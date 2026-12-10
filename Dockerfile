FROM python:3.11-slim
WORKDIR /app
COPY src src
COPY fixtures fixtures
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 18960
CMD ["python", "-m", "shadowfolio", "--db", "/data/shadowfolio.db", "serve", "--host", "0.0.0.0", "--port", "18960"]
