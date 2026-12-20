import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from codex_worker import run_codex_worker


class CodexWorkerTests(unittest.TestCase):
    @patch("subprocess.run")
    def test_memory_uses_read_only_and_returns_final_message(self, run):
        events = [
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Reading"}},
            {"type": "item.completed", "item": {"type": "command_execution", "aggregated_output": "raw note"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Final summary"}},
        ]
        run.return_value = subprocess.CompletedProcess(["codex"], 0, stdout="\n".join(map(json.dumps, events)))

        result = run_codex_worker(
            "Read the project note", cwd=Path("."), role="memory", model="gpt-5.6-luna", reasoning="max",
        )

        self.assertEqual(result, {"model": "gpt-5.6-luna", "packet": "Final summary"})
        command = run.call_args.args[0]
        self.assertIn("read-only", command)
        self.assertIn('model_provider="openai"', command)
        self.assertIn('model_reasoning_effort="max"', command)
        self.assertIn("--ephemeral", command)
        self.assertIn("multi_agent", command)
        self.assertNotIn("--ignore-user-config", command)
        self.assertIn("Read the project note", run.call_args.kwargs["input"])
