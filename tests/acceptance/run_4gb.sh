#!/usr/bin/env bash
# For the disposable acceptance image only.
set -euo pipefail
# Retain resource evidence even if a later model fails.
trap 'cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat || true' EXIT
limit=$(cat /sys/fs/cgroup/memory.max)
(( limit >= 3967995904 && limit <= 3968004096 ))
test "$(cat /sys/fs/cgroup/memory.swap.max)" = 0
pg_ctlcluster 16 main start
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE ROLE nexus LOGIN PASSWORD 'local-disposable'"
runuser -u postgres -- createdb -O nexus nexus
ollama serve >/tmp/ollama.log 2>&1 &
for attempt in {1..60}; do
  if ollama list >/dev/null 2>&1; then break; fi
  sleep 1
done
ollama list >/dev/null
ollama --version
ollama pull qwen3:1.7b
desktop_report="$(mktemp)"
repeat_report="$(mktemp)"
stage_report="$(mktemp)"
trap 'rm -f "$desktop_report" "$repeat_report" "$stage_report"; cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat || true' EXIT

# Record every stage; a failure never becomes a success because a later test passed.
# Stop further workloads after any OOM, but still report skipped stages as failures.
run_stage() {
  local name="$1" status=0 before_max after_max
  shift
  before_max=$(awk '$1=="max" {print $2}' /sys/fs/cgroup/memory.events)
  if ! awk '$1=="oom" || $1=="oom_kill" { if ($2 != 0) bad=1; n++ } END { exit (bad || n!=2) }' /sys/fs/cgroup/memory.events; then
    status=125
  else
    "$@" || status=$?
  fi
  printf '%s\t%s\n' "$name" "$status" >> "$stage_report"
  printf 'stage=%s exit=%s\n' "$name" "$status"
  after_max=$(awk '$1=="max" {print $2}' /sys/fs/cgroup/memory.events)
  printf 'stage=%s memory_max_events_delta=%s current_bytes=%s peak_bytes=%s\n' \
    "$name" "$((after_max-before_max))" "$(cat /sys/fs/cgroup/memory.current)" "$(cat /sys/fs/cgroup/memory.peak)"
  awk '$1=="anon" || $1=="file" || $1=="shmem" || $1=="file_mapped" || $1=="kernel" {print "stage_memory:",$0}' /sys/fs/cgroup/memory.stat
}
run_stage desktop_initial bash -o pipefail -c 'timeout 11m xvfb-run -a python3 tests/acceptance/desktop_4gb.py | tee "$1"' _ "$desktop_report"
run_stage gate_initial python3 tests/acceptance/quality_gate.py "$desktop_report"
run_stage paired_text timeout 6m python3 tests/acceptance/paired_text_4gb.py
run_stage writing timeout 4m python3 tests/acceptance/writing_4gb.py
run_stage ocr timeout 2m python3 tests/acceptance/ocr_4gb.py
run_stage camera timeout 2m python3 tests/acceptance/camera_4gb.py
run_stage piper timeout 4m python3 tests/acceptance/piper_4gb.py
run_stage vosk timeout 4m python3 tests/acceptance/vosk_4gb.py
run_stage visual_model timeout 8m ollama pull qwen3.5:0.8b
run_stage vision env NEXUS_EXPERIMENTAL_VISION=qwen3.5:0.8b timeout 12m python3 tests/acceptance/multimodal_4gb.py
run_stage mixed timeout 6m python3 tests/acceptance/mixed_4gb.py
run_stage desktop_repeat bash -o pipefail -c 'timeout 11m xvfb-run -a python3 tests/acceptance/desktop_4gb.py | tee "$1"' _ "$repeat_report"
run_stage gate_repeat python3 tests/acceptance/quality_gate.py "$repeat_report"
# Separate text-only model: download only in this disposable CI session.
run_stage light_model timeout 8m ollama pull qwen2.5:1.5b
run_stage adaptive_text timeout 5m python3 tests/acceptance/adaptive_text_rc44.py
run_stage queued_text bash -o pipefail -c '
  NEXUS_RESOURCE_PROFILE=eco timeout 4m xvfb-run -a python3 tests/acceptance/queued_text_rc48.py &&
  NEXUS_RESOURCE_PROFILE=balanced timeout 4m xvfb-run -a python3 tests/acceptance/queued_text_rc48.py
'
run_stage prolonged_text bash -o pipefail -c '
  result=0
  NEXUS_RESOURCE_PROFILE=eco timeout 18m xvfb-run -a python3 tests/acceptance/prolonged_text_rc51.py || result=1
  if awk "\$1==\"oom\" || \$1==\"oom_kill\" { if (\$2 != 0) bad=1; n++ } END { exit (bad || n!=2) }" /sys/fs/cgroup/memory.events; then
    NEXUS_RESOURCE_PROFILE=balanced timeout 18m xvfb-run -a python3 tests/acceptance/prolonged_text_rc51.py || result=1
  else
    result=1
  fi
  exit "$result"
'
cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat
python3 tests/acceptance/session_gate.py "$stage_report" /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak
