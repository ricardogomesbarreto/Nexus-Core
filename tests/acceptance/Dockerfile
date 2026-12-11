FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl postgresql python3-venv python3-tk xauth xvfb tesseract-ocr tesseract-ocr-por tesseract-ocr-eng fonts-dejavu-core ffmpeg zstd && rm -rf /var/lib/apt/lists/*
# Only the CPU runtime is needed in the bounded desktop trial.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# Same pinned, checksum-verified runtime as the successful RC34 vision trial.
RUN curl -fsSL --retry 6 --retry-delay 5 --retry-max-time 240 --connect-timeout 20 https://github.com/ollama/ollama/releases/download/v0.40.17/ollama-linux-amd64.tar.zst -o /tmp/ollama.tar.zst && echo '1df9d6228bac5a22e420b242708c0d10e5b886db97bab99d446a41760f4e79af  /tmp/ollama.tar.zst' | sha256sum -c - && tar --zstd -xf /tmp/ollama.tar.zst -C /usr --exclude='*cuda*' --exclude='*rocm*' && rm /tmp/ollama.tar.zst
WORKDIR /app
COPY . .
RUN python3 -m venv /opt/nexus && /opt/nexus/bin/pip install --no-cache-dir '.[voice,vision]' 'piper-tts>=1.3,<2'
ENV PATH="/opt/nexus/bin:$PATH"
ENV NEXUS_DATABASE_PASSWORD=local-disposable NEXUS_RESOURCE_PROFILE=eco PYTHONPATH=/app OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1
CMD ["bash","tests/acceptance/run_4gb.sh"]
