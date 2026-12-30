# base: Java, Spark and dbt. app: base plus this project's code. airflow: base plus Airflow.
FROM python:3.12-slim-trixie AS base
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 10 -r requirements.txt
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/app/data \
    DBT_PROJECT_DIR=/app/dbt DBT_PROFILES_DIR=/app/dbt DBT_SEND_ANONYMOUS_USAGE_STATS=false

# Airflow gets its own Python environment because it and dbt need different library versions.
FROM base AS airflow
ARG AIRFLOW_VERSION=3.4.1
RUN --mount=type=cache,target=/root/.cache/pip python -m venv /opt/airflow-venv \
 && /opt/airflow-venv/bin/pip install --retries 10 "apache-airflow==${AIRFLOW_VERSION}" pytest \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.12.txt"
# Last on the path, so "python" and "dbt" are still the ones from base.
ENV PATH="${PATH}:/opt/airflow-venv/bin" AIRFLOW_HOME=/opt/airflow AIRFLOW__CORE__DAGS_FOLDER=/app/dags AIRFLOW__CORE__LOAD_EXAMPLES=false
COPY . .
CMD ["airflow", "standalone"]

FROM base AS app
COPY . .
CMD ["python", "-m", "ingredient_tracker", "--help"]
