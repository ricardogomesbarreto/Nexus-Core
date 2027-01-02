#!/usr/bin/env bash
# Disposable venv only. Does not modify user configurations, services or database.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/previous" "$work/wheels"
# Fetch by exact SHA, not a mutable branch or tag.
git fetch --no-tags --depth=1 origin de1bb6488d1b9779e6427a699e4d4ce5f9dfec69
git archive de1bb6488d1b9779e6427a699e4d4ce5f9dfec69 | tar -xf - -C "$work/previous"
python -m pip install 'build==1.3.0'
python -m build --wheel --outdir "$work/wheels" "$work/previous"
python -m build --wheel --outdir "$work/wheels" .
old="$work/wheels/nexus_core-0.9.21rc42-py3-none-any.whl"
new="$work/wheels/nexus_core-0.9.21rc69-py3-none-any.whl"
test -s "$old" && test -s "$new"
python -m zipfile --test "$old"
python -m zipfile --test "$new"
sha256sum "$old" "$new"
python -m venv "$work/venv"
py="$work/venv/bin/python"
# Isolated imports: never accidentally import sources from the checkout.
cd "$work"
export XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data" XDG_STATE_HOME="$work/state"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"
printf 'preserve-rc69\n' > "$XDG_STATE_HOME/acceptance-marker"
check() {
  local expected="$1"
  "$py" -m pip check
  "$py" -I -c 'import importlib.metadata as m,sys; from importlib.resources import files; assert m.version("nexus-core")==sys.argv[1]; p=files("nexus").joinpath("assets","brand","nexus-core-app-icon.png"); assert p.is_file() and p.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))' "$expected"
  "$py" -I -m nexus.main --version | grep -F "$expected"
  test "$(cat "$XDG_STATE_HOME/acceptance-marker")" = preserve-rc69
}
"$py" -m pip install "$new"
check 0.9.21rc69
"$py" -m pip install --no-deps "$old"
check 0.9.21rc42
"$py" -m pip install --no-deps "$new"
check 0.9.21rc69
"$py" -I - <<'PY'
from nexus.desktop.chat_archive import ChatArchive
from nexus.desktop.preferences import DesktopPreferenceStore, DesktopPreferences
DesktopPreferenceStore().save(DesktopPreferences(remember_history=True))
store = ChatArchive()
store.set_limit(12)
store.append("teste local", "persistência")
PY
"$py" -m pip uninstall -y nexus-core
"$py" -I -c 'import importlib.util; assert importlib.util.find_spec("nexus") is None'
"$py" -m pip install --no-deps --no-index "$new"
check 0.9.21rc69
"$py" -I - <<'PY'
from nexus.desktop.chat_archive import ChatArchive
from nexus.desktop.preferences import DesktopPreferenceStore
assert DesktopPreferenceStore().load().remember_history
assert ChatArchive().retention() == (12, 1)
assert ChatArchive().load() == [("teste local", "persistência")]
PY
echo 'Distribution smoke: clean install, rollback, upgrade and wheel reinstall with local history passed.'
