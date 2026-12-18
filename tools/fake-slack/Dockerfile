FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn[standard]==0.32.1 pydantic==2.10.4

COPY src/ /app/src/
ENV PYTHONPATH=/app/src

EXPOSE 9090
CMD ["uvicorn", "fake_slack.app:app", "--host", "0.0.0.0", "--port", "9090"]
