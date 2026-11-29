FROM postgres:16-alpine

RUN apk add --no-cache python3 py3-cryptography
COPY snapshot_worker.py /app/snapshot_worker.py

ENV SNAPSHOT_DIR=/snapshots SNAPSHOT_PORT=8765
EXPOSE 8765
CMD ["python3", "/app/snapshot_worker.py"]
