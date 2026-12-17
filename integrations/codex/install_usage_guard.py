"""Install the local Codex quota guard as a user-scoped hook.

The installer only merges its two command handlers into hooks.json. It does not
edit config.toml, change hook trust, or invoke Codex with trust bypass options.
"""
import json
import os
from pathlib import Path
import shutil
import sys


HOOK_FILE = "archi_magic_usage_guard.py"
MARKER = "archi-magic usage guard"


def codex_home():
    configured = os.environ.get("CODEX_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".codex"


def install(home=None, source=None):
    home = Path(home) if home is not None else codex_home()
    source = Path(source) if source is not None else Path(__file__).with_name("usage_guard.py")
    if not source.is_file():
        raise FileNotFoundError(f"Usage guard script not found: {source}")

    hooks_dir = home / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    script = hooks_dir / HOOK_FILE
    shutil.copy2(source, script)
    resume_source = source.with_name("resume_queue.py")
    if resume_source.is_file():
        shutil.copy2(resume_source, hooks_dir / "resume_queue.py")

    config_path = home / "hooks.json"
    if config_path.exists():
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("hooks.json must contain a JSON object")
    else:
        config = {}
    hooks = config.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("hooks.json 'hooks' property must be an object")

    # Use an absolute path and platform-specific command override. User-level
    # hooks run in all projects; Codex itself still requires review and trust.
    py_script = str(script.resolve())
    command = f'python "{py_script}"'
    command_windows = f'py -3 "{py_script}"'
    events = {
        "UserPromptSubmit": {"type": "command", "command": command,
                             "commandWindows": command_windows, "timeout": 10,
                             "statusMessage": MARKER},
        "PostToolUse": {"type": "command", "command": command,
                        "commandWindows": command_windows, "timeout": 10,
                        "statusMessage": MARKER},
    }
    for event, handler in events.items():
        groups = hooks.setdefault(event, [])
        if not isinstance(groups, list):
            raise ValueError(f"hooks.json '{event}' property must be an array")
        # Remove only this installer's old entries; keep all other handlers and
        # matcher groups byte-for-byte at the JSON data level.
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                continue
            group["hooks"] = [h for h in group["hooks"]
                              if not (isinstance(h, dict) and h.get("statusMessage") == MARKER)]
        groups[:] = [g for g in groups if not isinstance(g, dict) or g.get("hooks")]
        groups.append({"hooks": [handler]})

    config["hooks"] = hooks
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = config_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    temporary.replace(config_path)
    return script, config_path


if __name__ == "__main__":
    try:
        script, config = install()
        print(f"Installed {script}\nUpdated {config}\nReview and trust the new handlers in Codex /hooks.")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Install failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
