FROM python:3.12-slim-trixie
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 10 -r requirements.txt
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/app/data \
    DBT_PROJECT_DIR=/app/dbt DBT_PROFILES_DIR=/app/dbt DBT_SEND_ANONYMOUS_USAGE_STATS=false
COPY . .
CMD ["python", "-m", "ingredient_tracker", "--help"]
