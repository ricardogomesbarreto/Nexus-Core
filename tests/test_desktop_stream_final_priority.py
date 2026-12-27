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


class FinalSuffixTests(TestCase):
    def setUp(self):
        from unittest.mock import Mock
        w = self.window = DesktopWindow.__new__(DesktopWindow)
        w._busy = True
        w._closing = w._cancel_requested = False
        w._stream_start = "preview_start"
        w._displayed_preview = "Olá"
        w.transcript = Mock()
        w.transcript.compare.return_value = True
        w.transcript.count.return_value = (32,)

    def test_only_suffix_is_written(self):
        w = self.window
        self.assertTrue(w._commit_preview("Olá, Ricardo!"))
        w.transcript.insert.assert_called_once_with("preview_end-2c", ", Ricardo!", "message-assistant")
        w.transcript.delete.assert_not_called()
        self.assertIsNone(w._stream_start)

    def test_changed_or_interleaved_preview_is_not_extended(self):
        w = self.window
        self.assertFalse(w._commit_preview("Outro texto"))
        w.transcript.compare.return_value = False
        self.assertFalse(w._commit_preview("Olá!"))
        w.transcript.insert.assert_not_called()

    def test_cancelled_suffix_is_not_inserted(self):
        w = self.window
        w._cancel_requested = True
        self.assertFalse(w._commit_preview("Olá!"))
        w.transcript.insert.assert_not_called()

    def test_overflow_leaves_marks_for_normal_redraw(self):
        w = self.window
        w.transcript.count.return_value = (w.MAX_VISIBLE_TRANSCRIPT_CHARS + 1,)
        self.assertFalse(w._commit_preview("Olá!"))
        w.transcript.mark_unset.assert_not_called()
        self.assertEqual(w._stream_start, "preview_start")
