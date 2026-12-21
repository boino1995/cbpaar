FROM python:3.12-slim

ARG GH_REPO
ARG GH_PAT

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN git clone --depth 1 "https://x-access-token:${GH_PAT}@github.com/${GH_REPO}.git" /tmp/repo \
    && cp /tmp/repo/app.py /app/app.py \
    && rm -rf /tmp/repo

RUN pip install --no-cache-dir fastapi uvicorn requests

ENV PORT=10000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000}"]
