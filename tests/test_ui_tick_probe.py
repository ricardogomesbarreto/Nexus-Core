import unittest

from acceptance.ui_tick_probe import UiTickProbe


class UiTickProbeTests(unittest.TestCase):
    def setUp(self):
        self.wall = self.cpu = 0.0
        self.thread = 1
        self.probe = UiTickProbe(lambda: self.wall, lambda: self.cpu, lambda: self.thread)

    def test_attributes_only_the_worst_tick(self):
        self.wall = .006
        self.probe.on_gc("start", {"generation": 2})
        self.wall = .017
        self.probe.on_gc("stop", {"generation": 2})
        self.cpu = .019
        self.probe.sample(.021, .058)
        self.cpu = .031
        self.probe.sample(.074, .083)
        self.assertEqual(self.probe.report(), {"tick_ms": 58, "before_tk_ms": 21,
            "tk_update_ms": 37, "ui_thread_cpu_ms": 19, "ui_gc_wall_ms": 11, "send_gc_ms": 0})

    def test_ignores_worker_collection_and_resets_per_turn(self):
        self.thread = 2
        self.probe.on_gc("start", {"generation": 2})
        self.wall = .019
        self.probe.on_gc("stop", {"generation": 2})
        self.thread = 1
        self.probe.sample(.020, .025)
        self.assertEqual(self.probe.report()["ui_gc_wall_ms"], 0)
        self.probe.begin(.040)
        self.assertEqual(self.probe.report()["tick_ms"], 0)

    def test_send_gc_is_separate_but_send_time_stays_in_first_tick(self):
        self.probe.on_gc("start", {})
        self.wall = .012
        self.probe.on_gc("stop", {})
        self.probe.sent()
        self.wall = .014
        self.probe.on_gc("start", {})
        self.wall = .018
        self.probe.on_gc("stop", {})
        self.probe.sample(.013, .021)
        self.assertEqual(self.probe.report()["tick_ms"], 21)
        self.assertEqual(self.probe.report()["send_gc_ms"], 12)
        self.assertEqual(self.probe.report()["ui_gc_wall_ms"], 4)
        self.probe.begin(.040)
        self.assertEqual(self.probe.report()["send_gc_ms"], 0)
