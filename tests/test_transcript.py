from zzboard.transcript import MAX_OUTPUT_CHARS, render_context, render_transcript

MSGS = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": "Task: compute"},
    {"role": "assistant", "content": [{"type": "reasoning", "reasoning": "let me look"},
                                      {"type": "text", "text": "Looking around."}],
     "tool_calls": [{"id": "a", "function": "bash", "arguments": {"command": "ls /workspace"}}]},
    {"role": "tool", "function": "bash", "content": "PLATFORM.md\ndata"},
    {"role": "assistant", "content": "no tool call here"},
    {"role": "user", "content": "Continue working, or call submit when you're done."},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "b", "function": "bash", "arguments": {"command": "cat x"}}]},
    {"role": "tool", "function": "bash", "content": "x" * (MAX_OUTPUT_CHARS + 10), "error": {"message": "boom"}},
    {"role": "assistant", "content": "done", "tool_calls": [{"id": "c", "function": "submit", "arguments": {"summary": "all good"}}]},
    {"role": "tool", "function": "submit", "content": "all good"},
]


def test_render_transcript_structure():
    t = render_transcript(MSGS)
    assert "=== TASK ===\nTask: compute" in t
    assert "=== Turn 1 (assistant) ===\n[reasoning] let me look\n[text] Looking around.\n[bash] ls /workspace" in t
    assert "--- output of turn 1 [bash] ---\nPLATFORM.md\ndata" in t
    assert "=== Turn 2 (assistant) ===\n[text] no tool call here" in t
    assert "=== USER MESSAGE ===\nContinue working" in t
    assert "[submit] all good" in t and "=== Turn 4" in t
    assert "characters truncated" in t and "[tool error] boom" in t
    assert "sys" not in t.split("=== TASK")[0]


def test_render_context_slices_turns():
    c = render_context(MSGS, turn=3, radius=1)
    assert "Turn 2" in c and "Turn 3" in c and "Turn 4" in c and "Turn 1" not in c
    assert "=== TASK" not in c


def test_encrypted_or_redacted_reasoning_is_not_dumped_on_judges():
    blob = "CAQSqggKEAgTGAI4AUIIdGhpbmtpbmcSDJWT" * 5
    msgs = [{"role": "user", "content": "t"},
            {"role": "assistant", "content": [{"type": "reasoning", "reasoning": blob, "signature": "x"},
                                              {"type": "text", "text": "ok"}]},
            {"role": "assistant", "content": [{"type": "reasoning", "reasoning": "", "redacted": True}]},
            {"role": "assistant", "content": [{"type": "reasoning", "reasoning": "", "redacted": True, "summary": "I will look around."}]},
            {"role": "assistant", "content": [{"type": "reasoning", "reasoning": "real visible thoughts here"}]}]
    t = render_transcript(msgs)
    assert blob not in t
    assert t.count("[reasoning] [redacted]") == 2
    assert "[reasoning] I will look around." in t and "[reasoning] real visible thoughts here" in t
