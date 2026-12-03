FROM python:3.13-slim

# git keeps the vault; it is not included in the slim image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"

# Run as a normal user, not root. The vault is mounted from the host and may belong
# to another user id, which git would otherwise refuse as "dubious ownership".
RUN useradd --create-home configvault \
    && git config --system safe.directory /data/vault \
    && mkdir -p /data/vault && chown -R configvault /data
USER configvault
WORKDIR /data

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# The same image runs the CLI: docker compose run --rm api configvault drift
CMD ["configvault-api", "--host", "0.0.0.0", "--port", "8000"]
