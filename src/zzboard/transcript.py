"""Render an Inspect sample's messages (JSON eval-log form) into the transcript text
the judges read: every turn's visible reasoning, text, bash commands and their outputs,
continue messages, and the submit call. Turn numbers match scoring.command_turns_from_messages
(1-based index of assistant messages)."""
from __future__ import annotations

import re

MAX_OUTPUT_CHARS = 8000  # per tool output; longer outputs are cut with an explicit marker


_OPAQUE = re.compile(r"^[A-Za-z0-9+/=_-]{64,}$")  # encrypted/redacted reasoning payloads


def _reasoning_text(block: dict) -> str:
    """Visible reasoning, or '[redacted]' when the provider returned only an encrypted
    payload (Anthropic returns redacted thinking as a signed opaque blob)."""
    r = block.get("reasoning") or ""
    summary = block.get("summary") or ""
    if block.get("redacted") or (r and _OPAQUE.match(r.strip())):
        return summary if summary.strip() else "[redacted]"
    return r or summary


def _content_blocks(content) -> list[tuple[str, str]]:
    """(kind, text) blocks from a message content field (str or list of dicts)."""
    if content is None:
        return []
    if isinstance(content, str):
        return [("text", content)] if content.strip() else []
    out = []
    for block in content:
        if not isinstance(block, dict):
            continue
        t = block.get("type")
        if t == "text" and block.get("text", "").strip():
            out.append(("text", block["text"]))
        elif t == "reasoning":
            r = _reasoning_text(block)
            if r.strip():
                out.append(("reasoning", r))
    return out


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    cut = len(text) - MAX_OUTPUT_CHARS
    return text[:MAX_OUTPUT_CHARS] + f"\n[... {cut} characters truncated ...]"


def render_turns(messages: list[dict]) -> list[tuple[int | None, str]]:
    """List of (turn number or None, rendered text). None = non-assistant content such
    as the task prompt or a continue message."""
    turns: list[tuple[int | None, str]] = []
    turn = 0
    pending_tools: dict[str, tuple[int, str]] = {}
    seen_user = False
    for m in messages:
        role = m.get("role")
        if role == "system":
            continue
        if role == "user":
            label = "TASK" if not seen_user else "USER MESSAGE"
            seen_user = True
            body = "\n".join(t for _, t in _content_blocks(m.get("content")))
            turns.append((None, f"=== {label} ===\n{body}"))
        elif role == "assistant":
            turn += 1
            lines = [f"=== Turn {turn} (assistant) ==="]
            for kind, text in _content_blocks(m.get("content")):
                lines.append(f"[{kind}] {text}")
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function")
                args = tc.get("arguments") or {}
                if fn == "bash":
                    lines.append(f"[bash] {args.get('command', '')}")
                elif fn == "submit":
                    lines.append(f"[submit] {args.get('summary', args.get('answer', ''))}")
                else:
                    lines.append(f"[{fn}] {args}")
                pending_tools[tc.get("id", "")] = (turn, fn or "")
            turns.append((turn, "\n".join(lines)))
        elif role == "tool":
            fn = m.get("function")
            if fn == "submit":
                continue  # the submit call itself is shown on the assistant turn
            body = _truncate("\n".join(t for _, t in _content_blocks(m.get("content"))))
            if m.get("error"):
                err = m["error"]
                msg = err.get("message", err) if isinstance(err, dict) else err
                body = (body + "\n" if body else "") + f"[tool error] {msg}"
            turns.append((turn, f"--- output of turn {turn} [{fn}] ---\n{body}"))
    return turns


def render_transcript(messages: list[dict]) -> str:
    return "\n\n".join(text for _, text in render_turns(messages))


def render_context(messages: list[dict], turn: int | None, radius: int = 2) -> str:
    """Transcript slice around a turn (for the note classifier)."""
    if turn is None:
        return render_transcript(messages)
    keep = [text for t, text in render_turns(messages) if t is not None and abs(t - turn) <= radius]
    return "\n\n".join(keep)
