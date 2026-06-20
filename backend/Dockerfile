FROM python:3.12-slim
WORKDIR /app
# Install production dependencies
COPY requirements-prod.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
# Application code (api must be importable as "main" from api dir)
COPY api ./api
COPY agents ./agents
COPY aws ./aws
COPY core ./core
COPY models ./models
COPY services ./services
COPY tasks ./tasks
COPY celery_app.py ./
ENV PYTHONPATH=/app/api:/app
ENV PORT=8000
EXPOSE 8000
# Health check target: GET /health
CMD ["sh", "-c", "cd /app/api && uvicorn main:app --host 0.0.0.0 --port ${PORT}"]