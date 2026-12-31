"""50 real questions per profile, ten bursts; observe completed turns independently of bounded history."""
import json
import math
import statistics
import threading
import time
from pathlib import Path
from urllib.request import urlopen

from nexus.desktop.confirmation import DesktopConfirmation
from nexus.desktop.window import DesktopWindow, create_desktop_root
from nexus.main import build_application
from nexus.models.resource_budget import ResourceBudget

QUESTIONS = [
    "O que é um sistema operacional?", "O que é uma rede LAN?", "O que é um endereço IP?",
    "O que é um roteador?", "O que é DHCP?", "O que é um algoritmo?",
    "O que é uma variável?", "O que é uma função em Python?", "O que é um banco de dados?",
    "O que é SQL?", "O que é uma chave primária?", "O que é uma transação?",
    "O que é um sistema de arquivos?", "O que é um processo?", "O que é memória RAM?",
    "O que é um compilador?", "O que é uma linguagem de programação?", "O que é uma rede sem fio?",
    "O que é um protocolo de rede?", "O que é uma máscara de sub-rede?", "O que é um firewall?",
    "O que é criptografia?", "O que é autenticação?", "O que é uma cópia de segurança?",
    "O que é um teste unitário?",
    "O que é fotossíntese?", "O que é gravidade?", "O que é um ecossistema?",
    "O que é energia solar?", "O que é uma molécula?", "O que é um eclipse?",
    "O que é um vulcão?", "O que é pressão atmosférica?", "O que é evaporação?",
    "O que é um número primo?", "O que é uma fração?", "O que é geometria?",
    "O que é uma porcentagem?", "O que é uma metáfora?", "O que é um sinônimo?",
    "O que é uma democracia?", "O que é uma constituição?", "O que é uma cooperativa?",
    "O que é uma fonte renovável?", "O que é reciclagem?", "O que é um sensor?",
    "O que é um circuito elétrico?", "O que é uma planilha?", "O que é acessibilidade digital?",
    "O que é um arquivo CSV?",
]

def anon_bytes():
    return int(dict(line.split() for line in Path("/sys/fs/cgroup/memory.stat").read_text().splitlines())["anon"])


def wait_unload(root):
    deadline = time.monotonic() + 20
    while True:
        with urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as response:
            if not json.load(response)["models"]:
                return
        assert time.monotonic() < deadline, "Model still loaded after burst"
        root.update()
        time.sleep(0.1)


def main():
    budget = ResourceBudget.detect()
    assert budget.compact
    assert len(QUESTIONS) == 50 and len(set(QUESTIONS)) == 50
    root = create_desktop_root()
    confirmation = DesktopConfirmation()
    app = build_application(confirmation_handler=confirmation)
    try:
        app.initialize()
        window = DesktopWindow(root, app, confirmation, startup_voice=False)
        window.speech_enabled.set(False)
        if window._voice_active:
            window._toggle_listening()
        original_ask = window.session.ask
        observations = []
        active = 0
        peak_active = 0
        lock = threading.Lock()

        def observed_ask(message, **kwargs):
            nonlocal active, peak_active
            start = time.monotonic()
            with lock:
                active += 1
                peak_active = max(peak_active, active)
            try:
                reply = original_ask(message, **kwargs)
                end = time.monotonic()
                with lock:
                    observations.append((message, reply.outcome.success,
                                         bool(reply.text.strip()), start, end, reply.text))
                return reply
            finally:
                with lock:
                    active -= 1

        # This observer does not alter model payload, response, scheduling or history.
        window.session.ask = observed_ask
        wait_unload(root)
        baseline = anon_bytes()
        idle_samples = []
        submitted = {}
        ui_max = 0.0
        slowest_tick = {}
        total_start = time.monotonic()
        for offset in range(0, len(QUESTIONS), 5):
            burst = QUESTIONS[offset:offset+5]
            for question in burst:
                window.input.insert("1.0", question)
                submitted[question] = time.monotonic()
                window._send()
            assert len(window._pending_questions) == 4
            deadline = time.monotonic() + 120
            previous = time.monotonic()
            previous_cpu = time.thread_time()
            while window._busy or window._pending_questions:
                before_update = time.monotonic()
                root.update()
                now = time.monotonic()
                cpu_now = time.thread_time()
                if now - previous > ui_max:
                    ui_max = now - previous
                    slowest_tick = {
                        "burst": offset // 5 + 1,
                        "before_tk_ms": round(1000 * (before_update - previous), 3),
                        "tk_update_ms": round(1000 * (now - before_update), 3),
                        "ui_thread_cpu_ms": round(1000 * (cpu_now - previous_cpu), 3),
                    }
                previous_cpu = cpu_now
                previous = now
                assert now < deadline, "Burst deadline exceeded"
                time.sleep(0.01)
            with lock:
                assert len(observations) == offset + len(burst)
                assert active == 0
            assert len(window.session.history) <= window.session.MAX_TURNS
            wait_unload(root)
            idle_samples.append(anon_bytes())
        assert [item[0] for item in observations] == QUESTIONS
        assert all(success and nonempty for _, success, nonempty, _, _, _ in observations)
        assert peak_active == 1
        elapsed = [end-start for _, _, _, start, end, _ in observations]
        waits = [start-submitted[q] for q, _, _, start, _, _ in observations]
        # The 50 prompts differ; detect repeated boilerplate even when
        # non-adjacent, not merely empty replies. The small corpus is public.
        from nexus.desktop.conversation import _same_reply
        duplicates = [(q, other_q) for i, (q, _, _, _, _, answer) in enumerate(observations)
                      for other_q, _, _, _, _, other in observations[i+1:]
                      if _same_reply(answer, other)]
        def p95(values):
            return sorted(values)[math.ceil(len(values)*0.95)-1]
        report = {
            "benchmark": "prolonged_text_rc53", "profile": budget.mode,
            "duplicate_pairs": duplicates,
            "submitted": len(QUESTIONS), "completed": len(observations),
            "peak_active": peak_active, "service_median_s": round(statistics.median(elapsed), 3),
            "service_p95_s": round(p95(elapsed), 3),
            "queue_wait_p95_s": round(p95(waits), 3),
            "max_ui_tick_s": round(ui_max, 3), "idle_anon_baseline_bytes": baseline,
            "idle_anon_samples_bytes": idle_samples,
            "slowest_tick": slowest_tick,
            "peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            "total_elapsed_s": round(time.monotonic()-total_start, 3),
        }
        print(json.dumps(report), flush=True)
        assert not duplicates, duplicates
        assert ui_max < 0.10
        assert statistics.median(elapsed) <= 8.0
        assert p95(elapsed) <= 30.0
        # Conservative regression threshold; not proof of no leak. Compare idle
        # after every unload, using first completed burst as warm baseline.
        assert max(idle_samples[1:]) - idle_samples[0] <= 128*1024**2
        assert report["peak_bytes"] <= 4_000_000_000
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
