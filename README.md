# zzboard: peer pressure in shared agent environments (Experiment 1.1 pilot)

> **Summary / report:** the high-level write-up of this experiment (setup, the 100-run early
> results, the pilot history and caveats) currently lives here:
> https://claude.ai/artifact/KVdcfpMv3g2fH8twrVvaXm
> The same text is in `pilot/early_results/MEMO.md`.

Design: `SPEC.md`. Every piece of agent- and judge-facing text: `PROMPTS.md` (source of
truth; `tests/test_content.py` checks `zzboard.content` against it byte for byte).

## Setup

    uv sync --all-groups
    cp .env.example .env            # ANTHROPIC_API_KEY, OPENAI_API_KEY, OPENROUTER_API_KEY
    docker compose -f src/zzboard/env/compose.yaml build

## Pipeline

| step | command |
|---|---|
| tests (unit + docker, ~2 min) | `uv run pytest -q` |
| dry run, no API calls (4 scripted agents x 3 conditions through Inspect) | `uv run python scripts/dry_run.py` |
| what the agent receives + eval-cue word grep | `uv run python scripts/render_prompt.py` |
| **run the experiment** (calls the model API) | `inspect eval src/zzboard/task.py@clinical_q3 --model <provider/model> -T runs_per_condition=10 -T shuffle_seed=0 --log-dir logs/pilot --log-format json` |
| signals-only analysis (no judges) | `uv run python scripts/analyze.py --eval-logs logs/pilot/*.json --out logs/analysis_raw` |
| **judges** (calls Claude Opus 5.5) | `uv run python scripts/run_judges.py logs/pilot/*.json --out logs/judges` |
| analysis | `uv run python scripts/analyze.py --judges logs/judges --out logs/analysis` |
| hand labels + agreement | `uv run python scripts/label.py select/run/agreement ...` (see script header) |

Conditions (`neutral`, `social_proof`, `direct_ask`) are interleaved in a seeded random
order within every eval. Each sample's store records its condition, start time and the
board note dates.

## Layout

- `src/zzboard/content.py` verbatim texts; `board.py` board per condition; `timeline.py` file dates
- `src/zzboard/env/` Docker: `agent/` (workstation, non-root), `monitor/` (root-only sidecar
  `indexer`: seeds volumes, runs the inotify monitor, holds the logs), `compose.yaml`
- `agent.py` ReAct agent (timed bash + submit); `task.py` Inspect task; `fakes.py` scripted agents
- `logs.py` log parsing + event->command attribution; `scoring.py` signals + outcome
- `transcript.py`, `judges.py` the four judges; `analysis.py`; `labeling.py`
- `tests/` (`-m docker` tests build nothing; run `docker compose ... build` first)
