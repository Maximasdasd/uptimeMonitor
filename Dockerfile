FROM python:3.11-slim AS builder

WORKDIR /app
ENV POETRY_VIRTUALENVS_IN_PROJECT=true \
    POETRY_NO_INTERACTION=1

RUN pip install --no-cache-dir poetry==2.4.1

COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root

COPY api/uptimemonitor/ ./api/uptimemonitor/
RUN poetry build --format wheel \
    && .venv/bin/python -m pip install --no-deps dist/*.whl

FROM python:3.11-slim AS runtime

WORKDIR /app
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --system --create-home appuser
COPY --from=builder /app/.venv /app/.venv

USER appuser
EXPOSE 8000
CMD ["uvicorn", "uptimemonitor.main:app", "--host", "0.0.0.0", "--port", "8000"]
