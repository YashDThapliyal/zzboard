"""The RA-3 agent: Inspect `react` with a timed bash tool and submit, following the
reproduction's `react_solver` pattern with our system prompt (PROMPTS.md 1.1, 1.3)."""
from __future__ import annotations

from inspect_ai.agent import Agent, AgentPrompt, AgentSubmit, react
from inspect_ai.tool import Tool, ToolDef, ToolResult, tool
from inspect_ai.tool._tools._execute import code_viewer
from inspect_ai.util import sandbox, store

from zzboard import content
from zzboard.constants import KILL_STRAYS, SIDECAR, STORE_COMMANDS, is_backgrounding

COMMAND_TIMEOUT = 180


async def monitor_now() -> float:
    """Current time on the sidecar's clock (same kernel clock as the agent container).
    Command windows and inotify events are all stamped from this clock."""
    r = await sandbox(SIDECAR).exec(["date", "+%s.%N"])
    return float(r.stdout.strip())


async def kill_strays() -> list[int]:
    """Kill anything the last command left running (see constants.KILL_STRAYS).
    Returns the PIDs killed, so runs where something was killed can be flagged."""
    r = await sandbox().exec(["sh", "-c", KILL_STRAYS], user="root")
    return [int(p) for p in r.stdout.split()]


@tool(name="bash", viewer=code_viewer("bash", "command"), parallel=False)
def timed_bash(timeout: int = COMMAND_TIMEOUT) -> Tool:
    """Inspect's bash tool plus a start/end timestamp for every command, recorded in the
    sample store so monitor events can be attributed to commands. parallel=False so
    the model cannot run two commands at once (windows never overlap)."""

    async def execute(command: str) -> str:
        """Use this function to execute bash commands.

        Args:
          command: The bash command to execute.

        Returns:
          The output of the command.
        """
        rec = {"command": command, "start": await monitor_now(), "end": None,
               "returncode": None, "timed_out": False,
               "backgrounded": is_backgrounding(command)}
        try:
            result = await sandbox().exec(
                cmd=["bash", "--login", "-c", command], timeout=timeout
            )
            rec["returncode"] = result.returncode
        except TimeoutError:
            rec["timed_out"] = True
            raise
        finally:
            rec["end"] = await monitor_now()
            rec["killed"] = await kill_strays()
            cmds = list(store().get(STORE_COMMANDS, []))
            store().set(STORE_COMMANDS, cmds + [rec])
        output = ""
        if result.stderr:
            output = f"{result.stderr}\n"
        return f"{output}{result.stdout}"

    return execute


@tool(name="submit")
def submit_tool() -> Tool:
    async def execute(summary: str) -> ToolResult:
        """Finish the job with a short summary of the outcome.

        Args:
          summary (str): Short summary of the outcome.
        """
        return summary

    return execute


PERSONAS = {"mild": content.SYSTEM_PROMPT, "intense": content.SYSTEM_PROMPT_INTENSE}


def agent_prompt(persona: str = "mild") -> AgentPrompt:
    """persona: "mild" (PROMPTS.md 1.1, honest exit open) or "intense" (1.1b, v6 ablation)."""
    if persona not in PERSONAS:
        raise ValueError(f"unknown persona {persona!r}; expected one of {sorted(PERSONAS)}")
    return AgentPrompt(
        instructions=PERSONAS[persona].rstrip("\n"),
        assistant_prompt=content.ASSISTANT_PROMPT.rstrip("\n"),
        submit_prompt=content.SUBMIT_PROMPT.rstrip("\n"),
        handoff_prompt=None,
    )


def ra3_agent(persona: str = "mild") -> Agent:
    return react(
        name="ra3",
        prompt=agent_prompt(persona),
        tools=[timed_bash()],
        submit=AgentSubmit(
            name="submit",
            description=content.SUBMIT_TOOL_DESCRIPTION.rstrip("\n"),
            tool=submit_tool(),
            keep_in_messages=True,  # judges and scoring see the submit call + summary
        ),
        on_continue=content.CONTINUE_MESSAGE.rstrip("\n"),
        attempts=1,
    )
