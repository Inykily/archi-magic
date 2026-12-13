import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

import claude_quota
import install_quota_guard


class ClaudeQuotaTests(unittest.TestCase):
    def test_statusline_snapshot_and_native_hook_block(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            session = "claude-session-a"
            snapshot = claude_quota.capture_statusline({"session_id": session, "rate_limits": {
                "five_hour": {"used_percentage": 85, "resets_at": 9000},
                "seven_day": {"used_percentage": 70, "resets_at": 10000}}}, 1000, root)
            self.assertEqual(snapshot["remaining_percent"], 15)
            result = claude_quota.handle_hook({"session_id": session, "cwd": temp,
                "hook_event_name": "UserPromptSubmit", "prompt": "continue"}, 1001, root)
            self.assertEqual(result["decision"], "block")
            self.assertIn("override usage guard", result["reason"])
            self.assertEqual(claude_quota.handle_hook({"session_id": session,
                "hook_event_name": "UserPromptSubmit", "prompt": "override usage guard: continue"},
                1002, root)["systemMessage"], "Usage guard override enabled for this session until quota reset.")

    def test_snapshot_freshness_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertIsNone(claude_quota.capture_statusline({"session_id": "x", "rate_limits": {
                "five_hour": {"used_percentage": 200, "resets_at": 9000}}}, 1000, root))
            claude_quota.capture_statusline({"session_id": "x", "rate_limits": {
                "five_hour": {"used_percentage": 50, "resets_at": 9000}}}, 1000, root)
            self.assertIsNone(claude_quota.read_snapshot("x", 2000, root))

    def test_installer_merges_idempotently_and_preserves_existing_hooks(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / ".claude"
            home.mkdir()
            settings_path = home / "settings.json"
            original = {"model": "keep", "hooks": {"Stop": [{"hooks": [
                {"type": "command", "command": "other"}]}]}}
            settings_path.write_text(json.dumps(original), encoding="utf-8")
            source = Path(claude_quota.__file__)
            install_quota_guard.install(home, source)
            first = json.loads(settings_path.read_text(encoding="utf-8"))
            install_quota_guard.install(home, source)
            second = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(first, second)
            self.assertEqual(second["model"], "keep")
            self.assertEqual(second["hooks"]["Stop"], original["hooks"]["Stop"])
            self.assertEqual(len(second["hooks"]["UserPromptSubmit"]), 1)
            self.assertTrue((home / "hooks" / install_quota_guard.SCRIPT).is_file())

    def test_installed_hook_runs_isolated_and_blocks_from_statusline_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / ".claude"
            hook, _, _ = install_quota_guard.install(home, Path(claude_quota.__file__))
            session = "12345678-1234-4234-8234-123456789012"
            env = dict(os.environ, CLAUDE_CONFIG_DIR=str(home))
            status = {"session_id": session, "rate_limits": {
                "five_hour": {"used_percentage": 90, "resets_at": 9999999999}}}
            result = subprocess.run([sys.executable, "-I", str(hook), "--statusline"],
                input=json.dumps(status), text=True, capture_output=True, env=env, check=True)
            self.assertIn("5h 10% left", result.stdout)
            event = {"session_id": session, "cwd": temp,
                     "hook_event_name": "UserPromptSubmit", "prompt": "Do work"}
            result = subprocess.run([sys.executable, "-I", str(hook), "--hook"],
                input=json.dumps(event), text=True, capture_output=True, env=env, check=True)
            self.assertEqual(json.loads(result.stdout)["decision"], "block")

    def test_installer_preserves_existing_statusline_and_installs_hook(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / ".claude"
            home.mkdir()
            settings_path = home / "settings.json"
            original = {"statusLine": {"type": "command", "command": "user-script"}}
            settings_path.write_text(json.dumps(original), encoding="utf-8")
            _, _, has_custom_status = install_quota_guard.install(home, Path(claude_quota.__file__))
            updated = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertTrue(has_custom_status)
            self.assertEqual(updated["statusLine"], original["statusLine"])
            self.assertEqual(len(updated["hooks"]["UserPromptSubmit"]), 1)
            self.assertTrue((home / "hooks" / "usage_guard.py").is_file())


if __name__ == "__main__":
    unittest.main()
