# syntax=docker/dockerfile:1.7
# CallAssist local models: CPU-only, multi-arch (linux/amd64 and linux/arm64).
#
#   docker build -t callassist-localmodels .                         # all models
#   docker build --secret id=hf_token,src=$HOME/.hf_token -t ... .   # the models are gated
#   docker build --build-arg MODELS=asr,ner -t ... .                 # a smaller image
#   docker build --target test -t callassist-localmodels:test .      # unit tests only (CI)

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
COPY requirements.txt ./
RUN pip install -r requirements.txt

# Unit tests with fake engines: proves the image's service layer without the weights.
FROM base AS test
COPY requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY . .
RUN python -m pytest -q && python -m ruff check . && python -m mypy

# The real thing: model libraries, then the weights, baked in at build time.
FROM base AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends libsndfile1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-models.txt ./
RUN pip install -r requirements-models.txt
ARG MODELS=asr,translate,ner
ENV MODELS_DIR=/models MODELS=${MODELS} HF_HUB_DISABLE_TELEMETRY=1 TRANSFORMERS_OFFLINE=1
COPY scripts/download_models.py scripts/
RUN --mount=type=secret,id=hf_token TRANSFORMERS_OFFLINE=0 python scripts/download_models.py
COPY app app
RUN useradd --create-home --uid 10001 models && chown -R models /models
USER models
EXPOSE 9000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9000/health', timeout=4)"
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "9000", "--workers", "1"]
