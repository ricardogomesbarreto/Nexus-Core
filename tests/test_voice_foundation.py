"""Activation phrase and no-capture diagnostics for local voice."""
import pytest

from nexus.voice.wake import extract_utterance
from nexus.voice import diagnostics


@pytest.mark.parametrize("utterance,expected", [
    ("Nexus, qual é a hora?", "qual é a hora"),
    ("nexus explique redes", "explique redes"),
    ("Ei Nexus, tudo bem?", "tudo bem"),
    ("olá nexus: Abra a conversa", "Abra a conversa"),
    ("Hey NEXUS - faça a pergunta", "faça a pergunta"),
    ("  NeXuS! cancelar?  ", "cancelar"),
    ("Nexus", None),
    ("ei nexus", None),
    ("Não mande o Nexus abrir nada", None),
    ("explica, nexus", None),
    ("supernexus executar", None),
    ("NexusCore pergunta", None),
    ("", None),
])
def test_optional_wake_gate_requires_anchored_activation(utterance, expected):
    assert extract_utterance(utterance, require_wake=True) == expected


def test_free_conversation_mode_remains_backward_compatible():
    assert extract_utterance("Qual é a hora?", require_wake=False) == "Qual é a hora?"
    assert extract_utterance("Nexus, qual é a hora?", require_wake=False) == "Nexus, qual é a hora?"


@pytest.mark.parametrize("bad", [None, "", "   ", "a\x00b", "x" * 4001])
def test_invalid_transcripts_are_not_forwarded(bad):
    assert extract_utterance(bad, require_wake=False) is None
    assert extract_utterance(bad, require_wake=True) is None


def test_diagnostics_never_calls_microphone_or_speaker(monkeypatch, tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    monkeypatch.setattr(diagnostics.shutil, "which",
                        lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(diagnostics.importlib.util, "find_spec",
                        lambda name: object())
    checks = diagnostics.inspect_voice(model)
    assert checks["recognition_ready_to_try"] is True
    assert checks["speech_ready_to_try"] is True
    assert checks["microphone_tested"] is False
    assert checks["speaker_tested"] is False
    assert checks["checks"] == {
        "alsa_arecord": True, "vosk_python": True,
        "vosk_local_model": True, "espeak_ng": True,
    }


def test_diagnostics_reports_missing_dependencies_without_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(diagnostics.shutil, "which", lambda name: None)
    monkeypatch.setattr(diagnostics.importlib.util, "find_spec", lambda name: None)
    checks = diagnostics.inspect_voice(tmp_path / "missing")
    assert not checks["recognition_ready_to_try"]
    assert not checks["speech_ready_to_try"]
    assert not any(checks["checks"].values())


def test_explicit_microphone_test_reports_signal_without_audio(monkeypatch):
    from array import array
    from nexus.voice.local import LocalRecognizer
    monkeypatch.setattr(LocalRecognizer, "capture_command",
                        classmethod(lambda cls, **kwargs: ["/usr/bin/arecord", "-d", "3"]))

    class Process:
        returncode = 0
        def communicate(self, timeout=None):
            return array("h", [0, 8000, 0]).tobytes(), b""
        def poll(self):
            return 0

    monkeypatch.setattr(diagnostics.subprocess, "Popen", lambda *a, **k: Process())
    result = diagnostics.test_microphone()
    assert result["microphone_tested"] is True
    assert result["backend"] == "alsa"
    assert result["signal_detected"] is True
    assert "audio" not in result


def test_neural_backend_diagnostic_without_espeak(monkeypatch, tmp_path):
    from nexus.voice.local import LocalSpeaker
    monkeypatch.setattr(LocalSpeaker, "neural_voice_ready", classmethod(lambda cls: True))
    monkeypatch.setattr(LocalSpeaker, "female_voice_ready", staticmethod(lambda: False))
    monkeypatch.setattr(diagnostics.shutil, "which",
                        lambda name: "/usr/bin/pw-play" if name == "pw-play" else None)
    result = diagnostics.inspect_voice(tmp_path)
    assert result["speech_ready_to_try"]
    assert result["neural_masculine_ready_to_try"]
    assert result["masculine_backend"] == "piper"
    assert not result["checks"]["espeak_ng"]
    assert not result["speaker_tested"]


def test_pipewire_only_diagnostic_does_not_require_alsa(monkeypatch, tmp_path):
    from nexus.voice.local import LocalRecognizer
    monkeypatch.setattr(diagnostics.shutil, "which",
                        lambda name: "/usr/bin/pw-record" if name == "pw-record" else None)
    monkeypatch.setattr(diagnostics.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(LocalRecognizer, "capture_command",
                        classmethod(lambda cls: ["/usr/bin/pw-record", "--raw", "-"]))
    result = diagnostics.inspect_voice(tmp_path)
    assert result["recognition_ready_to_try"]
    assert result["microphone_backend"] == "pipewire"
    assert not result["checks"]["alsa_arecord"]
    assert not result["microphone_tested"]
