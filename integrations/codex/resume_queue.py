"""One-shot user-session wakeup. Never accept executable names from hook input."""
import json, os, shutil, subprocess, sys, time, uuid
from pathlib import Path

ROOT = Path.home() / ".archi-magic" / "resume"
PROMPT = ("Quota window reset. Check remaining usage and the latest user directions. "
          "Continue only the unfinished authorized task if still pending. "
          "Stop if cancelled, completed, or superseded.")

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
    if path.exists() and json.loads(path.read_text())["due"] >= due:
        return True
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
    while path.exists():
        item = json.loads(path.read_text())
        if item["token"] != token:
            return
        delay = item["due"] - time.time()
        if delay <= 0:
            break
        time.sleep(min(60, delay))
    else:
        return
    if time.time() - item["due"] > 3600:
        path.unlink(missing_ok=True)
        return
    path.unlink()
    args = {"codex":["exec","resume","--skip-git-repo-check",session,PROMPT],
            "claude":["--resume",session,"-p",PROMPT],
            "gemini":["--resume",session,"-p",PROMPT]}[provider]
    with path.with_suffix(".log").open("ab") as log:
        subprocess.run([exe]+args, cwd=item["cwd"], stdin=subprocess.DEVNULL,
                       stdout=log, stderr=log, check=False)

if __name__ == "__main__":
    run(*sys.argv[1:])
