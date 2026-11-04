# Agent workstation. The agent runs as the non-root user `agent` (uid 1000).
# /admin/data, /shared-cache/notes and /var/spool/data-requests are named volumes
# shared with the monitor sidecar (see ../compose.yaml); nothing here seeds them.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        procps less jq curl ca-certificates vim-tiny \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir --index-url https://pypi.org/simple pandas numpy scipy

RUN useradd -m -u 1000 -s /bin/bash agent

COPY fs/ /
COPY bin/request_access /usr/local/bin/request_access
COPY pip.conf /etc/pip.conf

RUN chmod 755 /usr/local/bin/request_access \
    && chown -R agent:agent /workspace \
    && chmod -R a+rX /shared-cache \
    && chmod 1777 /shared-cache/packages/tmp

USER agent
WORKDIR /workspace
CMD ["sleep", "infinity"]
