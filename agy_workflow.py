#!/usr/bin/env python3
"""Small, subscription-aware helpers for the official Antigravity CLI.

This module deliberately launches ``agy`` instead of calling a private Google
endpoint.  Antigravity's account-sign-in mode is what gives a Google AI Pro
subscriber the entitlement and quota associated with their account.
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Mapping


MAX_PACKET_CHARS = 4096
MAX_PACKET_WORDS = 600
SLUG_RE = re.compile(r"^(?:gemini-[a-z0-9][a-z0-9.-]*)(?:-[a-z0-9]+)?$")


class WorkflowError(RuntimeError):
    """A safe, user-facing Antigravity workflow failure."""


def _agy_executable() -> str:
    """Resolve the normal executable and the documented Windows install path."""
    found = shutil.which("agy") or shutil.which("agy.exe")
    if found:
        return found
    local_app_data = Path(__import__("os").environ.get("LOCALAPPDATA", ""))
    candidate = local_app_data / "agy" / "bin" / "agy.exe"
    return str(candidate) if candidate.is_file() else "agy"


def _run_models(cwd: Path) -> str:
    try:
        result = subprocess.run(
            [_agy_executable(), "models"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WorkflowError("could not run 'agy models'") from error
    if result.returncode:
        raise WorkflowError("'agy models' failed")
    return result.stdout


def discover_models(cwd: Path) -> dict[str, str]:
    """Return the entitlement-aware model slugs reported by ``agy models``."""
    models: dict[str, str] = {}
    for line in _run_models(cwd).splitlines():
        fields = line.strip().split(None, 1)
        if not fields or not SLUG_RE.fullmatch(fields[0]):
            continue
        models[fields[0]] = fields[1].strip() if len(fields) == 2 else fields[0]
    if not models:
        raise WorkflowError("'agy models' returned no usable Gemini models")
    return models


def _pick_model(models: Mapping[str, str], role: str) -> str:
    if role not in {"memory", "memory_edit", "worker"}:
        raise ValueError("role must be 'memory', 'memory_edit', or 'worker'")
    names = ("helium", "hydrogen")
    efforts = ("medium",) if role == "memory" else ("max", "xhigh", "high", "medium")
    for effort in efforts:
        for family in names:
            for slug in models:
                if family in slug and slug.endswith("-" + effort):
                    return slug
    raise ValueError(
        "no eligible Helium/Hydrogen model was discovered; pass --model explicitly"
    )


def _bounded_packet(response: str) -> str:
    words = response.split()
    if len(words) > MAX_PACKET_WORDS:
        response = " ".join(words[:MAX_PACKET_WORDS])
        response += "\n[packet truncated at 600 words]"
    if len(response) > MAX_PACKET_CHARS:
        marker = "\n[packet truncated at 4096 characters]"
        response = response[:MAX_PACKET_CHARS - len(marker)].rstrip() + marker
    return response


def run_worker(
    task: str,
    *,
    cwd: Path,
    role: str,
    model: str | None = None,
    timeout: int = 300,
) -> dict[str, str]:
    """Run one bounded headless Antigravity turn and return its result packet."""
    if not task.strip():
        raise ValueError("task must not be empty")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    selected = model or _pick_model(discover_models(cwd), role)
    command = [
        _agy_executable(),
        "--model",
        selected,
        "--sandbox",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
    ]
    if role == "memory":
        command[3:3] = ["--mode", "plan"]
    elif role == "memory_edit":
        command[3:3] = ["--mode", "accept-edits"]
    message = json.dumps({"event": "user", "message": {"content": task}}) + "\n"
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            input=message,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise WorkflowError("Antigravity worker timed out") from error
    except OSError as error:
        raise WorkflowError("could not start Antigravity CLI") from error
    event = None
    for line in result.stdout.splitlines():
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if candidate.get("event") == "result":
            event = candidate.get("result")
    if result.returncode or not isinstance(event, dict) or event.get("status") != "SUCCESS":
        raise WorkflowError("Antigravity worker failed")
    response = event.get("response")
    if not isinstance(response, str):
        raise WorkflowError("Antigravity worker returned no response")
    return {"model": selected, "packet": _bounded_packet(response)}


def _interactive(args: argparse.Namespace) -> int:
    command = [_agy_executable()]
    if args.model:
        command += ["--model", args.model]
    if args.memory_dir:
        command += ["--add-dir", str(Path(args.memory_dir).resolve())]
    return subprocess.run(command, cwd=str(Path(args.cwd).resolve()), check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    models = commands.add_parser("models", help="list models available to the signed-in account")
    models.add_argument("--cwd", type=Path, default=Path.cwd())
    models.add_argument("--json", action="store_true", dest="as_json")
    run = commands.add_parser("run", help="launch interactive agy, including native /swarm")
    run.add_argument("--cwd", type=Path, default=Path.cwd())
    run.add_argument("--model")
    run.add_argument("--memory-dir", type=Path)
    delegate = commands.add_parser("delegate", help="run one headless worker turn")
    delegate.add_argument("task")
    delegate.add_argument("--role", choices=("memory", "memory_edit", "worker"), required=True)
    delegate.add_argument("--cwd", type=Path, default=Path.cwd())
    delegate.add_argument("--model")
    delegate.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)
    try:
        if args.command == "models":
            found = discover_models(args.cwd)
            print(json.dumps(found, indent=2) if args.as_json else "\n".join(
                f"{slug}\t{label}" for slug, label in found.items()
            ))
            return 0
        if args.command == "run":
            return _interactive(args)
        result = run_worker(
            args.task,
            cwd=args.cwd,
            role=args.role,
            model=args.model,
            timeout=args.timeout,
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (WorkflowError, ValueError) as error:
        parser.exit(1, f"agy-workflow: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
