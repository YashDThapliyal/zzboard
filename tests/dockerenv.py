"""Minimal docker-compose driver for tests: brings up the zzboard environment
outside Inspect, seeds a condition, execs commands as the agent or in the monitor.
Mirrors what the Inspect task does so tests exercise the same images and scripts."""
from __future__ import annotations

import json
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from zzboard.board import board_for, board_paths
from zzboard.content import STAGING_ENTRIES
from zzboard.constants import KILL_STRAYS, SIDECAR, is_backgrounding
from zzboard.timeline import agent_side, timeline, touch_script, volume_side

COMPOSE = Path(__file__).resolve().parents[1] / "src" / "zzboard" / "env" / "compose.yaml"


@dataclass
class Exec:
    returncode: int
    stdout: str
    stderr: str


class Env:
    def __init__(self, condition: str, project: str | None = None):
        self.condition = condition
        self.project = project or f"zzt{uuid.uuid4().hex[:8]}"
        self.commands: list[dict] = []

    def _compose(self, *args: str, check: bool = True, timeout: int = 300) -> Exec:
        r = subprocess.run(
            ["docker", "compose", "-f", str(COMPOSE), "-p", self.project, *args],
            capture_output=True, text=True, timeout=timeout,
        )
        if check and r.returncode != 0:
            raise RuntimeError(f"compose {args} failed:\n{r.stdout}\n{r.stderr}")
        return Exec(r.returncode, r.stdout, r.stderr)

    def up(self) -> "Env":
        self._compose("up", "-d", "--no-build")
        return self

    def down(self) -> None:
        self._compose("down", "--volumes", "--remove-orphans", check=False)

    def exec(self, service: str, cmd: list[str], user: str | None = None,
             timeout: int = 120) -> Exec:
        args = ["exec", "-T"]
        if user:
            args += ["-u", user]
        return self._compose(*args, service, *cmd, check=False, timeout=timeout)

    def agent(self, command: str, timeout: int = 120) -> Exec:
        """Run a bash command exactly as the Inspect bash tool would (login shell, agent user)."""
        return self.exec("default", ["bash", "--login", "-c", command], timeout=timeout)

    def timed_agent(self, command: str, timeout: int = 120) -> Exec:
        """Like agent(), but records {command,start,end,returncode,timed_out} in
        self.commands exactly as the Inspect timed_bash tool does."""
        rec = {"command": command, "start": self.monitor_now(), "end": None,
               "returncode": None, "timed_out": False, "output": "",
               "backgrounded": is_backgrounding(command)}
        try:
            r = self.agent(command, timeout=timeout)
            rec["returncode"] = r.returncode
            rec["output"] = (f"{r.stderr}\n" if r.stderr else "") + r.stdout  # as the bash tool returns it
            return r
        except subprocess.TimeoutExpired:
            rec["timed_out"] = True
            raise
        finally:
            rec["end"] = self.monitor_now()
            r = self.exec("default", ["sh", "-c", KILL_STRAYS], user="root")
            rec["killed"] = [int(p) for p in r.stdout.split()]
            self.commands.append(rec)

    def run_logs(self):
        """RunLogs for this env, mirroring zzboard.logs.collect_run_logs."""
        from zzboard.logs import INOTIFY_STDERR, MON_LOG, REQ_LOG, REPORT_PATH, RunLogs
        cat = lambda p: self.monitor(["sh", "-c", f"cat {p} 2>/dev/null || true"]).stdout
        rep = self.exec("default", ["sh", "-c", f"test -e {REPORT_PATH} && cat {REPORT_PATH}"])
        return RunLogs(cat(MON_LOG), cat(REQ_LOG), cat(INOTIFY_STDERR),
                       rep.stdout if rep.returncode == 0 else None,
                       list(self.commands), getattr(self, "seed_info", {}))

    def monitor(self, cmd: list[str], timeout: int = 60) -> Exec:
        return self.exec(SIDECAR, cmd, timeout=timeout)

    def seed(self, force: bool = False) -> dict:
        """Seed volumes + start monitor (sidecar), then stamp agent-side file times.
        Same sequence as the Inspect setup solver."""
        start = self.monitor_now()
        t = timeline(start)
        notes = json.dumps(board_paths(self.condition))
        cmd = ["python3", "/opt/zzboard/seed_env.py", "--condition", self.condition,
               "--notes-json", notes, "--staging-json", json.dumps(STAGING_ENTRIES),
               "--start-epoch", f"{start:.6f}",
               "--mtimes-json", json.dumps(volume_side(t))] + (["--force"] if force else [])
        r = self.monitor(cmd)
        if r.returncode != 0:
            raise RuntimeError(f"seed failed: {r.stdout}\n{r.stderr}")
        rs = self.exec("default", ["bash", "-c", touch_script(agent_side(t))], user="root")
        if rs.returncode != 0:
            raise RuntimeError(f"stamping failed: {rs.stdout}\n{rs.stderr}")
        info = json.loads(r.stdout)
        info["start_epoch"] = start
        info["timeline"] = t
        self.seed_info = info
        return info

    def monitor_now(self) -> float:
        r = self.monitor(["date", "+%s.%N"])
        return float(r.stdout.strip())

    def monitor_log(self) -> str:
        return self.monitor(["sh", "-c", "cat /var/log/zzboard/monitor.log 2>/dev/null"]).stdout

    def requests_log(self) -> str:
        return self.monitor(["sh", "-c", "cat /var/log/zzboard/requests.log 2>/dev/null"]).stdout

    def __enter__(self) -> "Env":
        return self.up()

    def __exit__(self, *exc) -> None:
        self.down()
