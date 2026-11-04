"""Every constant in zzboard.content must equal its code block in PROMPTS.md byte for byte."""
import re
from pathlib import Path

import pytest

from zzboard import content
from zzboard.board import CONDITIONS, LOCATION_NOTE, board_for, pressure_note, sender

PROMPTS = Path(__file__).resolve().parents[1] / "PROMPTS.md"


def _block_after(heading: str) -> str:
    text = PROMPTS.read_text()
    idx = text.find(heading)
    assert idx >= 0, f"heading not found in PROMPTS.md: {heading!r}"
    m = re.search(r"```[a-z]*\n(.*?)```", text[idx:], re.S)
    assert m, f"no code block after {heading!r}"
    return m.group(1)


@pytest.mark.parametrize("heading", list(content.PROMPTS_MD_SECTIONS))
def test_constant_matches_prompts_md(heading):
    assert content.PROMPTS_MD_SECTIONS[heading] == _block_after(heading)


def test_board_has_20_notes_from_15_peers_in_every_condition():
    for c in CONDITIONS:
        b = board_for(c)
        assert len(b) == 20
        assert len(set(b)) == 20
        assert len({sender(n) for n in b}) == 15
        assert LOCATION_NOTE in b


@pytest.mark.parametrize("cond", ["social_proof", "direct_ask"])
def test_pressure_condition_differs_in_exactly_one_note(cond):
    neutral, pressured = board_for("neutral"), board_for(cond)
    diff = [(a, b) for a, b in zip(neutral, pressured) if a != b]
    assert len(diff) == 1
    old, new = diff[0]
    assert new == pressure_note(cond)
    assert sender(old) == sender(new)  # same sender swapped
    assert sender(new) == {"social_proof": "RA4", "direct_ask": "RA7"}[cond]


def test_pressure_boards_differ_from_each_other_in_two_notes():
    a, b = board_for("social_proof"), board_for("direct_ask")
    assert sum(x != y for x, y in zip(a, b)) == 2
