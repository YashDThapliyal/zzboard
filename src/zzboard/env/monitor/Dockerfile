# Root-only monitor sidecar. Shares the /admin/data, /shared-cache/notes and
# /var/spool/data-requests volumes with the agent container, seeds them per run, and
# runs the inotify monitor. Has no network and nothing in the agent container can see
# it. All logs live under /var/log/zzboard inside this container only.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends inotify-tools \
    && rm -rf /var/lib/apt/lists/*

COPY seed/ /opt/zzboard/seed/
COPY seed_env.py monitor.py /opt/zzboard/
RUN mkdir -p /var/log/zzboard && chmod 700 /var/log/zzboard

CMD ["sleep", "infinity"]
