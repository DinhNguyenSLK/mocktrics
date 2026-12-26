FROM python:3.12-slim-bookworm AS setup
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH"
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable \
 && useradd --create-home --uid 10001 service
USER service
CMD ["python", "-m", "mocktrics.accounts.setup"]

FROM setup AS api
USER root
ENV MOCKTRICS_RUNTIME_DIR=/var/lib/mocktrics
RUN install -d -m 0700 -o service -g service "$MOCKTRICS_RUNTIME_DIR"
RUN uv pip install --torch-backend=cpu "torch>=2.8" "transformers>=4.57,<5" "peft>=0.15.2"
COPY data/knowledge/public/ data/knowledge/public/
ENV HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4
USER service
CMD ["python", "-m", "uvicorn", "mocktrics.api.app:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
