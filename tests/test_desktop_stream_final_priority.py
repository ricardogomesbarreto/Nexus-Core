from queue import Queue
from types import SimpleNamespace
from unittest import TestCase

from nexus.desktop.window import DesktopWindow


class StreamFinalPriorityTests(TestCase):
    def setUp(self):
        self.displayed = []
        self.window = SimpleNamespace(
            _replies=Queue(), _stream_text=Queue(), _show_partial=self.displayed.append,
        )

    def test_final_takes_priority_over_buffered_preview(self):
        self.window._replies.put("final")
        self.window._stream_text.put("preview")
        DesktopWindow._render_stream_preview(self.window)
        self.assertEqual(self.displayed, [])
        self.assertEqual(self.window._replies.get_nowait(), "final")
        self.assertEqual(self.window._stream_text.get_nowait(), "preview")

    def test_preview_remains_live_and_bounded_without_a_final(self):
        self.window._stream_text.put("first")
        self.window._stream_text.put("second")
        DesktopWindow._render_stream_preview(self.window)
        self.assertEqual(self.displayed, ["first"])
        DesktopWindow._render_stream_preview(self.window)
        DesktopWindow._render_stream_preview(self.window)
        self.assertEqual(self.displayed, ["first", "second"])
