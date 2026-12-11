# SafaiOS FastAPI backend image.
# Build from the repository root so the build context and the
# Application.Backend.app.main:app import path both resolve:
#   docker build -f Application/Backend/Dockerfile -t safaios-backend:latest .
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN python -m venv /opt/venv

COPY Application/Backend/requirements.txt ./Application/Backend/requirements.txt

# numpy is imported by the inference adapter but is not listed in the
# backend requirements file.
RUN /opt/venv/bin/pip install --no-cache-dir \
    -r Application/Backend/requirements.txt \
    "numpy>=1.24.0"

FROM python:3.11-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system safai \
    && useradd --system --gid safai --home-dir /app --no-create-home safai

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=safai:safai Application/Backend ./Application/Backend
COPY --chown=safai:safai src ./src

USER safai

EXPOSE 8000

CMD ["uvicorn", "Application.Backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
