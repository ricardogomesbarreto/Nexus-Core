"""Bounded text streaming and cancellation without a live Ollama server."""

import json
import os

import pytest

from nexus.models.contracts import ModelRequest, ModelValidationError
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import (
    OllamaCancelledError, OllamaInvalidJSONError, OllamaTransport,
)
from nexus.models.router import ModelRouter


class Frames:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def readline(self, size):
        return next(self.frames, b"")[:size]


def line(content, *, done=False):
    return (json.dumps({
        "model": "tiny", "message": {"content": content},
        "done": done, "prompt_eval_count": 2, "eval_count": 1,
    }).encode() + b"\n")


def test_transport_delivers_incremental_text_and_final_metadata():
    frames = Frames([line("Olá"), line(" mundo", done=True)])
    requests = []

    def opener(request, *, timeout):
        requests.append(json.loads(request.data))
        return frames

    snapshots = []
    transport = OllamaTransport(opener=opener)
    result = transport.chat_stream(
        payload={"model": "tiny", "stream": False}, timeout=2,
        on_partial=snapshots.append, is_cancelled=lambda: False,
    )
    assert requests[0]["stream"] is True
    assert snapshots == ["Olá", "Olá mundo"]
    assert result["message"]["content"] == "Olá mundo"
    assert frames.closed


def test_transport_closes_on_cancel_before_following_token():
    frames = Frames([line("primeiro"), line("segundo", done=True)])
    cancelled = False

    def partial(_):
        nonlocal cancelled
        cancelled = True

    with pytest.raises(OllamaCancelledError):
        OllamaTransport(opener=lambda *_args, **_kwargs: frames).chat_stream(
            payload={}, timeout=2, on_partial=partial,
            is_cancelled=lambda: cancelled,
        )
    assert frames.closed


@pytest.mark.parametrize("frames", [
    [line("não concluído")],
    [b"x" * 4097 + b"\n"],
    [line("x" * 4000), line("x" * 4000), line("x" * 3000, done=True)],
])
def test_transport_rejects_incomplete_or_unbounded_stream(frames):
    response = Frames(frames)
    with pytest.raises(OllamaInvalidJSONError):
        OllamaTransport(opener=lambda *_args, **_kwargs: response).chat_stream(
            payload={}, timeout=2, on_partial=lambda _: None,
            is_cancelled=lambda: False,
        )
    assert response.closed


def test_provider_and_router_stream_text_only():
    frames = Frames([line("sim", done=True)])
    transport = OllamaTransport(opener=lambda *_args, **_kwargs: frames)
    provider = OllamaProvider(model="tiny", transport=transport)
    router = ModelRouter(providers=[provider], default_provider_id="ollama")
    seen = []
    result = router.generate_stream(
        ModelRequest(prompt="Oi"), on_partial=seen.append,
        is_cancelled=lambda: False,
    )
    assert result.content == "sim" and seen == ["sim"]
    with pytest.raises(ModelValidationError):
        router.generate_stream(ModelRequest(prompt="oi", json_mode=True),
                               on_partial=seen.append, is_cancelled=lambda: False)


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="Requer display Linux")
def test_transcript_replaces_one_partial_turn_and_discards_it_on_cancel():
    import tkinter as tk
    from nexus.desktop.window import DesktopWindow

    root = tk.Tk()
    try:
        window = DesktopWindow.__new__(DesktopWindow)
        window.transcript = tk.Text(root)
        window._stream_start = None
        window._busy = True
        window._closing = False
        window._cancel_requested = False
        window._show_partial("primeiro")
        window._show_partial("primeiro segundo")
        assert window.transcript.get("1.0", "end").count("Nexus Core") == 1
        assert "primeiro segundo" in window.transcript.get("1.0", "end")
        assert not window._commit_preview("texto corrigido")
        assert window._commit_preview("primeiro segundo")
        assert window._stream_start is None
        assert window.transcript.get("1.0", "end").count("primeiro segundo") == 1
        window._show_partial("rascunho")
        window._append("Sistema", "Aviso posterior", "assistant")
        assert not window._commit_preview("rascunho")
        window._show_partial("prévia revisada 🐧")
        window._show_partial("prévia revisada 🐧 completa")
        rendered = window.transcript.get("1.0", "end")
        assert "prévia revisada 🐧 completa" in rendered and "Aviso posterior" in rendered
        window._cancel_requested = True
        window._clear_partial()
        assert "prévia" not in window.transcript.get("1.0", "end")
        assert "Aviso posterior" in window.transcript.get("1.0", "end")
    finally:
        root.destroy()


def test_planner_streams_conversation_but_not_tool_proposals(tmp_path):
    from nexus.agent import AgentPlanner
    from nexus.models.contracts import ModelResponse
    from nexus.security import AuditLogger, SecurityGate
    from nexus.tools import SystemInfoTool, ToolExecutor, ToolRegistry

    class Router:
        def __init__(self):
            self.streams = self.full = 0

        def generate_stream(self, request, *, on_partial, is_cancelled):
            assert not request.json_mode
            self.streams += 1
            on_partial("Olá")
            return ModelResponse("Olá", "tiny", True, 1, 1)

        def generate(self, request):
            assert request.json_mode
            self.full += 1
            return ModelResponse('{"type":"message","content":"Preciso do alvo."}',
                                 "tiny", True, 1, 1)

    router = Router()
    registry = ToolRegistry()
    registry.register(SystemInfoTool())
    executor = ToolExecutor(registry, SecurityGate(
        audit_logger=AuditLogger(tmp_path / "audit.log")))
    agent = AgentPlanner(router, registry, executor)
    partials = []
    assert agent.run("O que é isto?", on_partial=partials.append).content == "Olá"
    assert partials == ["Olá"] and router.streams == 1
    assert agent.run("Abra um programa específico?", on_partial=partials.append).content
    assert router.full == 1 and partials == ["Olá"]


def test_stream_coalesces_bursts_and_flushes_pending_text(monkeypatch):
    clock = iter([0.0, 0.0, 0.01, 0.01, 0.02, 0.02, 0.11, 0.11, 0.12, 0.12, 0.13])
    monkeypatch.setattr("nexus.models.ollama_transport.monotonic", lambda: next(clock))
    frames = Frames([line("A"), line("B"), line("C"), line("D"), line("", done=True)])
    previews = []
    result = OllamaTransport(opener=lambda *a, **k: frames).chat_stream(
        payload={}, timeout=2, on_partial=previews.append, is_cancelled=lambda: False,
    )
    assert previews == ["A", "ABC", "ABCD"]
    assert result["message"]["content"] == "ABCD"


def test_transport_prefers_cancel_over_eof_after_read():
    cancelled = False
    class Interrupted(Frames):
        def readline(self, size):
            nonlocal cancelled
            cancelled = True
            return b""

    response = Interrupted([])
    with pytest.raises(OllamaCancelledError):
        OllamaTransport(opener=lambda *a, **k: response).chat_stream(
            payload={}, timeout=2, on_partial=lambda _: pytest.fail("partial"),
            is_cancelled=lambda: cancelled,
        )
    assert response.closed


def test_rc39_repeated_preview_does_not_touch_tk():
    from nexus.desktop.window import DesktopWindow
    class NoRedraw:
        def configure(self, **kwargs):
            pytest.fail("duplicate snapshot triggered a redraw")
    window = DesktopWindow.__new__(DesktopWindow)
    window.transcript = NoRedraw()
    window._stream_start = "preview_start"
    window._displayed_preview = "Mesmo texto."
    window._busy = True
    window._closing = window._cancel_requested = False
    window._show_partial("Mesmo texto.")


def test_rc39_network_status_queries_are_rate_limited(monkeypatch):
    from queue import Queue
    from types import SimpleNamespace
    from nexus.desktop.window import DesktopWindow
    now = [100.]
    monkeypatch.setattr("nexus.desktop.window.monotonic", lambda: now[0])
    calls = []
    def status():
        calls.append(now[0])
        return SimpleNamespace(runtime_snapshot=lambda: SimpleNamespace(network_online=True))
    window = DesktopWindow.__new__(DesktopWindow)
    window._network_events = Queue()
    window._last_network_refresh = float("-inf")
    window.app = SimpleNamespace(connectivity_monitor=object(), status=status)
    states = []
    window._set_network_status = states.append
    window._refresh_network_status()
    now[0] += .08
    window._refresh_network_status()
    window._network_events.put("offline")
    window._refresh_network_status()
    assert calls == [100.] and states == ["online", "offline"]
    now[0] = 101.
    window._refresh_network_status()
    assert calls == [100., 101.] and states[-1] == "online"


def test_late_final_frame_is_discarded(monkeypatch):
    from nexus.models.ollama_transport import OllamaTimeoutError
    clock = iter([0, 0.9, 1.1])
    monkeypatch.setattr("nexus.models.ollama_transport.monotonic", lambda: next(clock))
    frames = Frames([line("tarde", done=True)])
    previews = []
    with pytest.raises(OllamaTimeoutError):
        OllamaTransport(opener=lambda *a, **k: frames).chat_stream(
            payload={}, timeout=1, on_partial=previews.append, is_cancelled=lambda: False,
        )
    assert frames.closed and not previews


def test_reset_during_stream_is_recoverable():
    from nexus.models.ollama_transport import OllamaUnavailableError

    class Reset(Frames):
        def readline(self, size):
            raise ConnectionResetError()

    frames = Reset([])
    with pytest.raises(OllamaUnavailableError):
        OllamaTransport(opener=lambda *a, **k: frames).chat_stream(
            payload={}, timeout=1, on_partial=lambda _: None, is_cancelled=lambda: False,
        )
    assert frames.closed


def test_compacted_stream_keeps_all_prefixes_rc64(monkeypatch):
    import io
    import itertools
    from nexus.models import ollama_transport as transport

    data = b'{"response":"ab"}\n' * 4000 + b'{"response":"","done":true}\n'
    monkeypatch.setattr(transport, "monotonic", itertools.count(0, .001).__next__)
    previews = []
    result = transport.OllamaTransport(opener=lambda *a, **k: io.BytesIO(data)).generate_stream(
        payload={}, timeout=30, on_partial=previews.append, is_cancelled=lambda: False)
    assert len(previews) > 2
    assert all(b.startswith(a) and len(b) > len(a) for a, b in zip(previews, previews[1:]))
    assert result["message"]["content"] == previews[-1] == "ab" * 4000
