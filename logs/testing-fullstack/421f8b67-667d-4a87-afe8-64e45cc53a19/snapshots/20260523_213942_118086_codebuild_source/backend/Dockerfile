FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

# Install production dependencies only
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code
COPY . .

ENV PORT=8000
EXPOSE 8000

# Shell form CMD to allow $PORT substitution at runtime
CMD uvicorn main:app --host 0.0.0.0 --port $PORT
