FROM python:3.11-slim

WORKDIR /app

# mysql client is used by the run_sql tool (invoked via docker exec or subprocess)
RUN apt-get update \
    && apt-get install -y --no-install-recommends default-mysql-client docker.io \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Source uses absolute `harness.app.*` imports; mirror that layout in the image
# so `uvicorn harness.app.main:app` can resolve them.
COPY __init__.py ./harness/__init__.py
COPY app ./harness/app

EXPOSE 8000

CMD ["uvicorn", "harness.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
