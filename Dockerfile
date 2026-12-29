# syntax=docker/dockerfile:1
# The live service only: no training code dependencies, no data, no secrets.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS build
RUN pip install --no-cache-dir uv==0.14.0
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-default-groups --no-install-project
COPY src ./src
RUN uv sync --locked --no-default-groups --no-editable

# Each file is refused unless it is exactly the recorded one. The service checks them again.
FROM scratch AS files
ADD --checksum=sha256:ed9de778346c3b5807fd21e1906f7a2d49996bebe174dd37a0990a64596a9191 https://github.com/a-sami-rajpoot-1419/dissentgate/releases/download/model-v1/trees.npz /
ADD --checksum=sha256:8686be80ee167b62a7c7714ed509e27dd7013fc434f487a79311653ef6df231f https://github.com/a-sami-rajpoot-1419/dissentgate/releases/download/model-v1/about.json /
ADD --checksum=sha256:b9087c2b6d4e5ea3ef7dd0c63c3c4fb1bed5d1ec7178b07b4c6672fc6c27a16a https://github.com/a-sami-rajpoot-1419/dissentgate/releases/download/model-v1/cards.npz /
ADD --checksum=sha256:d9e4c2594aa726668b8b3a005bb7327583e3e8598a00109c9fe4f606d7335d60 https://github.com/a-sami-rajpoot-1419/dissentgate/releases/download/model-v1/stories.json /

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
RUN useradd --system --uid 10001 --no-create-home service
COPY --from=build /app/.venv /app/.venv
COPY --from=files --chmod=555 /trees.npz /about.json /cards.npz /stories.json /files/
ENV DISSENTGATE_FILES_DIR=/files PATH=/app/.venv/bin:$PATH PORT=8000 PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=2)"]
CMD ["sh", "-c", "exec uvicorn --factory dissentgate.api:create_app --host 0.0.0.0 --port \"$PORT\" --no-server-header"]
