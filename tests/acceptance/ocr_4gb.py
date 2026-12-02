"""Repeatable, local OCR benchmark; generated fixture, no private screenshot."""
import io
import json
import os
import resource
import statistics
import subprocess
import time
import unicodedata
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
LINES = ("NEXUS CORE", "Conexão local: PostgreSQL", "Reconhecimento em português", "Status: pronto para iniciar")


def fold(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                           if not unicodedata.combining(c)).split())


def main():
    image = Image.new("RGB", (1536, 900), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(LINES):
        draw.text((48, 48 + i * 58), line, font=ImageFont.truetype(FONT, 26 - i * 3), fill="black")
    expected = [fold(line) for line in LINES]
    for edge in (1536, 768):
        frame = image.copy()
        frame.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        frame.save(buffer, "PNG")
        durations, scores, cpu_times = [], [], []
        for _ in range(5):
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.monotonic()
            result = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por+eng", "--psm", "11"],
                                    input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=12, check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
            durations.append(time.monotonic() - start)
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu_times.append(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime)
            recognized = fold(result.stdout.decode("utf-8", errors="replace"))
            scores.append(sum(line in recognized for line in expected))
        print(json.dumps({"benchmark": "ocr_fixture", "edge_px": edge, "runs": len(durations),
                          "median_s": round(statistics.median(durations), 3),
                          "max_s": round(max(durations), 3),
                          "mean_cpu_s": round(statistics.mean(cpu_times), 3),
                          "matched_lines_min": min(scores), "expected_lines": len(LINES),
                          "child_peak_rss_kib_cumulative": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss},
                         ensure_ascii=False), flush=True)
        if edge == 1536:
            assert min(scores) == len(LINES), "OCR did not recognize the reference text"

    from nexus.vision.local import LocalVision
    from nexus.config.settings import Settings

    class NoOllama:
        def list_models(self):
            raise AssertionError("OCR must not query Ollama")
        def chat(self, **kwargs):
            raise AssertionError("OCR must not invoke Ollama")

    original = io.BytesIO()
    image.save(original, "PNG")
    start = time.monotonic()
    result = LocalVision(Settings(), transport=NoOllama()).describe_screen(original.getvalue(), is_cancelled=lambda: False)
    assert result["model"] == "tesseract:por+eng"
    assert all(line in fold(result["description"]) for line in expected)
    print(json.dumps({"benchmark": "integrated_ocr", "seconds": round(time.monotonic() - start, 3),
                      "matched_lines": len(expected), "ollama_used": False}), flush=True)
    photo = LocalVision(Settings(), transport=NoOllama()).describe_camera_text(original.getvalue(), is_cancelled=lambda: False)
    assert all(line in fold(photo["description"]) for line in expected)
    assert 0 <= photo["ocr_mean_word_confidence"] <= 100
    print(json.dumps({"benchmark": "camera_ocr_confidence", "confidence": photo["ocr_mean_word_confidence"],
                      "uncertain": photo["ocr_uncertain"], "matched_lines": len(expected), "physical_webcam": False}), flush=True)


if __name__ == "__main__":
    main()
