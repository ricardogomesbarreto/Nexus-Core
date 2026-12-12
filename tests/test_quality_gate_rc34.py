import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location(
    "quality_gate", Path(__file__).parent / "acceptance" / "quality_gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def valid():
    return {"benchmark": "desktop_text", "completed": 16, "cancelled": 4,
            "first_median_s": 3.0, "total_median_s": 8.0,
            "max_ui_tick_s": 0.05, "cgroup_peak_bytes": 4_000_000_000}


def test_exact_limits_pass():
    assert gate.evaluate(valid()) == []


@pytest.mark.parametrize("key,value", [
    ("first_median_s", 3.001), ("total_median_s", 8.001),
    ("max_ui_tick_s", 0.0501), ("cgroup_peak_bytes", 4_000_000_001),
    ("completed", 15), ("cancelled", 3), ("completed", True),
    ("first_median_s", float("nan")), ("total_median_s", -1),
    ("max_ui_tick_s", None), ("first_median_s", True),
])
def test_invalid_metrics_reject(key, value):
    report = valid()
    report[key] = value
    assert key in gate.evaluate(report)


def test_missing_and_duplicate_reports_reject():
    import json
    for lines in ([], ["unrelated"], [json.dumps(valid())] * 2):
        with pytest.raises(ValueError):
            gate.parse_report(lines)
    assert gate.parse_report(["noise", json.dumps(valid())]) == valid()


def test_rc31_real_metrics_cannot_pass():
    report = valid()
    report.update(first_median_s=6.821, total_median_s=10.469,
                  max_ui_tick_s=0.04, cgroup_peak_bytes=3385524224)
    assert gate.evaluate(report) == ["first_median_s", "total_median_s"]


def test_technical_answers_distinguish_valid_resolution_from_file_naming(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "acceptance"))
    from adaptive_text_rc44 import check_definition, check_dns

    check_dns("DNS é responsável pela resolução de nomes de domínio para endereços IP.")
    with pytest.raises(AssertionError):
        check_dns("DNS é um sistema de nomeação para arquivos. Ele mapeia domínios para IP.")
    check_definition("Uma issue registra uma tarefa. Uma tag identifica um commit.")
    with pytest.raises(AssertionError):
        check_definition("Uma issue registra uma tarefa. Uma tag é um marcador de arquivos.")
