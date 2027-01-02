import subprocess
from unittest.mock import Mock

import pytest

from nexus.config.settings import settings
from nexus.platforms import session_services as services
from scripts import install_linux


def slot(home, name):
    target = home / "versions" / name
    target.mkdir(mode=0o700, parents=True)
    (target / "bin").mkdir()
    (target / "bin/python").write_bytes(b"original")
    return target


def test_same_version_verifies_without_mutating_active_or_previous(tmp_path, monkeypatch):
    active = slot(tmp_path, "v" + settings.version)
    prior = slot(tmp_path, "v0.9.21rc68")
    (tmp_path / "current").symlink_to(active)
    (tmp_path / "previous").symlink_to(prior)
    verify = Mock()
    monkeypatch.setattr(install_linux, "_verify_candidate", verify)
    monkeypatch.setattr(install_linux, "_run", lambda *a, **kw: pytest.fail("unexpected pip"))
    install_linux._install_managed_python_locked(tmp_path)
    verify.assert_called_once_with(active / "bin/python", tmp_path, settings.version)
    assert (tmp_path / "previous").resolve() == prior
    assert (tmp_path / "current").resolve() == active


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt, RuntimeError])
def test_interrupted_candidate_leaves_previous_executable(tmp_path, monkeypatch, failure):
    prior = slot(tmp_path, "v0.9.21rc68")
    (tmp_path / "current").symlink_to(prior)

    def interrupt(target, **kw):
        (target / "partial").touch()
        raise failure()

    monkeypatch.setattr(install_linux.venv, "create", interrupt)
    with pytest.raises(failure):
        install_linux._install_managed_python_locked(tmp_path)
    assert not (tmp_path / "versions" / ("v" + settings.version)).exists()
    assert (tmp_path / "current/bin/python").read_bytes() == b"original"


@pytest.mark.parametrize("status,identity,retained", [
    (0, "a" * 32, True), (0, "b" * 32, False), (3, "", False), (1, "", True),
])
def test_confirm_service_stop(tmp_path, monkeypatch, status, identity, retained):
    record = tmp_path / "started-services"
    line = "user\tnexus-core-ollama.service\t" + "a" * 32 + "\n"
    record.write_text(line)
    record.chmod(0o600)
    monkeypatch.setattr(services, "_record_path", lambda: record)
    monkeypatch.setattr(services, "_invocation", Mock(side_effect=["a" * 32, identity]))
    monkeypatch.setattr(services, "_systemctl", Mock(side_effect=[
        subprocess.CompletedProcess([], code) for code in (0, status)]))
    stop = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(services.subprocess, "run", stop)
    assert services.stop_owned_services(lease_held=True) is not retained
    assert stop.call_count == 1
    assert record.exists() == retained
    if retained:
        assert record.read_text() == line
