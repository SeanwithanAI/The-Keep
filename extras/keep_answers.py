#!/usr/bin/env python3
"""Let The Keep ask Hermes questions. Run once in the Hermes shell:   python3 keep_answers.py
It turns on Hermes' API server, gives the three agents The Keep uses one new key, and turns every tool off for API requests
only, so a question from The Keep can get an answer but can't run anything. Chat, Telegram and scheduled jobs keep their tools.
Nothing changes until you type yes. The key is shown once: paste it into The Keep's settings, not into a chat."""
import os, re, secrets, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(os.environ.get("KEEP_HERMES_ROOT", "/opt/data"))
AGENTS = {"default": ROOT, "trackers": ROOT / "profiles" / "trackers", "study": ROOT / "profiles" / "study"}
HERMES = os.environ.get("KEEP_HERMES_CMD", "hermes").split()


def main():
    missing = [n for n, h in AGENTS.items() if not (h / "config.yaml").is_file()]
    if missing:
        sys.exit("Couldn't find these agents: %s. Nothing was changed." % ", ".join(missing))
    envs = {n: (h / ".env").read_text(encoding="utf-8") if (h / ".env").exists() else "" for n, h in AGENTS.items()}
    used = [n for n, t in envs.items() if re.search(r"^\s*(export\s+)?API_SERVER_\w+\s*=", t, re.M)]
    if used:
        sys.exit("The API server is already set up for: %s. Nothing was changed." % ", ".join(used))
    print("This will turn on the API server for: %s, with tools off for API requests." % ", ".join(AGENTS))
    if input("Type yes to continue: ").strip().lower() != "yes":
        sys.exit("Nothing was changed.")
    stamp, key = time.strftime("%Y%m%d-%H%M%S"), secrets.token_urlsafe(32)
    for n, h in AGENTS.items():      # tools off first, so no agent is ever reachable with them on
        shutil.copy2(h / "config.yaml", h / ("config.yaml.before-keep-" + stamp))
        r = subprocess.run(HERMES + ["config", "set", "platform_toolsets.api_server", "[]"], env={**os.environ, "HERMES_HOME": str(h)}, capture_output=True, text=True)
        if r.returncode:
            sys.exit("Hermes didn't accept the setting for %s, so the API server stays off.\n%s" % (n, (r.stderr or r.stdout).strip()[-400:]))
        if not re.search(r"^platform_toolsets:[^\n]*\n(?:[ \t].*\n)*?[ \t]+api_server:\s*\[\]\s*$", (h / "config.yaml").read_text(encoding="utf-8"), re.M):
            sys.exit("Couldn't confirm that tools are off for %s, so the API server stays off." % n)
    for n, h in AGENTS.items():
        f, t = h / ".env", envs[n]
        add = "API_SERVER_KEY=%s\n" % key + ("API_SERVER_ENABLED=true\nAPI_SERVER_HOST=0.0.0.0\nAPI_SERVER_PORT=8642\n" if n == "default" else "")
        old = f.stat().st_mode & 0o777 if f.exists() else 0o600
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as o:
            o.write(("" if not t or t.endswith("\n") else "\n") + add)
        os.chmod(f, old)
    print("\nDone. Your key, shown once:\n\n  %s\n\nRestart Hermes, then paste it into The Keep: Settings, Answers from Hermes." % key)


if __name__ == "__main__":
    main()
