"""Actual local model smoke test with synthetic pixels, no private data."""
import io
import hashlib
import os
from dataclasses import replace
import json
import re
import time
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont

from nexus.config.settings import Settings
from nexus.vision.local import LocalVision, VisionError
from nexus.models.ollama_transport import OllamaTransport


def loaded_models():
    with urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as response:
        return json.load(response)["models"]


# Public photographic fixtures from scikit-image v0.25.2; the pinned
# commit and SHA256 hashes are recorded in its own data registry.
FIXTURE_ROOT = "https://raw.githubusercontent.com/scikit-image/scikit-image/e8a42ba85aaf5fd9322ef9ca51bc21063b22fcae/skimage/data/"
PHOTOS = (
    ("chelsea.png", "596aa1e7cb875eb79f437e310381d26b338a81c2da23439704a73c4651e8c4bb",
     "What animal is in the photo?", r"\b(cat|kitten|gato|gata|felino)\b", "animal"),
    ("coffee.png", "cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7",
     "What is in the cup?", r"\b(coffee|espresso|caf[eé])\b", "object"),
    ("rocket.jpg", "c2dd0de7c538df8d111e479619b129464d0269d0ae5fd18ca91d33a7fdfea95c",
     "What vehicle is on the launch pad?", r"\b(rocket|spacecraft|foguete)\b", "scene"),
)


def fetch_fixture(name, expected_hash):
    with urlopen(FIXTURE_ROOT + name, timeout=20) as response:
        data = response.read(LocalVision.MAX_INPUT_BYTES + 1)
    assert len(data) <= LocalVision.MAX_INPUT_BYTES
    assert hashlib.sha256(data).hexdigest() == expected_hash, "Fixture digest mismatch"
    return data


def encoded(image):
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def wait_unload():
    deadline = time.monotonic() + 15
    while loaded_models():
        assert time.monotonic() < deadline, "Visual model remained loaded"
        time.sleep(0.2)


def main():
    assert not loaded_models(), "Text model must unload before vision trial"
    model = os.environ.get("NEXUS_EXPERIMENTAL_VISION", "moondream:latest")
    if model == "qwen3.5:0.8b":
        # Experiment only: no change to production model allowlist or defaults.
        class ExperimentalTransport(OllamaTransport):
            def chat_stream(self, *, payload, **kwargs):
                return super().chat_stream(payload={**payload, "think": False}, **kwargs)

        class ExperimentalVision(LocalVision):
            VISION_MODEL_PREFIXES = LocalVision.VISION_MODEL_PREFIXES + ("qwen3.5:",)

        service = ExperimentalVision(Settings(), transport=ExperimentalTransport())
        service.resource_budget = replace(service.resource_budget, vision_context=2048)
    elif model == "moondream:latest":
        service = LocalVision(Settings())
    else:
        raise ValueError("Unsupported experimental model")
    cases = []
    for color, pattern in (("red", r"\b(red|vermelh[oa])\b"),
                           ("blue", r"\b(blue|azul)\b")):
        image = Image.new("RGB", (384, 384), "white")
        ImageDraw.Draw(image).rectangle((48, 48, 336, 336), fill=color)
        cases.append((color, "color", encoded(image), "What color is the square?", pattern))
    for name, digest, question, pattern, category in PHOTOS:
        cases.append((name, category, fetch_fixture(name, digest), question, pattern))
    text_image = Image.new("RGB", (768, 384), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    ImageDraw.Draw(text_image).text((40, 100), "NEXUS CORE 2026", fill="black", font=font)
    ocr = service.describe(encoded(text_image), question="Leia o texto", is_cancelled=lambda: False)
    assert ocr["model"] == "tesseract:por+eng" and "NEXUS CORE 2026" in ocr["description"]
    print(json.dumps({"benchmark": "visual_text_fixture", "matched": True, "model": ocr["model"]}), flush=True)

    failures = []
    for label, category, data, question, pattern in cases:
        started = time.monotonic()
        try:
            result = service.describe(data, model=model, question=question, is_cancelled=lambda: False)
            matched = bool(re.search(pattern, result["description"], re.I))
            diagnostic = None if matched else "reference_not_matched"
        except VisionError as exc:
            matched = False
            diagnostic = str(exc)
        print(json.dumps({"benchmark": "real_multimodal", "case": label,
                          "category": category, "matched": matched,
                          "seconds": round(time.monotonic() - started, 3),
                          "model": model, "diagnostic": diagnostic}), flush=True)
        if not matched:
            failures.append(label)
        wait_unload()
    assert not failures, "Visual cases failed: " + ", ".join(failures)


if __name__ == "__main__":
    main()
