"""Strict performance gate for a real, shared 4 GB desktop benchmark."""
import json
import math
import sys
from pathlib import Path

LIMITS = {
    "first_median_s": 3.0,
    "total_median_s": 8.0,
    "max_ui_tick_s": 0.05,
    "cgroup_peak_bytes": 4_000_000_000,
}


def evaluate(report):
    failures = []
    for key, expected in (("completed", 16), ("cancelled", 4)):
        if type(report.get(key)) is not int or report[key] != expected:
            failures.append(key)
    for key, maximum in LIMITS.items():
        value = report.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= maximum:
            failures.append(key)
    return failures


def parse_report(lines):
    records = []
    for line in lines:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and value.get("benchmark") == "desktop_text":
            records.append(value)
    if len(records) != 1:
        raise ValueError("Exactly one desktop benchmark is required")
    return records[0]


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: quality_gate.py DESKTOP_LOG")
    report = parse_report(Path(sys.argv[1]).read_text().splitlines())
    failures = evaluate(report)
    print(json.dumps({"benchmark": "quality_gate_4gb", "passed": not failures,
                      "failed_metrics": failures, "limits": LIMITS}), flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
