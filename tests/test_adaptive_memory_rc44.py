"""Physical desktop regression: unlimited cgroup and bounded model fallback."""
from pathlib import Path

import pytest

from nexus.config.settings import Settings
from nexus.models.contracts import ModelProviderResourceError, ModelRequest
from nexus.models.model_factory import build_model_router
from nexus.models.resource_budget import ResourceBudget, _memory_bytes
from nexus.models.ollama_transport import OllamaInvalidJSONError

MIB = 1024 ** 2


def test_unlimited_host_cgroup_does_not_double_count_pressure(monkeypatch):
    data = {
        "/proc/meminfo": "MemTotal: 6854656 kB\nMemAvailable: 1767424 kB",
        "/sys/fs/cgroup/memory.max": "max",
        "/sys/fs/cgroup/memory.current": str(6200 * MIB),
    }
    def read(path, **kw):
        if str(path) not in data:
            raise FileNotFoundError(str(path))
        return data[str(path)]
    monkeypatch.setattr(Path, "read_text", read)
    assert _memory_bytes() == (6694 * MIB, 1726 * MIB)


class Transport:
    def __init__(self, light=True):
        self.light = light
        self.calls = []
    def model_size(self, name):
        if name == "qwen3:1.7b":
            return 1400 * MIB
        if name == "llama3.2:1b-instruct-q4_K_M" and self.light:
            return 808_000_000
        raise OllamaInvalidJSONError("modelo ausente")
    def chat(self, *, payload, timeout):
        self.calls.append(payload)
        return {"model": payload["model"], "done": True,
                "message": {"content": "Resposta."},
                "prompt_eval_count": 4, "eval_count": 2}


@pytest.mark.parametrize("profile", ["eco", "balanced"])
def test_busy_eight_gb_selects_light_then_recovers_normal(monkeypatch, profile):
    available = [1726]
    budget = ResourceBudget.detect(requested=profile, total_bytes=6694*MIB,
                                   available_bytes=1726*MIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: available[0]))
    monkeypatch.delenv("NEXUS_LOCAL_MODEL_NAME", raising=False)
    monkeypatch.delenv("NEXUS_TEXT_MODEL_FALLBACK", raising=False)
    transport = Transport()
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    request = ModelRequest(prompt="O que é um issue?")
    assert router.generate(request).model == "llama3.2:1b-instruct-q4_K_M"
    assert transport.calls[-1]["keep_alive"] == "0s"
    assert transport.calls[-1]["options"]["num_ctx"] <= 768
    available[0] = 3000
    assert router.generate(request).model == "qwen3:1.7b"


@pytest.mark.parametrize("case", ["missing", "critical", "pinned", "tool"])
def test_never_bypass_memory_or_change_explicit_model(monkeypatch, case):
    budget = ResourceBudget.detect(requested="eco", total_bytes=6694*MIB,
                                   available_bytes=1726*MIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 900 if case == "critical" else 1726))
    monkeypatch.delenv("NEXUS_LOCAL_MODEL_NAME", raising=False)
    monkeypatch.delenv("NEXUS_TEXT_MODEL_FALLBACK", raising=False)
    if case == "pinned":
        monkeypatch.setenv("NEXUS_LOCAL_MODEL_NAME", "qwen3:1.7b")
    transport = Transport(light=case != "missing")
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    with pytest.raises(ModelProviderResourceError):
        router.generate(ModelRequest(prompt="teste", json_mode=case == "tool"))
    assert not transport.calls


def test_balanced_visual_refuses_large_model_and_uses_installed_small_candidate(monkeypatch):
    from nexus.vision.local import LocalVision, VisionMemoryError
    from PIL import Image
    import io

    budget = ResourceBudget.detect(requested="balanced", total_bytes=6694*MIB,
                                   available_bytes=1726*MIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1726))
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    class VisionTransport:
        def __init__(self):
            self.calls = []
        def list_models(self):
            return ["gemma3:4b", "qwen3.5:0.8b"]
        def model_size(self, name):
            return (2600 if name == "gemma3:4b" else 800)*MIB
        def chat(self, *, payload, timeout):
            self.calls.append(payload)
            return {"done": True, "message": {"content": "Uma imagem."}}
    transport = VisionTransport()
    vision = LocalVision(Settings(), transport=transport)
    raw = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(raw, "PNG")
    vision.describe(raw.getvalue())
    assert transport.calls[-1]["model"] == "qwen3.5:0.8b"
    assert transport.calls[-1]["keep_alive"] == "0s"
    with pytest.raises(VisionMemoryError):
        vision.describe(raw.getvalue(), model="gemma3:4b")
    assert len(transport.calls) == 1


@pytest.mark.parametrize("profile", ["eco", "balanced"])
def test_text_alternative_uses_bounded_sampling_only_for_conversation(monkeypatch, profile):
    budget = ResourceBudget.detect(requested=profile, total_bytes=4*1024*MIB,
                                   available_bytes=1726*MIB, cores=2)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1726))
    monkeypatch.delenv("NEXUS_LOCAL_MODEL_NAME", raising=False)
    monkeypatch.delenv("NEXUS_TEXT_MODEL_FALLBACK", raising=False)
    transport = Transport()
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    assert router.generate(ModelRequest(prompt="Explique DNS", temperature=0.7,
                                       concise_if_compact=True)).model == "llama3.2:1b-instruct-q4_K_M"
    options = transport.calls[-1]["options"]
    assert options["temperature"] == 0.1 and options["repeat_penalty"] == 1.10
    assert options["num_ctx"] <= 768 and options["num_batch"] <= 32
    assert router.generate(ModelRequest(prompt="Escreva uma frase", temperature=0.7,
                                       writing_context=True)).model == "llama3.2:1b-instruct-q4_K_M"
    assert transport.calls[-1]["options"]["temperature"] == 0.7
    assert "repeat_penalty" not in transport.calls[-1]["options"]
