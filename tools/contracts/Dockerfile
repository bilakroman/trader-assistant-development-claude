# Helper image of `make contracts`: the validator's hash-locked requirements installed once into an image layer,
# so the check installs nothing at run time (design-i4 "CI builds"). The contract set is mounted at /contracts.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt
WORKDIR /contracts
