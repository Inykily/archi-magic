"""Opt in to Claude Code quota hooks and statusLine capture."""
import json
import os
from pathlib import Path
import shutil
import sys

MARKER = "archi-magic Claude quota guard"
SCRIPT = "archi_magic_claude_quota.py"


def claude_home():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))).expanduser()


def install(home=None, source=None):
    home = Path(home) if home is not None else claude_home()
    source = Path(source) if source is not None else Path(__file__).with_name("claude_quota.py")
    if not source.is_file():
        raise FileNotFoundError(f"Claude quota adapter not found: {source}")
    settings_path = home / "settings.json"
    if settings_path.exists():
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        if not isinstance(settings, dict):
            raise ValueError("Claude settings.json must contain a JSON object")
    else:
        settings = {}
    hook_dir = home / "hooks"
    script = hook_dir / SCRIPT
    path_text = script.resolve().as_posix()
    runner = 'py -3' if os.name == "nt" else 'python3'
    hook_command = f'{runner} "{path_text}" --hook'
    status_command = f'{runner} "{path_text}" --statusline'
    current_status = settings.get("statusLine")
    has_custom_status = bool(current_status and current_status !=
                              {"type": "command", "command": status_command})
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("Claude settings.json 'hooks' property must be an object")
    groups = hooks.setdefault("UserPromptSubmit", [])
    if not isinstance(groups, list):
        raise ValueError("Claude settings.json hooks.UserPromptSubmit must be an array")

    hook_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, script)
    shutil.copy2(source.parents[1] / "codex" / "usage_guard.py", hook_dir / "usage_guard.py")

    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            continue
        group["hooks"] = [item for item in group["hooks"]
                          if not (isinstance(item, dict) and item.get("statusMessage") == MARKER)]
    groups[:] = [group for group in groups if not isinstance(group, dict) or group.get("hooks")]
    groups.append({"hooks": [{"type": "command", "statusMessage": MARKER,
                               "command": hook_command, "timeout": 10}]})
    if not current_status:
        settings["statusLine"] = {"type": "command", "command": status_command}

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = settings_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    temporary.replace(settings_path)
    return script, settings_path, has_custom_status


if __name__ == "__main__":
    try:
        script, settings, has_custom_status = install()
        print(f"Installed {script}\nUpdated {settings}")
        print("Review settings.json and the command hook in Claude Code /hooks. Workspace trust still applies.")
        if has_custom_status:
            print("Your existing statusLine was preserved. Add capture_statusline(data) to its script before relying on the quota hook.")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Install failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
