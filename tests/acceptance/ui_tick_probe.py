"""Diagnostic timing for the disposable desktop acceptance test only."""
from threading import get_ident
from time import monotonic, thread_time


class UiTickProbe:
    def __init__(self, clock=monotonic, cpu_clock=thread_time, identity=get_ident):
        self.clock = clock
        self.cpu_clock = cpu_clock
        self.identity = identity
        self.ui_thread = identity()
        self.gc_since_sample = 0.0
        self.gc_start = None
        self.begin(clock())

    def begin(self, started):
        self.gc_start = None
        self.send_gc = 0.0
        self.last = started
        self.last_cpu = self.cpu_clock()
        self.gc_since_sample = 0.0
        self.peak = (0.0, 0.0, 0.0, 0.0, 0.0)

    def on_gc(self, phase, info):
        if self.identity() != self.ui_thread:
            return
        if phase == "start":
            self.gc_start = self.clock()
        elif phase == "stop" and self.gc_start is not None:
            self.gc_since_sample += self.clock() - self.gc_start
            self.gc_start = None

    def sent(self):
        """Record the synchronous send separately without resetting the tick clock."""
        self.send_gc = self.gc_since_sample
        self.gc_since_sample = 0.0

    def sample(self, update_start, now):
        cpu_now = self.cpu_clock()
        elapsed = now - self.last
        if elapsed > self.peak[0]:
            self.peak = (elapsed, update_start - self.last, now - update_start,
                         cpu_now - self.last_cpu, self.gc_since_sample)
        self.last = now
        self.last_cpu = cpu_now
        self.gc_since_sample = 0.0

    def report(self):
        keys = ("tick_ms", "before_tk_ms", "tk_update_ms", "ui_thread_cpu_ms", "ui_gc_wall_ms")
        metrics = {key: round(value * 1000, 3) for key, value in zip(keys, self.peak)}
        metrics["send_gc_ms"] = round(self.send_gc * 1000, 3)
        return metrics
