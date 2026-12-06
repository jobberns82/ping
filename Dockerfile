FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ping ./ping
COPY VERSION .
EXPOSE 6002
# Eén worker: de poller praat met één sessie naar de router
CMD ["sh", "-c", "exec gunicorn -b 0.0.0.0:${PORT:-6002} -w 1 --threads 4 --access-logfile - 'ping.server:create_app()'"]
