FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
ARG EXTRAS=""
RUN pip install --no-cache-dir ".${EXTRAS}" \
    && useradd --create-home --uid 1000 jobradar \
    && mkdir -p /app/data && chown jobradar:jobradar /app/data

USER jobradar
ENV DATA_DIR=/app/data SOURCES_FILE=/app/config/sources.toml
VOLUME ["/app/data"]

HEALTHCHECK --interval=2m --timeout=10s --start-period=90s CMD ["jobradar", "healthcheck"]
CMD ["jobradar", "run"]
