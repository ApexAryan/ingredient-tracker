FROM python:3.12-slim-trixie
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1
COPY . .
CMD ["python", "-m", "ingredient_tracker", "--help"]
