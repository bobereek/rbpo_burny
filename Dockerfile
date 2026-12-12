FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.lock /build/
RUN pip install --no-cache-dir -r /build/requirements.lock
COPY pyproject.toml /build/
COPY src/ /build/src/
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels /build \
    && pip install --no-cache-dir --no-deps /wheels/wildburny-*.whl \
    && pip check

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-ec", "python -m wildburny.migrations && exec python -m uvicorn wildburny.main:create_app --factory --host 0.0.0.0 --port 8000"]
