# Toolchain image of tools/ (check-boundaries, measure): see README.md at the repository root.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PATH=/opt/venv/bin:$PATH \
    RUFF_CACHE_DIR=/tmp/ruff MYPY_CACHE_DIR=/tmp/mypy
COPY requirements-dev.txt /tmp/requirements-dev.txt
RUN python -m venv /opt/venv && pip install --no-cache-dir --require-hashes -r /tmp/requirements-dev.txt
WORKDIR /work
