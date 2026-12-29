"""Controlled GUI concurrency: queue, cancellation, authorization and shutdown."""
import json
import os
import time
from threading import Event, Lock

import pytest

from nexus.agent import AgentOutcome
from nexus.desktop.confirmation import DesktopConfirmation
from nexus.desktop.window import DesktopWindow


class ControlledAgent:
    def __init__(self):
        self.calls = []
        self.active = 0
        self.peak = 0
        self.lock = Lock()

    def run(self, prompt, is_cancelled=None, *, allow_tools=True, on_partial=None):
        question = json.loads(prompt)["mensagem_atual"]
        release = Event()
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.calls.append((question, allow_tools, release))
        try:
            while not release.wait(0.005):
                if is_cancelled and is_cancelled():
                    return AgentOutcome(False, error_code="CANCELLED")
            return AgentOutcome(True, content=f"Resposta {len(self.calls)}.")
        finally:
            with self.lock:
                self.active -= 1


class App:
    def __init__(self):
        self.agent = ControlledAgent()
        self.stopped = False

    def shutdown(self):
        self.stopped = True


class SilentAudio:
    def stop(self):
        pass

    def recognize_continuous(self, cancelled):
        return ""


def spin(root, predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        root.update()
        time.sleep(0.005)
    assert predicate()


@pytest.fixture
def ui():
    if not os.environ.get("DISPLAY"):
        pytest.skip("Tk requires Xvfb")
    import tkinter as tk
    root = tk.Tk()
    app = App()
    confirmation = DesktopConfirmation()
    window = DesktopWindow(root, app, confirmation, speaker=SilentAudio(),
                           recognizer=SilentAudio(), startup_voice=False)
    window.speech_enabled.set(False)
    if window._voice_active:
        window._toggle_listening()
    yield root, window, app
    if not app.stopped:
        window._close()
        spin(root, lambda: app.stopped)
    confirmation.close()
    try:
        root.destroy()
    except tk.TclError:
        pass


def send(window, question):
    window.input.delete("1.0", "end")
    window.input.insert("1.0", question)
    window._send()


def test_fifo_saturation_and_read_only_dispatch_preserve_draft(ui):
    root, window, app = ui
    questions = [f"O que é o conceito {i}?" for i in range(10)]
    send(window, questions[0])
    spin(root, lambda: len(app.agent.calls) == 1)
    for question in questions[1:]:
        send(window, question)
    assert len(window._pending_questions) == 8
    assert list(window._pending_questions) == questions[1:9]
    assert window.input.get("1.0", "end-1c") == questions[9]
    assert len(app.agent.calls) == 1
    for index in range(9):
        spin(root, lambda: len(app.agent.calls) == index + 1)
        app.agent.calls[index][2].set()
    spin(root, lambda: not window._busy and not window._pending_questions)
    assert [q for q, _, _ in app.agent.calls] == questions[:9]
    assert app.agent.calls[0][1] is True
    assert all(not allowed for _, allowed, _ in app.agent.calls[1:])
    assert app.agent.peak == 1
    assert window.input.get("1.0", "end-1c") == questions[9]


def test_cancel_current_continues_queue_without_archiving_cancelled_turn(ui):
    root, window, app = ui
    send(window, "O que é DNS?")
    spin(root, lambda: len(app.agent.calls) == 1)
    send(window, "O que é IP?")
    window._cancel_current()
    spin(root, lambda: len(app.agent.calls) == 2)
    app.agent.calls[1][2].set()
    spin(root, lambda: not window._busy)
    assert [q for q, _ in window.session.history] == ["O que é IP?"]
    assert app.agent.peak == 1


def test_actions_not_queued_and_clear_does_not_cancel_active(ui):
    root, window, app = ui
    send(window, "O que é DNS?")
    spin(root, lambda: len(app.agent.calls) == 1)
    send(window, "Abra o terminal")
    assert not window._pending_questions
    assert window.input.get("1.0", "end-1c") == "Abra o terminal"
    send(window, "O que é IP?")
    window._clear_pending_questions()
    assert window._busy and not window._pending_questions
    app.agent.calls[0][2].set()
    spin(root, lambda: not window._busy)
    assert len(app.agent.calls) == 1


def test_close_discards_queued_questions_without_dispatch(ui):
    root, window, app = ui
    send(window, "O que é DNS?")
    spin(root, lambda: len(app.agent.calls) == 1)
    send(window, "O que é IP?")
    window._close()
    spin(root, lambda: app.stopped)
    assert not window._pending_questions
    assert len(app.agent.calls) == 1
    assert app.agent.active == 0


def test_queue_has_one_timer_and_clears_it_on_cancel(ui):
    root, window, app = ui
    send(window, "Explique redes")
    spin(root, lambda: bool(app.agent.calls))
    assert window._queue_timer is None
    send(window, "Explique LAN")
    timer = window._queue_timer
    assert timer is not None
    send(window, "Explique WAN")
    assert window._queue_timer == timer
    window._clear_pending_questions()
    assert window._queue_timer is None
    assert timer not in root.tk.call("after", "info")
    app.agent.calls[0][2].set()
    spin(root, lambda: not window._busy)
    assert len(app.agent.calls) == 1


def test_notification_drains_queue_without_timer_and_releases_descriptors(ui):
    root, window, app = ui
    send(window, "Explique LAN")
    spin(root, lambda: bool(app.agent.calls))
    send(window, "Explique WAN")
    descriptors = window._reply_pipe
    assert descriptors
    window._stop_queue_watch()
    app.agent.calls[0][2].set()
    spin(root, lambda: len(app.agent.calls) == 2)
    assert app.agent.peak == 1
    window._close()
    spin(root, lambda: app.stopped)
    assert window._reply_pipe is None
    for fd in descriptors:
        with pytest.raises(OSError):
            os.fstat(fd)


def test_timer_fallback_when_pipe_is_unavailable(ui, monkeypatch):
    root, window, app = ui
    send(window, "Explique LAN")
    spin(root, lambda: bool(app.agent.calls))
    with monkeypatch.context() as patch:
        def unavailable(flags):
            raise OSError("no descriptors")
        patch.setattr(os, "pipe2", unavailable)
        send(window, "Explique WAN")
    assert window._reply_pipe is None
    assert window._queue_timer is not None
    app.agent.calls[0][2].set()
    spin(root, lambda: len(app.agent.calls) == 2)
    app.agent.calls[1][2].set()
    spin(root, lambda: not window._busy)
    assert app.agent.peak == 1
