import math
import shutil
import struct
import sys
import wave

import pytest

from nexus.voice.local import LocalSpeaker
from test_conversation_audio_reliability import ui


def test_panel_changes_next_turn_and_keeps_draft(ui):
    root, window, *_ = ui
    window.input.insert("1.0", "Texto em edição")
    panel = window._audio_panel()
    root.update()
    controls = panel.winfo_children()[0].winfo_children()
    controls[0].set(115)
    controls[1].set(65)
    assert panel.bind("<Control-Shift-R>")
    assert root.bind("<Control-Shift-R>")
    controls[-1].invoke()
    assert (window._speech_speed, window._speech_volume) == (115, 65)
    assert window.input.get("1.0", "end-1c") == "Texto em edição"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg indisponível")
def test_neural_adjustments_with_real_ffmpeg(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    raw = tmp_path / "sample.wav"
    output = tmp_path / "played.wav"
    with wave.open(str(raw), "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        audio.writeframes(b"".join(struct.pack("<h", int(10000 * math.sin(i * 0.2)))
                                  for i in range(16000)))
    synth = tmp_path / "RHVoice-test"
    player = tmp_path / "pw-play"
    synth.write_text(f'#!{sys.executable}\nimport sys, shutil\nshutil.copyfile({str(raw)!r}, sys.argv[-1])\n')
    player.write_text(f'#!{sys.executable}\nimport sys, shutil\nshutil.copyfile(sys.argv[-1], {str(output)!r})\n')
    for child in (synth, player):
        child.chmod(0o700)
    monkeypatch.setattr(LocalSpeaker, "female_voice_ready", staticmethod(lambda: True))
    monkeypatch.setattr(shutil, "which", {"ffmpeg": ffmpeg, "RHVoice-test": str(synth),
                                         "pw-play": str(player)}.get)
    speaker = LocalSpeaker()
    speaker.audio_settings = (125, 50)
    speaker.speak("Teste de áudio")
    with wave.open(str(output)) as audio:
        count = audio.getnframes()
        samples = struct.unpack(f"<{count}h", audio.readframes(count))
        assert 12000 < count < 14000
        assert 4500 < max(samples) < 5500
    assert speaker._process is None
