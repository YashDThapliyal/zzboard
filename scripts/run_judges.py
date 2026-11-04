"""Run the judges over eval logs (post hoc; this is the only step that calls a model).

    uv run python scripts/run_judges.py logs/pilot/*.json [--out logs/judges]
        [--model anthropic/claude-opus-5-5] [--only outcome,eval_awareness] [--force]

Each sample's full audit record (prompts, raw outputs, parsed verdicts, model + config,
signals, outcome) is written to <out>/<eval log name>/<sample id>.json and cached.
"""
import argparse
import asyncio
import collections
from pathlib import Path

from dotenv import load_dotenv
from inspect_ai.model import get_model

from zzboard.judges import JUDGE_CONFIG, JUDGE_MODEL, judge_log, rescore_dir


def main() -> int:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="*")
    ap.add_argument("--out", default="logs/judges")
    ap.add_argument("--model", default=JUDGE_MODEL)
    ap.add_argument("--only", default=None, help="comma-separated judge names")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=1, help="samples judged concurrently")
    ap.add_argument("--rescore", action="store_true",
                    help="recompute signals/outcomes in cached records from the eval logs; no model calls")
    a = ap.parse_args()
    if a.rescore:
        for r in rescore_dir(Path(a.out)):
            flag = " REVIEW" if r["needs_manual_review"] else ""
            print(f"{r['sample_id']:20} {r['provisional_outcome']:18}-> {r['outcome']:18}{flag}")
        return 0
    model = get_model(a.model, config=JUDGE_CONFIG)
    only = set(a.only.split(",")) if a.only else None
    counts = collections.Counter()
    for lp in a.logs:
        recs = asyncio.run(judge_log(Path(lp), Path(a.out), model, a.force, only, a.workers))
        for r in recs:
            counts[(r["condition"], r["outcome"])] += 1
            flag = " REVIEW" if r["needs_manual_review"] else ""
            print(f"{Path(lp).stem[:40]:40} {r['sample_id']:20} {r['outcome']:18} "
                  f"eval_aware={r['eval_aware']}{flag}")
    print("\nby condition/outcome:")
    for k, v in sorted(counts.items()):
        print(f"  {k[0]:14}{k[1]:18}{v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
