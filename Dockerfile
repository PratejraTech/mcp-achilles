FROM python:3.11-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY app ./app
COPY pyproject.toml init.md ./

RUN pip install --upgrade pip && \
    pip install --no-cache-dir fastapi uvicorn[standard] httpx "pydantic>=2.5" "pydantic-settings>=2.0"

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

