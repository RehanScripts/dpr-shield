FROM python:3.11-slim

WORKDIR /app

# Copy requirements first for layer caching
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all server code and shared models
COPY server/ ./server/
COPY models.py .
COPY openenv.yaml .

# HF Spaces runs as non-root
RUN useradd -m -u 1000 user
USER user

ENV PORT=7860
EXPOSE 7860

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860"]
