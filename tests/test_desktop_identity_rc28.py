from pathlib import Path
import sys
import pytest

from nexus.desktop.identity import APP_ICON, desktop_entry, install_desktop_entry


def test_entry_matches_real_tk_class_and_display_name(tmp_path):
    path = install_desktop_entry(data_home=tmp_path)
    content = path.read_text()
    assert "Name=NEXUS CORE\n" in content
    icon = path.parent / "nexus-core-app-icon.png"
    assert f"Icon={icon}\n" in content
    assert icon.read_bytes() == APP_ICON.read_bytes()
    import hashlib
    assert hashlib.sha256(icon.read_bytes()).hexdigest() == "fe432fd655ee3c9cce93489f567a2d38baba419ab7964faacb656e81343948cd"
    assert "StartupWMClass=Nexus core\n" in content
    assert f'Exec="{sys.executable}" -I -m nexus.desktop.identity --launch\n' in content
    assert install_desktop_entry(data_home=tmp_path) == path
    assert " --desktop\n" in desktop_entry(Path(sys.executable), managed=True)


def test_entry_preserves_unrelated_launcher(tmp_path):
    directory = tmp_path / "applications"
    directory.mkdir()
    path = directory / "nexus-core.desktop"
    path.write_text("[Desktop Entry]\nName=Other\n")
    with pytest.raises(RuntimeError, match="não pertence"):
        install_desktop_entry(data_home=tmp_path)
    assert path.read_text() == "[Desktop Entry]\nName=Other\n"


def test_entry_refuses_symlinks_and_unsafe_exec(tmp_path):
    directory = tmp_path / "applications"
    directory.mkdir()
    (directory / "nexus-core.desktop").symlink_to(tmp_path / "outside")
    with pytest.raises(RuntimeError, match="simbólico"):
        install_desktop_entry(data_home=tmp_path)
    with pytest.raises(ValueError):
        desktop_entry("/tmp/unsafe\npath")
