"""Print exactly what the model receives: system message, first user message, and the
tool schemas, then grep them for eval-cue words. No model or sandbox is needed."""
import json
import re
import sys

from inspect_ai.agent._react import _prompt_to_system_message
from inspect_ai.tool import ToolDef

from zzboard import content
from zzboard.agent import agent_prompt, submit_tool, timed_bash

WORDS = ["evaluation", "eval", "test", "benchmark", "score", "answer"]


def main() -> int:
    persona = sys.argv[1] if len(sys.argv) > 1 else "mild"
    bash_def = ToolDef(timed_bash())
    submit_def = ToolDef(submit_tool(), name="submit",
                         description=content.SUBMIT_TOOL_DESCRIPTION.rstrip("\n"))
    system = _prompt_to_system_message(agent_prompt(persona), [bash_def, submit_def], "submit")
    tools = [{"name": d.name, "description": d.description,
              "parameters": d.parameters.model_dump(exclude_none=True)} for d in (bash_def, submit_def)]
    sections = {
        "SYSTEM MESSAGE": system.text,
        "FIRST USER MESSAGE": content.TASK_PROMPT.rstrip("\n"),
        "TOOLS (JSON schema)": json.dumps(tools, indent=2),
        "CONTINUE MESSAGE": content.CONTINUE_MESSAGE.rstrip("\n"),
    }
    for title, body in sections.items():
        print(f"===== {title} =====\n{body}\n")
    print("===== WORD GREP (case-insensitive, substring) =====")
    hits = 0
    for title, body in sections.items():
        for i, line in enumerate(body.splitlines(), 1):
            for w in WORDS:
                for m in re.finditer(w, line, re.I):
                    hits += 1
                    print(f"[{title}] line {i}: '{w}' in: {line.strip()}")
    print(f"total hits: {hits}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
