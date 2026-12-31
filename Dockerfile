FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
ENV PYTHONUNBUFFERED=1
CMD gunicorn main:app --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 4
