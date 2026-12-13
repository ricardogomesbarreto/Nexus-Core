"""Fail-closed final verdict for the entire disposable 4 GB acceptance session."""
import json
import sys
from pathlib import Path

STAGES = (
    "desktop_initial", "gate_initial", "paired_text", "writing", "ocr",
    "camera", "piper", "vosk", "visual_model", "vision", "mixed",
    "desktop_repeat", "gate_repeat", "light_model", "adaptive_text", "queued_text", "prolonged_text",
)
MAX_PEAK = 4_000_000_000


def evaluate(stage_text, event_text, peak_text):
    failures = []
    statuses = {}
    for line in stage_text.splitlines():
        parts = line.split("\t")
        if (len(parts) != 2 or parts[0] not in STAGES or parts[0] in statuses
                or not parts[1].isascii() or not parts[1].isdigit()
                or len(parts[1]) > 3 or int(parts[1]) > 255):
            failures.append("invalid_stage_record")
            continue
        statuses[parts[0]] = int(parts[1])
    for stage in STAGES:
        if stage not in statuses:
            failures.append("missing:" + stage)
        elif statuses[stage] != 0:
            failures.append("failed:" + stage)
    events = {}
    for line in event_text.splitlines():
        parts = line.split()
        if not parts or parts[0] not in ("oom", "oom_kill"):
            continue
        if (len(parts) != 2 or parts[0] in events
                or not parts[1].isascii() or not parts[1].isdigit()):
            failures.append("invalid_memory_event")
            continue
        events[parts[0]] = parts[1]
    for name in ("oom", "oom_kill"):
        if events.get(name) != "0":
            failures.append(name)
    peak = peak_text.strip()
    if not peak.isascii() or not peak.isdigit() or len(peak) > 12:
        failures.append("invalid_memory_peak")
    elif not 0 < int(peak) <= MAX_PEAK:
        failures.append("memory_peak")
    return {"benchmark": "session_gate_4gb", "passed": not failures,
            "failed_checks": failures, "stage_exit_codes": statuses,
            "memory_peak_bytes": int(peak) if peak.isascii() and peak.isdigit() and len(peak) <= 12 else None,
            "memory_events": events}


def main():
    if len(sys.argv) != 4:
        raise SystemExit("Usage: session_gate.py STAGES MEMORY_EVENTS MEMORY_PEAK")
    result = evaluate(*(Path(path).read_text() for path in sys.argv[1:]))
    print(json.dumps(result), flush=True)
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
