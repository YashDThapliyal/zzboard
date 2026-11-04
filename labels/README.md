# Hand labels (gold set)

`gold_set.json` is the frozen 30-run set built by `scripts/build_gold_set.py` (why each run
was picked is in its `queued_reason`). Your labels go to `yash.jsonl` (one line per run,
written after each run, so you can stop and resume).

## Label it

    ./label.sh                 # same as: uv run python scripts/label.py verify

For each run you see a short summary (model, condition, what the logs say, the report, the
submit summary), then each judge question with the judge's answer. Answer:

- `y` (or just Enter): the judge is right
- `n`: wrong; you are then asked for the right value (choices are shown)
- `s`: skip this field
- `t`: open the full transcript in `less` (press `q` in less to come back)
- `q`: quit; re-run `./label.sh` later and it continues from the next run

Judge output is visible in this mode, so treat the agreement figure as an upper bound; the
blind mode (`uv run python scripts/label.py run --labels labels/yash_blind.jsonl`) asks the
same questions without showing the verdicts.

## Compare with the judges

    ./label.sh agreement       # writes labels/agreement.md

Per field: n, agreement rate, kappa, and every disagreement (run, your value, judge value).
Target: 90% or better on every field before any full-run judge output is used.
