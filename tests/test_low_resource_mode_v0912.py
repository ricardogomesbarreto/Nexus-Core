"""Low-resource desktop inference never needs network or elevated privileges."""

import base64
import io
import logging
from pathlib import Path
import subprocess

import pytest
from PIL import Image

from nexus.config.settings import Settings
from nexus.desktop.runtime_log import live_event
from nexus.models.contracts import ModelProviderResourceError, ModelRequest
from nexus.models.model_factory import build_model_router
from nexus.models.resource_budget import ResourceBudget
from nexus.vision.local import LocalVision
from nexus.voice.speech_text import speech_from_model_text

MIB = 1024 * 1024
GIB = 1024 * MIB


def test_automatic_mode_adapts_to_6gb_notebook():
    budget = ResourceBudget.detect(
        requested="auto", total_bytes=6 * GIB + GIB // 2,
        available_bytes=617 * MIB, cores=8,
    )
    assert budget.mode == "eco"
    assert budget.num_thread == 2
    assert budget.vision_edge == 768
    assert budget.vision_context <= 1024
    assert budget.keep_alive == "0s"
    assert budget.text_options(4096, 512)["num_predict"] <= 160


def test_balanced_profile_preserves_fast_response_on_powerful_pc():
    budget = ResourceBudget.detect(
        requested="auto", total_bytes=32 * GIB,
        available_bytes=22 * GIB, cores=12,
    )
    assert budget.mode == "balanced"
    assert budget.num_thread == 4
    assert budget.vision_edge == 1536
    assert budget.keep_alive == "45s"


def test_four_gib_profile_bounds_context_batch_and_visual_pixels():
    budget = ResourceBudget.detect(requested="auto", total_bytes=4 * GIB,
                                   available_bytes=2500 * MIB, cores=8)
    assert budget.mode == "eco" and budget.compact
    assert budget.text_context == 768
    assert budget.text_options(4096, 512) == {
        "num_ctx": 768, "num_thread": 2, "num_batch": 32,
        "num_predict": 128,
    }
    assert budget.vision_edge == 512
    assert budget.vision_options()["num_batch"] == 16
    assert budget.text_keep_alive() == "0s"


def test_four_gib_text_refuses_model_that_exceeds_live_headroom(monkeypatch):
    budget = ResourceBudget.detect(requested="eco", total_bytes=4 * GIB,
                                   available_bytes=2500 * MIB, cores=4)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: budget)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1800))
    class SizedTransport(Transport):
        def model_size(self, name):
            if name != "qwen3:1.7b":
                from nexus.models.ollama_transport import OllamaInvalidJSONError
                raise OllamaInvalidJSONError("alternativa não instalada")
            return 1400 * MIB
    transport = SizedTransport()
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    request = ModelRequest(prompt="Oi", context_length=2048)
    with pytest.raises(ModelProviderResourceError, match="não cabe"):
        router.generate(request)
    assert transport.calls == []
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2500))
    assert router.generate(request).content
    assert transport.calls[0][0]["options"]["num_batch"] == 32
    assert transport.calls[0][0]["keep_alive"] == "0s"


def test_eco_reuses_text_briefly_only_with_live_and_startup_headroom(monkeypatch):
    ample = ResourceBudget.detect(requested="eco", total_bytes=8 * GIB,
                                  available_bytes=5 * GIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 5000))
    assert ample.text_keep_alive() == "10s"
    assert ample.keep_alive == "0s"  # Vision always unloads after a request.
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    assert ample.text_keep_alive() == "0s"
    tight = ResourceBudget.detect(requested="eco", total_bytes=8 * GIB,
                                 available_bytes=2 * GIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 5000))
    assert tight.text_keep_alive() == "0s"


def test_available_memory_can_select_eco_on_large_busy_workstation():
    budget = ResourceBudget.detect(
        requested="auto", total_bytes=32 * GIB,
        available_bytes=800 * MIB, cores=24,
    )
    assert budget.mode == "eco"


@pytest.mark.parametrize("setting", ["on", "fast", "safe", "unlimited", "", "SUDO"])
def test_unknown_profile_must_fail_without_shell_execution(setting):
    with pytest.raises(ValueError, match="NEXUS_RESOURCE_PROFILE"):
        ResourceBudget.detect(
            requested=setting, total_bytes=8 * GIB, available_bytes=4 * GIB,
            cores=8,
        )


def test_explicit_profile_override_is_available_without_system_changes():
    eco = ResourceBudget.detect(
        requested="eco", total_bytes=64 * GIB,
        available_bytes=48 * GIB, cores=32,
    )
    assert eco.mode == "eco"
    assert eco.num_thread == 2


class Transport:
    def __init__(self):
        self.calls = []
    def chat(self, *, payload, timeout):
        self.calls.append((payload, timeout))
        return {
            "model": "qwen3:1.7b", "done": True,
            "message": {"content": "Uma resposta breve."},
            "prompt_eval_count": 12, "eval_count": 8,
        }


def test_factory_uses_eco_options_but_never_activates_ollama(monkeypatch):
    eco = ResourceBudget.detect(requested="eco", total_bytes=6*GIB,
                                available_bytes=700*MIB, cores=6)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: eco)
    transport = Transport()
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    assert transport.calls == []
    answer = router.generate(ModelRequest(
        prompt="Explique redes", context_length=4096,
        max_output_tokens=300,
    ))
    assert answer.content == "Uma resposta breve."
    payload, timeout = transport.calls[0]
    assert payload["model"] == "qwen3:1.7b"
    assert payload["options"]["num_ctx"] == 1024
    assert payload["options"]["num_thread"] == 2
    assert payload["options"]["num_predict"] == 160
    assert payload["keep_alive"] == "0s"
    assert "tools" not in payload
    assert timeout == 120


def test_eco_prevents_text_model_load_during_critical_pressure(monkeypatch):
    eco = ResourceBudget.detect(requested="eco", total_bytes=6*GIB,
                                available_bytes=617*MIB, cores=8)
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: eco)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 617))
    transport = Transport()
    router = build_model_router(Settings(), transport_factory=lambda **kw: transport)
    with pytest.raises(ModelProviderResourceError):
        router.generate(ModelRequest(prompt="Oi", context_length=1024))
    assert transport.calls == []
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1536))
    assert router.generate(ModelRequest(prompt="Oi", context_length=1024)).content


def test_multimodal_eco_reduces_pixels_without_persisting_frames(monkeypatch):
    monkeypatch.delenv("NEXUS_VISION_MODEL", raising=False)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2500))
    eco = ResourceBudget.detect(
        requested="eco", total_bytes=6 * GIB,
        available_bytes=700 * MIB, cores=8,
    )
    monkeypatch.setattr(ResourceBudget, "detect", lambda **kw: eco)
    class VisionTransport:
        def __init__(self): self.calls = []
        def chat(self, *, payload, timeout):
            self.calls.append(payload)
            return {"done": True, "message": {"content": "Uma paisagem simples."}}
    transport = VisionTransport()
    out = io.BytesIO()
    Image.new("RGB", (1800, 1100), "purple").save(out, "PNG")
    vision = LocalVision(Settings(), transport=transport)
    assert vision.describe(out.getvalue())["description"]
    payload = transport.calls[0]
    encoded = base64.b64decode(payload["messages"][0]["images"][0])
    with Image.open(io.BytesIO(encoded)) as image:
        assert max(image.size) <= 768
        assert not image.info
    assert payload["keep_alive"] == "0s"
    assert payload["options"]["num_thread"] == 2
    assert payload["options"]["num_predict"] == 144
    assert payload["model"] == "moondream:latest"
    assert payload["options"]["num_ctx"] == 2048


def test_speech_budget_keeps_full_text_for_chat():
    original = "A resposta é importante. " * 130
    rendered = speech_from_model_text(original, max_characters=450)
    assert len(rendered) < 550
    assert rendered.endswith("Consulte o restante na conversa.")
    assert len(original) > len(rendered)
    with pytest.raises(ValueError):
        speech_from_model_text("Oi", max_characters=3)


def test_resource_telemetry_logs_only_bounded_numbers(caplog):
    caplog.set_level(logging.INFO, logger="nexus.desktop_runtime")
    live_event("recurso", "pronto", profile="eco", threads=2,
               memory_mib=617)
    live_event("teste", "iniciado", source="voz")
    live_event("teste", "recebido", source="voz")
    live_event("teste", "concluido", source="voz")
    live_event("reconhecimento", "sem_transcricao", source="voz",
               peak_percent=123, samples=12)
    assert "evento=recurso estado=pronto perfil=eco threads=2 ram_disponivel_mib=617" in caplog.text
    assert "evento=teste estado=concluido origem=voz" in caplog.text
    assert "evento=reconhecimento estado=sem_transcricao origem=voz pico=100% amostras=12" in caplog.text
    assert "password" not in caplog.text
    with pytest.raises(ValueError):
        live_event("recurso", "pronto", memory_mib="123password")
    with pytest.raises(ValueError):
        live_event("reconhecimento", "sem_transcricao", peak_percent="secret", samples=12)


def test_session_script_has_syntax_and_avoids_autoenable():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "nexus_core_session.sh"
    result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert result.returncode == 0
    source = script.read_text()
    assert "systemctl enable" not in source
    assert "ollama pull" not in source
    assert "pg_lsclusters" in source
    assert "--desktop" in source


@pytest.mark.skipif(not __import__("os").environ.get("DISPLAY"), reason="Requer display Xvfb")
def test_gui_test_panel_never_claims_unobserved_success(monkeypatch, caplog):
    import tkinter as tk
    import gc
    from nexus.desktop.confirmation import DesktopConfirmation
    from nexus.desktop.window import DesktopWindow
    import time

    class App:
        agent = object()
        closed = False
        def shutdown(self): self.closed = True
    class Recognition:
        def recognize_continuous(self, cancelled):
            while not cancelled(): time.sleep(.01)
            return ""
        def stop(self): pass
    class Speaker:
        def speak(self, text, voice): pass
        def stop(self): pass
    root = tk.Tk()
    confirmation = DesktopConfirmation()
    try:
        window = DesktopWindow(
            root, App(), confirmation, recognizer=Recognition(),
            speaker=Speaker(),
        )
        caplog.set_level(logging.INFO, logger="nexus.desktop_runtime")
        window._show_test_panel()
        root.update()
        assert window.test_button.cget("text") == "Testar funções"
        assert "evento=teste estado=solicitado" in caplog.text
        assert "evento=teste estado=concluido" not in caplog.text
        window._start_voice_diagnostic()
        root.update()
        assert window._test_voice_turns_remaining == 2
        assert "evento=teste estado=iniciado origem=voz" in caplog.text
        assert "evento=teste estado=concluido origem=voz" not in caplog.text
        window._close()
    finally:
        # Release modal Toplevels explicitly on the main Tk thread. Leaving
        # them reachable after root.destroy can trigger PhotoImage.__del__
        # from a later garbage collection in an unrelated pytest case.
        for child in list(root.winfo_children()):
            if isinstance(child, tk.Toplevel):
                child.destroy()
        confirmation.close()
        try:
            root.update_idletasks()
            gc.collect()
            root.destroy()
            gc.collect()
        except tk.TclError:
            pass


def test_cgroup_budget_counts_clean_unmapped_cache(monkeypatch):
    from pathlib import Path
    from nexus.models.resource_budget import _memory_bytes

    contents = {
        "/proc/meminfo": "MemTotal: 8388608 kB\nMemAvailable: 4194304 kB",
        "/sys/fs/cgroup/memory.max": str(4 * 1024**3),
        "/sys/fs/cgroup/memory.current": str(3 * 1024**3),
        "/sys/fs/cgroup/memory.stat": (
            "file 2000000000\nshmem 400000000\nfile_mapped 100000000\n"
            "file_dirty 30000000\nfile_writeback 20000000"
        ),
    }
    monkeypatch.setattr(Path, "read_text", lambda path, **kw: contents[str(path)])
    assert _memory_bytes() == (4 * 1024**3, 1024**3 + 1450000000)
    contents["/sys/fs/cgroup/memory.stat"] = "file invalid"
    assert _memory_bytes() == (4 * 1024**3, 1024**3)


def test_compact_model_lease_requires_stream_and_live_headroom(monkeypatch):
    from nexus.models.ollama_provider import OllamaProvider

    class Inventory:
        def model_size(self, name):
            return 1400 * MIB

    provider = OllamaProvider(model="tiny", transport=Inventory())
    budget = ResourceBudget.detect(requested="eco", total_bytes=4 * GIB,
                                   available_bytes=3 * GIB, cores=2)
    for available, streaming, expected in (
        (3000, True, "4s"), (3000, False, "0s"), (2100, True, "0s"),
    ):
        monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: available))
        assert provider._compact_keep_alive(budget, streaming=streaming, is_cancelled=None) == expected


@pytest.mark.parametrize("mode,total_gib,enabled,json_mode,expected", [
    ("eco", 4, True, False, True),
    ("eco", 4, False, False, False),
    ("eco", 4, True, True, False),
    ("eco", 8, True, False, True),
    ("balanced", 16, True, False, False),
])
def test_compact_concise_policy_is_opt_in_and_excludes_tools(
    monkeypatch, mode, total_gib, enabled, json_mode, expected
):
    from nexus.models.ollama_provider import OllamaProvider
    budget = ResourceBudget.detect(requested=mode, total_bytes=total_gib * GIB,
                                   available_bytes=3 * GIB, cores=4)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    transport = Transport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = budget
    provider.generate(ModelRequest(prompt="Pergunta", system_prompt="Regra original.",
                                   concise_if_compact=enabled, json_mode=json_mode))
    payload = transport.calls[0][0]
    assert payload["messages"][0]["content"].startswith("Regra original.")
    assert ("até 35 palavras" in payload["messages"][0]["content"]) is expected
    assert payload["options"]["num_predict"] == budget.text_predict


def test_writing_context_opt_in_does_not_change_chat_or_memory_policy(monkeypatch):
    from nexus.agent.writing import writing_request
    from nexus.models.ollama_provider import OllamaProvider
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    transport = Transport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = ResourceBudget.detect(requested="eco", total_bytes=4 * GIB,
                                                     available_bytes=3 * GIB, cores=2)
    provider.generate(ModelRequest(prompt="Pergunta"))
    provider.generate(writing_request("revisar", "O curso tem 80 horas."))
    regular, writing = [call[0] for call in transport.calls]
    assert regular["options"]["num_ctx"] == 768
    assert regular["options"]["num_predict"] == 128
    assert writing["options"]["num_ctx"] == 1536
    assert writing["options"]["num_predict"] == 192
    assert writing["options"]["num_batch"] == regular["options"]["num_batch"]
    assert writing["options"]["num_thread"] == regular["options"]["num_thread"]
    assert writing["keep_alive"] == regular["keep_alive"] == "0s"

def test_eco_larger_machine_checks_model_size_under_pressure(monkeypatch):
    from nexus.models.ollama_provider import OllamaProvider
    class SizedTransport(Transport):
        def model_size(self, name):
            return 1400 * MIB
    transport = SizedTransport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = ResourceBudget.detect(requested="eco", total_bytes=6 * GIB,
                                                      available_bytes=3 * GIB, cores=2)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1500))
    with pytest.raises(ModelProviderResourceError, match="não cabe"):
        provider.generate(ModelRequest(prompt="Oi"))
    assert not transport.calls
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    assert provider.generate(ModelRequest(prompt="Oi")).content


@pytest.mark.parametrize("recovers", [True, False])
def test_zero_keepalive_waits_for_own_recent_unload(monkeypatch, recovers):
    import nexus.models.ollama_provider as module
    class SizedTransport(Transport):
        def model_size(self, name):
            return 1400 * MIB
    transport = SizedTransport()
    provider = module.OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = ResourceBudget.detect(requested="eco", total_bytes=6 * GIB,
                                                       available_bytes=3 * GIB, cores=2)
    clock = [100.0]
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    monkeypatch.setattr(module, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 2500))
    provider.generate(ModelRequest(prompt="Primeiro"))
    assert transport.calls[0][0]["keep_alive"] == "0s"
    assert provider._compact_expiry == 105.0
    monkeypatch.setattr(ResourceBudget, "available_now_mib",
                        staticmethod(lambda: 2500 if recovers and clock[0] >= 101 else 1500))
    if recovers:
        provider.generate(ModelRequest(prompt="Segundo"))
        assert 101 <= clock[0] < 105 and len(transport.calls) == 2
    else:
        with pytest.raises(ModelProviderResourceError, match="1912 MiB"):
            provider.generate(ModelRequest(prompt="Segundo"))
        assert clock[0] == 105 and len(transport.calls) == 1
        assert provider._compact_expiry == 105.0


def test_recent_unload_wait_is_cancellable(monkeypatch):
    import nexus.models.ollama_provider as module
    from nexus.models.contracts import ModelProviderError
    class SizedTransport(Transport):
        def model_size(self, name):
            return 1400 * MIB
    transport = SizedTransport()
    provider = module.OllamaProvider(model="tiny", transport=transport)
    budget = ResourceBudget.detect(requested="eco", total_bytes=6 * GIB,
                                   available_bytes=3 * GIB, cores=2)
    clock = [100.0]
    provider._compact_expiry = 105.0
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    monkeypatch.setattr(module, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 1500))
    with pytest.raises(ModelProviderError, match="cancelada"):
        provider._compact_keep_alive(budget, streaming=True, is_cancelled=lambda: clock[0] >= 100.2)
    assert clock[0] < 105 and not transport.calls


def test_rc39_concise_policy_never_changes_writing_request(monkeypatch):
    from nexus.models.ollama_provider import OllamaProvider
    transport = Transport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = ResourceBudget.detect(requested="eco", total_bytes=4 * GIB,
                                                      available_bytes=3 * GIB, cores=2)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    provider.generate(ModelRequest(prompt="Tema", system_prompt="Escreva uma seção.",
                                   writing_context=True, concise_if_compact=True))
    assert transport.calls[0][0]["messages"][0]["content"] == "Escreva uma seção."
    assert transport.calls[0][0]["options"]["num_predict"] == 192


@pytest.mark.parametrize("mode,gib,streaming,concise,writing,expected", [
    ("eco", 4, True, True, False, 2),
    ("eco", 4, True, False, False, 2),
    ("eco", 4, False, True, False, 2),
    ("eco", 4, True, True, True, 2),
    ("eco", 8, True, True, False, 2),
    ("balanced", 16, True, True, False, 4),
])
def test_compact_interactive_threads_respect_cpu_capacity(
        monkeypatch, mode, gib, streaming, concise, writing, expected):
    from nexus.models.ollama_provider import OllamaProvider

    monkeypatch.setattr("nexus.models.ollama_provider.effective_cpu_capacity", lambda: 2)

    class StreamingTransport(Transport):
        def chat_stream(self, *, payload, timeout, on_partial, is_cancelled):
            result = self.chat(payload=payload, timeout=timeout)
            on_partial(result["message"]["content"])
            return result

    budget = ResourceBudget.detect(requested=mode, total_bytes=gib * GIB,
                                   available_bytes=3 * GIB, cores=4)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    transport = StreamingTransport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = budget
    request = ModelRequest(prompt="Redes de computadores", think=False,
                           concise_if_compact=concise, writing_context=writing)
    seen = []
    if streaming:
        result = provider.generate_stream(request, on_partial=seen.append,
                                          is_cancelled=lambda: False)
        assert seen == [result.content]
    else:
        result = provider.generate(request)
    options = transport.calls[0][0]["options"]
    assert result.done and options["num_thread"] == expected
    assert options["num_batch"] == budget.text_options(request.context_length,
                                                      request.max_output_tokens)["num_batch"]
    if writing:
        assert options["num_predict"] == 192
    else:
        assert options["num_predict"] == budget.text_predict


@pytest.mark.parametrize("mode", ["eco", "balanced", "auto"])
@pytest.mark.parametrize("total_mib", [3072, 3584, 4096, 5120])
def test_low_ram_cannot_be_overridden_by_balanced(mode, total_mib):
    budget = ResourceBudget.detect(requested=mode, total_bytes=total_mib * MIB,
                                   available_bytes=2048 * MIB, cores=8)
    assert budget.compact and budget.num_thread == 2
    assert budget.text_options(4096, 512) == {
        "num_ctx": 768, "num_thread": 2, "num_batch": 32, "num_predict": 128}
    assert budget.vision_options()["num_batch"] == 16
    assert budget.keep_alive == budget.text_keep_alive() == "0s"
    if mode != "auto":
        assert budget.mode == mode


@pytest.mark.parametrize("quota,expected", [("100000 100000", 1), ("150000 100000", 1),
                                             ("200000 100000", 2), ("max 100000", 8)])
def test_effective_cpu_capacity_respects_quota(monkeypatch, quota, expected):
    from nexus.models import resource_budget
    monkeypatch.setattr(resource_budget, "_logical_cores", lambda: 8)
    monkeypatch.setattr(resource_budget.Path, "read_text", lambda self: quota)
    assert resource_budget.effective_cpu_capacity() == expected


def test_compact_stream_single_cpu_retains_one_thread(monkeypatch):
    from nexus.models.ollama_provider import OllamaProvider
    monkeypatch.setattr("nexus.models.ollama_provider.effective_cpu_capacity", lambda: 1)
    monkeypatch.setattr(ResourceBudget, "available_now_mib", staticmethod(lambda: 3000))
    class StreamingTransport(Transport):
        def chat_stream(self, *, payload, timeout, on_partial, is_cancelled):
            return self.chat(payload=payload, timeout=timeout)
    transport = StreamingTransport()
    provider = OllamaProvider(model="tiny", transport=transport)
    provider.resource_budget = ResourceBudget.detect(requested="eco", total_bytes=4*GIB,
                                                      available_bytes=3*GIB, cores=4)
    provider.generate_stream(ModelRequest(prompt="Explique uma rede", concise_if_compact=True),
                             on_partial=lambda text: None, is_cancelled=lambda: False)
    assert transport.calls[0][0]["options"]["num_thread"] == 1
