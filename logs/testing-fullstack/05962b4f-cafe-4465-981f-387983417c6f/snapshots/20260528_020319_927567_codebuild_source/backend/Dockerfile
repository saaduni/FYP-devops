FROM public.ecr.aws/docker/library/python:3.12-slim

# ---- Security: create a non‑root user ----
RUN groupadd -r appgroup && \
    useradd -r -g appgroup appuser

# ---- Working directory ----
WORKDIR /app

# ---- Install production Python dependencies (cached) ----
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache/pip

# ---- Copy application source code (all files that are part of the repo) ----
COPY . ./

# ---- Drop privileges ----
USER appuser

# ---- Runtime configuration ----
ENV PORT=8000
EXPOSE 8000

# ---- Start FastAPI via uvicorn (exec form with shell for $PORT expansion) ----
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port $PORT"]