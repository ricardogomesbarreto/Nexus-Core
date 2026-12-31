"""Vision model isolation and simulated capture backends."""
import base64
import io
import subprocess

import pytest
from PIL import Image

from nexus.config.settings import Settings
from nexus.models.resource_budget import ResourceBudget
from nexus.vision.local import LocalVision, VisionError, VisionInputError, vision_dependencies


def image_bytes():
    output = io.BytesIO()
    Image.new("RGB", (16, 16), (120, 120, 120)).save(output, format="PNG")
    return output.getvalue()


class Transport:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def chat(self, *, payload, timeout):
        self.calls.append((payload, timeout))
        return self.response


def test_multimodal_local_payload_never_invokes_agent_tools():
    transport = Transport({"done": True, "message": {"content": "Uma tela simples."}})
    service = LocalVision(Settings(local_model_timeout=23.0), transport=transport)
    result = service.describe(image_bytes(), question="Descreva", model="gemma3:4b")
    assert result == {"model": "gemma3:4b", "description": "Uma tela simples."}
    payload, timeout = transport.calls[0]
    assert timeout == 23.0
    assert payload["stream"] is False
    assert "tools" not in payload
    assert payload["messages"][0]["content"] == "Descreva"
    image = base64.b64decode(payload["messages"][0]["images"][0])
    assert image.startswith(b"\x89PNG")


def test_cancelled_visual_preparation_never_posts_image_to_ollama(monkeypatch):
    transport = Transport({"done": True, "message": {"content": "sem uso"}})
    service = LocalVision(Settings(), transport=transport)
    state = {"cancelled": False}

    def prepare(image, *, max_edge):
        state["cancelled"] = True
        return image

    monkeypatch.setattr(service, "_normalize_image", prepare)
    with pytest.raises(VisionError, match="Análise cancelada"):
        service.describe(image_bytes(), is_cancelled=lambda: state["cancelled"])
    assert transport.calls == []


def test_already_cancelled_visual_request_skips_model_lookup():
    class TransportWithLookup(Transport):
        def list_models(self):
            raise AssertionError("lookup must not run after cancellation")

    service = LocalVision(Settings(), transport=TransportWithLookup({}))
    with pytest.raises(VisionError, match="Análise cancelada"):
        service.describe(image_bytes(), is_cancelled=lambda: True)


def test_eco_refuses_large_model_before_normalizing_or_sending_image(monkeypatch):
    class Inventory:
        sent = False

        def list_models(self): return ["gemma3:4b"]
        def model_size(self, name): return 3 * 1024 ** 3
        def chat(self, *, payload, timeout):
            self.sent = True
            raise AssertionError("memory gate must stop inference")

    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2048))
    transport = Inventory()
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr(service, "_normalize_image",
                        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("decode")))
    with pytest.raises(VisionError, match="2048 MiB disponíveis") as error:
        service.describe(b"private-frame")
    assert "Nenhuma imagem foi enviada" in str(error.value)
    assert not transport.sent


def test_eco_allows_model_when_local_memory_estimate_has_headroom(monkeypatch):
    class Inventory:
        def list_models(self): return ["gemma3:4b"]
        def model_size(self, name): return 2 * 1024 ** 3
        def chat(self, *, payload, timeout):
            return {"done": True, "message": {"content": "Uma imagem."}}

    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3072))
    assert LocalVision(Settings(), transport=Inventory()).describe(image_bytes())[
        "description"] == "Uma imagem."


def test_four_gib_uses_installed_small_vision_model_for_authorized_photo(monkeypatch):
    budget = ResourceBudget.detect(requested="eco", total_bytes=4 * 1024 ** 3,
                                   available_bytes=2500 * 1024 ** 2, cores=4)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2500))
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    class Inventory:
        payload = None
        def list_models(self): return ["gemma3:4b", "moondream:latest"]
        def model_size(self, name):
            assert name == "moondream:latest"
            return 1700 * 1024 ** 2
        def chat(self, *, payload, timeout):
            self.payload = payload
            return {"done": True, "message": {"content": "Uma cadeira."}}
    transport = Inventory()
    result = LocalVision(Settings(), transport=transport).describe(image_bytes())
    assert result == {"model": "moondream:latest", "description": "Uma cadeira."}
    assert transport.payload["options"]["num_batch"] == 16
    assert transport.payload["options"]["num_ctx"] == 2048
    assert transport.payload["options"]["num_thread"] == 2
    assert transport.payload["options"]["num_predict"] == 96
    assert transport.payload["messages"][0]["content"] == "Describe this image in Portuguese."
    assert transport.payload["keep_alive"] == "0s"
    assert base64.b64decode(transport.payload["messages"][0]["images"][0]).startswith(b"\x89PNG")


def test_eco_blocks_vision_under_one_gib_without_model_metadata(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 617))
    transport = Transport({})
    with pytest.raises(VisionError, match="abaixo de 1 GiB"):
        LocalVision(Settings(), transport=transport).describe(image_bytes())
    assert transport.calls == []


@pytest.mark.parametrize("response", [
    {}, {"done": False, "message": {"content": "unfinished"}},
    {"done": True, "message": {}},
    {"done": True, "message": {"content": ""}},
])
def test_model_response_must_be_finished_nonempty_text(response):
    with pytest.raises(VisionError):
        LocalVision(Settings(), transport=Transport(response)).describe(image_bytes())


@pytest.mark.parametrize("camera", [-1, 256, "0", True, None])
def test_invalid_camera_index_fails_before_hardware(monkeypatch, camera):
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: None)
    with pytest.raises(VisionInputError):
        LocalVision(Settings()).camera(camera)


def test_missing_graphical_session_fails_closed(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(VisionError):
        LocalVision(Settings()).screen()


def test_capture_backends_use_fixed_arguments(monkeypatch):
    service = LocalVision(Settings())
    calls = []
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: "/bin/" + n)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    service._capture = lambda args, **kwargs: calls.append(args) or image_bytes()
    monkeypatch.setattr(service, "selected_screen", lambda *, window: calls.append(
        ("portal", window)) or image_bytes())
    service.screen()
    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.setenv("DISPLAY", ":1")
    service.screen()
    service.camera(2)
    service.camera(10)
    assert calls[0] == ("portal", False)  # Tela requests a screen, not a window.
    assert calls[1] == ["/bin/import", "-window", "root", "png:-"]
    assert calls[2][-1] == "pipe:1"
    assert "/dev/video2" in calls[2]
    assert "-nostdin" in calls[2]
    assert "/dev/video10" in calls[3]


def test_capture_output_is_bounded(monkeypatch):
    class Result:
        returncode = 0

    def run(argv, *, stdout, **kwargs):
        stdout.write(b"x" * (LocalVision.MAX_INPUT_BYTES + 1))
        return Result()

    monkeypatch.setattr("nexus.vision.local.subprocess.run", run)
    with pytest.raises(VisionInputError):
        LocalVision._capture(["fake-capture"])


def test_capture_timeout_is_sanitized(monkeypatch):
    def run(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    monkeypatch.setattr("nexus.vision.local.subprocess.run", run)
    with pytest.raises(VisionError, match="tempo limite"):
        LocalVision._capture(["fake-capture"])


def test_capability_probe_does_not_use_hardware(monkeypatch):
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: None)
    monkeypatch.setattr("importlib.util.find_spec", lambda n: None)
    result = vision_dependencies()
    assert result["camera_capture_tested"] is False
    assert result["screen_capture_tested"] is False
    assert not any(result["checks"].values())


def test_capture_applies_os_file_size_limit(monkeypatch):
    options = {}
    class Result:
        returncode = 0

    def run(argv, *, stdout, preexec_fn=None, **kwargs):
        options["preexec_fn"] = preexec_fn
        stdout.write(image_bytes())
        return Result()

    monkeypatch.setattr("nexus.vision.local.subprocess.run", run)
    assert LocalVision._capture(["capture-test"]).startswith(b"\x89PNG")
    assert options["preexec_fn"] == LocalVision._limit_capture_output


def test_capture_can_normalize_directly_to_eco_edge(monkeypatch):
    class Result:
        returncode = 0

    def run(argv, *, stdout, **kwargs):
        output = io.BytesIO()
        Image.new("RGB", (1800, 1200), "purple").save(output, "PNG")
        stdout.write(output.getvalue())
        return Result()

    monkeypatch.setattr("nexus.vision.local.subprocess.run", run)
    with Image.open(io.BytesIO(LocalVision._capture(["capture-test"], max_edge=768))) as out:
        assert max(out.size) <= 768


def test_camera_skips_initial_exposure_frames(monkeypatch):
    service = LocalVision(Settings())
    commands = []
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: "/usr/bin/ffmpeg")
    service._capture = lambda args, **kwargs: commands.append(args) or image_bytes()
    assert service.camera(0).startswith(b"\x89PNG")
    assert len(commands) == 1  # One authorized still photo, no continuous preview.
    filters = commands[0][commands[0].index("-vf") + 1]
    assert filters.startswith(r"select=gte(n\,8),scale=")
    assert "force_original_aspect_ratio=decrease" in filters
    assert commands[0][commands[0].index("-threads") + 1] == "1"
    assert commands[0][commands[0].index("-frames:v") + 1] == "1"


def test_black_camera_capture_is_not_sent_to_visual_model(monkeypatch):
    from PIL import Image
    blank = io.BytesIO()
    Image.new("RGB", (100, 80), (0, 0, 0)).save(blank, "PNG")
    service = LocalVision(Settings())
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: "/usr/bin/ffmpeg")
    service._capture = lambda args, **kwargs: blank.getvalue()
    with pytest.raises(VisionError, match="praticamente preta"):
        service.camera(0)


def test_bright_camera_frame_remains_usable():
    assert LocalVision._camera_frame_is_dark(image_bytes()) is False


def test_moondream_preserves_explicit_question_and_reports_empty_response(monkeypatch):
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2500))
    transport = Transport({"done": True, "done_reason": "stop", "eval_count": 1,
                           "message": {"content": ""}})
    service = LocalVision(Settings(), transport=transport)
    with pytest.raises(VisionError, match=r"moondream:latest; motivo: stop; tokens gerados: 1"):
        service.describe(image_bytes(), question="What color is the object?", model="moondream:latest")
    payload, _ = transport.calls[0]
    assert payload["messages"][0]["content"] == "What color is the object?"
    assert payload["options"]["num_ctx"] == 2048


def test_screen_ocr_uses_local_text_without_ollama(monkeypatch):
    transport = Transport({})
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda name: "/usr/bin/tesseract")
    def run(args, **kwargs):
        assert args == ["/usr/bin/tesseract", "stdin", "stdout", "-l", "por+eng", "--psm", "11"]
        assert kwargs["env"]["OMP_THREAD_LIMIT"] == "1"
        assert kwargs["timeout"] == 12
        assert kwargs["input"].startswith(b"\\x89PNG".replace(b"\\x89", bytes([137])))
        return subprocess.CompletedProcess(args, 0, stdout="NEXUS CORE — Conversa local".encode())
    monkeypatch.setattr("nexus.vision.local.subprocess.run", run)
    result = service.describe_screen(image_bytes())
    assert result["model"] == "tesseract:por+eng"
    assert "NEXUS CORE" in result["description"]
    assert not transport.calls


def test_screen_ocr_missing_falls_back_to_visual_model(monkeypatch):
    transport = Transport({"done": True, "message": {"content": "Uma janela."}})
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda name: None)
    assert service.describe_screen(image_bytes())["description"] == "Uma janela."
    assert len(transport.calls) == 1


@pytest.mark.parametrize("question", ["Leia o texto da imagem.", "O que está escrito na tela?", "TRANSCR EVA o texto"])
def test_explicit_ocr_question_routing(monkeypatch, question):
    expected = question != "TRANSCR EVA o texto"
    assert LocalVision.requests_text(question) is expected


def test_explicit_ocr_short_text_does_not_load_ollama(monkeypatch):
    transport = Transport({})
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: "/usr/bin/tesseract")
    monkeypatch.setattr("nexus.vision.local.subprocess.run",
                        lambda args, **kw: subprocess.CompletedProcess(args, 0, stdout=b"OK"))
    result = service.describe(image_bytes(), question="Leia o texto da imagem")
    assert result["model"] == "tesseract:por+eng"
    assert result["description"].endswith("OK")
    assert not transport.calls


def test_explicit_ocr_missing_does_not_invent_visual_answer(monkeypatch):
    transport = Transport({})
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda n: None)
    with pytest.raises(VisionError, match="OCR local indisponível"):
        service.describe(image_bytes(), question="Leia a tela")
    assert not transport.calls


def test_eco_prefers_moondream_on_six_gib_notebook(monkeypatch):
    budget = ResourceBudget.detect(requested="eco", total_bytes=7 * 1024**3,
                                   available_bytes=2500 * 1024**2, cores=4)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    class Inventory:
        def list_models(self): return ["gemma3:4b", "moondream:latest"]
    assert LocalVision(Settings(), transport=Inventory())._installed_vision_model(None) == "moondream:latest"


def test_explicit_vision_model_overrides_environment_and_never_falls_back(monkeypatch):
    monkeypatch.setenv("NEXUS_VISION_MODEL", "moondream:latest")
    class Inventory:
        def list_models(self): return ["moondream:latest", "gemma3:4b"]
    service = LocalVision(Settings(), transport=Inventory())
    assert service._installed_vision_model("gemma3:4b") == "gemma3:4b"
    with pytest.raises(VisionError, match="não está instalado"):
        service._installed_vision_model("llava:latest")


def test_eco_fallback_prefers_smallest_measured_visual_model(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    class Inventory:
        def list_models(self): return ["gemma3:4b", "llava:latest", "qwen3:1.7b"]
        def model_size(self, name):
            return {"gemma3:4b": 3 * 1024**3, "llava:latest": 2 * 1024**3}[name]
    assert LocalVision(Settings(), transport=Inventory())._installed_vision_model(None) == "llava:latest"


def test_cancelled_vision_response_is_discarded():
    state = {"cancelled": False}
    class TransportWithCancellation(Transport):
        def chat(self, *, payload, timeout):
            state["cancelled"] = True
            return {"done": True, "message": {"content": "Não exibir"}}
    service = LocalVision(Settings(), transport=TransportWithCancellation({}))
    with pytest.raises(VisionError, match="Análise cancelada"):
        service.describe(image_bytes(), is_cancelled=lambda: state["cancelled"])


def test_ocr_cooperative_cancellation_reaps_real_child():
    import sys
    import time
    started = time.monotonic()
    with pytest.raises(VisionError, match="Análise cancelada"):
        LocalVision._run_ocr(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            b"image", lambda: time.monotonic() - started >= 0.25,
        )
    assert time.monotonic() - started < 3


def test_ocr_cooperative_poll_preserves_full_input():
    import sys
    import hashlib
    image = b"x" * 100000
    code = ("import sys, time, hashlib; data=sys.stdin.buffer.read(); "
            "time.sleep(0.3); print(hashlib.sha256(data).hexdigest())")
    result = LocalVision._run_ocr([sys.executable, "-c", code], image, lambda: False)
    assert result.returncode == 0
    assert result.stdout.decode().strip() == hashlib.sha256(image).hexdigest()


def test_cancelled_ocr_never_falls_back_to_ollama(monkeypatch):
    transport = Transport({})
    service = LocalVision(Settings(), transport=transport)
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda name: "/usr/bin/tesseract")
    def cancelled(*args, **kwargs):
        raise VisionError("Análise cancelada.")
    monkeypatch.setattr(service, "_run_ocr", cancelled)
    with pytest.raises(VisionError, match="Análise cancelada"):
        service.describe_screen(image_bytes(), is_cancelled=lambda: False)
    assert not transport.calls


@pytest.mark.parametrize("cancel", [False, True])
def test_visual_stream_closes_response_and_preserves_image(monkeypatch, cancel):
    import json
    from nexus.models.ollama_transport import OllamaTransport
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "balanced")
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    state = {"cancelled": False}
    requests = []

    class Frames:
        closed = False
        reads = 0
        def __enter__(self):
            return self
        def __exit__(self, *_):
            self.closed = True
        def readline(self, size):
            self.reads += 1
            if self.reads == 1:
                frame = {"message": {"content": "Uma"}, "done": False}
            else:
                state["cancelled"] = cancel
                frame = {"message": {"content": " janela."}, "done": True}
            return (json.dumps(frame).encode() + b"\n")[:size]

    frames = Frames()
    def opener(request, *, timeout):
        requests.append(json.loads(request.data))
        return frames

    transport = OllamaTransport(opener=opener)
    monkeypatch.setattr(transport, "list_models", lambda: ["gemma3:4b"])
    # The balanced production path now performs memory admission before POST.
    # Supply a measured inventory separately; keep the stream assertions intact.
    monkeypatch.setattr(transport, "model_size", lambda name: 1400 * 1024**2)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    service = LocalVision(Settings(), transport=transport)
    if cancel:
        with pytest.raises(VisionError, match="Análise cancelada"):
            service.describe(image_bytes(), is_cancelled=lambda: state["cancelled"])
    else:
        result = service.describe(image_bytes(), is_cancelled=lambda: state["cancelled"])
        assert result["description"] == "Uma janela."
    assert frames.closed
    assert len(requests) == 1
    assert requests[0]["stream"] is True
    assert "tools" not in requests[0]
    assert base64.b64decode(requests[0]["messages"][0]["images"][0]).startswith(bytes([137]) + b"PNG")


@pytest.mark.parametrize("cancel,answer", [(False, "Uma cadeira."), (False, ""), (True, "")])
def test_moondream_empty_stream_retries_once_without_changing_payload(monkeypatch, cancel, answer):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    state = {"cancelled": False}

    class EmptyStream(Transport):
        def chat_stream(self, *, payload, timeout, on_partial, is_cancelled):
            self.stream_payload = payload
            state["cancelled"] = cancel
            return {"done": True, "done_reason": "stop", "eval_count": 1,
                    "message": {"content": ""}}

    transport = EmptyStream({"done": True, "message": {"content": answer}})
    service = LocalVision(Settings(), transport=transport)
    if cancel:
        with pytest.raises(VisionError, match="Análise cancelada"):
            service.describe(image_bytes(), model="moondream:latest",
                             is_cancelled=lambda: state["cancelled"])
        assert not transport.calls
    else:
        if answer:
            result = service.describe(image_bytes(), model="moondream:latest",
                                      is_cancelled=lambda: False)
            assert result["description"] == answer
        else:
            with pytest.raises(VisionError, match="não retornou descrição"):
                service.describe(image_bytes(), model="moondream:latest",
                                 is_cancelled=lambda: False)
        assert len(transport.calls) == 1
        assert transport.calls[0][0] == transport.stream_payload
        assert 0 < transport.calls[0][1] <= service.settings.local_model_timeout


def test_live_frame_validates_image_and_rejects_black():
    service = LocalVision(Settings())
    frame = io.BytesIO()
    Image.new("RGB", (640, 480), "black").save(frame, "JPEG")
    with pytest.raises(VisionError, match="praticamente preta"):
        service.prepare_camera_frame(frame.getvalue())
    with pytest.raises(VisionInputError):
        service.prepare_camera_frame(b"not an image")
    assert service.prepare_camera_frame(image_bytes()).startswith(bytes([137]) + b"PNG")


def test_moondream_native_first_then_chat_preserves_exact_image_and_budget(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))

    class Native(Transport):
        def chat_stream(self, *, payload, timeout, on_partial, is_cancelled):
            self.original = payload
            self.remaining = timeout
            return {"done": True, "message": {"content": "Red."}}

        def generate_stream(self, *, payload, timeout, on_partial, is_cancelled):
            self.native = payload
            return {"done": True, "message": {"content": ""}}

    transport = Native({})
    service = LocalVision(Settings(), transport=transport)
    result = service.describe(image_bytes(), model="moondream:latest",
                              question="What color is the square?", is_cancelled=lambda: False)
    assert result["description"] == "Red."
    assert transport.native["prompt"] == transport.original["messages"][0]["content"]
    assert transport.native["images"] == transport.original["messages"][0]["images"]
    assert transport.native["options"]["temperature"] == 0
    assert {k:v for k,v in transport.native["options"].items() if k != "temperature"} == {
        k:v for k,v in transport.original["options"].items() if k != "temperature"}
    assert transport.native["keep_alive"] == transport.original["keep_alive"]
    assert 0 < transport.remaining <= service.settings.local_model_timeout
    assert not transport.calls


def test_native_retry_waits_for_memory_without_bypassing_guard(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    values = iter([3000, 1200, 3000])
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: next(values)))
    waits = []
    monkeypatch.setattr("nexus.vision.local.sleep", lambda seconds: waits.append(seconds))
    class Native(Transport):
        def model_size(self, model):
            return 1658 * 1024**2
        def generate_stream(self, **kwargs):
            return {"done": True, "message": {"content": ""}}
        def chat_stream(self, **kwargs):
            return {"done": True, "message": {"content": "Red."}}
    service = LocalVision(Settings(), transport=Native({}))
    assert service.describe(image_bytes(), model="moondream:latest",
                            is_cancelled=lambda: False)["description"] == "Red."
    assert len(waits) == 1 and 0 < waits[0] <= 0.2


def test_native_generate_stream_normalizes_frames_and_checks_cancel():
    import json
    from nexus.models.ollama_transport import OllamaTransport, OllamaCancelledError
    requests = []
    class Frames(io.BytesIO):
        pass
    def opener(request, *, timeout):
        requests.append((request.full_url, json.loads(request.data)))
        return Frames(b'{"response":"Red","done":false}\n{"response":".","done":true}\n')
    transport = OllamaTransport(opener=opener)
    result = transport.generate_stream(payload={"prompt": "Color?", "images": ["fixture"]},
                                       timeout=5, on_partial=lambda _: None,
                                       is_cancelled=lambda: False)
    assert result["message"]["content"] == "Red."
    assert requests[0][0].endswith("/api/generate")
    assert requests[0][1]["images"] == ["fixture"]
    assert requests[0][1]["stream"] is True
    with pytest.raises(OllamaCancelledError):
        transport.generate_stream(payload={}, timeout=5, on_partial=lambda _: None,
                                  is_cancelled=lambda: True)
    assert len(requests) == 1


@pytest.mark.parametrize("callback", [None, lambda: False])
@pytest.mark.parametrize("total_gib", [4, 8])
def test_qwen35_vision_uses_local_chat_without_thinking(monkeypatch, callback, total_gib):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    budget = ResourceBudget.detect(requested="eco", total_bytes=total_gib*1024**3,
                                   available_bytes=3000*1024**2, cores=2)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))

    class QwenTransport(Transport):
        def list_models(self):
            return ["qwen3.5:0.8b"]
        def model_size(self, model):
            return 1300 * 1024**2
        def chat_stream(self, *, payload, timeout, on_partial, is_cancelled):
            assert not is_cancelled()
            self.calls.append((payload, timeout))
            return {"done": True, "message": {"content": "Uma xícara."}}

    transport = QwenTransport({})
    service = LocalVision(Settings(), transport=transport)
    import io
    from PIL import Image
    image = io.BytesIO()
    Image.new("RGB", (960, 720), "white").save(image, "PNG")
    assert service.describe(image.getvalue(), model="qwen3.5:0.8b",
                            question="O que aparece?", is_cancelled=callback)["description"] == "Uma xícara."
    payload, timeout = transport.calls[0]
    assert payload["think"] is False
    assert payload["options"]["num_ctx"] == (1536 if total_gib == 4 else 2048)
    assert payload["options"]["num_batch"] == (8 if total_gib == 4 else 64)
    assert payload["options"]["temperature"] == 0.0
    assert payload["options"]["num_thread"] <= 2
    assert payload["keep_alive"] == "0s"
    assert payload["messages"][0]["role"] == "system"
    assert "Use only visible evidence" in payload["messages"][0]["content"]
    assert "Do not guess" in payload["messages"][0]["content"]
    assert payload["messages"][1]["role"] == "user"
    assert payload["messages"][1]["content"] == "O que aparece?"
    raw = base64.b64decode(payload["messages"][1]["images"][0])
    assert raw.startswith(bytes([137])+b"PNG")
    with Image.open(io.BytesIO(raw)) as normalized:
        assert max(normalized.size) <= (512 if total_gib == 4 else budget.vision_edge)
    assert "tools" not in payload


def test_qwen35_model_respects_eco_memory_guard(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1100))
    class QwenTransport(Transport):
        def model_size(self, model):
            return 1300 * 1024**2
    transport = QwenTransport({})
    with pytest.raises(VisionError, match="Memória insuficiente"):
        LocalVision(Settings(), transport=transport).describe(image_bytes(), model="qwen3.5:0.8b")
    assert not transport.calls


def test_camera_preserves_ocr_detail_without_changing_default(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    service = LocalVision(Settings())
    commands = []
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda name: "/usr/bin/ffmpeg")
    service._capture = lambda args, **kwargs: commands.append((args, kwargs)) or image_bytes()
    service.camera(0)
    service.camera(0, preserve_text=True)
    assert commands[0][1]["max_edge"] == service.resource_budget.vision_edge
    assert commands[1][1]["max_edge"] == 1536
    assert "scale=w='min(iw,1536)':h='min(ih,1536)':" in commands[1][0][commands[1][0].index("-vf") + 1]


def test_visual_length_termination_is_marked_partial():
    service = LocalVision(Settings(), transport=Transport(
        {"done": True, "done_reason": "length", "message": {"content": "Uma sala com"}}))
    result = service.describe(image_bytes(), model="gemma3:4b")
    assert result["description"].startswith("Uma sala com")
    assert "Descrição parcial" in result["description"]


def test_camera_text_uses_native_detail_and_sparse_segmentation(monkeypatch):
    import subprocess
    service = LocalVision(Settings())
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda _: "/usr/bin/tesseract")
    def run(command, image, is_cancelled):
        assert command[-3:] in (["--psm", "11", "tsv"], ["--psm", "6", "tsv"])
        with Image.open(io.BytesIO(image)) as photo:
            assert photo.mode == ("RGB" if command[-2] == "11" else "L")
        return subprocess.CompletedProcess(command, 0, stdout=(
            b"level\tpage_num\tblock_num\tpar_num\tline_num\tconf\ttext\n"
            b"5\t1\t1\t1\t1\t90\tNEXUS\n"
            b"5\t1\t1\t1\t1\t80\tCORE\n"
            b"5\t1\t1\t1\t1\t20\t2026\n"))
    monkeypatch.setattr(service, "_run_ocr", run)
    result = service.describe_camera_text(image_bytes())
    assert "NEXUS CORE 2026" in result["description"]
    assert result["ocr_mean_word_confidence"] == 63.3
    assert result["ocr_uncertain"] is True
    assert "Leitura incerta" in result["description"]


def test_rc32_camera_prefers_mjpeg_then_recovers_dark_frame(monkeypatch):
    service = LocalVision(Settings())
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda _: "/usr/bin/ffmpeg")
    blank = io.BytesIO()
    Image.new("RGB", (100, 80), "black").save(blank, "PNG")
    calls = []
    def capture(args, **kwargs):
        calls.append((args, kwargs))
        return blank.getvalue() if len(calls) == 1 else image_bytes()
    service._capture = capture
    assert service.camera(0, preserve_text=True) == image_bytes()
    assert len(calls) == 2 and "mjpeg" in calls[0][0] and "1280x720" in calls[0][0]
    assert "-input_format" not in calls[1][0]
    assert all(kwargs["timeout"] == 8 for _, kwargs in calls)


def test_rc32_camera_ocr_selects_better_contrast_pass(monkeypatch):
    import subprocess
    service = LocalVision(Settings())
    monkeypatch.setattr("nexus.vision.local.shutil.which", lambda _: "/usr/bin/tesseract")
    calls = []
    def run(command, image, is_cancelled):
        calls.append(command)
        if len(calls) == 2:
            import io
            from PIL import Image
            with Image.open(io.BytesIO(image)) as retry:
                assert retry.mode == "L"
        score = 35 if len(calls) == 1 else 92
        data = ("level\tpage_num\tblock_num\tpar_num\tline_num\tconf\ttext\n"
                f"5\t1\t1\t1\t1\t{score}\tNEXUS\n").encode()
        return subprocess.CompletedProcess(command, 0, stdout=data)
    monkeypatch.setattr(service, "_run_ocr", run)
    answer = service.describe_camera_text(image_bytes())
    assert len(calls) == 2 and calls[1][-3:] == ["--psm", "6", "tsv"]
    assert answer["ocr_mean_word_confidence"] == 92 and not answer["ocr_uncertain"]


def test_rc35_eco_prefers_validated_qwen_when_installed(monkeypatch):
    monkeypatch.setenv("NEXUS_RESOURCE_PROFILE", "eco")
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    class Inventory:
        def list_models(self):
            return ["moondream:latest", "gemma3:4b", "qwen3.5:0.8b"]
    service = LocalVision(Settings(), transport=Inventory())
    assert service._installed_vision_model(None) == "qwen3.5:0.8b"
    assert service._installed_vision_model("moondream:latest") == "moondream:latest"
    monkeypatch.setenv("NEXUS_VISION_MODEL", "gemma3:4b")
    assert service._installed_vision_model(None) == "gemma3:4b"
