FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

# Install system dependencies (if any, none required for this app)

# Copy only requirements first to leverage Docker cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Environment variable for port binding
ENV PORT=8000

# Expose the application port
EXPOSE 8000

# Use a non-root user for better security
RUN addgroup --system app && adduser --system --group app
USER app

# Run the application with uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
