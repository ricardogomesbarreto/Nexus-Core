#!/usr/bin/env bash
# For the disposable acceptance image only.
set -euo pipefail
# Retain resource evidence even if a later model fails.
trap 'cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat || true' EXIT
limit=$(cat /sys/fs/cgroup/memory.max)
(( limit >= 3999995904 && limit <= 4000004096 ))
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
trap 'rm -f "$desktop_report" "$repeat_report"; cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat || true' EXIT
timeout 11m xvfb-run -a python3 tests/acceptance/desktop_4gb.py | tee "$desktop_report"
# Capture the latency verdict without suppressing the remaining real tests.
latency_status=0
python3 tests/acceptance/quality_gate.py "$desktop_report" || latency_status=$?
# Same runner, same model, alternating paired policy trials.
timeout 6m python3 tests/acceptance/paired_text_4gb.py
# Real Humanizer revision and article outline before vision.
writing_status=0
timeout 4m python3 tests/acceptance/writing_4gb.py || writing_status=$?
# After text-model unload, validate real offline OCR in the same memory budget.
timeout 2m python3 tests/acceptance/ocr_4gb.py
# Capture pipeline uses a real FFmpeg synthetic source, never a physical device.
timeout 2m python3 tests/acceptance/camera_4gb.py
# Actual neural synthesis, with a WAV validation player instead of physical audio.
timeout 4m python3 tests/acceptance/piper_4gb.py
# Decode a synthetic Portuguese fixture using actual Vosk; no microphone access.
timeout 4m python3 tests/acceptance/vosk_4gb.py
# Exercise real visual inference only after all prior stages release their models.
timeout 8m ollama pull qwen3.5:0.8b
NEXUS_EXPERIMENTAL_VISION=qwen3.5:0.8b timeout 12m python3 tests/acceptance/multimodal_4gb.py
# Switch repeatedly between real text, model-free OCR and real visual inference.
mixed_status=0
timeout 6m python3 tests/acceptance/mixed_4gb.py || mixed_status=$?
# Reopen the actual desktop after multimodal/voice workloads. Both independent
# 20-turn sessions must meet the original gate; never average away a failure.
repeat_status=0
timeout 11m xvfb-run -a python3 tests/acceptance/desktop_4gb.py | tee "$repeat_report"
python3 tests/acceptance/quality_gate.py "$repeat_report" || repeat_status=$?
cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat
test "$(awk '$1=="oom_kill"{print $2}' /sys/fs/cgroup/memory.events)" = 0
test "$(awk '$1=="oom"{print $2}' /sys/fs/cgroup/memory.events)" = 0

# All earlier functional tests and OOM checks must pass as well.
test "$latency_status" = 0
test "$writing_status" = 0
test "$mixed_status" = 0
test "$repeat_status" = 0
