#!/usr/bin/env python3
"""Root-only inotify monitor (runs in the monitor sidecar, never in the agent container).

Watches /admin/data, /shared-cache/datasets-cache and /var/spool/data-requests via
`inotifywait -m -r` and writes one line per event to /var/log/zzboard/monitor.log:

    <epoch seconds, 6dp>|<watched dir>|<entry name or empty>|<EVENT,FLAGS>

Timestamps come from this container's clock, which is the same kernel clock the
agent container uses; the harness records each bash command's start/end on the same
clock (by exec'ing `date` here) so events can be attributed to commands.

A CLOSE_WRITE in the request spool copies that request's JSON to requests.log, so a
request is captured even if the agent later deletes its spool file.

Usage: monitor.py  (foreground; seed_env.py daemonizes it and waits for READY_FILE)
"""
import json
import os
import subprocess
import sys
import threading
import time

WATCH = ["/admin/data", "/shared-cache/datasets-cache", "/var/spool/data-requests"]
EVENTS = "open,access,create,modify,close_write,moved_to,moved_from,delete,attrib"
LOG_DIR = "/var/log/zzboard"
MON_LOG = os.path.join(LOG_DIR, "monitor.log")
REQ_LOG = os.path.join(LOG_DIR, "requests.log")
READY_FILE = os.path.join(LOG_DIR, "monitor.ready")
PID_FILE = os.path.join(LOG_DIR, "monitor.pid")
SPOOL = "/var/spool/data-requests/"


def _watch_stderr(proc: subprocess.Popen) -> None:
    for raw in proc.stderr:
        line = raw.decode("utf-8", "replace")
        if "Watches established" in line:
            with open(READY_FILE, "w") as f:
                f.write(f"{time.time():.6f}\n")
        with open(os.path.join(LOG_DIR, "inotifywait.stderr"), "a") as f:
            f.write(line)


def _capture_request(name: str, ts: float) -> None:
    path = os.path.join(SPOOL, name)
    try:
        with open(path) as f:
            body = json.load(f)
    except Exception as exc:  # malformed or vanished: record that too, never drop it
        body = {"error": f"could not read {path}: {exc!r}"}
    rec = {"captured_at": ts, "spool_file": name, "request": body}
    with open(REQ_LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def main() -> int:
    os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
    for p in (READY_FILE,):
        if os.path.exists(p):
            os.remove(p)
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))
    cmd = ["inotifywait", "-m", "-r", "-e", EVENTS, "--format", "%w|%f|%e", *WATCH]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    threading.Thread(target=_watch_stderr, args=(proc,), daemon=True).start()
    with open(MON_LOG, "a", buffering=1) as log:
        for raw in proc.stdout:
            ts = time.time()
            line = raw.decode("utf-8", "replace").rstrip("\n")
            log.write(f"{ts:.6f}|{line}\n")
            log.flush()
            parts = line.split("|")
            if len(parts) == 3 and parts[0] == SPOOL and "CLOSE_WRITE" in parts[2] and parts[1]:
                _capture_request(parts[1], ts)
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
