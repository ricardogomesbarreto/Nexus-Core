"""Sample shared cgroup memory throughout one disposable acceptance stage."""
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path("/sys/fs/cgroup")
FIELDS = ("anon", "file", "shmem", "file_mapped", "kernel", "inactive_file")


def sample(root=ROOT):
    stat = dict(line.split() for line in (root / "memory.stat").read_text().splitlines())
    values = {key: int(stat[key]) for key in FIELDS}
    values["current"] = int((root / "memory.current").read_text())
    if any(value < 0 for value in values.values()):
        raise ValueError("Negative cgroup counter")
    return values


def main(argv):
    stage, *command = argv
    if not command:
        raise ValueError("Missing stage command")
    peaks = sample()
    count = 1
    start = time.monotonic()
    child = subprocess.Popen(command)
    try:
        while True:
            try:
                result = child.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                result = None
            current = sample()
            count += 1
            for key, value in current.items():
                peaks[key] = max(peaks[key], value)
            if result is not None:
                break
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
    print(json.dumps({"benchmark": "stage_memory_samples", "stage": stage,
                      "sample_count": count, "interval_target_s": 0.25,
                      "elapsed_s": round(time.monotonic()-start, 3),
                      "sampled_max_bytes": peaks,
                      "note": "independent sampled maxima, not simultaneous or exact peaks"},
                     ensure_ascii=False), flush=True)
    return result if result >= 0 else 128-result


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
