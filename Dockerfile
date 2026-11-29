FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    USSOS_DATABASE=/app/instance/ussos.db
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    useradd --create-home ussos && mkdir instance && chown ussos:ussos instance
COPY app.py .
COPY templates/ templates/
COPY static/ static/
USER ussos
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "app:create_app()"]
