"""Actual local model smoke test with synthetic pixels, no private data."""
import io
import json
import re
import time
from urllib.request import urlopen

from PIL import Image, ImageDraw

from nexus.config.settings import Settings
from nexus.vision.local import LocalVision


def loaded_models():
    with urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as response:
        return json.load(response)["models"]


def main():
    assert not loaded_models(), "Text model must unload before vision trial"
    service = LocalVision(Settings())
    for color, expected in (("red", r"\b(red|vermelh[oa])\b"),
                            ("blue", r"\b(blue|azul)\b")):
        image = Image.new("RGB", (384, 384), "white")
        ImageDraw.Draw(image).rectangle((48, 48, 336, 336), fill=color)
        output = io.BytesIO()
        image.save(output, "PNG")
        started = time.monotonic()
        result = service.describe(output.getvalue(), model="moondream:latest",
                                  question="What color is the square? Answer with one word.",
                                  is_cancelled=lambda: False)
        elapsed = time.monotonic() - started
        correct = bool(re.search(expected, result["description"], re.I))
        print(json.dumps({"benchmark": "real_multimodal", "expected": color,
                          "matched": correct, "seconds": round(elapsed, 3),
                          "model": result["model"]}), flush=True)
        assert correct, "Synthetic color recognition failed"
        deadline = time.monotonic() + 15
        while loaded_models():
            assert time.monotonic() < deadline, "Visual model remained loaded"
            time.sleep(0.2)


if __name__ == "__main__":
    main()
