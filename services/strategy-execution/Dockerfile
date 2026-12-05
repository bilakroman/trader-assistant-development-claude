# Images of strategy-execution, one file (TD-3). Target `dev`: the toolchain image (lint, test), see the "Toolchain
# convention" section of the service README. Target `prod` (the last stage, built when no target is named): the
# runtime image, locked dependencies, non-root, no state in the container. The stage `base` holds the Python image
# and the virtual environment both targets install into.
FROM python:3.12.16-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PATH=/opt/venv/bin:$PATH
RUN python -m venv /opt/venv

FROM base AS dev
ENV RUFF_CACHE_DIR=/tmp/ruff MYPY_CACHE_DIR=/tmp/mypy
COPY requirements.txt requirements-dev.txt /tmp/
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements-dev.txt
WORKDIR /work

FROM base AS prod
ENV PYTHONUNBUFFERED=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY domain/ domain/
COPY application/ application/
COPY adapters/ adapters/
COPY entrypoints/ entrypoints/
USER 10001
EXPOSE 8080
CMD ["python", "-m", "entrypoints.main"]
