"""One-shot user-session wakeup. Never accept executable names from hook input."""
import json, os, shutil, subprocess, sys, time, uuid
from pathlib import Path

ROOT = Path.home() / ".archi-magic" / "resume"
PROMPT = ("Quota window reset. Check remaining usage and the latest user directions. "
          "Continue only the unfinished authorized task if still pending. "
          "Stop if cancelled, completed, or superseded.")
LOCK_CONFLICT = "already has an active writer"
RETRY_DELAYS = (120, 300, 600)

def target(provider, session):
    if provider not in ("codex", "claude", "gemini"):
        raise ValueError("unsupported resume adapter")
    return ROOT / (provider + "-" + str(uuid.UUID(str(session))) + ".json")

def cancel(provider, session):
    target(provider, session).unlink(missing_ok=True)

def enqueue(provider, session, reset_epoch, cwd):
    path = target(provider, session)
    due = int(reset_epoch) + 90
    if due <= time.time() or not cwd or not Path(cwd).is_dir():
        return False
    exe = shutil.which(provider, path=os.environ.get("PATH",""))
    if not exe or (os.name == "nt" and not exe.lower().endswith(".exe")):
        return False
    ROOT.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing.get("due", 0) >= due:
                # Start a recovery worker too. An OS lock below ensures only
                # one worker can invoke the provider for this session.
                token = existing["token"]
                flags = 0x08000000 if os.name == "nt" else 0
                subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), provider,
                                  str(session), token, exe], cwd=str(Path.home()),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=flags,
                                 start_new_session=os.name != "nt")
                return True
        except (OSError, ValueError, KeyError, TypeError):
            pass
    token = uuid.uuid4().hex
    temp = path.with_suffix("." + token)
    temp.write_text(json.dumps(dict(due=due, token=token, cwd=str(cwd))))
    temp.replace(path)
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), provider,
                      str(session), token, exe], cwd=str(Path.home()),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=flags,
                     start_new_session=os.name != "nt")
    return True

def run(provider, session, token, exe):
    path = target(provider, session)
    lock_path = path.with_suffix(".lock")
    lock_file = lock_path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0, 2)
            if lock_file.tell() == 0:
                lock_file.write(b"0"); lock_file.flush()
            lock_file.seek(0)
            try:
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return
        else:
            import fcntl
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return
        _run_locked(provider, session, token, exe, path)
    finally:
        lock_file.close()


def _run_locked(provider, session, token, exe, path=None):
    path = path or target(provider, session)
    while path.exists():
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if item["token"] != token:
            return
        delay = item["due"] - time.time()
        if delay <= 0:
            break
        time.sleep(min(60, delay))
    else:
        return
    if time.time() - item["due"] > 3600:
        item["expired"] = True
        path.write_text(json.dumps(item), encoding="utf-8")
        return
    args = {"codex":["exec","resume","--skip-git-repo-check",session,PROMPT],
            "claude":["--resume",session,"-p",PROMPT],
            "gemini":["--resume",session,"-p",PROMPT]}[provider]
    log_path = path.with_suffix(".log")
    attempt = int(item.get("attempt", 0))
    while True:
        # Re-read the queue record before every attempt. An override or newer
        # token cancels this worker without creating another session.
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if current.get("token") != token:
            return
        item = current
        start = log_path.stat().st_size if log_path.exists() else 0
        try:
            with log_path.open("ab") as log:
                result = subprocess.run([exe] + args, cwd=item["cwd"], stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=log, check=False)
            with log_path.open("rb") as log:
                log.seek(start)
                output = log.read().decode("utf-8", "replace")
        except OSError as exc:
            output = str(exc)
            result = None
        if result is not None and result.returncode == 0:
            path.unlink(missing_ok=True)
            return
        if LOCK_CONFLICT.lower() not in output.lower() or attempt >= len(RETRY_DELAYS):
            item["attempt"] = attempt
            item["last_error"] = output[-2000:]
            path.write_text(json.dumps(item), encoding="utf-8")
            return
        delay = RETRY_DELAYS[attempt]
        attempt += 1
        item.update(attempt=attempt, due=time.time() + delay,
                    last_error=output[-2000:])
        path.write_text(json.dumps(item), encoding="utf-8")
        time.sleep(delay)

if __name__ == "__main__":
    run(*sys.argv[1:])
