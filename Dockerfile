FROM --platform=linux/amd64 python:3.11-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV REPLAY_LLM=true
ENV SEED_DIR=/app/seed
ENV CASE_ID=CEDX-0A0837
ENV PIPELINE_NOW=2026-06-26

CMD ["sh", "-c", "make demo && make verify"]
