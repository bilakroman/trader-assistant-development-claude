# Helper image of the pip-audit part of `make audit`: pip-audit and its hash-locked dependencies installed once into an
# image layer, so the check installs nothing at run time (design-i4 "CI builds"). The audit itself still queries the
# advisory database. The repository is mounted read-only at /repo.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PATH=/opt/venv/bin:$PATH
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/venv && pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt
WORKDIR /repo
