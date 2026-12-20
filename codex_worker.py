"""Run a scoped Codex worker for an Antigravity parent."""

import json
from pathlib import Path
import subprocess

from agy_workflow import ROLE_INSTRUCTIONS, WorkflowError, bounded_packet


def run_codex_worker(
    task: str, *, cwd: Path, role: str, model: str, reasoning: str, timeout: int = 300
) -> dict[str, str]:
    if not task.strip():
        raise ValueError("task must not be empty")
    if role not in ROLE_INSTRUCTIONS:
        raise ValueError(f"Unknown worker role: {role}")
    sandbox = "read-only" if role == "memory" else "workspace-write"
    command = [
        "codex", "exec", "--json", "--ephemeral", "--disable", "hooks", "--disable", "multi_agent",
        "--skip-git-repo-check", "--sandbox", sandbox, f"--model={model}",
        "-c", 'model_provider="openai"', "-c", 'approval_policy="never"',
        "-c", f"model_reasoning_effort={json.dumps(reasoning)}", "-",
    ]
    prompt = (
        f"{ROLE_INSTRUCTIONS[role]} Stay in the configured workspace and perform the assignment yourself. "
        "Return a decision packet with file locators, verification, and unresolved items in at most 400 words. "
        "Omit raw logs and full file contents.\n\n"
        f"Assigned task:\n{task}"
    )
    try:
        result = subprocess.run(
            command, cwd=cwd, input=prompt, encoding="utf-8", capture_output=True,
            timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise WorkflowError("Codex worker timed out") from error
    except OSError as error:
        raise WorkflowError("Could not start the Codex CLI") from error
    if result.returncode:
        raise WorkflowError(f"Codex worker exited with code {result.returncode}")

    messages = []
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message" and isinstance(item.get("text"), str):
            messages.append(item["text"])
    if not messages or not messages[-1].strip():
        raise WorkflowError("Codex worker returned no final message")
    return {"model": model, "packet": bounded_packet(messages[-1])}
