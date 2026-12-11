import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location(
    "stage_memory_rc49", Path(__file__).parent / "acceptance" / "stage_memory_rc49.py")
meter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(meter)


def test_cgroup_sampling(tmp_path):
    (tmp_path / "memory.stat").write_text("\n".join(
        f"{name} {i+1}" for i, name in enumerate(meter.FIELDS)))
    (tmp_path / "memory.current").write_text("4096")
    snapshot = meter.sample(tmp_path)
    assert snapshot["anon"] == 1 and snapshot["file"] == 2
    assert snapshot["current"] == 4096


def test_missing_or_negative_counters_fail(tmp_path):
    (tmp_path / "memory.stat").write_text("anon 1")
    (tmp_path / "memory.current").write_text("4096")
    with pytest.raises(KeyError):
        meter.sample(tmp_path)
    (tmp_path / "memory.stat").write_text("\n".join(
        f"{name} -1" for name in meter.FIELDS))
    with pytest.raises(ValueError):
        meter.sample(tmp_path)
