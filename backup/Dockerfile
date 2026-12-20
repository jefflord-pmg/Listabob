FROM rclone/rclone:1 AS rclone

FROM python:3.12-slim
COPY --from=rclone /usr/local/bin/rclone /usr/local/bin/rclone
COPY backup.py /app/backup.py

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RCLONE_CONFIG=/config/rclone/rclone.conf \
    RCLONE_CACHE_DIR=/tmp/rclone

USER 1000:1000
ENTRYPOINT ["python", "/app/backup.py"]
CMD ["loop"]
