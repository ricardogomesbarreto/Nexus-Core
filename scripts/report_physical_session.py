#!/usr/bin/env python3
"""Summarize one physical desktop observer log, without copying private text."""
import argparse
import json
import math
import re
import statistics
from pathlib import Path

CHAT = re.compile(r"\| nexus\.desktop_runtime \| TESTE-LOCAL evento=chat estado=(iniciado|concluido|falhou|cancelado)(?: origem=(texto|voz|outra))?(?: duracao_ms=([0-9]{1,7}))?$")
RESOURCE = re.compile(r"^\[MEDICAO-LOCAL\] tempo_s=([0-9]+) ram_disponivel_mib=(\d{1,7}|indisponivel) swap_usada_mib=(\d{1,7}|indisponivel) modelos_carregados=(\d{1,7}|indisponivel) nexus_rss_mib=(\d{1,7}|indisponivel)$")
SUMMARY = re.compile(r"^\[MEDICAO-LOCAL\] resumo duracao_s=\d+ amostras=(\d+) ram_disponivel_min_mib=(\d{1,7}|indisponivel) swap_usada_max_mib=(\d{1,7}|indisponivel) nexus_rss_max_mib=(\d{1,7}|indisponivel) codigo_saida=(-?\d+)$")
CLEANUP = "[SERVIÇO] Parada das instâncias registradas concluída; outros serviços preservados."
INCOMPLETE = "[SERVIÇO] Parada incompleta:"


def _number(value):
    return int(value) if value is not None and value.isascii() and value.isdecimal() and int(value) <= 1_000_000 else None


def _extreme(values, operation):
    known = [value for value in values if value is not None]
    return operation(known) if known else None


def summarize(lines):
    counts = dict(iniciado=0, concluido=0, falhou=0, cancelado=0)
    times = {"texto": [], "voz": [], "outra": []}
    samples = []
    summaries = []
    cleanup = 0
    incomplete = 0
    malformed = 0
    for raw in lines:
        line = raw.strip()
        # Ignore arbitrary input, logs from other components and model content.
        match = CHAT.search(line)
        if match:
            state, source, duration = match.groups()
            counts[state] += 1
            if state == "concluido":
                if duration is None or int(duration) > 3_600_000:
                    malformed += 1
                else:
                    times[source or "outra"].append(int(duration))
            continue
        match = RESOURCE.fullmatch(line)
        if match:
            samples.append(tuple(_number(value) for value in match.groups()[1:]))
            continue
        match = SUMMARY.fullmatch(line)
        if match:
            summaries.append(match.groups())
            continue
        if line == CLEANUP:
            cleanup += 1
        elif line.startswith(INCOMPLETE):
            incomplete += 1
    unresolved = counts["iniciado"] - sum(counts[key] for key in ("concluido", "falhou", "cancelado"))
    issues = []
    if len(summaries) != 1:
        issues.append("missing_or_multiple_observer_summaries")
    if not samples:
        issues.append("no_resource_samples")
    if unresolved:
        issues.append("unbalanced_chat_events")
    if malformed:
        issues.append("missing_or_invalid_completion_duration")
    if counts["iniciado"] == 0:
        issues.append("no_chat_events")
    if counts["falhou"]:
        issues.append("chat_failures")
    if incomplete or not cleanup:
        issues.append("cleanup_not_confirmed")
    code = None
    if len(summaries) == 1:
        expected, minimum, swap, rss, exit_code = summaries[0]
        code = int(exit_code)
        if int(expected) != len(samples):
            issues.append("sample_count_mismatch")
        if code != 0:
            issues.append("session_exit_nonzero")
        extrema = (_extreme([row[0] for row in samples], min),
                   _extreme([row[1] for row in samples], max),
                   _extreme([row[3] for row in samples], max))
        if extrema != tuple(_number(value) for value in (minimum, swap, rss)):
            issues.append("summary_extrema_mismatch")
    def latency(values):
        if not values:
            return {"n": 0, "median_ms": None, "p95_ms": None, "max_ms": None}
        return {"n": len(values), "median_ms": statistics.median(values),
                "p95_ms": sorted(values)[math.ceil(len(values)*0.95)-1],
                "max_ms": max(values)}
    metrics = {}
    for index, (name, operation) in enumerate((("ram_disponivel_min_mib", min),
        ("swap_usada_max_mib", max), ("modelos_carregados_max", max),
        ("nexus_rss_max_mib", max))):
        values = [row[index] for row in samples]
        metrics[name] = _extreme(values, operation)
        metrics[name+"_known_samples"] = sum(value is not None for value in values)
        if not values or any(value is None for value in values):
            issues.append("incomplete_" + name)
    return {"schema": 1, "chat_events": counts, "unresolved": unresolved,
            "completed_latency": {key: latency(value) for key, value in times.items()},
            "sample_count": len(samples), "sampled_resources": metrics,
            "exit_code": code, "cleanup_message_count": cleanup,
            "evidence_issues": issues,
            "physical_acceptance": "manual_review_required",
            "limitations": ["wall time from dispatch to final reply; excludes queue wait and speech",
                            "first visible token is not measured by this log",
                            "sampled host memory and session RSS are not exact integrated peaks",
                            "cleanup message is not proof of independent systemd state",
                            "no semantic, microphone, camera or hardware capacity verdict"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("log", type=Path, help="One observer session log")
    args = cli.parse_args()
    with args.log.open(encoding="utf-8", errors="replace") as handle:
        report = summarize(handle)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["evidence_issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
