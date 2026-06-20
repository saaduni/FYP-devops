FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Copy only the dependency file first for better layer caching
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source files (including .env) explicitly – no __pycache__ or other artifacts
COPY main.py crud.py database.py models.py schemas.py .env ./

# Create a non‑root user for security
RUN addgroup --system app && adduser --system --ingroup app app && chown -R app:app /app
USER app

ENV PORT=8000
EXPOSE 8000

# Use exec form for proper signal handling; port is fixed to match EXPOSE
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]