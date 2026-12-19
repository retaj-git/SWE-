FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
RUN mkdir -p src/static/uploads/receipts src/static/uploads/profiles src/static/uploads/events src/instance/private_receipts
EXPOSE 5000
CMD ["sh", "-c", "python src/seed.py && gunicorn --bind 0.0.0.0:5000 --workers 4 --threads 4 --worker-class gthread --timeout 180 --keep-alive 5 'src.app:create_app()'"]
