"""Real Portuguese Vosk decoding from a synthetic Piper fixture, no microphone."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from unittest.mock import patch

from nexus.voice.local import LocalRecognizer, LocalSpeaker
from scripts.local_models import install_portuguese_voice_model


def main():
    recognizer = LocalRecognizer()
    install_portuguese_voice_model(recognizer.model_path)
    model = LocalSpeaker.neural_model_path()
    assert model.is_file()
    binary = Path(sys.executable).with_name("piper")
    with tempfile.TemporaryDirectory(prefix="nexus-vosk-benchmark-") as tmp:
        source = Path(tmp) / "source.wav"
        fixture = Path(tmp) / "fixture.wav"
        subprocess.run([str(binary), "--model", str(model), "--output_file", str(source)],
                       input="Bom dia. Como você está?\n", text=True, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(source),
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(fixture)],
                       check=True, timeout=15)
        start = time.monotonic()
        with patch.object(recognizer, "capture_command", return_value=["cat", str(fixture)]):
            result = recognizer.recognize()
        elapsed = time.monotonic() - start
        normalized = "".join(c for c in unicodedata.normalize("NFKD", result.casefold())
                             if not unicodedata.combining(c))
        words = set(re.findall(r"\w+", normalized))
        matched = len(words & {"bom", "dia", "como", "voce", "esta"})
        print(json.dumps({"benchmark": "vosk_pt_br", "seconds": round(elapsed, 3),
                          "matched_reference_words": matched, "expected_words": 5,
                          "physical_microphone": False}), flush=True)
        assert matched >= 3, "Synthetic speech recognition below minimum fixture threshold"


if __name__ == "__main__":
    main()
