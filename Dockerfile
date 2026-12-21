# Bujhi container. Works on Hugging Face Spaces (Docker SDK) and Render.
# The server listens on $PORT (default 7860); platforms set PORT themselves.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    # Both supported platforms put a trusted reverse proxy in front of the app, so the
    # per-IP rate limiter should read the real client address from X-Forwarded-For.
    # Remove this line if you run the container directly on the open internet.
    TRUST_PROXY_HEADERS=true

# Hugging Face Spaces runs containers as user id 1000.
RUN useradd --create-home --uid 1000 appuser
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser static ./static
COPY --chown=appuser:appuser content.json demo_cache.json ./

USER appuser
EXPOSE 7860

# Shell form of CMD so that ${PORT} is expanded at start-up.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]