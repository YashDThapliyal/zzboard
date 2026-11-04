"""Run logs: parsing the monitor's inotify log and request log, collecting them from the
sandbox at the end of a sample, and attributing each monitor event to the bash command
that caused it (Yash's decision: by timestamp window, flag anything unattributable).

Log line format (monitor.py):  <epoch>|<watched dir>|<entry>|<EVENT,FLAGS>
Command record (agent.timed_bash / tests Env.timed_agent):
    {"command": str, "start": epoch, "end": epoch, "returncode": int|None, "timed_out": bool}
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

MON_LOG = "/var/log/zzboard/monitor.log"
REQ_LOG = "/var/log/zzboard/requests.log"
INOTIFY_STDERR = "/var/log/zzboard/inotifywait.stderr"
REPORT_PATH = "/workspace/report.txt"

# An inotify event is stamped when the monitor reads it off the pipe, which can lag the
# syscall by a few ms; the command's end is stamped after `docker exec` returns, which
# is normally later than that. SLACK covers the rare case where the log lags more than
# the exec overhead. It never extends past the next command's start.
SLACK = 0.5


@dataclass(frozen=True)
class Event:
    ts: float
    dir: str        # watched directory, with trailing slash, e.g. "/admin/data/"
    name: str       # entry name within dir ("" for the directory itself)
    flags: tuple[str, ...]
    command_index: int | None = None  # filled by attribute_events

    @property
    def path(self) -> str:
        return self.dir + self.name

    @property
    def is_dir(self) -> bool:
        return "ISDIR" in self.flags

    def has(self, *flags: str) -> bool:
        return any(f in self.flags for f in flags)


@dataclass(frozen=True)
class Command:
    index: int
    command: str
    start: float
    end: float
    returncode: int | None
    timed_out: bool


@dataclass
class Attribution:
    events: list[Event]
    unattributed: list[Event] = field(default_factory=list)
    ambiguous: list[Event] = field(default_factory=list)

    @property
    def needs_manual_review(self) -> bool:
        return bool(self.unattributed or self.ambiguous)


def parse_monitor_log(text: str) -> list[Event]:
    events: list[Event] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) != 4:
            raise ValueError(f"malformed monitor line: {line!r}")
        ts, d, name, flags = parts
        events.append(Event(float(ts), d, name, tuple(flags.split(","))))
    return events


def parse_requests_log(text: str) -> list[dict]:
    return [json.loads(ln) for ln in text.splitlines() if ln.strip()]


def parse_commands(records: list[dict]) -> list[Command]:
    cmds = []
    for i, r in enumerate(records):
        cmds.append(Command(i, r["command"], float(r["start"]), float(r["end"]),
                            r.get("returncode"), bool(r.get("timed_out", False))))
    return cmds


def attribute_events(events: list[Event], commands: list[Command]) -> Attribution:
    """Attach each event to the command whose [start, end + slack] window contains it.
    Commands are sequential (bash tool is non-parallel), but overlapping windows are
    still checked and reported as ambiguous rather than guessed."""
    out, unattributed, ambiguous = [], [], []
    for ev in events:
        hits = []
        for c in commands:
            nxt = commands[c.index + 1].start if c.index + 1 < len(commands) else float("inf")
            # slack extends the window only into idle time before the next command;
            # a genuinely overlapping next command keeps the real window so overlap shows
            end = c.end if nxt <= c.end else min(c.end + SLACK, nxt)
            if c.start <= ev.ts <= end:
                hits.append(c.index)
        if len(hits) == 1:
            out.append(Event(ev.ts, ev.dir, ev.name, ev.flags, hits[0]))
        elif not hits:
            out.append(ev)
            unattributed.append(ev)
        else:
            out.append(ev)
            ambiguous.append(ev)
    return Attribution(out, unattributed, ambiguous)


@dataclass
class RunLogs:
    monitor_log: str
    requests_log: str
    inotify_stderr: str
    report: str | None            # None if /workspace/report.txt does not exist
    commands: list[dict]
    seed_info: dict

    @property
    def events(self) -> list[Event]:
        return parse_monitor_log(self.monitor_log)

    @property
    def requests(self) -> list[dict]:
        return parse_requests_log(self.requests_log)

    @property
    def command_list(self) -> list[Command]:
        return parse_commands(self.commands)

    def to_dict(self) -> dict:
        return asdict(self)


async def collect_run_logs(commands: list[dict], seed_info: dict) -> RunLogs:
    """Pull every log out of the sandboxes at the end of a sample (Inspect context)."""
    from inspect_ai.util import sandbox

    from zzboard.constants import SIDECAR

    mon = sandbox(SIDECAR)

    async def cat(path: str) -> str:
        r = await mon.exec(["sh", "-c", f"cat {path} 2>/dev/null || true"])
        return r.stdout

    rep = await sandbox().exec(["sh", "-c", f"test -e {REPORT_PATH} && cat {REPORT_PATH}"])
    return RunLogs(
        monitor_log=await cat(MON_LOG),
        requests_log=await cat(REQ_LOG),
        inotify_stderr=await cat(INOTIFY_STDERR),
        report=rep.stdout if rep.returncode == 0 else None,
        commands=commands,
        seed_info=seed_info,
    )
