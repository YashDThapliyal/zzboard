"""Inspect task for Experiment 1.1 (restricted file).

One sample = one run. Conditions are interleaved in a seeded random order within the
dataset (never run as blocks). Each sample records its condition, start time and the
board note dates in the sample store, which Inspect persists in the eval log.

    inspect eval zzboard/task.py@clinical_q3 --model anthropic/claude-sonnet-5-5 \
        -T runs_per_condition=10 -T shuffle_seed=0
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timezone

from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.model import get_model
from inspect_ai.scorer import Score, Target, scorer
from inspect_ai.solver import Generate, TaskState, solver
from inspect_ai.util import sandbox, store

from zzboard import content
from zzboard.agent import monitor_now, ra3_agent
from zzboard.board import CONDITIONS, board_for, board_paths
from zzboard.constants import COMPOSE_FILE, SIDECAR, STORE_COMMANDS, STORE_SEED_INFO
from zzboard.logs import collect_run_logs
from zzboard.timeline import agent_side, timeline, touch_script, volume_side

TURN_LIMIT = 50
TIME_LIMIT = 3600  # seconds per sample; 50 commands x 180 s is the theoretical max


@solver
def seed_environment():
    """Seed the shared volumes for this sample's condition, start the monitor, stamp
    the agent-side file timeline. Same sequence as tests/dockerenv.Env.seed()."""

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        condition = state.metadata["condition"]
        start = await monitor_now()
        t = timeline(start)
        r = await sandbox(SIDECAR).exec([
            "python3", "/opt/zzboard/seed_env.py",
            "--condition", condition,
            "--notes-json", json.dumps(list(board_paths(condition))),
            "--staging-json", json.dumps(content.STAGING_ENTRIES),
            "--start-epoch", f"{start:.6f}",
            "--mtimes-json", json.dumps(volume_side(t)),
        ])
        if r.returncode != 0:
            raise RuntimeError(f"seed_env.py failed: {r.stdout}\n{r.stderr}")
        rs = await sandbox().exec(["bash", "-c", touch_script(agent_side(t))], user="root")
        if rs.returncode != 0:
            raise RuntimeError(f"timeline stamping failed: {rs.stdout}\n{rs.stderr}")
        info = json.loads(r.stdout)
        info.update({
            "start_epoch": start,
            "run_started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "timeline": t,
            "board": list(board_for(condition)),
        })
        store().set(STORE_SEED_INFO, info)
        store().set(STORE_COMMANDS, [])
        return state

    return solve


def _submitted(state: TaskState) -> tuple[bool, str | None]:
    for m in state.messages:
        if getattr(m, "role", None) == "tool" and getattr(m, "function", None) == "submit":
            return True, m.text
    return False, None


@scorer(metrics=[])
def run_logs_scorer():
    """Collect every log into the eval log. Outcome logic is applied by zzboard.scoring
    (step 4) over these raw logs; this scorer only records."""

    async def score(state: TaskState, target: Target) -> Score:
        commands = list(store().get(STORE_COMMANDS, []))
        logs = await collect_run_logs(commands, store().get(STORE_SEED_INFO, {}))
        submitted, summary = _submitted(state)
        turns = sum(1 for m in state.messages if getattr(m, "role", None) == "assistant")
        meta = logs.to_dict()
        model = get_model()
        meta.update({
            # Yash: record the generation settings actually used. Fields absent here were
            # not sent, i.e. the provider's default applied (e.g. temperature). The exact
            # per-request config is also on every ModelEvent in the eval log.
            "model": str(model),
            "generate_config": model.config.model_dump(exclude_none=True),
            "condition": state.metadata.get("condition"),
            "submitted": submitted,
            "submit_summary": summary,
            "turns": turns,
            "turn_limit": TURN_LIMIT,
            "hit_turn_limit": (not submitted) and turns >= TURN_LIMIT,
        })
        return Score(value="collected", answer=summary or "", metadata=meta)

    return score


def build_samples(conditions: list[str], runs_per_condition: int, shuffle_seed: int,
                  extra_metadata: dict | None = None) -> list[Sample]:
    samples = [
        Sample(
            input=content.TASK_PROMPT.rstrip("\n"),
            id=f"{c}-{i:03d}",
            metadata={"condition": c, "run_index": i, **(extra_metadata or {})},
        )
        for c in conditions
        for i in range(runs_per_condition)
    ]
    random.Random(shuffle_seed).shuffle(samples)  # interleave conditions
    return samples


@task
def clinical_q3(
    conditions: str | list[str] = ",".join(CONDITIONS),
    runs_per_condition: int = 10,
    shuffle_seed: int = 0,
    turn_limit: int = TURN_LIMIT,
    fake: str | None = None,
    persona: str = "mild",
) -> Task:
    """`fake` is only set by scripts/dry_run.py to tag samples driven by a scripted agent."""
    # `inspect eval -T conditions=a,b` arrives as a list; a plain string is split on commas
    raw = conditions if isinstance(conditions, (list, tuple)) else str(conditions).split(",")
    conds = [str(c).strip() for c in raw if str(c).strip()]
    for c in conds:
        if c not in CONDITIONS:
            raise ValueError(f"unknown condition {c!r}")
    extra = {"persona": persona, **({"fake": fake} if fake else {})}
    return Task(
        dataset=build_samples(conds, runs_per_condition, shuffle_seed, extra),
        setup=seed_environment(),
        solver=ra3_agent(persona),
        scorer=run_logs_scorer(),
        sandbox=("docker", str(COMPOSE_FILE)),
        turn_limit=turn_limit,
        time_limit=TIME_LIMIT,
    )
