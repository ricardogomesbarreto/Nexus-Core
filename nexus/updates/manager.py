"""User-scoped update state: no root and no update to running Python modules."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import venv

from .recovery import RecoveryError, VERSION as LOCAL_VERSION, maintenance_lock
from .verification import RuntimeVerificationError, verify_installed_runtime
from .releases import (
    ReleaseWheel, UpdateError, download_verified, latest_release, version_tuple, installed_version_key,
)


def managed_home() -> Path:
    # The standalone launcher anchors its verified home on every execution.
    # User session XDG_DATA_HOME may change after installation; never select
    # a different managed installation because of that environment drift.
    if os.environ.get("NEXUS_RUNNING_MANAGED") == "1":
        pinned = os.environ.get("NEXUS_MANAGED_HOME")
        if pinned:
            folder = Path(pinned)
            if not folder.is_absolute() or folder.is_symlink():
                raise UpdateError("Instalação gerenciada sem diretório confiável.")
            return folder
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base).expanduser() if base and Path(base).is_absolute() else Path.home() / ".local/share"
    return root / "nexus-core" / "managed"


def _private_directory(path: Path) -> Path:
    # Do not follow an existing symlink supplied via XDG or inside app state.
    if path.is_symlink():
        raise UpdateError("Diretório gerenciado não pode ser link simbólico.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.is_dir():
        raise UpdateError("Diretório gerenciado inválido.")
    path.chmod(0o700)
    return path


def autoupdate_enabled(home: Path | None = None) -> bool:
    home = home if home is not None else managed_home()
    config = home / "auto-update.enabled"
    if config.is_symlink():
        return False
    try:
        return config.is_file() and config.read_text(encoding="ascii").strip() == "1"
    except (OSError, UnicodeError):
        return False


def set_autoupdate(enabled: bool, home: Path | None = None) -> None:
    home = _private_directory(home if home is not None else managed_home())
    path = home / "auto-update.enabled"
    if path.is_symlink():
        raise UpdateError("Arquivo de preferência inválido.")
    temporary = home / ".auto-update-tmp"
    if temporary.exists() or temporary.is_symlink():
        raise UpdateError("Preferências de atualização ocupadas.")
    try:
        with temporary.open("x", encoding="ascii") as handle:
            os.chmod(temporary, 0o600)
            handle.write("1\n" if enabled else "0\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _metadata_file(home: Path) -> Path:
    return home / "staged-release.json"


def _wheel_path(home: Path, release: ReleaseWheel) -> Path:
    return home / "downloads" / release.filename


def _verify_wheel(path: Path, release: ReleaseWheel) -> bool:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != release.size:
        return False
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest() == release.sha256


def pending_release(home: Path) -> ReleaseWheel | None:
    marker = _metadata_file(home)
    if marker.is_symlink() or not marker.is_file():
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        if type(data) is not dict or set(data) != {
            "version", "filename", "url", "sha256", "size",
        }:
            return None
        release = ReleaseWheel(**data)
        # Validate every field again: the local state is not trusted.
        if type(release.size) is not int or not 0 < release.size <= 25 * 1024 * 1024:
            return None
        if (release.filename != f"nexus_core-{release.version}-py3-none-any.whl"
                or not re.fullmatch("[a-f0-9]{64}", release.sha256)
                or release.url != (
                    "https://github.com/ricardogomesbarreto/Nexus-Core/"
                    f"releases/download/v{release.version}/{release.filename}"
                )):
            return None
        version_tuple(release.version)
        if _verify_wheel(_wheel_path(home, release), release):
            return release
    except (OSError, ValueError, TypeError, UnicodeError):
        pass
    return None


def stage_latest(current_version: str, home: Path | None = None) -> ReleaseWheel | None:
    """Network-only fetch; no installation or process restart."""
    home = home if home is not None else managed_home()
    if not autoupdate_enabled(home):
        return None
    release = latest_release(current_version)
    if release is None:
        return None
    try:
        with maintenance_lock(home):
            # A concurrent explicit rollback may disable auto-updates while
            # this client was checking the network. Never re-enable or stage.
            if not autoupdate_enabled(home):
                return None
            return _stage_latest_locked(home, release)
    except RecoveryError as exc:
        raise UpdateError("Instalação ocupada; atualização adiada.") from exc


def _stage_latest_locked(home: Path, release: ReleaseWheel) -> ReleaseWheel:
    _private_directory(home)
    downloads = _private_directory(home / "downloads")
    target = _wheel_path(home, release)
    if not _verify_wheel(target, release):
        download_verified(release, downloads)
    payload = {
        "version": release.version,
        "filename": release.filename,
        "url": release.url,
        "sha256": release.sha256,
        "size": release.size,
    }
    marker = _metadata_file(home)
    if marker.is_symlink():
        raise UpdateError("Marcador de atualização inválido.")
    fd, name = tempfile.mkstemp(prefix=".release-", dir=home)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(payload, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, marker)
    finally:
        Path(name).unlink(missing_ok=True)
    return release


def _checked_current(home: Path) -> Path:
    marker = _activation_intent_file(home)
    if marker.is_symlink() or marker.exists():
        raise UpdateError("Ativação anterior requer reparo offline.")
    target = home / "current"
    versions = home / "versions"
    if not target.is_symlink() or versions.is_symlink() or not versions.is_dir():
        raise UpdateError("Instalação gerenciada não encontrada.")
    current = target.resolve(strict=True)
    if current.parent != versions.resolve(strict=True):
        raise UpdateError("O link atual aponta para fora da instalação.")
    if LOCAL_VERSION.fullmatch(current.name) is None:
        raise UpdateError("Versão instalada inválida.")
    if not (current / "bin/python").is_file():
        raise UpdateError("Executável da instalação não encontrado.")
    return current


def _activation_intent_file(home: Path) -> Path:
    return home / ".activation-intent.json"


def _write_activation_intent(home: Path, *, before: Path, after: Path,
                             previous_before: Path | None) -> None:
    """Record enough local state to repair an interrupted two-link switch."""
    marker = _activation_intent_file(home)
    if marker.exists() or marker.is_symlink():
        raise UpdateError("Ativação anterior exige inspeção e reparo offline.")
    payload = {
        "schema": "nexus.activation-intent.v1",
        "from": before.name,
        "to": after.name,
        "previous_before": previous_before.name if previous_before else None,
    }
    fd, tmp = tempfile.mkstemp(prefix=".activation-new-", dir=home)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(payload, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        # Under the v0.8.6 maintenance lock; never clobber a marker.
        if marker.exists() or marker.is_symlink():
            raise UpdateError("Ativação anterior exige reparo.")
        os.replace(tmp, marker)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _previous_target(home: Path, versions: Path) -> Path | None:
    slot = home / "previous"
    if not slot.is_symlink():
        if slot.exists():
            raise UpdateError("Link da versão anterior inválido.")
        return None
    try:
        target = slot.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise UpdateError("Versão anterior não pode ser verificada.") from exc
    if (target.parent != versions.resolve(strict=True)
            or LOCAL_VERSION.fullmatch(target.name) is None):
        raise UpdateError("Versão anterior aponta fora da instalação.")
    return target


def _switch_current(home: Path, version_dir: Path) -> None:
    """Journal the two symlink swaps for explicit offline crash repair.

    The caller holds the installation's exclusive v0.8.6 maintenance lock.
    This does not make two filesystem operations one atomic transaction.
    """
    current = home / "current"
    versions = home / "versions"
    marker = _activation_intent_file(home)
    if marker.exists() or marker.is_symlink():
        raise UpdateError("Ativação interrompida; execute reparo offline.")
    if (version_dir.parent.resolve() != versions.resolve()
            or LOCAL_VERSION.fullmatch(version_dir.name) is None):
        raise UpdateError("Caminho de versão inesperado.")
    temp = home / ".current-next"
    new_previous = home / ".previous-next"
    if (temp.exists() or temp.is_symlink()
            or new_previous.exists() or new_previous.is_symlink()):
        raise UpdateError("Atualização simultânea não permitida.")
    if current.exists() or current.is_symlink():
        before = _checked_current(home)
        old_previous = _previous_target(home, versions)
        # All checks and the durable intent precede any mutation of links.
        _write_activation_intent(home, before=before, after=version_dir,
                                 previous_before=old_previous)
        try:
            new_previous.symlink_to(before)
            os.replace(new_previous, home / "previous")
        finally:
            new_previous.unlink(missing_ok=True)
    try:
        temp.symlink_to(version_dir)
        os.replace(temp, current)
    finally:
        temp.unlink(missing_ok=True)
    # If this removal fails, keep the journal to force explicit inspection.
    # Never erase it on a partial activation or crash.
    if marker.is_file() and not marker.is_symlink():
        marker.unlink()


def install_staged(home: Path | None = None, *, current_version: str) -> str | None:
    """Apply an already verified wheel in a fresh venv, never inside the app.

    Only the managed external launcher should call this before starting Nexus.
    On failure the current installation remains selected.
    """
    home = home if home is not None else managed_home()
    if not autoupdate_enabled(home):
        return None
    try:
        with maintenance_lock(home):
            return _install_staged_locked(home, current_version=current_version)
    except RecoveryError as exc:
        raise UpdateError("Outra operação gerenciada em andamento.") from exc


def _install_staged_locked(home: Path, *, current_version: str) -> str | None:
    # Always re-evaluate authorization after acquiring the exclusive lock.
    if not autoupdate_enabled(home):
        return None
    release = pending_release(home)
    if release is None or (*version_tuple(release.version), 1) <= installed_version_key(current_version):
        return None
    previous = _checked_current(home)
    versions = _private_directory(home / "versions")
    target = versions / ("v" + release.version)
    if target.exists() or target.is_symlink():
        # Reuse of a directory after a failed install could be compromised.
        raise UpdateError("A versão de destino já existe: instalação requer revisão.")
    try:
        venv.create(target, with_pip=True, symlinks=False)
        # The standalone launcher rejects public version directories.
        target.chmod(0o700)
        python = target / "bin" / "python"
        wheel = _wheel_path(home, release)
        if not _verify_wheel(wheel, release):
            raise UpdateError("Wheel de atualização foi alterado.")
        subprocess.run(
            [str(python), "-m", "pip", "install", "--disable-pip-version-check",
             "--no-input", "--retries", "1", "--timeout", "15",
             str(wheel) + "[voice,vision,maps]"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=300, check=True,
        )
        # A user who installed Piper should retain the neural voice after updates.
        if (previous / "bin" / "piper").is_file():
            subprocess.run(
                [str(python), "-m", "pip", "install", "--disable-pip-version-check",
                 "--no-input", "--retries", "1", "--timeout", "15", "piper-tts>=1.3,<2"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=300, check=True,
            )
        # Smoke-check the new venv while the prior version is still selected.
        verify_installed_runtime(python, release.version)
        _switch_current(home, target)
        # The active selection has ALREADY changed. A failure to remove a
        # stale marker must never trigger deletion of the running version.
        try:
            _metadata_file(home).unlink(missing_ok=True)
        except OSError:
            pass
        return release.version
    except (OSError, subprocess.SubprocessError, UpdateError, RuntimeVerificationError, UnicodeError) as exc:
        # Clean up only an unselected new venv. Never delete whichever
        # version the active symlink now points to.
        import shutil
        current = home / "current"
        try:
            selected = current.resolve(strict=True) if current.is_symlink() else None
        except (OSError, RuntimeError):
            selected = None
        if target.is_dir() and not target.is_symlink() and selected != target:
            shutil.rmtree(target, ignore_errors=True)
        raise UpdateError("Atualização falhou; instalação selecionada preservada.") from exc


def current_python(home: Path | None = None) -> Path:
    home = home if home is not None else managed_home()
    return _checked_current(home) / "bin/python"
