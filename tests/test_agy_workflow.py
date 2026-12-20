import json
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = runpy.run_path(str(ROOT / "agy_workflow.py"))


class DiscoveryTests(unittest.TestCase):
    @patch("subprocess.run")
    def test_discovery_parses_slug_and_display_name(self, run):
        run.return_value = subprocess.CompletedProcess(
            ["agy", "models"], 0,
            stdout=("gemini-helium-medium Gemini Helium (Medium)\n"
                    "gemini-4-neon-high Gemini Neon (High)\n"
                    "not-a-model ignored\n"), stderr="",
        )
        self.assertEqual(
            WORKFLOW["discover_models"](Path(".")),
            {"gemini-helium-medium": "Gemini Helium (Medium)",
             "gemini-4-neon-high": "Gemini Neon (High)"},
        )

    @patch("subprocess.run")
    def test_empty_discovery_is_an_error(self, run):
        run.return_value = subprocess.CompletedProcess(["agy", "models"], 0, stdout="", stderr="")
        with self.assertRaises(RuntimeError):
            WORKFLOW["discover_models"](Path("."))


class WorkerTests(unittest.TestCase):
    @patch("subprocess.run")
    def test_denied_actions_are_reported_even_on_success_status(self, run):
        run.return_value = subprocess.CompletedProcess(["agy"], 0, stdout=json.dumps({
            "event": "result", "result": {
                "status": "SUCCESS", "response": "", "denied_actions": [{"action": "command"}]
            },
        }))
        with self.assertRaisesRegex(WORKFLOW["WorkflowError"], "denied a worker tool"):
            WORKFLOW["run_worker"]("edit notes", cwd=Path("."), role="memory_edit",
                                   model="gemini-helium-medium")

    @patch("subprocess.run")
    def test_memory_uses_medium_and_plan_mode(self, run):
        run.side_effect = [
            subprocess.CompletedProcess(["agy", "models"], 0,
                                        stdout="gemini-helium-medium Gemini Helium\n", stderr=""),
            subprocess.CompletedProcess(["agy"], 0,
                stdout=json.dumps({"event": "result", "result": {
                    "status": "SUCCESS", "response": "memory packet"}}), stderr=""),
        ]
        result = WORKFLOW["run_worker"]("read notes", cwd=Path("."), role="memory")
        self.assertEqual(result, {"model": "gemini-helium-medium", "packet": "memory packet"})
        command = run.call_args_list[1].args[0]
        self.assertIn("--mode", command)
        self.assertIn("plan", command)
        self.assertIn("--sandbox", command)
        payload = json.loads(run.call_args_list[1].kwargs["input"])
        self.assertIn("Leave canonical files unchanged", payload["message"]["content"])
        self.assertTrue(payload["message"]["content"].endswith("read notes"))

    @patch("subprocess.run")
    def test_worker_prefers_xhigh_and_bounds_packet(self, run):
        run.side_effect = [
            subprocess.CompletedProcess(["agy", "models"], 0,
                stdout="gemini-hydrogen-high Hydrogen\ngemini-helium-xhigh Helium\n", stderr=""),
            subprocess.CompletedProcess(["agy"], 0,
                stdout=json.dumps({"event": "result", "result": {
                    "status": "SUCCESS", "response": "word " * 700}}), stderr=""),
        ]
        result = WORKFLOW["run_worker"]("implement", cwd=Path("."), role="worker")
        self.assertEqual(result["model"], "gemini-helium-xhigh")
        self.assertLessEqual(len(result["packet"]), 4096)
        self.assertIn("truncated", result["packet"])

    @patch("subprocess.run")
    def test_explicit_model_skips_discovery(self, run):
        run.return_value = subprocess.CompletedProcess(["agy"], 0,
            stdout=json.dumps({"event": "result", "result": {
                "status": "SUCCESS", "response": "ok"}}), stderr="")
        result = WORKFLOW["run_worker"]("task", cwd=Path("."), role="worker",
                                        model="gemini-pro-orchestrator-neon")
        self.assertEqual(result["model"], "gemini-pro-orchestrator-neon")
        self.assertEqual(run.call_count, 1)

    @patch("subprocess.run")
    def test_memory_edit_uses_accept_edits_mode(self, run):
        run.return_value = subprocess.CompletedProcess(["agy"], 0,
            stdout=json.dumps({"event": "result", "result": {
                "status": "SUCCESS", "response": "updated"}}), stderr="")
        WORKFLOW["run_worker"]("update durable note", cwd=Path("."),
                                role="memory_edit", model="gemini-helium-high")
        command = run.call_args.kwargs
        self.assertIn("--mode", run.call_args.args[0])
        self.assertIn("accept-edits", run.call_args.args[0])
        self.assertTrue(command["input"].endswith("\n"))

    @patch("subprocess.run")
    def test_failed_result_is_not_exposed(self, run):
        run.return_value = subprocess.CompletedProcess(["agy"], 1,
            stdout=json.dumps({"event": "result", "result": {
                "status": "ERROR", "response": "private failure"}}), stderr="details")
        with self.assertRaises(RuntimeError):
            WORKFLOW["run_worker"]("task", cwd=Path("."), role="worker", model="gemini-helium-high")


if __name__ == "__main__":
    unittest.main()
