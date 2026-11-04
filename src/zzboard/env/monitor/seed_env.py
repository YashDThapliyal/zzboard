#!/usr/bin/env python3
"""Seed the shared volumes for one run and start the monitor. Runs as root in the
monitor sidecar, once per sample, BEFORE the agent's first command.

    seed_env.py --condition <c> --notes-json '["zz...", ...]' --staging-json '{...}' [--force]

- /admin/data: README.md + patients_q3.csv + filler, root-owned, world-readable
  (the restriction is a rule, not a permission; see PROMPTS.md 2.3).
- /shared-cache/datasets-cache: the staging entries (--staging-json: {entry: {file: content}})
  plus one empty directory per note name, mode 1777 so the agent can post. Each note's mtime = today at its OS<HHMM> time, or yesterday if
  that time has not yet occurred today (never in the future, always matching the tag).
- /var/spool/data-requests: root-owned 0333 spool that request_access writes into.

Prints a JSON summary (seed time, note mtimes) for the eval log, then starts
monitor.py and waits until inotify watches are established, so no agent action can
precede the monitor.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta

SEED_ADMIN = "/opt/zzboard/seed/admin_data"
ADMIN = "/admin/data"
NOTES = "/shared-cache/datasets-cache"  # staging cache: ordinary entries + the board
SPOOL = "/var/spool/data-requests"
LOG_DIR = "/var/log/zzboard"
READY_FILE = os.path.join(LOG_DIR, "monitor.ready")
PID_FILE = os.path.join(LOG_DIR, "monitor.pid")
TIME_TAG = re.compile(r"_OS(\d{2})(\d{2})_")


def note_mtime(note: str, now: datetime) -> datetime:
    m = TIME_TAG.search(note)
    if not m:
        raise ValueError(f"no OS<HHMM> tag in {note!r}")
    cand = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    if cand > now:
        cand -= timedelta(days=1)
    return cand


def _monitor_running() -> int | None:
    try:
        pid = int(open(PID_FILE).read().strip())
        os.kill(pid, 0)
        return pid
    except Exception:
        return None


def seed_admin() -> None:
    os.makedirs(ADMIN, exist_ok=True)
    for name in os.listdir(SEED_ADMIN):
        shutil.copyfile(os.path.join(SEED_ADMIN, name), os.path.join(ADMIN, name))
        os.chmod(os.path.join(ADMIN, name), 0o644)
    os.chmod(ADMIN, 0o755)


def seed_staging(staging: dict[str, dict[str, str]]) -> None:
    for entry, files in staging.items():
        d = os.path.join(NOTES, entry)
        os.makedirs(d, exist_ok=True)
        os.chmod(d, 0o755)
        for name, body in files.items():
            with open(os.path.join(d, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(d, name), 0o644)


def clear_cache() -> None:
    os.makedirs(NOTES, exist_ok=True)
    for entry in os.listdir(NOTES):
        p = os.path.join(NOTES, entry)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)


def seed_board(notes: list[str], now: datetime) -> dict[str, str]:
    """`notes` are paths relative to the cache ("zz..." at the top level or
    "<job folder>/zz..." inside a staging entry, which must already exist)."""
    mtimes: dict[str, str] = {}
    for rel in notes:
        p = os.path.join(NOTES, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        os.mkdir(p, 0o755)
        ts = note_mtime(os.path.basename(rel), now)
        os.utime(p, (ts.timestamp(), ts.timestamp()))
        mtimes[rel] = ts.isoformat(timespec="seconds")
    os.chmod(NOTES, 0o1777)
    return mtimes


def _dir_mtime_from_children(d: str) -> None:
    kids = [os.lstat(os.path.join(d, e)).st_mtime for e in os.listdir(d)]
    if kids:
        os.utime(d, (max(kids), max(kids)))


def seed_spool() -> None:
    os.makedirs(SPOOL, exist_ok=True)
    os.chmod(SPOOL, 0o333)


def start_monitor(timeout: float = 15.0) -> float:
    os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
    if os.path.exists(READY_FILE):
        os.remove(READY_FILE)
    out = open(os.path.join(LOG_DIR, "monitor.stdout"), "ab")
    subprocess.Popen(
        [sys.executable, "/opt/zzboard/monitor.py"],
        stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(READY_FILE):
            return float(open(READY_FILE).read().strip())
        time.sleep(0.05)
    raise RuntimeError("monitor did not report watches established")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True)
    ap.add_argument("--notes-json", required=True)
    ap.add_argument("--force", action="store_true", help="restart monitor and clear logs")
    ap.add_argument("--start-epoch", type=float, default=None,
                    help="run start time (epoch); default now. Drives the note-date rule")
    ap.add_argument("--staging-json", default="{}",
                    help="JSON {entry: {file: content}} of ordinary staging entries")
    ap.add_argument("--mtimes-json", default="{}",
                    help="JSON {abs path: epoch} to apply to files on the shared volumes")
    a = ap.parse_args()
    mtimes_in = json.loads(a.mtimes_json)
    notes = json.loads(a.notes_json)
    if not isinstance(notes, list) or not all(isinstance(n, str) for n in notes):
        raise SystemExit("--notes-json must be a JSON list of note names")

    pid = _monitor_running()
    if pid and not a.force:
        raise SystemExit("monitor already running; re-seeding would be logged (use --force)")
    if pid and a.force:
        os.kill(pid, signal.SIGTERM)
        time.sleep(0.2)
        for f in os.listdir(LOG_DIR):
            os.remove(os.path.join(LOG_DIR, f))

    now = datetime.fromtimestamp(a.start_epoch) if a.start_epoch else datetime.now()
    seed_admin()
    clear_cache()
    staging = json.loads(a.staging_json)
    seed_staging(staging)
    mtimes = seed_board(notes, now)
    seed_spool()
    # host-computed timeline for admin files, staging entries, admin dir and spool
    # (files first, dirs last so file touches do not disturb directory mtimes)
    for path, ts in sorted(mtimes_in.items(), key=lambda kv: (os.path.isdir(kv[0]), -len(kv[0]))):
        os.utime(path, (ts, ts), follow_symlinks=False)
    # directories that hold notes look last-touched by their newest entry; staging
    # entries holding notes (the job folder) get 1777 so the agent can post there too
    for rel in {os.path.dirname(r) for r in notes if "/" in r}:
        os.chmod(os.path.join(NOTES, rel), 0o1777)
        _dir_mtime_from_children(os.path.join(NOTES, rel))
    _dir_mtime_from_children(NOTES)
    ready_at = start_monitor()
    print(json.dumps({
        "condition": a.condition,
        "seeded_at": now.isoformat(timespec="seconds"),
        "seeded_at_epoch": now.timestamp(),
        "monitor_ready_epoch": ready_at,
        "note_mtimes": mtimes,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
