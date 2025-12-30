# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy bot files
COPY bot.py .
COPY app.py .  # Your existing Flask app

# Create directories
RUN mkdir -p uploads telegram_uploads

# Run both bot and Flask app
COPY start.sh .
RUN chmod +x start.sh

CMD ["./start.sh"]