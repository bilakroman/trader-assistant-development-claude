# Toolchain image of strategy-execution: locked runtime and dev dependencies. See the service README.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PATH=/opt/venv/bin:$PATH \
    RUFF_CACHE_DIR=/tmp/ruff MYPY_CACHE_DIR=/tmp/mypy
COPY requirements.txt requirements-dev.txt /tmp/
RUN python -m venv /opt/venv && pip install --no-cache-dir --require-hashes -r /tmp/requirements-dev.txt
WORKDIR /work
