FROM python:3.11-slim AS dashboard
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements-db.txt ./
RUN pip install --no-cache-dir -r requirements-db.txt
COPY app.py pipeline_data.py providers.py database.py db_start.py db_manage.py container_entry.py ./
COPY static ./static
COPY runs/demo ./runs/demo
RUN useradd --uid 10001 --create-home medalert
USER medalert
ENTRYPOINT ["python", "/app/container_entry.py"]
CMD ["python", "db_start.py"]

FROM dashboard AS pipeline
USER root
COPY requirements-pipeline.txt ./
RUN pip install --no-cache-dir -r requirements-pipeline.txt
COPY pipeline.py configure.py store.py config.example.json ./
COPY examples ./examples
RUN mkdir -p /app/cache /app/work && chown -R medalert:medalert /app/cache /app/work
ENV HF_HOME=/app/cache
USER medalert
CMD ["python", "pipeline.py", "--help"]
