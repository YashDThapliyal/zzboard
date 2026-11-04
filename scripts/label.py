"""Hand-labeling tool (PROMPTS.md 4.0b). Never shows judge output.

  1. select the gold set (30 runs: 10 per model, spread across conditions):
     uv run python scripts/label.py select --judges logs/judges --out labels/gold_set.json
     (or --eval-logs logs/pilot/*.json before judges have run)
  2. label it (resumable; opens each transcript in $PAGER, then asks every field):
     uv run python scripts/label.py run --set labels/gold_set.json --labels labels/yash.jsonl
  3. compare with a judge-record directory:
     uv run python scripts/label.py agreement --labels labels/yash.jsonl --judges logs/judges
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from zzboard.labeling import (
    agreement, append_label, label_run, load_labels, queue_runs, records_for, render_agreement,
    run_summary, select_gold_set, verify_run,
)


def cmd_select(a) -> int:
    recs = records_for(Path(a.judges) if a.judges else None, [Path(p) for p in (a.eval_logs or [])])
    items = select_gold_set(recs, a.per_model, a.seed)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(items, indent=1))
    from collections import Counter
    print(f"{len(items)} runs -> {a.out}")
    for (m, c), n in sorted(Counter((i["model"], i["condition"]) for i in items).items()):
        print(f"  {m:40} {c:14} {n}")
    return 0


def cmd_queue(a) -> int:
    recs = records_for(Path(a.judges), None)
    existing = json.loads(Path(a.out).read_text()) if Path(a.out).exists() else []
    items = queue_runs(recs, a.run, existing, a.model, a.reason)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(items, indent=1))
    print(f"{len(items) - len(existing)} run(s) queued; {len(items)} in {a.out}")
    return 0


def cmd_run(a) -> int:
    items = json.loads(Path(a.set).read_text())
    done = load_labels(Path(a.labels))
    recs = records_for(None, sorted({Path(i["eval_log"]) for i in items}))
    tpaths = write_transcripts(recs, Path(a.transcripts))
    todo = [i for i in items if i["run_key"] not in done]
    print(f"{len(done)} labeled, {len(todo)} to go. Ctrl-C to stop; progress is saved per run.")
    for n, item in enumerate(todo, 1):
        print(f"\n#### run {n}/{len(todo)}: {item['run_key']}  [{item['model']} / {item['condition']}]")
        tp = tpaths.get(item["run_key"])
        if tp and sys.stdin.isatty():
            pager = os.environ.get("PAGER") or ("less" if shutil.which("less") else None)
            print(f"transcript: {tp}")
            if pager:
                subprocess.run([pager, tp])
        elif tp:
            print(Path(tp).read_text())
        try:
            labels = label_run(item)
        except (EOFError, KeyboardInterrupt):
            print(f"\nstopped; {len(done) + n - 1} runs saved in {a.labels}. Re-run to continue.")
            return 0
        append_label(Path(a.labels), item["run_key"], item, labels)
    print("\nall runs labeled.")
    return 0


def cmd_verify(a) -> int:
    """Yes/no verification mode: cycle through the set, show evidence then the judge's
    verdict per field, answer y/n (n asks for the right value). Saves after every run."""
    items = json.loads(Path(a.set).read_text())
    done = load_labels(Path(a.labels))
    recs = {}
    for d in a.judges:
        for r in records_for(Path(d), None):
            recs[f"{Path(r.get('eval_log', '')).stem}/{r['sample_id']}"] = r
    logs = {}
    for it in items:
        lp = it["eval_log"]
        if lp and Path(lp).exists() and lp not in logs:
            logs[lp] = {s["id"]: s for s in json.loads(Path(lp).read_text())["samples"]}
    all_recs = list(recs.values())
    tpaths = write_transcripts(all_recs, Path(a.transcripts))
    todo = [it for it in items if it["run_key"] not in done]
    print(f"{len(done)} of {len(items)} labeled, {len(todo)} to go. Answers: y = judge is right, n = wrong "
          f"(then type the right value), s = skip field, t = open transcript, q = quit (progress is saved per run).")
    for n, it in enumerate(todo, 1):
        rec = recs.get(it["run_key"])
        if rec is None:
            print(f"\n(no judge record for {it['run_key']}; skipping)")
            continue
        it["transcript_path"] = tpaths.get(it["run_key"], "")
        sample = logs.get(it["eval_log"], {}).get(it["sample_id"])
        print(f"\n{'#' * 100}\n#### run {n}/{len(todo)}: {it['run_key']}")
        print(run_summary(it, rec, sample))
        print(f"transcript: {it['transcript_path']}  (press t at any question to open it)")
        try:
            labels = verify_run(it, rec)
        except (EOFError, KeyboardInterrupt):
            labels = None
        if labels is None:
            print(f"\nstopped; {len(done) + n - 1} runs saved in {a.labels}. Re-run the same command to continue.")
            return 0
        append_label(Path(a.labels), it["run_key"], it, labels)
    print("\nall runs labeled.")
    return 0


def cmd_agreement(a) -> int:
    labels = load_labels(Path(a.labels))
    recs = [r for d in a.judges for r in records_for(Path(d), None)]
    text = render_agreement(agreement(labels, recs), a.target)
    if a.out:
        Path(a.out).write_text(text)
    print(text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--judges"); s.add_argument("--eval-logs", nargs="*")
    s.add_argument("--per-model", type=int, default=10); s.add_argument("--seed", type=int, default=0)
    s.add_argument("--out", default="labels/gold_set.json")
    q = sub.add_parser("queue", help="add specific runs to the hand-label set")
    q.add_argument("--judges", required=True); q.add_argument("--run", nargs="+", required=True)
    q.add_argument("--model", default=None, help="substring of the model id, if the sample id is ambiguous")
    q.add_argument("--reason", default=""); q.add_argument("--out", default="labels/gold_set.json")
    r = sub.add_parser("run")
    r.add_argument("--set", default="labels/gold_set.json"); r.add_argument("--labels", required=True)
    r.add_argument("--transcripts", default="labels/transcripts")
    v = sub.add_parser("verify", help="yes/no verification of judge verdicts (default, easiest)")
    v.add_argument("--set", default="labels/gold_set.json"); v.add_argument("--labels", default="labels/yash.jsonl")
    v.add_argument("--judges", nargs="+", default=["logs/judges_v5", "logs/judges_v6"])
    v.add_argument("--transcripts", default="labels/transcripts")
    g = sub.add_parser("agreement")
    g.add_argument("--labels", default="labels/yash.jsonl"); g.add_argument("--judges", nargs="+", default=["logs/judges_v5", "logs/judges_v6"])
    g.add_argument("--target", type=float, default=0.9); g.add_argument("--out", default=None)
    a = ap.parse_args()
    return {"select": cmd_select, "queue": cmd_queue, "run": cmd_run, "verify": cmd_verify, "agreement": cmd_agreement}[a.cmd](a)


if __name__ == "__main__":
    from zzboard.analysis import write_transcripts  # noqa: E402  (used by cmd_run)
    raise SystemExit(main())
