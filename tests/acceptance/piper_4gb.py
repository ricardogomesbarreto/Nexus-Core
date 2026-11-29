"""Real Piper/Faber synthesis via LocalSpeaker, no audio hardware or user data."""
from array import array
import json
import os
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

from nexus.voice.local import LocalSpeaker
from scripts.local_models import install_piper_voice


PLAYER = """import json, os, sys, time, wave
from array import array
from pathlib import Path

with wave.open(sys.argv[-1], "rb") as audio:
    frames = audio.getnframes()
    rate = audio.getframerate()
    assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
    assert 0 < frames <= rate * 60
    samples = array("h", audio.readframes(frames))
    assert any(abs(sample) > 100 for sample in samples), "silent audio"
    Path(os.environ["NEXUS_TEST_AUDIO_REPORT"]).write_text(json.dumps({
        "duration_s": frames / rate, "sample_rate": rate, "frames": frames
    }))
    if os.environ.get("NEXUS_TEST_HOLD_PLAYBACK") == "1":
        time.sleep(30)
"""


def main():
    model = LocalSpeaker.neural_model_path()
    install_piper_voice(model)
    assert LocalSpeaker.neural_voice_ready(), "Piper or Faber missing"
    prompts = [
        "Olá! Bem-vindo ao Nexus Core.",
        "A conexão local está funcionando. Como posso ajudar você hoje?",
        "O reconhecimento de tela é realizado localmente, com segurança e privacidade.",
    ]
    times, factors = [], []
    with tempfile.TemporaryDirectory(prefix="nexus-voice-benchmark-") as tmp:
        directory = Path(tmp)
        player = directory / "aplay"
        player.write_text("#!" + sys.executable + "\n" + PLAYER)
        player.chmod(0o700)
        report = directory / "wave.json"
        import shutil
        locate = shutil.which
        def test_player(name):
            if name == "pw-play":
                return None
            if name == "aplay":
                return str(player)
            return locate(name)

        with patch("nexus.voice.local.shutil.which", side_effect=test_player), patch.dict(
            os.environ, {"NEXUS_TEST_AUDIO_REPORT": str(report)}
        ):
            speaker = LocalSpeaker()
            for i, prompt in enumerate(prompts, 1):
                report.unlink(missing_ok=True)
                before = resource.getrusage(resource.RUSAGE_CHILDREN)
                start = time.monotonic()
                speaker.speak(prompt, "Masculina")
                elapsed = time.monotonic() - start
                after = resource.getrusage(resource.RUSAGE_CHILDREN)
                audio = json.loads(report.read_text())
                assert 0 < elapsed < 30, "Neural synthesis exceeded time budget"
                factor = elapsed / audio["duration_s"]
                times.append(elapsed)
                factors.append(factor)
                print(json.dumps({"benchmark": "piper_faber", "run": i,
                                  "wall_s": round(elapsed, 3),
                                  "audio_s": round(audio["duration_s"], 3),
                                  "sample_rate": audio["sample_rate"],
                                  "real_time_factor": round(factor, 3),
                                  "child_cpu_s": round(after.ru_utime + after.ru_stime -
                                                       before.ru_utime - before.ru_stime, 3),
                                  "child_peak_rss_kib_cumulative": after.ru_maxrss,
                                  "physical_playback": False}), flush=True)
            report.unlink(missing_ok=True)
            speaker.speak("Não sintetizar esta frase.", "Masculina", cancelled=lambda: True)
            assert not report.exists(), "Cancelled speech was processed"
            # A real neural synthesis precedes a deliberately blocked test player.
            # The callback must terminate and reap that subprocess promptly.
            detected = []
            def cancel_on_playback():
                if not report.exists():
                    return False
                if not detected:
                    detected.append(time.monotonic())
                return True
            with patch.dict(os.environ, {"NEXUS_TEST_HOLD_PLAYBACK": "1"}):
                speaker.speak("Teste de cancelamento durante a reprodução.", "Masculina",
                              cancelled=cancel_on_playback)
            assert detected, "Playback phase was not reached"
            latency = time.monotonic() - detected[0]
            assert latency < 3, "Playback cancellation did not finish promptly"
            assert speaker._process is None
            report.unlink(missing_ok=True)
            speaker.speak("A voz foi retomada normalmente.", "Masculina")
            assert report.exists(), "Speech did not recover after cancellation"
            print(json.dumps({"benchmark": "piper_cancel_recovery",
                              "cancel_cleanup_s": round(latency, 3),
                              "recovered": True, "physical_playback": False}), flush=True)
    print(json.dumps({"benchmark": "piper_summary", "runs": len(times),
                      "median_wall_s": round(statistics.median(times), 3),
                      "max_wall_s": round(max(times), 3),
                      "median_real_time_factor": round(statistics.median(factors), 3),
                      "cancel_before_start": True, "physical_playback": False}), flush=True)


if __name__ == "__main__":
    main()
