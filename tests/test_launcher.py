import types

import launcher


def test_exit_waits_for_window_close_and_running_send(monkeypatch):
    # window appears, stays open one check, then closes while a send runs for 2 more checks
    window = iter([True, True, False, False, False])
    busy = iter([True, True, False])
    monkeypatch.setattr(launcher, "edge_window_open", lambda: next(window))
    monkeypatch.setattr(launcher.time, "sleep", lambda s: None)
    server = types.SimpleNamespace(should_exit=False)
    launcher.exit_when_closed(server, lambda: next(busy))
    assert server.should_exit
    assert next(busy, "done") == "done"  # did not stop before the send finished


def test_no_edge_window_keeps_server_running(monkeypatch):
    monkeypatch.setattr(launcher, "edge_window_open", lambda: False)
    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(launcher.time, "time", lambda: next(clock))
    monkeypatch.setattr(launcher.time, "sleep", lambda s: None)
    server = types.SimpleNamespace(should_exit=False)
    launcher.exit_when_closed(server, lambda: False)
    assert not server.should_exit
