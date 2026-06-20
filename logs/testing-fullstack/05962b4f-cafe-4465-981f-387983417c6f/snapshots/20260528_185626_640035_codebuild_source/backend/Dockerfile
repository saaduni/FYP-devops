FROM public.ecr.aws/docker/library/python:3.12-slim

# Create a non‑root user for security
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

# Set a deterministic working directory and change ownership
WORKDIR /app
RUN chown appuser:appgroup /app

# Install only production dependencies (no cache files left behind)
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache/pip

# Copy application source code (exclude caches via .dockerignore if present)
COPY . ./
RUN chown -R appuser:appgroup /app

# Runtime configuration – expose the port FastAPI will listen on
ENV PORT=8000
EXPOSE 8000

# Switch to the non‑root user
USER appuser

# Use the exec form so that signals are forwarded correctly
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]