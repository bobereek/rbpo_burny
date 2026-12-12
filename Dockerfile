FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7 AS builder
RUN python -m pip install --no-cache-dir --upgrade pip==26.3.1 \
    && python -m venv --without-pip /opt/venv
COPY requirements.lock /build/
RUN pip --python /opt/venv install --no-cache-dir --only-binary=:all: -r /build/requirements.lock
COPY pyproject.toml /build/
COPY src/ /build/src/
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels /build \
    && pip --python /opt/venv install --no-cache-dir --no-deps /wheels/wildburny-*.whl \
    && pip --python /opt/venv check

FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
RUN python -m pip uninstall -y pip && rm -rf /usr/local/lib/python3.12/ensurepip
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-ec", "python -m wildburny.migrations && exec python -m uvicorn wildburny.main:create_app --factory --host 0.0.0.0 --port 8000"]
