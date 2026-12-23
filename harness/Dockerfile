FROM python:3.11-slim

WORKDIR /app

# mysql client (run_sql) + docker CLI (talks to the host daemon via mounted socket)
# + node/npm (build_frontend runs `npm install && npm run build`).
# Note: install `docker-cli`, NOT `docker.io` (the daemon) — the harness only needs the client.
RUN apt-get update \
    && apt-get install -y --no-install-recommends default-mysql-client docker-cli nodejs npm \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Source uses absolute `harness.app.*` imports; mirror that layout in the image
# so `uvicorn harness.app.main:app` can resolve them.
COPY __init__.py ./harness/__init__.py
COPY app ./harness/app

EXPOSE 8002

CMD ["uvicorn", "harness.app.main:app", "--host", "0.0.0.0", "--port", "8002"]
