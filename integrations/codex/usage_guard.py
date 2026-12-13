"""Provider-neutral quota policy with a Codex transcript adapter.

Adapters return a normalized snapshot: {remaining_percent, reset_at}. The hook
only reads usage state and emits Codex hook decisions; it never runs commands.
"""
import json
import os
import re
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

THRESHOLD = 20
MAX_TAIL = 8 * 1024 * 1024
OVERRIDE = re.compile(r"^\s*override usage guard:\s*(\S.*)$", re.I)


def codex_home():
    configured = os.environ.get("CODEX_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".codex"


def codex_snapshot(path, now):
    """Codex adapter: parse the newest rate limit event in a transcript."""
    if not path:
        return None
    try:
        with Path(path).open("rb") as f:
            pos = f.seek(0, 2)
            end = max(0, pos - MAX_TAIL)
            carry = b""
            while pos > end:
                start = max(end, pos - 65536)
                f.seek(start)
                rows = (f.read(pos - start) + carry).split(b"\n")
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
                        windows = []
                        resets = []
                        for key in ("primary", "secondary"):
                            window = limits.get(key) or {}
                            used = window.get("used_percent")
                            if isinstance(used, (int, float)) and 0 <= used <= 100:
                                reset = window.get("resets_at")
                                if not isinstance(reset, (int, float)) or reset > now:
                                    windows.append(100 - used)
                                    if isinstance(reset, (int, float)):
                                        resets.append(reset)
                        if windows:
                            return {"remaining_percent": min(windows),
                                    "reset_at": min(resets) if resets else None}
                        if limits:
                            return None
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
    except OSError:
        return None
    return None


def normalized_snapshot(data, now):
    """Generic adapter input for any provider that supplies normalized quota data."""
    quota = data.get("quota_snapshot")
    if isinstance(quota, dict):
        left, reset = quota.get("remaining_percent"), quota.get("reset_at")
        if (isinstance(left, (int, float)) and 0 <= left <= 100
                and (reset is None or isinstance(reset, (int, float)) and reset > now)):
            return {"remaining_percent": left, "reset_at": reset}
    # Provider-specific adapters are registered here. Unsupported providers
    # fail open until they supply the normalized adapter contract above.
    provider = str(data.get("provider", "codex")).lower()
    if provider == "codex":
        return codex_snapshot(data.get("transcript_path"), now)
    return None


def state_path(session_id, home=None):
    # Session IDs are untrusted input. Use a digest as a safe local filename.
    import hashlib
    key = hashlib.sha256(str(session_id or "unknown").encode("utf-8", "replace")).hexdigest()
    folder = (Path(home) if home is not None else codex_home()) / "usage-guard"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (key + ".json")


def read_state(session_id, home=None):
    try:
        state = json.loads(state_path(session_id, home).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def write_state(session_id, state, home=None):
    target = state_path(session_id, home)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(target)


def clear_state(session_id, home=None):
    try:
        state_path(session_id, home).unlink(missing_ok=True)
    except OSError:
        pass


def handle(data, now, state_home=None, schedule_resume=True):
    event = data.get("hook_event_name")
    if event not in ("UserPromptSubmit", "PostToolUse"):
        return {}
    session_id = data.get("session_id") or "unknown"
    provider_id = str(data.get("provider", "codex")).lower()
    snapshot = normalized_snapshot(data, now)
    left = snapshot.get("remaining_percent") if snapshot else None
    reset_at = snapshot.get("reset_at") if snapshot else None
    state = read_state(session_id, state_home)
    if state.get("reset_at") and state["reset_at"] <= now:
        clear_state(session_id, state_home)
        state = {}
    prompt = data.get("prompt", data.get("prompt_text", ""))
    override = OVERRIDE.match(prompt) if isinstance(prompt, str) else None
    if override:
        # Explicit, session-scoped user override; it expires at quota reset.
        write_state(session_id, {"override": True, "reset_at": reset_at}, state_home)
        if schedule_resume:
            try:
                import resume_queue
                resume_queue.cancel(provider_id, session_id)
            except (ImportError, AttributeError, OSError, ValueError, TypeError):
                pass
        return {"systemMessage": "Usage guard override enabled for this session until quota reset."}
    if state.get("override"):
        return {}
    paused = state.get("paused")
    if paused and (reset_at is None or reset_at > now):
        left = 0 if left is None else left
    if left is None or left >= THRESHOLD:
        if paused:
            clear_state(session_id, state_home)
        return {}
    msg = f"Provider quota below 20% ({left:.2f}% remaining in the tightest window)."
    write_state(session_id, {"paused": True, "reset_at": reset_at}, state_home)
    if event == "UserPromptSubmit":
        return {"decision": "block", "reason": msg +
                " Paused until reset. To continue now, submit: override usage guard: <reason>."}
    instructions = (
        msg + " Wrap up now. Do not start new work, broad tests or new agents. "
        "Stop new worker tasks. Save a brief private handoff. For each repository changed by this task, "
        "review and commit only the intended changes, then push all such commits to the intended remote branch. "
        "Never force push, publish secrets or private deliverables, include unrelated work or bypass permissions. "
        "If a branch or destination is uncertain, leave it local and report the blocker. "
        "Record the pending user task for continuation after reset, then end the turn."
    )
    if schedule_resume:
        try:
            import resume_queue
            resume_queue.enqueue(provider_id, session_id, reset_at, data.get("cwd"))
        except (ImportError, AttributeError, OSError, ValueError, TypeError):
            pass
    return {"systemMessage": msg + " Wrap up and pause until reset.",
            "hookSpecificOutput": {"hookEventName": event, "additionalContext": instructions}}


if __name__ == "__main__":
    try:
        print(json.dumps(handle(json.load(sys.stdin), time.time())))
    except (OSError, ValueError, TypeError, AttributeError):
        print("{}")
