# syntax=docker/dockerfile:1
FROM python:3.13.5-slim-bookworm
ARG TARGETARCH
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/var/cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORKDIR /service
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
# Avoid pulling CUDA dependencies on x86; Linux ARM64 PyPI wheel is CPU-only.
RUN if [ "$TARGETARCH" = "amd64" ]; then \
      pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1; \
    elif [ "$TARGETARCH" = "arm64" ]; then \
      pip install torch==2.7.1; \
    else echo "Unsupported embedding architecture: $TARGETARCH" >&2; exit 1; fi \
    && pip install -r requirements.txt \
    && pip check \
    && groupadd -g 10002 embeddings && useradd -u 10002 -g 10002 -m embeddings \
    && mkdir -p /var/cache/huggingface && chown 10002:10002 /var/cache/huggingface
COPY server.py smoke.py ./
USER 10002:10002
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-access-log"]
