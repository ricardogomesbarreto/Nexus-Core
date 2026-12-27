"""Real text turns in a disposable Tk, PostgreSQL and Ollama session."""
import gc
import json
import time
import statistics
from urllib.request import urlopen
import tkinter as tk
from pathlib import Path

from ui_tick_probe import UiTickProbe

from nexus.desktop.confirmation import DesktopConfirmation
from nexus.desktop.window import DesktopWindow, create_desktop_root
from nexus.main import build_application
from nexus.models.resource_budget import ResourceBudget


def main():
    budget = ResourceBudget.detect()
    assert budget.compact and budget.total_ram_mib < 4000, budget
    root = create_desktop_root()
    assert root.winfo_class() == "Nexus core"
    assert root.tk.call("tk", "appname") == "NEXUS CORE"
    assert root._nexus_icon_ref.width() == 96
    assert root._nexus_icon_ref.height() == 96
    confirmation = DesktopConfirmation()
    app = build_application(confirmation_handler=confirmation)
    timing = UiTickProbe()
    gc_callback = timing.on_gc
    gc.callbacks.append(gc_callback)
    try:
        app.initialize()
        window = DesktopWindow(root, app, confirmation, startup_voice=False)
        window.speech_enabled.set(False)
        prompts = ["Por que o céu parece azul?", "Como a chuva se forma?",
                   "Explique em detalhes como as nuvens se formam.",
                   "Por que as folhas costumam ser verdes?",
                   "Como o som se propaga?", "Como funciona um termômetro?",
                   "Por que vemos um arco-íris?", "Como uma planta absorve água?",
                   "O que causa as marés?", "Como se formam as ondas do mar?"]
        prompts += ["O que é energia solar?", "Como funciona uma bateria?",
                    "Explique em detalhes o ciclo da água.", "O que é fotossíntese?",
                    "Por que os metais conduzem eletricidade?", "Como funciona uma bússola?",
                    "Por que o gelo flutua?", "O que são placas tectônicas?",
                    "O que é pressão atmosférica?", "Como funcionam os eclipses?"]
        cancelled_turns = {2, 6, 12, 16}
        cpu_file = Path("/sys/fs/cgroup/cpu.stat")
        def cpu_seconds():
            stats = dict(line.split() for line in cpu_file.read_text().splitlines())
            return int(stats["usage_usec"]) / 1_000_000

        def loaded_models():
            with urlopen("http://127.0.0.1:11434/api/ps", timeout=2) as response:
                return [m["name"] for m in json.load(response)["models"]]

        warm_turns = 0
        completed_metrics = []
        ui_ticks = []
        for i, prompt in enumerate(prompts):
            warm = "qwen3:1.7b" in loaded_models()
            warm_turns += int(warm)
            print(f"before_turn={i+1} available_mib={budget.available_now_mib()} "
                  f"cgroup_current={Path('/sys/fs/cgroup/memory.current').read_text().strip()}", flush=True)
            history = list(window.session.history)
            window.input.insert("1.0", prompt)
            start = time.monotonic()
            timing.begin(start)
            cpu_start = cpu_seconds()
            window._send()
            timing.sent()
            assert window._busy
            first = None
            max_tick = 0.0
            max_update = 0.0
            send_seconds = time.monotonic() - start
            last = start
            while window._busy:
                update_start = time.monotonic()
                root.update()
                now = time.monotonic()
                max_update = max(max_update, now - update_start)
                max_tick = max(max_tick, now - last)
                last = now
                timing.sample(update_start, now)
                if first is None and window._stream_start is not None:
                    first = now - start
                    if i in cancelled_turns:
                        window._cancel_current()
                assert now - start < 150, "Turn timed out"
                time.sleep(0.012)
            if i in cancelled_turns:
                assert first is not None and window.session.history == history
            else:
                assert window.session.history and window.session.history[-1][0] == prompt, window.transcript.get("1.0", "end")[-600:]
                assert window.session.history[-1][1].strip()
            assert first is not None, "No incremental preview appeared"
            assert len(window.session.history) <= window.session.MAX_TURNS
            print(f"turn={i+1} first_visible_s={first} total_s={now-start:.3f} "
                  f"max_ui_tick_s={max_tick:.3f} max_root_update_s={max_update:.3f} "
                  f"send_seconds={send_seconds:.3f} cpu_s={cpu_seconds()-cpu_start:.3f} warm={warm}", flush=True)
            print(json.dumps({"benchmark": "ui_tick_breakdown", "turn": i + 1,
                              **timing.report()}), flush=True)
            ui_ticks.append(max_tick)
            if i not in cancelled_turns:
                completed_metrics.append((first, now-start))
                assert first < 30 and now-start < 90, "Text performance budget exceeded"
            assert max_tick < 0.5, "Desktop event loop stalled"
        assert warm_turns, "The short reuse window was never exercised"
        assert len(completed_metrics) == 16
        print(json.dumps({"benchmark": "desktop_text", "completed": len(completed_metrics),
                          "cancelled": len(cancelled_turns),
                          "first_median_s": round(statistics.median(m[0] for m in completed_metrics), 3),
                          "first_max_s": round(max(m[0] for m in completed_metrics), 3),
                          "total_median_s": round(statistics.median(m[1] for m in completed_metrics), 3),
                          "total_max_s": round(max(m[1] for m in completed_metrics), 3),
                          "max_ui_tick_s": round(max(ui_ticks), 3),
                          "cgroup_peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text())}, ensure_ascii=False), flush=True)
        idle_start = time.monotonic()
        while loaded_models():
            root.update()
            assert time.monotonic() - idle_start < 10, "Model remained loaded at idle"
            time.sleep(0.1)
        print(f"warm_turns={warm_turns} idle_unload_s={time.monotonic()-idle_start:.2f}", flush=True)
        closed = []
        root.bind("<Destroy>", lambda event: closed.append(True) if event.widget is root else None, add="+")
        window._close()
        end = time.monotonic() + 30
        while not closed and time.monotonic() < end:
            root.update()
            time.sleep(0.02)
        assert closed, "Desktop did not shut down"
    finally:
        gc.callbacks.remove(gc_callback)
        confirmation.close()
        app.shutdown()


if __name__ == "__main__":
    main()
