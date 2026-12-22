FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web ./web
COPY frontend/dist ./frontend/dist
COPY docs-site/.vitepress/dist ./docs-site/.vitepress/dist

EXPOSE 8010
CMD ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010"]
