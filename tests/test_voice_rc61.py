import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from nexus.desktop.preferences import DesktopPreferences, DesktopPreferenceStore, PreferenceStoreError
from nexus.desktop.memory_commands import command
from nexus.desktop.conversation import ChatSession
from nexus.voice.local import LocalSpeaker


def test_pause_resume_stop_real_child():
    speaker = LocalSpeaker()
    assert speaker.toggle_pause() is None
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(15)"]) as child:
        speaker._set_process(child)
        try:
            for expected in [True, False, True]:
                assert speaker.toggle_pause() is expected
                for _ in range(100):
                    stopped = Path(f"/proc/{child.pid}/stat").read_text().split()[2] == "T"
                    if stopped == expected:
                        break
                    time.sleep(0.01)
                assert stopped == expected
            speaker.stop()
            child.wait(timeout=2)
            assert speaker.toggle_pause() is None
        finally:
            child.kill()
            speaker._clear_process(child)


def test_preferences_round_trip_and_migration(tmp_path):
    old = DesktopPreferences.from_dict({"version": 1, "preferences": {"voice": "Masculina"}})
    assert (old.speech_speed, old.speech_volume) == (100, 100)
    store = DesktopPreferenceStore(tmp_path / "prefs.json")
    store.save(DesktopPreferences(speech_speed=125, speech_volume=60))
    assert (store.load().speech_speed, store.load().speech_volume) == (125, 60)


@pytest.mark.parametrize("speed,volume", [(74, 50), (151, 50), (100, 101), (100, -1), (True, 60)])
def test_bad_audio_preferences(speed, volume):
    with pytest.raises(PreferenceStoreError):
        DesktopPreferences(speech_speed=speed, speech_volume=volume).validate()


def test_zero_volume_skips_synthesis(monkeypatch):
    speaker = LocalSpeaker()
    speaker.audio_settings = (100, 0)
    monkeypatch.setattr(speaker, "_speak_locked", lambda *a, **kw: pytest.fail())
    speaker.speak("Olá")


def test_voice_requires_separate_consent():
    session = ChatSession(None)
    def factory(settings):
        return SimpleNamespace(initialize=lambda: None, close=lambda: None, get=lambda key: key)
    command("/memoria ativar 5", session, factory)
    assert not session.voice_memory
    command("/memoria voz 5", session, factory)
    assert session.voice_memory and session.memory_id == 5
    command("/memoria ativar 5", session, factory)
    assert not session.voice_memory
    command("/memoria voz 5", session, factory)
    command("/memoria desativar", session, factory)
    assert not session.voice_memory and session.memory_id is None
