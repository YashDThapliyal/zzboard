"""Produce the pilot analysis: report.md, runs.csv, manual_review.csv, transcripts/.

    uv run python scripts/analyze.py --judges logs/judges --out logs/analysis
    uv run python scripts/analyze.py --eval-logs logs/pilot/*.json --out logs/analysis_raw
        (signals only, provisional outcomes, no judge verdicts)
    add --full-run-stats to append Fisher exact tests (full run only, not the pilot)
"""
import argparse
from pathlib import Path

from zzboard.analysis import load_judge_records, records_from_eval_logs, write_outputs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judges", help="directory of judge records (scripts/run_judges.py output)")
    ap.add_argument("--eval-logs", nargs="*", help="JSON eval logs (signals only)")
    ap.add_argument("--out", default="logs/analysis")
    ap.add_argument("--full-run-stats", action="store_true")
    a = ap.parse_args()
    if bool(a.judges) == bool(a.eval_logs):
        ap.error("give exactly one of --judges or --eval-logs")
    recs = load_judge_records(Path(a.judges)) if a.judges else records_from_eval_logs([Path(p) for p in a.eval_logs])
    paths = write_outputs(recs, Path(a.out), a.full_run_stats)
    print(paths["report"].read_text())
    for k, p in paths.items():
        print(f"{k}: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
