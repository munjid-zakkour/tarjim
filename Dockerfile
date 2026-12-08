# Tarjim — CLI image (server mode available via `tarjim web`).
FROM python:3.12-slim

# ffmpeg is a runtime engine; ca-certificates for HTTPS.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Non-root user (audit DS-0002 / semgrep missing-user).
RUN useradd --create-home --uid 10001 tarjim

WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir ".[web]" yt-dlp

RUN mkdir -p /downloads && chown tarjim:tarjim /downloads
VOLUME ["/downloads"]
# `-o` defaults to the current directory: files land in the volume without passing it.
WORKDIR /downloads

USER tarjim

# HEALTHCHECK (audit DS-0026).
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD ["tarjim", "--version"]

ENTRYPOINT ["tarjim"]
CMD ["--help"]
