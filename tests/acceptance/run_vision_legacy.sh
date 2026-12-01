#!/usr/bin/env bash
set -euo pipefail
trap 'cat /sys/fs/cgroup/memory.events /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat || true' EXIT
limit=$(cat /sys/fs/cgroup/memory.max)
(( limit >= 3999995904 && limit <= 4000004096 ))
test "$(cat /sys/fs/cgroup/memory.swap.max)" = 0
ollama serve >/tmp/ollama.log 2>&1 &
for attempt in {1..60}; do
  if ollama list >/dev/null 2>&1; then break; fi
  sleep 1
done
ollama list >/dev/null
timeout 8m ollama pull moondream:latest
timeout 12m python3 tests/acceptance/multimodal_4gb.py
test "$(awk '$1=="oom"{print $2}' /sys/fs/cgroup/memory.events)" = 0
test "$(awk '$1=="oom_kill"{print $2}' /sys/fs/cgroup/memory.events)" = 0
