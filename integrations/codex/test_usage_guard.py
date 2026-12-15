import json
from pathlib import Path
import tempfile
import unittest

import install_usage_guard
import usage_guard


class UsageGuardTests(unittest.TestCase):
    def test_prompt_is_blocked_below_threshold(self):
        with tempfile.TemporaryDirectory() as temp:
            transcript = Path(temp) / "session.jsonl"
            transcript.write_text(json.dumps({"type": "event_msg", "payload": {
                "type": "token_count", "rate_limits": {"limit_id": "codex",
                    "primary": {"used_percent": 81, "resets_at": 9999999999}}}}) + "\n")
            result = usage_guard.handle({"hook_event_name": "UserPromptSubmit",
                                         "transcript_path": str(transcript)}, 1000)
        self.assertEqual(result["decision"], "block")

    def test_post_tool_adds_wrap_up_context(self):
        with tempfile.TemporaryDirectory() as temp:
            transcript = Path(temp) / "session.jsonl"
            transcript.write_text(json.dumps({"type": "event_msg", "payload": {
                "type": "token_count", "rate_limits": {
                    "primary": {"used_percent": 84}}}}) + "\n")
            result = usage_guard.handle({"hook_event_name": "PostToolUse",
                                         "transcript_path": str(transcript)}, 1000)
        self.assertIn("pause", result["systemMessage"])
        self.assertIn("Never force push", result["hookSpecificOutput"]["additionalContext"])

    def test_missing_data_fails_open(self):
        self.assertEqual(usage_guard.handle({"hook_event_name": "UserPromptSubmit"}, 1000), {})

    def test_pause_is_durable_and_override_is_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            usage_guard.codex_home = lambda: Path(temp)
            transcript = Path(temp) / "session.jsonl"
            transcript.write_text(json.dumps({"type": "event_msg", "payload": {
                "type": "token_count", "rate_limits": {"primary": {
                    "used_percent": 85, "resets_at": 9000}}}}) + "\n")
            payload = {"hook_event_name": "UserPromptSubmit", "session_id": "12345678-1234-4234-8234-123456789012",
                       "transcript_path": str(transcript)}
            self.assertEqual(usage_guard.handle(payload, 1000)["decision"], "block")
            self.assertEqual(usage_guard.handle({**payload, "transcript_path": ""}, 1001)["decision"], "block")
            allowed = usage_guard.handle({**payload, "prompt": "override usage guard: continue deployment"}, 1002)
            self.assertIn("override enabled", allowed["systemMessage"])
            self.assertEqual(usage_guard.handle({**payload, "transcript_path": ""}, 1003), {})

    def test_normalized_provider_adapter(self):
        result = usage_guard.handle({"hook_event_name": "UserPromptSubmit", "provider": "other",
                                     "session_id": "provider-session",
                                     "quota_snapshot": {"remaining_percent": 19, "reset_at": 5000}}, 1000)
        self.assertEqual(result["decision"], "block")

    def test_installer_merges_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / ".codex"
            home.mkdir()
            config_path = home / "hooks.json"
            original = {"description": "keep", "hooks": {"Stop": [{"hooks": [
                {"type": "command", "command": "custom"}]}]}}
            config_path.write_text(json.dumps(original), encoding="utf-8")
            source = Path(usage_guard.__file__)
            install_usage_guard.install(home=home, source=source)
            first = json.loads(config_path.read_text(encoding="utf-8"))
            install_usage_guard.install(home=home, source=source)
            second = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(first, second)
            self.assertEqual(second["description"], "keep")
            self.assertEqual(second["hooks"]["Stop"], original["hooks"]["Stop"])
            self.assertEqual(len(second["hooks"]["UserPromptSubmit"]), 1)
            self.assertEqual(len(second["hooks"]["PostToolUse"]), 1)
            self.assertTrue((home / "hooks" / install_usage_guard.HOOK_FILE).is_file())


if __name__ == "__main__":
    unittest.main()
