FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

# Copy only requirements first to leverage Docker layer caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Set environment variables
ENV PORT=8000

# Expose the application port
EXPOSE 8000

# Use the default CMD that starts the FastAPI app with uvicorn
CMD uvicorn main:app --host 0.0.0.0 --port $PORT
