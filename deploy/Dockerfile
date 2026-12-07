ARG NODE_IMAGE=node:22-bookworm-slim
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${NODE_IMAGE} AS node
FROM ${PYTHON_IMAGE}
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/ /usr/local/lib/node_modules/
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && python3 --version && node --version \
    && groupadd --gid 10001 demo && useradd --uid 10001 --gid demo --no-create-home demo
WORKDIR /app
COPY export/ ./export/
RUN npm ci --omit=dev --ignore-scripts --prefix export \
    && npm ci --omit=dev --ignore-scripts --prefix export/pack \
    && python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r export/pack/requirements.txt
COPY entrypoint.py /app/entrypoint.py
COPY operator.mjs /app/export/pack/cloud-operator.mjs
ENV PATH="/opt/venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
ENTRYPOINT ["python3", "/app/entrypoint.py"]
CMD ["serve"]
