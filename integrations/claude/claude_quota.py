"""Claude Code hook adapter using its documented statusLine rate-limit data."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))).expanduser()
MAX_SNAPSHOT_AGE = 600
shared = Path(__file__).resolve().parent / "usage_guard.py"
if not shared.is_file():
    shared = Path(__file__).resolve().parents[1] / "codex" / "usage_guard.py"
sys.path.insert(0, str(shared.parent))
import usage_guard


def snapshot_path(session_id, root=ROOT):
    digest = hashlib.sha256(str(session_id or "unknown").encode("utf-8", "replace")).hexdigest()
    folder = Path(root) / "usage-guard" / "snapshots"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (digest + ".json")


def capture_statusline(data, now=None, root=ROOT):
    """Persist current server-reported five-hour and seven-day limits."""
    now = time.time() if now is None else now
    limits = data.get("rate_limits")
    if not isinstance(limits, dict):
        if data.get("session_id"):
            try:
                snapshot_path(data["session_id"], root).unlink(missing_ok=True)
            except OSError:
                pass
        return None
    remaining, resets = [], []
    for name in ("five_hour", "seven_day"):
        window = limits.get(name)
        if not isinstance(window, dict):
            continue
        used = window.get("used_percentage")
        reset = window.get("resets_at")
        if (isinstance(used, (int, float)) and 0 <= used <= 100
                and isinstance(reset, (int, float)) and reset > now):
            remaining.append(100 - used)
            resets.append(reset)
    if not remaining:
        try:
            snapshot_path(data.get("session_id"), root).unlink(missing_ok=True)
        except OSError:
            pass
        return None
    snapshot = {"remaining_percent": min(remaining), "reset_at": min(resets),
                "captured_at": now, "provider": "claude"}
    try:
        path = snapshot_path(data.get("session_id"), root)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(snapshot), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        pass
    return snapshot


def read_snapshot(session_id, now=None, root=ROOT):
    now = time.time() if now is None else now
    try:
        item = json.loads(snapshot_path(session_id, root).read_text(encoding="utf-8"))
        age = now - item.get("captured_at", 0)
        left, reset = item.get("remaining_percent"), item.get("reset_at")
        if (0 <= age <= MAX_SNAPSHOT_AGE and isinstance(left, (int, float))
                and 0 <= left <= 100 and isinstance(reset, (int, float)) and reset > now):
            return {"remaining_percent": left, "reset_at": reset}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def handle_hook(data, now=None, root=ROOT):
    now = time.time() if now is None else now
    snapshot = read_snapshot(data.get("session_id"), now, root)
    payload = dict(data, provider="claude", quota_snapshot=snapshot,
                   hook_event_name="UserPromptSubmit")
    return usage_guard.handle(payload, now, state_home=root, schedule_resume=False)


def main():
    try:
        data = json.load(sys.stdin)
        if "--statusline" in sys.argv[1:]:
            capture_statusline(data)
            limits = data.get("rate_limits") or {}
            fields = []
            for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
                used = (limits.get(key) or {}).get("used_percentage")
                if isinstance(used, (int, float)):
                    fields.append(f"{label} {100-used:.0f}% left")
            print("Quota: " + " | ".join(fields) if fields else "Quota: unavailable")
            return
        if data.get("hook_event_name") == "UserPromptSubmit":
            print(json.dumps(handle_hook(data)))
        else:
            print("{}")
    except (OSError, ValueError, TypeError, AttributeError):
        print("Quota: unavailable" if "--statusline" in sys.argv[1:] else "{}")


if __name__ == "__main__":
    main()
