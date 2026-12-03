#!/usr/bin/env bash
# Disposable venv only. Does not modify user configurations, services or database.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/previous" "$work/wheels"
# Fetch by exact SHA, not a mutable branch or tag.
git fetch --no-tags --depth=1 origin 6bd6702aa60e06fe1f31c615af0121239809e968
git archive 6bd6702aa60e06fe1f31c615af0121239809e968 | tar -xf - -C "$work/previous"
python -m pip install 'build==1.3.0'
python -m build --wheel --outdir "$work/wheels" "$work/previous"
python -m build --wheel --outdir "$work/wheels" .
old="$work/wheels/nexus_core-0.9.21rc41-py3-none-any.whl"
new="$work/wheels/nexus_core-0.9.21rc42-py3-none-any.whl"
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
printf 'preserve-rc42\n' > "$XDG_STATE_HOME/acceptance-marker"
check() {
  local expected="$1"
  "$py" -m pip check
  "$py" -I -c 'import importlib.metadata as m,sys; from importlib.resources import files; assert m.version("nexus-core")==sys.argv[1]; p=files("nexus").joinpath("assets","brand","nexus-core-app-icon.png"); assert p.is_file() and p.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))' "$expected"
  "$py" -I -m nexus.main --version | grep -F "$expected"
  test "$(cat "$XDG_STATE_HOME/acceptance-marker")" = preserve-rc42
}
"$py" -m pip install "$new"
check 0.9.21rc42
"$py" -m pip install --no-deps "$old"
check 0.9.21rc41
"$py" -m pip install --no-deps "$new"
check 0.9.21rc42
echo 'Distribution smoke: clean install, rollback and upgrade passed; database migration and physical device acceptance are separate.'
