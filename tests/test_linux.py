"""Linux-specific pieces: systemd timers, tar.gz update, browser lock, Ctrl+C in the terminal."""
import io
import os
import signal
import sys
import tarfile
from datetime import datetime

import pytest

import launcher
from modules import cli, updater
from modules.scheduler import SystemdTimerRegistrar
from tests.test_api import client  # noqa: F401


def test_systemd_timer_files_and_commands(tmp_path):
    calls = []
    reg = SystemdTimerRegistrar(unit_dir=str(tmp_path), run=lambda *a: calls.append(a))
    reg.register("azienda 1-abc", datetime(2027, 1, 27, 9, 30), "/opt/Invia Cedolini/InviaCedolini",
                 '--run-scheduled "/home/u/dati 100%" abc', "/opt/Invia Cedolini")
    unit = "inviacedolini-azienda_1-abc"
    service = (tmp_path / f"{unit}.service").read_text()
    timer = (tmp_path / f"{unit}.timer").read_text()
    assert 'ExecStart="/opt/Invia Cedolini/InviaCedolini" --run-scheduled "/home/u/dati 100%%" abc' in service
    assert "WorkingDirectory=/opt/Invia Cedolini\n" in service
    assert "OnCalendar=2027-01-27 09:30:00" in timer and "Persistent=true" in timer
    assert calls == [("daemon-reload",), ("enable", "--now", f"{unit}.timer")]

    calls.clear()
    reg.unregister("azienda 1-abc")
    assert list(tmp_path.iterdir()) == []
    assert calls == [("disable", "--now", f"{unit}.timer"), ("daemon-reload",)]


def test_systemd_timer_rejects_newlines(tmp_path):
    reg = SystemdTimerRegistrar(unit_dir=str(tmp_path), run=lambda *a: None)
    with pytest.raises(RuntimeError):
        reg.register("x", datetime(2027, 1, 1), "/bin/app", '--run-scheduled "/a\nExecStartPre=/bin/evil" x', "/")
    assert list(tmp_path.iterdir()) == []


def test_linux_update_asset_and_swap_script(tmp_path, monkeypatch):
    assert updater.asset_name("v3.0.0", installed=False, windows=False) == "InviaCedolini-v3.0.0-linux-x86_64.tar.gz"
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda args, **kw: started.append(args))
    archive = tmp_path / "InviaCedolini-v3.0.0-linux-x86_64.tar.gz"
    with tarfile.open(archive, "w:gz") as t:
        for name, data in (("InviaCedolini-v3.0.0/InviaCedolini", b"\x7fELF new"), ("InviaCedolini-v3.0.0/LICENSE", b"MIT")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    exe = tmp_path / "my app" / "InviaCedolini"
    updater.apply_update(str(archive), installed=False, exe_path=str(exe), pid=4242, windows=False)
    assert (tmp_path / "InviaCedolini.new").read_bytes() == b"\x7fELF new"
    script = (tmp_path / "aggiorna.sh").read_text()
    assert "kill -0 4242" in script and f"'{exe}'" in script
    assert script.index("mv -f") < script.index("nohup")
    assert started == [["/bin/sh", str(tmp_path / "aggiorna.sh")]]

    with tarfile.open(archive, "w:gz"):
        pass  # an archive without the binary
    with pytest.raises(RuntimeError):
        updater.apply_update(str(archive), installed=False, exe_path=str(exe), pid=4242, windows=False)


@pytest.mark.skipif(sys.platform == "win32", reason="Chromium lock symlink exists only on Linux")
def test_browser_lock_follows_chromium_pid(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    profile = launcher.edge_profile_dir()
    os.makedirs(profile)
    lock = os.path.join(profile, "SingletonLock")
    assert not launcher.edge_window_open()
    os.symlink(f"myhost-{os.getpid()}", lock)
    assert launcher.edge_window_open()
    os.remove(lock)
    os.symlink("myhost-999999999", lock)  # left over by a crashed browser
    assert not launcher.edge_window_open()


def test_first_ctrl_c_stops_after_current_email_second_exits(monkeypatch, capsys):
    monkeypatch.delenv(cli.STOP_ENV, raising=False)
    monkeypatch.setattr(cli, "_interrupted", cli.threading.Event())
    assert not cli._stop_requested()
    cli._on_sigint(signal.SIGINT, None)
    assert cli._stop_requested()
    assert "Ctrl+C" in capsys.readouterr().err
    with pytest.raises(KeyboardInterrupt):
        cli._on_sigint(signal.SIGINT, None)


def test_missing_password_store_gives_readable_error(client, monkeypatch):
    """Linux without gnome-keyring/KWallet: keyring raises NoKeyringError on every call."""
    import keyring.errors

    def no_keyring(*a):
        raise keyring.errors.NoKeyringError("No recommended backend")
    monkeypatch.setattr("keyring.get_password", no_keyring)
    monkeypatch.setattr("keyring.set_password", no_keyring)
    assert client.get("/api/settings").json()["has_password"] is False
    r = client.put("/api/settings", json={"sender_email": "ufficio@example.com", "password": "x"})
    assert r.status_code == 400 and "gnome-keyring" in r.json()["detail"]
