"""Real desktop burst submission: single inference, bounded FIFO, no lost turns."""
import json
import time
import statistics
import math
from pathlib import Path
from urllib.request import urlopen

from nexus.desktop.confirmation import DesktopConfirmation
from nexus.desktop.window import DesktopWindow, create_desktop_root
from nexus.main import build_application
from nexus.models.resource_budget import ResourceBudget


def main():
    assert ResourceBudget.detect().compact
    root = create_desktop_root()
    confirmation = DesktopConfirmation()
    app = build_application(confirmation_handler=confirmation)
    try:
        app.initialize()
        window = DesktopWindow(root, app, confirmation, startup_voice=False)
        window.speech_enabled.set(False)
        if window._voice_active:
            window._toggle_listening()
        # Different prompts, deliberately submit before the first reply.
        questions = ["O que é DNS?", "O que é uma rede LAN?", "O que é um endereço IP?",
                     "O que é um roteador?", "O que é um switch?", "O que é DHCP?"]
        start = time.monotonic()
        for question in questions:
            window.input.insert("1.0", question)
            window._send()
        enqueue_s = time.monotonic() - start
        assert window._busy and len(window._pending_questions) == 5
        assert not window.input.get("1.0", "end-1c")
        window.input.insert("1.0", "Rascunho não enviado")
        max_tick = 0.0
        completion_times = []
        history_start = len(window.session.history)
        last = time.monotonic()
        while window._busy or window._pending_questions:
            root.update()
            now = time.monotonic()
            max_tick = max(max_tick, now - last)
            last = now
            observed = len(window.session.history) - history_start
            while len(completion_times) < observed:
                completion_times.append(now - start)
            assert now - start < 180, "Burst did not complete"
            time.sleep(0.01)
        turns = window.session.history[-6:]
        assert len(completion_times) == len(questions)
        gaps = [completion_times[0]] + [b-a for a,b in zip(completion_times, completion_times[1:])]
        # Queue wait is not model latency; report both separately.
        ordered = sorted(gaps)
        p95 = ordered[math.ceil(0.95 * len(ordered))-1]
        assert [q for q, _ in turns] == questions, turns
        assert all(a.strip() for _, a in turns)
        from nexus.desktop.conversation import _same_reply
        assert not any(_same_reply(a, b) for i, (_, a) in enumerate(turns)
                       for _, b in turns[i+1:]), turns
        assert window.input.get("1.0", "end-1c") == "Rascunho não enviado"
        assert enqueue_s < 1.0 and max_tick < 0.10, (enqueue_s, max_tick)
        deadline = time.monotonic() + 15
        while True:
            with urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as response:
                if not json.load(response)["models"]:
                    break
            assert time.monotonic() < deadline, "Model remained loaded"
            root.update()
            time.sleep(0.1)
        print(json.dumps({"benchmark": "queued_text_4gb", "profile": ResourceBudget.detect().mode,
                          "submitted": len(questions),
                          "completed": len(turns), "enqueue_s": round(enqueue_s, 3),
                          "elapsed_s": round(time.monotonic()-start, 3),
                          "completion_from_enqueue_s": [round(v, 3) for v in completion_times],
                          "inter_completion_median_s": round(statistics.median(gaps), 3),
                          "inter_completion_p95_s": round(p95, 3),
                          "max_ui_tick_s": round(max_tick, 3),
                          "peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text())}), flush=True)
        closed = []
        root.bind("<Destroy>", lambda e: closed.append(True) if e.widget is root else None, add="+")
        window._close()
        deadline = time.monotonic() + 30
        while not closed:
            assert time.monotonic() < deadline
            root.update()
            time.sleep(0.02)
    finally:
        confirmation.close()
        app.shutdown()


if __name__ == "__main__":
    main()
