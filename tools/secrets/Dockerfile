FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY ta_secrets ta_secrets
ENTRYPOINT ["python", "-m", "ta_secrets"]
