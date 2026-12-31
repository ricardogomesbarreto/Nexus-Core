"""Real model transitions in one bounded, disposable 4 GB environment."""
import io
import json
import re
import time
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from nexus.config.settings import Settings
from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget
from nexus.vision.local import LocalVision
from multimodal_4gb import loaded_models, wait_unload


def encoded(image):
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


CASES = (
    ("red", r"\b(vermelh[oa]|red)\b", "Quanto é 2 + 3?", r"\b5\b"),
    ("blue", r"\b(azul|blue)\b", "Quanto é 4 + 3?", r"\b7\b"),
    ("green", r"\b(verde|green)\b", "Quanto é 6 + 3?", r"\b9\b"),
)


def main():
    assert not loaded_models(), "Previous stage left a model loaded"
    budget = ResourceBudget.detect()
    assert budget.compact and budget.total_ram_mib < 4000
    provider = OllamaProvider(model="qwen3:1.7b", transport=OllamaTransport())
    provider.resource_budget = budget
    vision = LocalVision(Settings())
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    cycles = CASES * 2
    for index, (color, color_pattern, question, number_pattern) in enumerate(cycles, 1):
        if index == len(CASES) + 1:
            # Run real Piper synthesis and Vosk decoding between visual bursts.
            subprocess.run([sys.executable, str(Path(__file__).with_name("vosk_4gb.py"))],
                           check=True, timeout=90)
            assert not loaded_models()
        started = time.monotonic()
        answer = provider.generate(ModelRequest(
            prompt=question,
            system_prompt="Responda em português somente com o resultado numérico.",
            think=False, temperature=0.0, context_length=768,
            max_output_tokens=64, timeout_seconds=45))
        assert answer.done and not answer.truncated and re.fullmatch(number_pattern + r"[.!]?", answer.content.strip()), (
            "Text reference did not match", index, answer.content[:120])
        text_seconds = time.monotonic() - started
        wait_unload()

        page = Image.new("RGB", (768, 384), "white")
        marker = f"NEXUS CORE {2026 + index}"
        ImageDraw.Draw(page).text((40, 100), marker, fill="black", font=font)
        started = time.monotonic()
        ocr = vision.describe(encoded(page), question="Leia o texto",
                              is_cancelled=lambda: False)
        assert ocr["model"] == "tesseract:por+eng" and marker in ocr["description"]
        assert not loaded_models(), "OCR unexpectedly loaded a model"
        ocr_seconds = time.monotonic() - started

        picture = Image.new("RGB", (384, 384), "white")
        ImageDraw.Draw(picture).rectangle((48, 48, 336, 336), fill=color)
        started = time.monotonic()
        # No explicit model: exercise the real Eco selection policy.
        visual = vision.describe(encoded(picture), question="Qual é a cor do quadrado?",
                                 is_cancelled=lambda: False)
        visual_seconds = time.monotonic() - started
        assert visual["model"] == "qwen3.5:0.8b", "Wrong default visual model"
        assert re.search(color_pattern, visual["description"], re.I), (
            "Visual reference did not match", index, visual["description"][:120])
        wait_unload()
        assert not loaded_models(), "Model remained loaded between cycles"
        print(json.dumps({"benchmark": "mixed_text_ocr_vision", "cycle": index,
                          "text_s": round(text_seconds, 3),
                          "ocr_s": round(ocr_seconds, 3),
                          "visual_s": round(visual_seconds, 3),
                          "default_visual_model": visual["model"],
                          "all_references_matched": True,
                          "unloaded_between_operations": True}), flush=True)
    print(json.dumps({"benchmark": "mixed_summary", "cycles": len(cycles),
                      "passed": True}), flush=True)


if __name__ == "__main__":
    main()
