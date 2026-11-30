FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code and data
COPY . .

# Install project package so `app` is importable from anywhere and CLI scripts work
RUN pip install --no-cache-dir --no-deps -e .

CMD ["python", "-m", "app.chatApp"]

