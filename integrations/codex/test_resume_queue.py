import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import resume_queue


class ResumeQueueTests(unittest.TestCase):
    def test_active_writer_conflict_retries_same_session_and_preserves_pending(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old_root = resume_queue.ROOT
            resume_queue.ROOT = root
            session = "12345678-1234-4234-8234-123456789012"
            path = resume_queue.target("codex", session)
            item = {"due": resume_queue.time.time() - 10, "token": "fixed-token", "cwd": temp}
            path.write_text(json.dumps(item), encoding="utf-8")
            calls = []

            def fake_run(args, **kwargs):
                calls.append((list(args), json.loads(path.read_text(encoding="utf-8"))))
                if len(calls) < 3:
                    kwargs["stdout"].write(b"thread-store conflict: already has an active writer\n")
                    return types.SimpleNamespace(returncode=1)
                kwargs["stdout"].write(b"resumed same thread\n")
                return types.SimpleNamespace(returncode=0)

            try:
                with patch.object(resume_queue.subprocess, "run", side_effect=fake_run), \
                     patch.object(resume_queue.time, "sleep") as sleep:
                    resume_queue.run("codex", session, "fixed-token", "codex.exe")
                self.assertEqual(len(calls), 3)
                self.assertTrue(all(call[0][1:4] == ["exec", "resume", "--skip-git-repo-check"] for call in calls))
                self.assertTrue(all(call[0][4] == session for call in calls))
                self.assertEqual([call[1].get("attempt", 0) for call in calls], [0, 1, 2])
                self.assertEqual(sleep.call_args_list, [unittest.mock.call(120), unittest.mock.call(300)])
                self.assertFalse(path.exists(), "successful same-session resume clears the pending queue")
            finally:
                resume_queue.ROOT = old_root

    def test_conflict_retries_are_bounded_and_pending_record_remains(self):
        with tempfile.TemporaryDirectory() as temp:
            old_root = resume_queue.ROOT
            resume_queue.ROOT = Path(temp)
            session = "12345678-1234-4234-8234-123456789012"
            path = resume_queue.target("codex", session)
            path.write_text(json.dumps({"due": resume_queue.time.time() - 10, "token": "tok", "cwd": temp}), encoding="utf-8")
            calls = []

            def always_conflict(args, **kwargs):
                calls.append(args)
                kwargs["stdout"].write(b"already has an active writer")
                return types.SimpleNamespace(returncode=1)

            try:
                with patch.object(resume_queue.subprocess, "run", side_effect=always_conflict), \
                     patch.object(resume_queue.time, "sleep") as sleep:
                    resume_queue.run("codex", session, "tok", "codex.exe")
                self.assertEqual(len(calls), len(resume_queue.RETRY_DELAYS) + 1)
                self.assertEqual(sleep.call_count, len(resume_queue.RETRY_DELAYS))
                pending = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(pending["token"], "tok")
                self.assertEqual(pending["attempt"], len(resume_queue.RETRY_DELAYS))
                self.assertIn("already has an active writer", pending["last_error"])
            finally:
                resume_queue.ROOT = old_root


if __name__ == "__main__":
    unittest.main()
