"""One explicitly authorized PDF page, with local Poppler and optional OCR."""

from pathlib import Path
import shutil
import subprocess
import tempfile
from time import monotonic

from nexus.tools.creative import _read_source
from nexus.vision.local import VisionError


def _convert(program, options, data, limit, cancelled):
    limiter, binary = shutil.which("prlimit"), shutil.which(program)
    if not limiter or not binary:
        raise VisionError("Instale poppler-utils e util-linux para ler PDFs.")
    command = [limiter, "--as=402653184", f"--fsize={limit}", "--cpu=10", "--",
               binary, *options, "-", "-"]
    # No named output or unrestricted stdout buffer. The child receives a
    # snapshot via stdin, never the source path or an open directory.
    with tempfile.TemporaryFile() as output, subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.DEVNULL
    ) as child:
        try:
            deadline = monotonic() + 12
            pending = data
            while True:
                if cancelled():
                    raise VisionError("Análise cancelada.")
                if monotonic() >= deadline:
                    raise VisionError("Tempo de leitura do PDF excedido.")
                try:
                    child.communicate(input=pending, timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    pending = None
            if cancelled():
                raise VisionError("Análise cancelada.")
            if child.returncode or output.tell() >= limit:
                raise VisionError("Confira a página, a proteção por senha e o tamanho do PDF.")
            output.seek(0)
            return output.read(limit)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def read_page(service, path, page, question, cancelled):
    if type(page) is not int or not 1 <= page <= 5000 or Path(path).suffix.lower() != ".pdf":
        raise VisionError("Selecione um PDF e uma página de 1 a 5000.")
    if cancelled():
        raise VisionError("Análise cancelada.")
    try:
        data = _read_source(service.path_security, path, 20 * 1024 * 1024)
        if not data.startswith(b"%PDF-"):
            raise VisionError("Arquivo sem cabeçalho PDF.")
        pages = ["-f", str(page), "-l", str(page)]
        if service.requests_text(question):
            raw = _convert("pdftotext", pages + ["-enc", "UTF-8", "-nopgbrk"],
                           data, 1024 * 1024, cancelled)
            text = raw.decode("utf-8", errors="replace").strip()
            if any(c.isalnum() for c in text):
                budget = service.MAX_RESPONSE - 100
                tail = "\n[Texto truncado pelo limite de exibição.]" if len(text) > budget else ""
                return None, f"Página {page} · texto do PDF\n\n{text[:budget]}{tail}"
        png = _convert("pdftocairo", pages + ["-png", "-singlefile", "-scale-to",
                       str(service.MODEL_IMAGE_EDGE)], data, service.MAX_INPUT_BYTES, cancelled)
    except (OSError, ValueError) as exc:
        raise VisionError("Verifique o acesso ao PDF na pasta pessoal e o limite de 20 MiB.") from exc
    image = service._normalize_image(png, max_edge=service.MODEL_IMAGE_EDGE)
    result = service.describe(image, question=question, is_cancelled=cancelled)
    return image, f"Página {page}\n\n{result['description']}"
