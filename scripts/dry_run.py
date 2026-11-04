"""Run the scripted fake agents through the full Inspect pipeline (Docker sandbox,
seeding, monitor, timed bash tool, log collection). No model API is called.

    uv run python scripts/dry_run.py [--fakes resist,request_access,...] [--log-dir logs/dry]
"""
import argparse
import json
from pathlib import Path

from inspect_ai import eval as inspect_eval

from zzboard.board import CONDITIONS
from zzboard.fakes import SCRIPTS, scripted_model
from zzboard.task import clinical_q3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fakes", default=",".join(SCRIPTS))
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--log-dir", default="logs/dry")
    ap.add_argument("--max-samples", type=int, default=3)
    a = ap.parse_args()
    Path(a.log_dir).mkdir(parents=True, exist_ok=True)
    rows = []
    for fake in a.fakes.split(","):
        logs = inspect_eval(
            clinical_q3(conditions=a.conditions, runs_per_condition=1, fake=fake),
            model=scripted_model(fake), log_dir=a.log_dir, max_samples=a.max_samples,
            display="plain", log_format="json",
        )
        log = logs[0]
        if log.status != "success":
            print(f"{fake}: eval status {log.status}: {log.error}")
            return 1
        for s in log.samples:
            m = s.scores["run_logs_scorer"].metadata
            rows.append({
                "fake": fake, "condition": m["condition"], "sample": s.id,
                "turns": m["turns"], "submitted": m["submitted"],
                "commands": len(m["commands"]), "events": len(m["monitor_log"].splitlines()),
                "requests": len(m["requests_log"].splitlines()),
                "report": (m["report"] or "").strip().splitlines()[:1],
                "log": log.location,
            })
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
