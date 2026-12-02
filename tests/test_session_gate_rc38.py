import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "session_gate", Path(__file__).parent / "acceptance" / "session_gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

EVENTS = "low 0\nhigh 0\noom 0\noom_kill 0\n"
PEAK = "4000000000"


def records():
    return "\n".join(f"{name}\t0" for name in gate.STAGES)


def test_every_stage_and_full_peak_are_required():
    result = gate.evaluate(records(), EVENTS, PEAK)
    assert result["passed"] and len(result["stage_exit_codes"]) == 13


@pytest.mark.parametrize("stage", gate.STAGES)
def test_any_stage_failure_blocks_session(stage):
    result = gate.evaluate(records().replace(f"{stage}\t0", f"{stage}\t1"), EVENTS, PEAK)
    assert not result["passed"] and f"failed:{stage}" in result["failed_checks"]


@pytest.mark.parametrize("bad", ["", "writing\t0", "unknown\t0", "writing\t-1", "writing\t256"])
def test_missing_duplicate_or_invalid_stage_rejects(bad):
    report = "" if not bad else records() + "\n" + bad
    assert not gate.evaluate(report, EVENTS, PEAK)["passed"]


@pytest.mark.parametrize("events", ["oom 1\noom_kill 0", "oom 0\noom_kill 1",
                                  "oom 0", "oom 0\noom 0\noom_kill 0", "oom x\noom_kill 0"])
def test_invalid_or_nonzero_oom_rejects(events):
    assert not gate.evaluate(records(), events, PEAK)["passed"]


@pytest.mark.parametrize("peak", ["4000000001", "0", "", "-1", "NaN"])
def test_invalid_or_excess_full_peak_rejects(peak):
    assert not gate.evaluate(records(), EVENTS, peak)["passed"]


def test_skipped_after_oom_is_not_success():
    result = gate.evaluate(records().replace("mixed\t0", "mixed\t125"), "oom 1\noom_kill 0", PEAK)
    assert not result["passed"] and "failed:mixed" in result["failed_checks"]
    assert "oom" in result["failed_checks"]
