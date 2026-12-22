FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml alembic.ini README.md ./
COPY hub/ hub/
RUN pip install --no-cache-dir . "psycopg[binary]"
ENV PYTHONPATH=hub/src
ENV TRAINHARD__ENV=production
EXPOSE 8000
CMD ["uvicorn", "trainhard.interfaces.http.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
