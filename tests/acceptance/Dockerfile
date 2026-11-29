FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl postgresql python3-venv python3-tk xauth xvfb tesseract-ocr tesseract-ocr-por tesseract-ocr-eng fonts-dejavu-core ffmpeg && rm -rf /var/lib/apt/lists/*
# Only the CPU runtime is needed in the bounded desktop trial.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN curl -fsSL --retry 3 https://github.com/ollama/ollama/releases/download/v0.11.10/ollama-linux-amd64.tgz | tar -xz -C /usr --exclude='*cuda*' --exclude='*rocm*'
WORKDIR /app
COPY . .
RUN python3 -m venv /opt/nexus && /opt/nexus/bin/pip install --no-cache-dir '.[voice,vision]' 'piper-tts>=1.3,<2'
ENV PATH="/opt/nexus/bin:$PATH"
ENV NEXUS_DATABASE_PASSWORD=local-disposable NEXUS_RESOURCE_PROFILE=eco PYTHONPATH=/app
CMD ["bash","tests/acceptance/run_4gb.sh"]
