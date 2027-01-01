"""Explicit, bounded local image/screen/camera analysis.

No automatic capture, monitoring, filesystem enumeration, image retention,
network egress, agent actions or screenshot uploads to third-party services.
"""

import base64
import csv
import math
import fcntl
import glob
import io
import json
import os
import re
import resource
import shutil
import stat
import subprocess
import tempfile
import unicodedata
import warnings
from pathlib import Path
from time import monotonic, sleep
from typing import Callable

from nexus.config.settings import Settings
from nexus.models.resource_budget import ResourceBudget
from nexus.models.ollama_transport import (
    OllamaCancelledError, OllamaHTTPError, OllamaTimeoutError, OllamaUnavailableError,
    OllamaTransport, OllamaTransportError,
)
from nexus.security.paths import PathSecurity


class VisionError(RuntimeError):
    """Generic operational failure without image data or credentials."""


class VisionMemoryError(VisionError):
    """Insufficient live memory for safe local inference."""


class VisionInputError(VisionError, ValueError):
    """Image or capture parameters violate the explicit security limits."""


class LocalVision:
    MAX_INPUT_BYTES = 6 * 1024 * 1024
    MAX_OUTPUT_BYTES = 6 * 1024 * 1024
    MODEL_IMAGE_EDGE = 1536  # Reduce base64, decoding latency and RAM usage.
    MAX_PIXELS = 8_000_000
    MAX_DIMENSION = 4096
    MAX_PROMPT = 2000
    MAX_RESPONSE = 12000
    CAPTURE_TIMEOUT = 20
    # Common raster inputs are converted to metadata-free PNG for the model.
    # AVIF decoding depends on the Pillow build; unsupported codecs fail closed.
    FORMATS = frozenset({"PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF", "AVIF"})
    FILE_SUFFIXES = (".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp",
                     ".bmp", ".gif", ".tif", ".tiff", ".avif")
    DEFAULT_PROMPT = ("Analise a imagem realmente enviada. Identifique os objetos, textos "
                      "ou elementos visíveis com precisão e responda em português brasileiro. "
                      "Se estiver ilegível ou incerto, informe a limitação; não invente.")
    VISION_MODEL_PREFIXES = ("gemma3:", "llava:", "llama3.2-vision:",
                             "qwen2.5vl:", "qwen3-vl:", "moondream:", "minicpm-v:", "qwen3.5:")
    MODEL_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,127}$")
    MAX_CAMERA_INDEX = 255

    def __init__(self, settings: Settings, path_security: PathSecurity | None = None,
                 transport=None):
        self.settings = settings
        self.resource_budget = ResourceBudget.detect()
        self.path_security = path_security if path_security is not None else PathSecurity()
        self.transport = transport if transport is not None else OllamaTransport(
            base_url=settings.local_model_base_url
        )

    @classmethod
    def validate_question(cls, question: str | None) -> str:
        if question is None:
            return cls.DEFAULT_PROMPT
        if not isinstance(question, str) or not question.strip() or (
            len(question) > cls.MAX_PROMPT or "\x00" in question
        ):
            raise VisionInputError("Pergunta inválida (máximo 2000 caracteres).")
        return question.strip()

    @classmethod
    def validate_model(cls, model: str) -> str:
        if not isinstance(model, str) or not cls.MODEL_PATTERN.fullmatch(model):
            raise VisionInputError("Identificador de modelo local inválido.")
        return model

    @classmethod
    def _normalize_image(cls, data: bytes, *, max_edge: int | None = None,
                         portal_capture: bool = False) -> bytes:
        if not data or len(data) > cls.MAX_INPUT_BYTES:
            raise VisionInputError("Imagem vazia ou maior que 6 MiB.")
        try:
            from PIL import Image, ImageOps, UnidentifiedImageError
        except ImportError as exc:
            raise VisionError("Instale suporte de visão: pip install -e '.[vision]'.") from exc

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as raw:
                    if raw.format not in cls.FORMATS:
                        raise VisionInputError("Formato não suportado (PNG/JPEG/WEBP/BMP/GIF/TIFF/AVIF).")
                    width, height = raw.size
                    if (width <= 0 or height <= 0 or width > cls.MAX_DIMENSION
                            or height > cls.MAX_DIMENSION
                            or width * height > cls.MAX_PIXELS):
                        raise VisionInputError("Imagem excede 4096 px ou 8 megapixels.")
                    edge = min(cls.MODEL_IMAGE_EDGE, max_edge or cls.MODEL_IMAGE_EDGE)
                    if raw.format == "JPEG" and max(raw.size) > edge:
                        # JPEG can decode at reduced resolution. For notebook
                        # cameras this avoids full-resolution RGB allocations.
                        # JPEG uses the smaller of both axis reduction ratios.
                        # Match the aspect ratio without decoding below the target.
                        longest = max(width, height)
                        target = tuple(max(1, (side * edge + longest - 1) // longest)
                                       for side in (width, height))
                        raw.draft("RGB", target)
                    raw.load()
                    # A square bounding box is invariant under EXIF rotations.
                    # Shrink before transposing to avoid a second full-size frame.
                    if max(raw.size) > edge:
                        raw.thumbnail(
                            (edge, edge),
                            Image.Resampling.LANCZOS,
                            # JPEG already received its decoder hint before load().
                            reducing_gap=None if raw.format == "JPEG" else 2.0,
                        )
                    ImageOps.exif_transpose(raw, in_place=True)
                    if portal_capture and ("A" in raw.getbands() or "transparency" in raw.info):
                        # Discard invisible RGB data before OCR or inference.
                        rgba = raw if raw.mode == "RGBA" else raw.convert("RGBA")
                        normalized = Image.new("RGB", raw.size)
                        normalized.paste(rgba, mask=rgba.getchannel("A"))
                    else:
                        normalized = raw if raw.mode == "RGB" else raw.convert("RGB")
                    if portal_capture and normalized.getbbox() is None:
                        raise VisionError(
                            "O portal retornou uma captura preta ou transparente. "
                            "Deixe o conteúdo visível e selecione novamente no diálogo do sistema."
                        )
                    normalized.info.clear()
                    buffer = io.BytesIO()
                    normalized.save(buffer, format="PNG", optimize=True)
                    image = buffer.getvalue()
                    # For detailed photos, PNG may expand to several megabytes.
                    # JPEG is accepted by Ollama and uses fewer local resources.
                    if len(image) > 1024 * 1024:
                        buffer = io.BytesIO()
                        normalized.save(buffer, format="JPEG", quality=84,
                                        optimize=True, progressive=False)
                        image = buffer.getvalue()
        except VisionInputError:
            raise
        except (OSError, ValueError, Image.DecompressionBombWarning,
                Image.DecompressionBombError) as exc:
            raise VisionInputError("Imagem inválida, corrompida ou excessiva.") from exc
        if len(image) > cls.MAX_OUTPUT_BYTES:
            raise VisionInputError("Imagem normalizada maior que 6 MiB.")
        return image

    def image_from_file(self, source: str | Path, *, preserve_text: bool = False) -> bytes:
        if not isinstance(source, (str, Path)) or not os.fspath(source).strip():
            raise VisionInputError("Caminho de imagem inválido.")
        path = Path(source).expanduser()
        if path.suffix.lower() not in self.FILE_SUFFIXES:
            raise VisionInputError("Somente PNG, JPEG, WEBP, BMP, GIF, TIFF ou AVIF.")
        try:
            with self.path_security.open_regular_file(path) as (fd, _):
                if os.fstat(fd).st_size > self.MAX_INPUT_BYTES:
                    raise VisionInputError("Imagem maior que 6 MiB.")
                data = bytearray()
                while len(data) <= self.MAX_INPUT_BYTES:
                    chunk = os.read(fd, min(65536, self.MAX_INPUT_BYTES + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
        except (OSError, PermissionError) as exc:
            raise VisionInputError("Imagem fora do HOME autorizado ou inacessível.") from exc
        return self._normalize_image(bytes(data), max_edge=(self.MODEL_IMAGE_EDGE
                                    if preserve_text else self.resource_budget.vision_edge))

    @classmethod
    def _limit_capture_output(cls) -> None:
        # Linux kernel hard-limit on the child's stdout regular file.
        # Enforced while the capture runs, not only after it finishes.
        resource.setrlimit(
            resource.RLIMIT_FSIZE,
            (cls.MAX_INPUT_BYTES + 1, cls.MAX_INPUT_BYTES + 1),
        )

    @classmethod
    def _capture(cls, command: list[str], *, max_edge: int | None = None, timeout: int | None = None) -> bytes:
        # No shell; stdout is an anonymous OS temporary file, not a saved screenshot.
        # Bounded subprocess runtime and file size prevent unbounded pipe allocation.
        try:
            with tempfile.TemporaryFile(mode="w+b") as output:
                result = subprocess.run(
                    command, stdin=subprocess.DEVNULL, stdout=output,
                    stderr=subprocess.DEVNULL, timeout=min(timeout or cls.CAPTURE_TIMEOUT, cls.CAPTURE_TIMEOUT),
                    check=False, preexec_fn=cls._limit_capture_output,
                )
                if result.returncode != 0:
                    raise VisionError("Não foi possível capturar imagem local.")
                if output.tell() > cls.MAX_INPUT_BYTES:
                    raise VisionInputError("Captura maior que 6 MiB.")
                output.seek(0)
                return cls._normalize_image(output.read(cls.MAX_INPUT_BYTES + 1),
                                            max_edge=max_edge)
        except (subprocess.TimeoutExpired, OSError) as exc:
            raise VisionError("Captura local falhou ou ultrapassou o tempo limite.") from exc

    @staticmethod
    def is_wayland_session() -> bool:
        return bool(os.environ.get("WAYLAND_DISPLAY")) or (
            os.environ.get("XDG_SESSION_TYPE", "").strip().lower() == "wayland"
        )

    def screen(self) -> bytes:
        if self.is_wayland_session():
            # The Tela button asks for a screen/monitor, not a window-only
            # capture. Legacy portals support the interactive chooser only.
            return self.selected_screen(window=False)
        if os.environ.get("DISPLAY"):
            binary = shutil.which("import")
            if not binary:
                raise VisionError("X11 exige ImageMagick (comando import).")
            return self._capture([binary, "-window", "root", "png:-"],
                                 max_edge=self.MODEL_IMAGE_EDGE)
        raise VisionError("Não há sessão gráfica Wayland/X11 disponível.")

    def selected_screen(self, *, window: bool = True) -> bytes:
        """Select a window (or monitor) in the compositor, then read one frame."""
        from nexus.vision.portal import PortalError, choose_screenshot
        try:
            selected = choose_screenshot(window=window)
            # Portal files may be outside HOME. Treat the URI as a one-shot
            # capability, with a bounded read and the normal image sanitizer.
            with selected.open("rb") as stream:
                data = stream.read(self.MAX_INPUT_BYTES + 1)
            return self._normalize_image(data, max_edge=self.MODEL_IMAGE_EDGE,
                                         portal_capture=True)
        except PortalError as exc:
            raise VisionError(str(exc)) from exc
        except OSError as exc:
            raise VisionError("Imagem do portal não pôde ser lida.") from exc

    @staticmethod
    def _camera_supports_capture(path: Path) -> bool:
        """Check V4L2 capture capability, not merely /dev/video* existence.

        Some integrated webcams have two nodes: a video capture node and a
        metadata-only node. A QUERYCAP ioctl does not capture any frames.
        """
        try:
            flags = (os.O_RDONLY | os.O_NONBLOCK |
                     getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0))
            fd = os.open(path, flags)
            try:
                if not stat.S_ISCHR(os.fstat(fd).st_mode):
                    return False
                capability = bytearray(104)  # struct v4l2_capability
                fcntl.ioctl(fd, 0x80685600, capability, True)  # VIDIOC_QUERYCAP
                flags = int.from_bytes(capability[84:88], "little")
                device_caps = int.from_bytes(capability[88:92], "little")
                effective = device_caps if flags & 0x80000000 else flags
                return bool(effective & (0x00000001 | 0x00001000))
            finally:
                os.close(fd)
        except (OSError, ValueError):
            # An inaccessible/unsupported V4L2 device must not be offered.
            return False

    @staticmethod
    def cameras() -> list[tuple[int, str]]:
        """Discover actual V4L2 video capture devices without taking photos."""
        devices = []
        for path in glob.glob("/dev/video[0-9]*"):
            name = Path(path).name
            if not re.fullmatch(r"video(?:0|[1-9][0-9]{0,2})", name):
                continue
            index = int(name[5:])
            if index > LocalVision.MAX_CAMERA_INDEX:
                continue
            if not LocalVision._camera_supports_capture(Path(path)):
                continue
            try:
                label = Path(f"/sys/class/video4linux/{name}/name").read_text().strip()
            except OSError:
                label = "Câmera"
            devices.append((index, label[:100] or "Câmera"))
        return sorted(devices)

    @staticmethod
    def camera_discovery_hint() -> str:
        """Explain why discovery is empty without opening or capturing a device."""
        nodes = glob.glob("/dev/video[0-9]*")
        if not nodes:
            return "Nenhum dispositivo /dev/video foi encontrado. Conecte a webcam e confira a tecla/tampa de privacidade."
        if all(not os.access(path, os.R_OK) for path in nodes):
            return "Dispositivos /dev/video existem, mas o usuário não tem acesso de leitura. Confira permissões e grupos."
        return ("Dispositivos /dev/video encontrados, mas nenhum oferece captura V4L2 acessível. "
                "Confira permissões, se a webcam está em uso e o driver da câmera.")

    @staticmethod
    def _camera_frame_is_dark(image: bytes) -> bool:
        """Detect near-black captures without storing or changing image data.

        Returning a black first frame is common while a UVC device adjusts
        exposure. A closed privacy shutter may produce the same result.
        """
        from PIL import Image, ImageStat
        with Image.open(io.BytesIO(image)) as frame:
            frame.thumbnail((96, 96))
            sample = frame.convert("L")
            mean = ImageStat.Stat(sample).mean[0]
            _low, high = sample.getextrema()
            return mean < 10 and high < 28

    def camera(self, index: int, *, preserve_text: bool = False) -> bytes:
        if type(index) is not int or not 0 <= index <= self.MAX_CAMERA_INDEX:
            raise VisionInputError("Câmera deve ter índice de 0 a 255.")
        binary = shutil.which("ffmpeg")
        if not binary:
            raise VisionError("Captura de câmera exige FFmpeg.")
        edge = self.MODEL_IMAGE_EDGE if preserve_text else self.resource_budget.vision_edge
        # One preferred MJPEG still, then at most one compatible retry.
        # OCR retains native detail; object recognition uses a smaller frame.
        size = "1280x720" if preserve_text else "640x480"
        filters = (r"select=gte(n\,8)," +
                   (f"scale=w='min(iw,{edge})':h='min(ih,{edge})':" if preserve_text
                    else f"scale={edge}:{edge}:") +
                   "force_original_aspect_ratio=decrease:force_divisible_by=2")
        dark = False
        last_error = None
        for preferred in (True, False):
            input_options = (["-input_format", "mjpeg", "-video_size", size, "-framerate", "30"]
                             if preferred else [])
            try:
                image = self._capture([
                    binary, "-hide_banner", "-loglevel", "error", "-nostdin",
                    "-f", "video4linux2", *input_options, "-i", f"/dev/video{index}",
                    "-filter_threads", "1", "-vf", filters if preferred else
                    filters.replace(r"n\,8", r"n\,16", 1),
                    "-frames:v", "1", "-threads", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1",
                ], max_edge=edge, timeout=8)
                if not self._camera_frame_is_dark(image):
                    return image
                dark = True
            except VisionInputError:
                raise
            except VisionError as exc:
                last_error = exc
        if dark:
            raise VisionError(
                f"A câmera {index} retornou imagem praticamente preta após duas tentativas. "
                "Confira iluminação e privacidade."
            )
        raise VisionError(
            f"A câmera {index} não conseguiu capturar uma foto. "
            "Verifique permissões, se ela está em uso e o formato V4L2."
        ) from last_error

    def prepare_camera_frame(self, image: bytes, *, preserve_text: bool = False) -> bytes:
        """Validate an authorized live JPEG before allowing visual inference."""
        normalized = self._normalize_image(image, max_edge=(self.MODEL_IMAGE_EDGE if preserve_text else self.resource_budget.vision_edge))
        if self._camera_frame_is_dark(normalized):
            raise VisionError(
                "A câmera retornou uma imagem praticamente preta. "
                "Verifique a iluminação e a tampa de privacidade antes de tentar novamente."
            )
        return normalized

    def _installed_vision_model(self, requested: str | None) -> str:
        """Honor explicit choices; ECO prefers smaller installed visual models."""
        configured = os.environ.get("NEXUS_VISION_MODEL", "").strip()
        explicit = requested is not None or bool(configured)
        preferred = "moondream:latest" if self.resource_budget.mode == "eco" else "gemma3:4b"
        candidate = self.validate_model(requested if requested is not None else
                                        (configured or preferred))
        query = getattr(self.transport, "list_models", None)
        if not callable(query):
            return candidate
        try:
            installed = query()
        except OllamaTransportError as exc:
            raise VisionError(
                "Ollama local indisponível. Inicie o Ollama e confira o modelo visual."
            ) from exc
        if not isinstance(installed, list):
            raise VisionError("Não foi possível consultar os modelos do Ollama.")
        names = [name for name in installed if isinstance(name, str)]
        # Prefer the experimentally validated compact model when already
        # installed. Never pull models or override an explicit selection.
        if not explicit and (self.resource_budget.mode == "eco" or self.resource_budget.compact) and "qwen3.5:0.8b" in names:
            return "qwen3.5:0.8b"
        if candidate in names:
            if not candidate.startswith(self.VISION_MODEL_PREFIXES):
                raise VisionError(
                    f"O modelo '{candidate}' não possui capacidade visual confirmada. "
                    "Use um modelo visual local, como moondream:latest."
                )
            return candidate
        if not explicit:
            alternatives = [name for name in names if name.startswith(self.VISION_MODEL_PREFIXES)]
            query_size = getattr(self.transport, "model_size", None)
            if self.resource_budget.mode == "eco" and len(alternatives) > 1 and callable(query_size):
                measured = []
                for name in alternatives:
                    try:
                        size = query_size(self.validate_model(name))
                    except (OllamaTransportError, VisionInputError):
                        continue
                    if type(size) is int and size > 0:
                        measured.append((size, name))
                if measured:
                    return min(measured)[1]
            if alternatives:
                return self.validate_model(alternatives[0])
        raise VisionError(
            f"Modelo visual '{candidate}' não está instalado no Ollama local. "
            f"Instale um modelo compatível: ollama pull {preferred}. Ou ajuste a seleção. "
            "A imagem não foi enviada a outro serviço."
        )

    def _check_visual_memory(self, model_name: str) -> None:
        """Avoid starting a large model when the eco profile is under pressure.

        Ollama's disk size is only a hint, not an exact RAM prediction. The
        check is deliberately conservative; it never unloads another app's
        model or silently changes the requested vision model.
        """
        query_size = getattr(self.transport, "model_size", None)
        if self.resource_budget.mode != "eco" and not callable(query_size):
            return
        available = self.resource_budget.available_now_mib()
        if available is None:
            if callable(query_size):
                raise VisionMemoryError("Não foi possível verificar a RAM disponível para análise visual.")
            return
        if available < 1024:
            raise VisionMemoryError(
                "Memória disponível abaixo de 1 GiB. A análise visual foi "
                "interrompida antes de carregar o modelo. Feche aplicativos "
                "pesados e confira 'free -h' e 'ollama ps'."
            )
        query_size = getattr(self.transport, "model_size", None)
        if not callable(query_size):
            return  # An injected adapter cannot provide a size estimate.
        try:
            size = query_size(model_name)
        except OllamaTransportError as exc:
            raise VisionError("Não foi possível verificar o tamanho do modelo visual local.") from exc
        if type(size) is not int or size <= 0:
            raise VisionError("Tamanho do modelo visual local inválido.")
        size_mib = (size + 1024 * 1024 - 1) // (1024 * 1024)
        if size_mib + 512 > available:
            raise VisionMemoryError(
                f"Memória insuficiente para análise visual no perfil {self.resource_budget.mode}: "
                f"{available} MiB disponíveis, modelo '{model_name}' com "
                f"{size_mib} MiB em disco (mínimo estimado: {size_mib + 512} MiB). Feche aplicativos pesados ou "
                "configure um modelo visual local menor. Nenhuma imagem foi enviada."
            )

    @staticmethod
    def requests_text(question: str | None) -> bool:
        """Explicit transcription only; never infer an instruction from OCR."""
        if not question:
            return False
        folded = unicodedata.normalize("NFKD", question.casefold())
        folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
        folded = re.sub(r"[^a-z0-9 ]", " ", folded)
        folded = " ".join(folded.split())
        return folded in {
            "leia o pdf", "leia a pagina", "transcreva a pagina", "extraia o texto do pdf",
            "leia o texto", "leia a tela", "leia o texto da tela",
            "leia o texto da imagem", "leia o texto desta imagem",
            "leia o texto desta tela", "transcreva o texto",
            "transcreva o texto da imagem", "transcreva o texto da tela",
            "extraia o texto", "extraia o texto da imagem",
            "extraia o texto da tela", "qual texto aparece na tela",
            "o que esta escrito na tela", "o que esta escrito na imagem",
            "read the text", "transcribe the text", "extract text",
        }

    @staticmethod
    def _run_ocr(command: list[str], image: bytes,
                 is_cancelled: Callable[[], bool] | None) -> subprocess.CompletedProcess:
        """Run local OCR with bounded time and cooperative cancellation."""
        env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
        if is_cancelled is None:
            return subprocess.run(command, input=image, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=12,
                                  check=False, env=env)
        if is_cancelled():
            raise VisionError("Análise cancelada.")
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=env) as process:
            deadline = monotonic() + 12
            pending = image
            try:
                while True:
                    if is_cancelled():
                        raise VisionError("Análise cancelada.")
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, 12)
                    try:
                        output, _ = process.communicate(input=pending, timeout=min(0.2, remaining))
                    except subprocess.TimeoutExpired:
                        pending = None
                        continue
                    if is_cancelled():
                        raise VisionError("Análise cancelada.")
                    return subprocess.CompletedProcess(command, process.returncode, stdout=output)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

    @staticmethod
    def _camera_ocr_tsv(output: bytes) -> tuple[str, float | None]:
        """Word-level engine confidence, not a calibrated accuracy probability."""
        if len(output) > 1024 * 1024:
            raise VisionError("Resultado OCR excede o limite de diagnóstico.")
        rows = csv.DictReader(io.StringIO(output.decode("utf-8", errors="replace")),
                              delimiter="\t", quoting=csv.QUOTE_NONE)
        lines = {}
        scores = []
        for index, row in enumerate(rows):
            if index >= 4000:
                raise VisionError("Resultado OCR excede o limite de diagnóstico.")
            if row.get("level") != "5":
                continue
            word = (row.get("text") or "").strip()
            if not word:
                continue
            try:
                score = float(row.get("conf") or "-1")
            except ValueError:
                continue
            if not math.isfinite(score) or not 0 <= score <= 100:
                continue
            key = tuple(row.get(k) for k in ("page_num", "block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(word)
            scores.append(score)
        return "\n".join(" ".join(words) for words in lines.values()), (
            round(sum(scores) / len(scores), 1) if scores else None)

    def _screen_ocr(self, image: bytes, *, explicit: bool, camera_text: bool = False,
                    is_cancelled: Callable[[], bool] | None = None) -> dict | None:
        def check_cancelled():
            if is_cancelled and is_cancelled():
                raise VisionError("Análise cancelada.")

        check_cancelled()
        binary = shutil.which("tesseract")
        if binary:
            normalized = self._normalize_image(image, max_edge=self.MODEL_IMAGE_EDGE)
            check_cancelled()
            try:
                result = self._run_ocr(
                    [binary, "stdin", "stdout", "-l", "por+eng", "--psm", "11"]
                    + (["tsv"] if camera_text else []),
                    normalized, is_cancelled,
                )
            except (OSError, subprocess.TimeoutExpired):
                result = None
            check_cancelled()
            confidence = None
            extracted = ""
            if result is not None and result.returncode == 0:
                if camera_text:
                    extracted, confidence = self._camera_ocr_tsv(result.stdout)
                else:
                    extracted = result.stdout.decode("utf-8", errors="replace").strip()
            # A single bounded contrast/block pass for a weak camera OCR result.
            # Confidence is heuristic: do not trade most of the text for one word.
            if camera_text and (confidence is None or confidence < 70):
                from PIL import Image, ImageOps
                check_cancelled()
                with Image.open(io.BytesIO(normalized)) as frame:
                    enhanced = ImageOps.autocontrast(frame.convert("L"), cutoff=1)
                    buffer = io.BytesIO()
                    with enhanced:
                        enhanced.save(buffer, format="PNG")
                try:
                    second = self._run_ocr(
                        [binary, "stdin", "stdout", "-l", "por+eng", "--psm", "6", "tsv"],
                        buffer.getvalue(), is_cancelled)
                except (OSError, subprocess.TimeoutExpired):
                    second = None
                check_cancelled()
                if second is not None and second.returncode == 0:
                    alternate, score = self._camera_ocr_tsv(second.stdout)
                    if (score is not None and score >= 70
                            and score >= (confidence or 0) + 10
                            and len(re.findall(r"\w", alternate)) >= max(1, len(re.findall(r"\w", extracted)))):
                        extracted, confidence = alternate, score
            if extracted:
                if len(re.findall(r"\w", extracted)) >= (1 if explicit else 12):
                    description = ("Texto reconhecido na imagem (OCR local; "
                                   "objetos e layout não foram interpretados):\n\n"
                                   + extracted[:self.MAX_RESPONSE - 180])
                    answer = {"model": "tesseract:por+eng", "description": description}
                    if camera_text:
                        answer["ocr_mean_word_confidence"] = confidence
                        answer["ocr_uncertain"] = confidence is None or confidence < 70
                        if answer["ocr_uncertain"]:
                            answer["description"] += "\n\n[Leitura incerta: confira a foto, a iluminação e a distância.]"
                    return answer
        if explicit:
            raise VisionError(
                "OCR local indisponível ou nenhum texto legível. Confira Tesseract, "
                "os idiomas por/eng e a resolução da imagem. Nenhum modelo visual foi carregado."
            )
        return None

    def describe_camera_text(self, image: bytes, *, is_cancelled=None) -> dict:
        """Explicit photo transcription with sparse-text segmentation."""
        return self._screen_ocr(image, explicit=True, camera_text=True,
                                is_cancelled=is_cancelled)

    def describe_screen(self, image: bytes, *, question: str | None = None,
                        model: str | None = None,
                        is_cancelled: Callable[[], bool] | None = None) -> dict:
        """Prefer OCR for authorized screen text; preserve visual questions."""
        prompt = self.validate_question(question)
        if is_cancelled and is_cancelled():
            raise VisionError("Análise cancelada.")
        if model is None and prompt == self.DEFAULT_PROMPT:
            result = self._screen_ocr(image, explicit=False, is_cancelled=is_cancelled)
            if result is not None:
                return result
        return self.describe(image, question=prompt, model=model,
                             is_cancelled=is_cancelled)

    def describe(self, image: bytes, *, question: str | None = None,
                 model: str | None = None,
                 is_cancelled: Callable[[], bool] | None = None) -> dict:
        def check_cancelled() -> None:
            if is_cancelled is not None and is_cancelled():
                raise VisionError("Análise cancelada.")

        check_cancelled()
        prompt = self.validate_question(question)
        if model is None and self.requests_text(prompt):
            return self._screen_ocr(image, explicit=True, is_cancelled=is_cancelled)
        model_name = self._installed_vision_model(model)
        check_cancelled()
        try:
            self._check_visual_memory(model_name)
        except VisionMemoryError:
            # Only switch an automatic choice before sending any image.
            # Do not change an explicit selection or an in-flight request.
            query = getattr(self.transport, "list_models", None)
            if (model is not None or os.environ.get("NEXUS_VISION_MODEL", "").strip()
                    or model_name == "qwen3.5:0.8b" or not callable(query)):
                raise
            check_cancelled()
            try:
                alternatives = query()
            except OllamaTransportError as exc:
                raise VisionError("Não foi possível consultar a alternativa visual local.") from exc
            if not isinstance(alternatives, list) or "qwen3.5:0.8b" not in alternatives:
                raise
            self._check_visual_memory("qwen3.5:0.8b")
            model_name = "qwen3.5:0.8b"
        check_cancelled()
        # Bound scene resolution on compact hardware. OCR has its own path;
        # the real visual reference gate must still pass.
        edge = self.resource_budget.vision_edge
        if model_name.startswith("qwen3.5:") and self.resource_budget.compact:
            edge = min(edge, 512)
        normalized = self._normalize_image(image, max_edge=edge)
        check_cancelled()
        options = self.resource_budget.vision_options()
        visual_keep_alive = self.resource_budget.keep_alive
        if self.resource_budget.mode == "balanced" and callable(getattr(self.transport, "model_size", None)):
            # A 45s visual lease can block the next text turn on a busy PC.
            visual_keep_alive = "0s"
            options["num_thread"] = min(options["num_thread"], 2)
            options["num_batch"] = min(options["num_batch"], 64)
        if model_name.startswith("moondream:"):
            # Image embeddings occupy context too. The compact 768-token
            # budget can leave almost no room for the question and answer.
            # Moondream 2 supports a 2048-token window; retain the eco
            # thread, batch, output and memory-admission limits.
            options["num_ctx"] = 2048
            if prompt == self.DEFAULT_PROMPT:
                # The small VQA model handles short, direct questions better
                # than multi-instruction prompts. Preserve custom questions.
                prompt = "Describe this image in Portuguese."
        if model_name.startswith("qwen3.5:"):
            # The 4 GB trial reached its memory ceiling during visual and
            # mixed workloads. Reduce KV context and batch only on compact
            # hardware; keep image detail and the memory admission reserve.
            options["num_ctx"] = 1536 if self.resource_budget.compact else 2048
            if self.resource_budget.compact:
                options["num_batch"] = min(options["num_batch"], 8)
            options["temperature"] = 0.0
        payload = {
            "model": model_name,
            "messages": [{
                "role": "user", "content": prompt,
                "images": [base64.b64encode(normalized).decode("ascii")],
            }],
            "stream": False,
            "options": options,
            "keep_alive": visual_keep_alive,
        }
        if model_name.startswith("qwen3.5:"):
            payload["think"] = False
            # Ground the answer without changing the authorized user question.
            # Do not guess brand, identity or unreadable markings from pixels.
            payload["messages"].insert(0, {
                "role": "system",
                "content": (
                    "Answer the question in its language. Use only visible evidence. "
                    "For a simple identification, answer in one short sentence. "
                    "Do not guess specific names, brands, locations or unreadable text. "
                    "If uncertain, say so."
                ),
            })
        check_cancelled()
        try:
            stream = getattr(self.transport, "chat_stream", None)
            generate = getattr(self.transport, "generate_stream", None)
            deadline = monotonic() + self.settings.local_model_timeout
            cancelled = is_cancelled or (lambda: False)
            native_first = model_name.startswith("moondream:") and callable(generate)
            if native_first:
                # Native Question/Answer completion avoids the known empty
                # chat response before loading the same model a second time.
                native = {
                    "model": model_name,
                    "prompt": prompt,
                    "images": payload["messages"][0]["images"],
                    "options": {**options, "temperature": 0.0},
                    "keep_alive": payload["keep_alive"],
                }
                response = generate(payload=native, timeout=self.settings.local_model_timeout,
                                    on_partial=lambda _text: None, is_cancelled=cancelled)
            elif callable(stream) and (is_cancelled is not None or model_name.startswith("qwen3.5:")):
                response = stream(payload=payload, timeout=self.settings.local_model_timeout,
                                  on_partial=lambda _text: None, is_cancelled=cancelled)
            else:
                response = self.transport.chat(payload=payload, timeout=self.settings.local_model_timeout)

            # One compatibility attempt only, without bypassing the cold-load
            # guard. Allow the zero-keepalive runner to finish unloading first.
            if (model_name.startswith("moondream:")
                    and (native_first or (is_cancelled is not None and callable(stream)))
                    and isinstance(response, dict) and response.get("done") is True
                    and isinstance(response.get("message"), dict)
                    and isinstance(response["message"].get("content"), str)
                    and not response["message"]["content"].strip()):
                retry_deadline = min(deadline, monotonic() + 8)
                while True:
                    check_cancelled()
                    try:
                        self._check_visual_memory(model_name)
                        break
                    except VisionMemoryError:
                        remaining = retry_deadline - monotonic()
                        if remaining <= 0:
                            raise
                        sleep(min(0.2, remaining))
                check_cancelled()
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise OllamaTimeoutError("tempo limite visual")
                if native_first and callable(stream):
                    response = stream(payload=payload, timeout=remaining,
                                      on_partial=lambda _text: None, is_cancelled=cancelled)
                else:
                    response = self.transport.chat(payload=payload, timeout=remaining)
        except OllamaCancelledError as exc:
            raise VisionError("Análise cancelada.") from exc
        except OllamaTimeoutError as exc:
            raise VisionError(
                f"O modelo visual '{model_name}' excedeu o tempo de resposta "
                f"({self.settings.local_model_timeout:g} s). Tente uma imagem "
                "menor ou um modelo visual mais leve. Use 'ollama ps' e 'free -h' "
                "para conferir os recursos locais."
            ) from exc
        except OllamaUnavailableError as exc:
            raise VisionError(
                "O Ollama não está acessível em 127.0.0.1:11434. "
                "A análise visual funciona sem internet, mas exige que "
                "o serviço Ollama esteja iniciado localmente."
            ) from exc
        except OllamaHTTPError as exc:
            code = exc.status_code
            if code in (500, 502, 503, 507):
                detail = ("O Ollama retornou erro interno ou falta de recursos "
                          f"(HTTP {code}). Confira 'ollama ps' e 'free -h'; "
                          "um modelo visual mais leve pode ajudar.")
            elif code in (400, 413, 422):
                detail = ("O Ollama rejeitou a requisição visual "
                          f"(HTTP {code}). Verifique a versão do Ollama e "
                          "a compatibilidade do modelo com imagens.")
            elif code == 404:
                detail = ("O modelo visual indicado não foi encontrado no "
                          "Ollama (HTTP 404). Confira 'ollama list'.")
            else:
                detail = f"Ollama local respondeu HTTP {code or 'desconhecido'}."
            raise VisionError(detail) from exc
        except OllamaTransportError as exc:
            raise VisionError(
                "A resposta do Ollama visual local está inválida. "
                "Verifique os logs do serviço e 'ollama ps'."
            ) from exc
        check_cancelled()
        if not isinstance(response, dict) or response.get("done") is not True:
            raise VisionError("Resposta visual incompleta do Ollama.")
        message = response.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise VisionError("Resposta visual inválida do Ollama.")
        answer = message["content"].strip()
        if not answer:
            reason = response.get("done_reason")
            reason = reason if reason in ("stop", "length", "load") else "desconhecido"
            count = response.get("eval_count")
            count = str(count) if type(count) is int and 0 <= count <= 1000000 else "desconhecido"
            raise VisionError(
                f"O modelo visual não retornou descrição. Modelo: {model_name}; "
                f"motivo: {reason}; tokens gerados: {count}."
            )
        if response.get("done_reason") == "length" or len(answer) > self.MAX_RESPONSE:
            suffix = "\n\n[Descrição parcial: limite de geração atingido. Faça uma pergunta mais específica.]"
            answer = answer[:self.MAX_RESPONSE - len(suffix)] + suffix
        return {"model": model_name, "description": answer}


def vision_dependencies() -> dict:
    """Readiness report only; never opens a camera, display or Ollama socket."""
    from importlib.util import find_spec
    return {
        "mode": "local-on-demand",
        "screen_capture_tested": False,
        "camera_capture_tested": False,
        "ollama_vision_tested": False,
        "checks": {
            "pillow": find_spec("PIL") is not None,
            "wayland_portal_client": find_spec("dbus_next") is not None,
            "x11_import": bool(shutil.which("import")),
            "camera_ffmpeg": bool(shutil.which("ffmpeg")),
            "screen_ocr_tesseract": bool(shutil.which("tesseract")),
        },
        "notice": "O diagnóstico não captura imagens nem valida hardware real. OCR requer idiomas por e eng.",
    }
