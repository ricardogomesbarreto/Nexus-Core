"""Read-only storage inventory. Never remove a directory or follow a version symlink."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from nexus.updates.manager import managed_home

VERSION = re.compile(r"v\d+\.\d+\.\d+(?:rc\d+|\.dev\d+)?\Z")


def disk_bytes(path: Path) -> int | None:
    try:
        result = subprocess.run(["du", "-s", "-B1", "--", str(path)],
                                capture_output=True, text=True, timeout=20, check=True)
        return int(result.stdout.split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def version_inventory(home: Path, *, measure=disk_bytes) -> dict:
    versions = home / "versions"
    protected = set()
    blockers = []
    if home.is_symlink() or versions.is_symlink() or not versions.is_dir():
        return {"versions": [], "blockers": ["Diretório de versões ausente ou inválido."],
                "candidate_bytes": 0}
    for name in ("current", "previous"):
        link = home / name
        try:
            if not link.is_symlink():
                raise ValueError()
            target = link.resolve(strict=True)
            if target.parent != versions.resolve() or not VERSION.fullmatch(target.name):
                raise ValueError()
            protected.add(target)
        except (OSError, RuntimeError, ValueError):
            blockers.append("Referência " + name + " ausente ou inválida.")
    # In-use environments and interrupted activation cannot be assumed safe.
    try:
        executable = Path(sys.prefix).resolve()
        if executable.parent == versions.resolve():
            protected.add(executable)
        if any(p.name.startswith(".") and p.name != ".maintenance.lock"
               for p in home.iterdir()):
            blockers.append("Metadados de manutenção presentes; revise antes de limpar.")
    except OSError:
        blockers.append("Não foi possível inspecionar metadados.")
    entries = []
    for entry in sorted(versions.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or not VERSION.fullmatch(entry.name):
            continue
        locked = entry.resolve() in protected
        entries.append({"version": entry.name, "bytes": measure(entry),
                        "status": "protected" if locked else
                        "review_only" if blockers else "candidate_for_review"})
    return {"versions": entries, "blockers": blockers,
            "candidate_bytes": sum(e["bytes"] or 0 for e in entries
                                   if e["status"] == "candidate_for_review")}


def storage_report() -> dict:
    home = Path.home()
    managed = managed_home()
    roots = [managed.parent, home / "Projetos" / "Nexus-Core",
             home / ".ollama", Path("/usr/share/ollama/.ollama"),
             Path("/usr/local/lib/ollama"), Path("/usr/lib/ollama"),
             Path("/var/lib/ollama"), Path("/var/lib/postgresql")]
    roots.extend((home / "Projetos").glob("Nexus-Core-rc*"))
    items = []
    seen = set()
    for root in roots:
        if root.is_symlink() or not root.is_dir():
            continue
        resolved = root.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        items.append({"path": str(root), "bytes": disk_bytes(root)})
    return {"schema": "nexus.storage.v1", "locations": items,
            "managed": version_inventory(managed),
            "home_free_bytes": shutil.disk_usage(home).free,
            "deleted": False,
            "notice": "Medições parciais: sem sudo, caminhos inacessíveis retornam null; "
                      "não some entradas compartilhadas ou sobrepostas. Candidatos não são autorização de remoção."}


if __name__ == "__main__":
    print(json.dumps(storage_report(), ensure_ascii=False))
