from unittest.mock import Mock

from nexus.desktop import window


def test_collect_widgets_once_after_destruction(monkeypatch):
    desktop = window.DesktopWindow.__new__(window.DesktopWindow)
    desktop._workers = []
    scans = []
    monkeypatch.setattr(window, "Thread", Mock())
    monkeypatch.setattr(window, "gc", Mock(collect=lambda gen=2: scans.append(gen)))
    for _ in range(3):
        desktop._start_worker(lambda: None)
    desktop._mark_widget_cleanup(None)
    desktop._mark_widget_cleanup(None)
    desktop._start_worker(lambda: None)
    desktop._start_worker(lambda: None)
    assert scans == [2, 0, 0, 2, 0]


def test_destruction_during_collection_is_preserved(monkeypatch):
    desktop = window.DesktopWindow.__new__(window.DesktopWindow)
    desktop._workers = []
    monkeypatch.setattr(window, "Thread", Mock())
    monkeypatch.setattr(window, "gc", Mock(collect=lambda: desktop._mark_widget_cleanup(None)))
    desktop._start_worker(lambda: None)
    assert desktop._widget_cleanup_pending
