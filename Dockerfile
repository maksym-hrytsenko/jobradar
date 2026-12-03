FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
ARG EXTRAS=""
RUN pip install --no-cache-dir ".${EXTRAS}" \
    && useradd --create-home --uid 1000 lovec \
    && mkdir -p /app/data && chown lovec:lovec /app/data

USER lovec
ENV DATA_DIR=/app/data SOURCES_FILE=/app/config/sources.toml
VOLUME ["/app/data"]

HEALTHCHECK --interval=2m --timeout=10s --start-period=90s CMD ["lovec", "healthcheck"]
CMD ["lovec", "run"]
