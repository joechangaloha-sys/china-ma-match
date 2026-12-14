FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    MAMATCH_LLM=off \
    MAMATCH_UPLOAD_DIR=/app/data/uploads

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils clamav libgl1 libglib2.0-0 fonts-arphic-uming \
    && rm -rf /var/lib/apt/lists/*

# Package index for pip and uv. Defaults to PyPI; the Beijing server passes Tencent's mirror
# (deploy/lighthouse/deploy_beijing.sh) because downloads from PyPI often stall in mainland China.
ARG PIP_INDEX_URL=https://pypi.org/simple

# Dependencies first, in their own layer: a deploy that only changes src/ reuses this layer and
# downloads nothing. The versions and hashes still come from uv.lock.
COPY pyproject.toml uv.lock README.md ./
RUN pip install --no-cache-dir --index-url "$PIP_INDEX_URL" uv==0.12.5 \
    && uv export --frozen --no-dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt \
    && uv venv /app/.venv \
    && UV_DEFAULT_INDEX="$PIP_INDEX_URL" uv pip install --python /app/.venv/bin/python --no-cache \
        -r /tmp/requirements.txt

COPY src ./src
RUN UV_DEFAULT_INDEX="$PIP_INDEX_URL" uv pip install --python /app/.venv/bin/python --no-cache --no-deps . \
    && groupadd --system --gid 10001 mamatch \
    && useradd --system --uid 10001 --gid mamatch --home-dir /app mamatch \
    && mkdir -p /app/data/uploads \
    && chown -R mamatch:mamatch /app

ENV PATH="/app/.venv/bin:$PATH"
USER mamatch
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8080') + '/health/live', timeout=3)"

CMD ["python", "-m", "mamatch.container"]
