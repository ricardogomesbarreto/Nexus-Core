import shutil

import pytest

from nexus.config.settings import Settings
from nexus.vision.local import LocalVision, VisionError
from nexus.vision.pdf_page import read_page


@pytest.fixture
def reader(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return LocalVision(Settings())


@pytest.mark.parametrize("page", [0, -1, 5001, True, "2"])
def test_page_bounds_before_open(reader, page):
    with pytest.raises(VisionError, match="5000"):
        read_page(reader, "missing.pdf", page, "Leia o texto", lambda: False)


def test_cancel_before_open(reader):
    with pytest.raises(VisionError, match="cancelada"):
        read_page(reader, "missing.pdf", 1, "Leia o texto", lambda: True)


def test_invalid_content(reader, tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_bytes(b"not PDF")
    with pytest.raises(VisionError, match="cabeçalho"):
        read_page(reader, str(path), 1, "Leia o texto", lambda: False)


@pytest.mark.skipif(not all(shutil.which(p) for p in ("pdftotext", "prlimit")),
                    reason="Poppler e util-linux")
def test_native_page_isolated(reader, tmp_path):
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    path = tmp_path / "texto.pdf"
    doc = canvas.Canvas(str(path))
    for message in ("Outra folha", "Educação e ciência"):
        doc.drawString(50, 500, message)
        doc.showPage()
    doc.save()
    image, text = read_page(reader, str(path), 2, "Transcreva a página", lambda: False)
    assert image is None and "Educação e ciência" in text and "Outra" not in text
    with pytest.raises(VisionError, match="página"):
        read_page(reader, str(path), 3, "Leia o texto", lambda: False)


@pytest.mark.skipif(not all(shutil.which(p) for p in ("pdftotext", "pdftocairo", "prlimit", "tesseract")),
                    reason="Poppler, Tesseract e util-linux")
def test_scan_ocr(reader, tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    path = tmp_path / "scan.pdf"
    scan = Image.new("RGB", (1100, 600), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 66)
    except OSError:
        pytest.skip("Fonte DejaVu ausente")
    ImageDraw.Draw(scan).text((80, 170), "NEXUS CORE 2026", font=font, fill="black")
    scan.save(path, "PDF")
    image, text = read_page(reader, str(path), 1, "Leia o PDF", lambda: False)
    assert image and "NEXUS CORE 2026" in text


def test_question_uses_only_selected_page(reader, monkeypatch, tmp_path):
    from PIL import Image
    from io import BytesIO
    from nexus.vision import pdf_page
    path = tmp_path / "pergunta.pdf"
    path.write_bytes(b"%PDF-1.7")
    buf = BytesIO()
    Image.new("RGB", (80, 60), "white").save(buf, "PNG")
    calls = []

    def convert(name, options, *args):
        calls.append((name, options[:4]))
        return buf.getvalue()

    monkeypatch.setattr(pdf_page, "_convert", convert)
    monkeypatch.setattr(reader, "describe", lambda image, question, is_cancelled:
                        {"description": question})
    image, answer = read_page(reader, str(path), 7, "Qual a data?", lambda: False)
    assert calls == [("pdftocairo", ["-f", "7", "-l", "7"])]
    assert image and answer == "Página 7\n\nQual a data?"


def test_symlink_blocked(reader, tmp_path):
    original = tmp_path / "original.pdf"
    original.write_bytes(b"%PDF-1.7")
    link = tmp_path / "link.pdf"
    link.symlink_to(original)
    with pytest.raises(VisionError, match="acesso"):
        read_page(reader, str(link), 1, "Leia o texto", lambda: False)
