# base: Java, Spark and dbt. app: base plus this project's code. airflow: base plus Airflow.
FROM python:3.12-slim-trixie AS base
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 10 -r requirements.txt
# Delta Lake for this version of Spark. A changed file fails the build.
ADD --checksum=sha256:2b764b00df8992ed9443aa7bd2a22c8de3ac09678ffa5b64875fa5f7fbbe8f14 --chmod=644 \
    https://repo1.maven.org/maven2/io/delta/delta-spark_4.3_2.13/4.5.0/delta-spark_4.3_2.13-4.5.0.jar \
    /usr/local/lib/python3.12/site-packages/pyspark/jars/
ADD --checksum=sha256:995fb0ddb2b4bcbde287abe5094d75fb460df5b3e343e2a7bb2accd6b838a25e --chmod=644 \
    https://repo1.maven.org/maven2/io/delta/delta-storage/4.5.0/delta-storage-4.5.0.jar \
    /usr/local/lib/python3.12/site-packages/pyspark/jars/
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
