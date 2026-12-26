"""Tests for the session-handoff hooks and marketplace manifests."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS_DIR = os.path.join(REPO_ROOT, "plugins", "session-handoff", "hooks")

# Isolate all hook state from the developer's real ~/.codebuddy directory.
TEST_HOME = tempfile.mkdtemp(prefix="session-handoff-test-home-")
atexit.register(shutil.rmtree, TEST_HOME, ignore_errors=True)
os.environ["HOME"] = TEST_HOME
sys.path.insert(0, HOOKS_DIR)

from session_watch_common import load_config, load_state, save_state  # noqa: E402
from session_watch_docs import get_compact_ratio, get_model_limit  # noqa: E402
from session_watch_transcript import find_task_command, read_transcript  # noqa: E402


def _make_project(root, doc="Docs/2026-12-26-demo/task.md"):
    doc_path = os.path.join(root, doc)
    os.makedirs(os.path.dirname(doc_path), exist_ok=True)
    with open(doc_path, "w", encoding="utf-8") as handle:
        handle.write("---\ntask: demo\nupdated: 2026-12-26 10:00\n---\n# 任务：demo\n")
    return doc


def _make_transcript(root, last_tokens, user_text="user", padding=0):
    path = os.path.join(root, "transcript.jsonl")
    line = json.dumps({"type": "user", "message": {"content": user_text}})
    message = {"message": {"usage": {"lastTokens": last_tokens}}}
    if padding:
        message["pad"] = "x" * padding
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.write(json.dumps(message) + "\n")
    return path


def _run_hook(payload, home=TEST_HOME):
    env = dict(os.environ, HOME=home)
    return subprocess.run(
        [sys.executable, os.path.join(HOOKS_DIR, "session_watch.py")],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        capture_output=True,
        env=env,
    )


class HookContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="session-handoff-test-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.project = os.path.join(self.tmp, "project")
        os.makedirs(self.project)
        _make_project(self.project)
        cfg_dir = os.path.join(self.home, ".codebuddy", "session-handoff")
        os.makedirs(cfg_dir)
        with open(os.path.join(cfg_dir, "config.json"), "w", encoding="utf-8") as handle:
            json.dump({"context_window_overrides": {"demo-model": 1000000}}, handle)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _payload(self, event, transcript, **extra):
        data = {
            "hook_event_name": event,
            "session_id": "test-session",
            "cwd": self.project,
            "transcript_path": transcript,
            "model": "demo-model",
        }
        data.update(extra)
        return data

    def test_stop_warns_with_exit_code_2_and_no_loop(self):
        transcript = _make_transcript(self.tmp, 900000, "/start-task demo")
        result = _run_hook(self._payload("Stop", transcript, stop_hook_active=False), self.home)
        self.assertEqual(result.returncode, 2, result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(output["continue"])
        self.assertIn("Docs/2026-12-26-demo/task.md", output["stopReason"])
        state_path = os.path.join(
            self.home, ".codebuddy", "session-handoff", "state", "test-session.json"
        )
        with open(state_path, encoding="utf-8") as handle:
            self.assertTrue(json.load(handle)["warned"])

        # The follow-up Stop after feedback must not warn again.
        again = _run_hook(self._payload("Stop", transcript, stop_hook_active=True), self.home)
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stdout, "")

    def test_precompact_instructions_and_calibration(self):
        transcript = _make_transcript(self.tmp, 500000, "/start-task demo")
        result = _run_hook(
            self._payload("PreCompact", transcript, trigger="auto", custom_instructions=""),
            self.home,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Docs/2026-12-26-demo/task.md", result.stdout)
        calib = os.path.join(self.home, ".codebuddy", "session-handoff", "calibration.json")
        with open(calib, encoding="utf-8") as handle:
            models = json.load(handle)["models"]
        self.assertAlmostEqual(models["demo-model"], 0.5, places=3)

    def test_no_reminder_when_no_task_doc(self):
        empty_project = os.path.join(self.tmp, "empty")
        os.makedirs(empty_project)
        transcript = _make_transcript(self.tmp, 900000)
        payload = self._payload("Stop", transcript, cwd=empty_project, stop_hook_active=False)
        result = _run_hook(payload, self.home)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


class HelperTests(unittest.TestCase):
    def test_config_default_window_and_longest_match(self):
        cfg = load_config()
        cfg["default_context_window"] = 128000
        cfg["context_window_overrides"] = {
            "deepseek": 32000,
            "deepseek-v3-2-volc": 96000,
        }
        self.assertEqual(get_model_limit("unlisted-model", cfg), 128000)
        self.assertEqual(get_model_limit("deepseek-v3-2-volc", cfg), 96000)
        self.assertEqual(get_model_limit("", cfg), 128000)
        import session_watch_docs
        original_path = session_watch_docs.CALIBRATION_PATH
        calib_path = os.path.join(TEST_HOME, "calibration-test.json")
        with open(calib_path, "w", encoding="utf-8") as handle:
            json.dump({"models": {"deepseek": 0.3, "deepseek-v3-2-volc": 0.7}}, handle)
        session_watch_docs.CALIBRATION_PATH = calib_path
        try:
            self.assertEqual(
                get_compact_ratio("deepseek-v3-2-volc", {"default_compact_ratio": 0.5}),
                0.7,
            )
        finally:
            session_watch_docs.CALIBRATION_PATH = original_path

    def test_corrupt_state_is_tolerated(self):
        save_state("corrupt-session", {"max_seen_tokens": "not-a-number", "updated_at": None})
        state = load_state("corrupt-session")
        self.assertEqual(state["max_seen_tokens"], 0)
        self.assertEqual(state["updated_at"], 0)

    def test_command_detection_is_anchored(self):
        self.assertEqual(find_task_command(["/start-task demo"])[0], "start-task")
        self.assertEqual(find_task_command(["@command://end-task demo"])[0], "end-task")
        self.assertEqual(find_task_command(["参考 @command://start-task 的用法"])[0], None)

    def test_jsonl_single_large_line_is_not_dropped(self):
        path = os.path.join(TEST_HOME, "single-large.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pad": "x" * (600 * 1024), "message": {"usage": {"lastTokens": 12345}}}))
        self.assertEqual(read_transcript(path)["last_tokens"], 12345)


class ManifestTests(unittest.TestCase):
    def test_marketplace_and_plugins_are_consistent(self):
        with open(os.path.join(REPO_ROOT, ".codebuddy-plugin", "marketplace.json"), encoding="utf-8") as handle:
            market = json.load(handle)
        self.assertEqual(market["name"], "btw-plugin-market")
        for entry in market["plugins"]:
            plugin_dir = os.path.join(REPO_ROOT, entry["source"])
            manifest_path = os.path.join(plugin_dir, ".codebuddy-plugin", "plugin.json")
            with open(manifest_path, encoding="utf-8") as handle:
                manifest = json.load(handle)
            self.assertEqual(entry["name"], manifest["name"])
            self.assertIn("version", entry)
            self.assertNotIn("version", manifest)
            self.assertNotIn("rules", manifest)

    def test_skills_use_codebuddy_tool_names(self):
        for name in ("start-task", "end-task"):
            path = os.path.join(REPO_ROOT, "plugins", "session-handoff", "skills", name, "SKILL.md")
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertNotIn("ask_followup_question", content)
            self.assertIn("AskUserQuestion", content)
            header = content.split("---", 2)[1]
            self.assertIn("AskUserQuestion", header)
            self.assertIn("disable-model-invocation: true", header)


if __name__ == "__main__":
    unittest.main()
