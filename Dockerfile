FROM python:3.11

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy application code
COPY node.py .

# Create directory for persistent data
RUN mkdir -p /data

# Expose port (will be specified at runtime)
EXPOSE 8000

# Run the application
CMD ["python", "node.py"]
