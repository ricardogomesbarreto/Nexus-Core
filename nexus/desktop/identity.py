"""Explicit XDG launcher registration; no automatic desktop writes at startup."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

APP_NAME = "NEXUS CORE"
WINDOW_CLASS = "Nexus core"  # Tk canonicalizes the class; match actual WM_CLASS.
MARKER = "X-Nexus-Core-Managed=true"
APP_ICON = Path(__file__).resolve().parents[1] / "assets/brand/nexus-core-app-icon.png"


def _safe_path(path):
    value = str(path)
    if not Path(value).is_absolute() or any(c in value for c in '\r\n\t"\\$`%'):
        raise ValueError("Caminho de atalho inválido.")
    return value


def desktop_entry(executable, *, managed=False, icon=None):
    command = '"' + _safe_path(executable) + '"'
    command += " --desktop" if managed else " -I -m nexus.desktop.identity --launch"
    icon = _safe_path(icon) if icon is not None else "applications-utilities"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Assistente pessoal local\n"
        f"Exec={command}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
        f"StartupWMClass={WINDOW_CLASS}\n"
        f"{MARKER}\n"
    )


def install_desktop_entry(*, executable=None, data_home=None):
    """Register only on explicit request; refuse to overwrite unrelated entries."""
    managed = executable is not None
    executable = Path(executable if managed else sys.executable)
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("Executável do NEXUS CORE indisponível.")
    base = Path(data_home or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not base.is_absolute():
        raise ValueError("XDG_DATA_HOME deve ser absoluto.")
    directory = base / "applications"
    if directory.is_symlink():
        raise RuntimeError("Diretório de atalhos não pode ser link simbólico.")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "nexus-core.desktop"
    if destination.is_symlink():
        raise RuntimeError("Atalho não pode ser link simbólico.")
    if destination.exists():
        if not destination.is_file() or destination.stat().st_size > 16384:
            raise RuntimeError("Atalho existente não reconhecido.")
        if MARKER not in destination.read_text(encoding="utf-8").splitlines():
            raise RuntimeError("Atalho existente não pertence ao instalador; preserve-o antes de registrar.")
    # Keep the icon in the XDG data directory so a source checkout can be removed.
    icon = directory / "nexus-core-app-icon.png"
    if not APP_ICON.is_file():
        raise RuntimeError("Ícone oficial ausente no pacote.")
    if icon.is_symlink() or (icon.exists() and not icon.is_file()):
        raise RuntimeError("Ícone existente inseguro.")
    _atomic_write(icon, APP_ICON.read_bytes())
    _atomic_write(destination, desktop_entry(executable, managed=managed, icon=icon).encode("utf-8"))
    return destination


def _atomic_write(destination, content):
    fd, name = tempfile.mkstemp(prefix=".nexus-desktop-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
        os.replace(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)


def launch_candidate():
    from nexus.updates.managed_entrypoint import load_local_database_config
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    config = load_local_database_config(base / "nexus-core/credentials.json")
    if not config:
        raise RuntimeError("Credenciais locais não encontradas.")
    for key, value in config.items():
        os.environ.setdefault("NEXUS_" + key.upper(), value)
    os.execv(sys.executable, [sys.executable, "-I", "-m", "nexus.main", "--desktop"])


def main():
    parser = argparse.ArgumentParser(description="Identidade gráfica NEXUS CORE")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--install", action="store_true", help="Registrar o atalho do Python atual.")
    group.add_argument("--launch", action="store_true", help="Abrir a candidata com credenciais locais.")
    args = parser.parse_args()
    try:
        if args.install:
            print(install_desktop_entry())
        else:
            launch_candidate()
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"NEXUS CORE: {exc}\n")


if __name__ == "__main__":
    main()
