"""Local Codex usage guard. Emits instructions only, never runs repository code."""
import json
import sys
import time
from pathlib import Path

THRESHOLD = 20
MAX_TAIL = 8 * 1024 * 1024

def remaining(path, now):
    if not path:
        return None
    with Path(path).open("rb") as f:
        pos = f.seek(0, 2)
        end = max(0, pos - MAX_TAIL)
        carry = b""
        while pos > end:
            start = max(end, pos - 65536)
            f.seek(start)
            rows = (f.read(pos-start) + carry).split(b"\n")
            pos = start
            carry = rows.pop(0) if pos else b""
            for line in reversed(rows):
                if b'"token_count"' not in line or b'"rate_limits"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                    if obj.get("type") != "event_msg":
                        continue
                    event = obj["payload"]
                    if event.get("type") != "token_count":
                        continue
                    limits = event.get("rate_limits") or {}
                    if limits.get("limit_id") not in (None, "codex"):
                        continue
                    left = []
                    for key in ("primary", "secondary"):
                        w = limits.get(key) or {}
                        used = w.get("used_percent")
                        if not isinstance(used, (int, float)) or not 0 <= used <= 100:
                            continue
                        reset = w.get("resets_at")
                        if isinstance(reset, (int, float)) and reset <= now:
                            continue
                        left.append(100 - used)
                    if left:
                        return min(left)
                    if limits:
                        return None
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    return None

def handle(data, now):
    event = data.get("hook_event_name")
    if event not in ("UserPromptSubmit", "PostToolUse"):
        return {}
    left = remaining(data.get("transcript_path"), now)
    if left is None or left >= THRESHOLD:
        return {}
    msg = f"Codex quota below 20% ({left:.2f}% remaining in the tightest window)."
    if event == "UserPromptSubmit":
        return {"decision":"block", "reason":msg+" Paused to preserve quota. Resume after reset or disable this hook in /hooks."}
    instructions = (
        msg + " Wrap up now. Do not start new work, broad tests or new agents. "
        "Stop new worker tasks. Save a brief private handoff. For each repository changed by this task, "
        "review and commit only the intended changes, then push all such commits to the intended remote branch. "
        "Never force push, publish secrets or private deliverables, include unrelated work or bypass permissions. "
        "If a branch or destination is uncertain, leave it local and report the blocker. "
        "Verify pushes, summarize remaining work and end the turn. Never poll for reset."
    )
    return {"systemMessage":msg+" Wrap up, push task branches and pause.",
            "hookSpecificOutput":{"hookEventName":event, "additionalContext":instructions}}

if __name__ == "__main__":
    try:
        print(json.dumps(handle(json.load(sys.stdin), time.time())))
    except (OSError, ValueError, TypeError, AttributeError):
        print("{}")
