#!/usr/bin/env python3
"""Send Hermes task names, next run times, project names and the reminder list to The Keep.
It changes one thing in Hermes: a reminder ticked in The Keep is marked done, through the reminder script's own "done" step.
Set up once inside the Hermes container:   python3 /opt/data/profiles/coder/scripts/keep_sync.py --setup
Then the scheduled job runs it. It also passes on the prices from the weekly wishlist job. With keep_usage.py in the same folder it also sends token counts and chat titles for the AI usage page.
It prints nothing when all is well, never task names, and never sends prompts or results."""
import copy, datetime, getpass, importlib.util, json, os, re, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("KEEP_SYNC_ROOT", "/opt/data"))
CONF = Path(os.environ.get("KEEP_SYNC_CONF", "/opt/data/profiles/coder/keep-sync.json"))
NAG = 6 * 3600      # say something only after this long without a successful update


def homes():
    yield "default", ROOT
    base = ROOT / "profiles"
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        if p.is_dir() and not p.name.startswith("."):
            yield p.name, p


def often(s):
    """More than about once a day: a background check, not something to list with a time."""
    if s.get("kind") == "interval":
        return (s.get("minutes") or 0) < 1440
    f = str(s.get("expr") or "").split()
    return s.get("kind") == "cron" and len(f) >= 5 and (any(c in f[-5] for c in "*/,-") or any(c in f[-4] for c in "*/-"))


def epoch(v):
    if not v:
        return None
    d = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return int(d.timestamp())


def collect(skip=()):
    """An unreadable file raises, so half an update never replaces a good one."""
    tasks, projects = [], []
    for name, home in homes():
        if name in skip:
            continue
        f = home / "cron" / "jobs.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            for j in (d["jobs"] if isinstance(d, dict) else d):
                paused = j.get("state") == "paused" or bool(j.get("paused_at"))
                if not paused and (not j.get("enabled", True) or not j.get("next_run_at")):
                    continue        # finished
                title = " ".join(str(j.get("name") or "Scheduled task").split())
                tasks.append({"id": "%s:%s" % (name, re.sub(r"[^A-Za-z0-9_.-]", "", str(j["id"]))[:60]), "title": title[:120],
                              "next": epoch(j.get("next_run_at")), "profile": name, "often": often(j.get("schedule") or {}), "paused": paused})
        f = home / "projects.db"
        if f.exists():
            c = sqlite3.connect("file:%s?mode=ro" % f, uri=True, timeout=5)
            try:
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='projects'").fetchone():
                    projects += [{"name": str(n)[:80], "profile": name} for (n,) in c.execute("SELECT name FROM projects WHERE archived=0 ORDER BY name")]
            finally:
                c.close()
    return {"tasks": tasks, "projects": projects}


def reminders():
    """The reminder script and its list, wherever a profile has them: (module, list) or (None, None)."""
    for _, home in homes():
        code = home / "scripts" / "reminders.py"
        if not code.exists():
            continue
        spec = importlib.util.spec_from_file_location("keep_reminders", code)
        mod = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        spec.loader.exec_module(mod)
        f = mod.DATA / "reminders.json"
        if f.exists():
            return mod, json.loads(f.read_text())      # the script swaps the file in one move, so this is never half written
    return None, None


AHEAD = 14          # days to plan ahead. Later reminders show on their own date


def planned(mod, db, cfg, now):
    """The day and time each reminder will really come up: {id: (day, time)}. Hermes fits only so many chore minutes in a day and
    pushes the rest back, so this runs its own planner on a copy, as if each day's list gets done."""
    sim, today, out = copy.deepcopy(db), now.date(), {}
    sim["config"] = cfg
    for n in range(AHEAD):
        d = today + datetime.timedelta(n)
        if n or sim["day"].get("date") != d.isoformat():
            sim["day"] = {}
            mod.build_day(sim, d)
        for i in [i for i in sim["day"]["items"] if i["status"] == "open"]:
            t = mod.by_id(sim, i["id"])
            if t:
                out.setdefault(i["id"], (d.isoformat(), i["time"]))
                mod.finish(sim, t, datetime.datetime.combine(d, datetime.time(23)), "done")
    return out


def chores(mod, db):
    """Every reminder's next date. occ is the date it was scheduled for and never changes when it's moved; day is when it's now planned."""
    if not mod:
        return [], []
    cfg = {**mod.DEFAULTS, **db["config"]}
    now = mod.now_for(cfg)
    today, out = now.date(), []
    plan, when = db["day"].get("items", []) if db["day"].get("date") == today.isoformat() else [], planned(mod, db, cfg, now)
    for t in db["tasks"]:
        d = mod.effective(t)
        kind = mod.day_type(cfg, d)
        at = t.get("moved_time") or t.get("time") or cfg["times"][kind][t["category"]]
        if kind == "work" and not t.get("moved_time"):
            at = max(at, cfg["work_earliest"])
        # no room in the next two weeks: the day after them, never a day Hermes won't remind on
        day, at = when.get(t["id"]) or (max(d, today + datetime.timedelta(AHEAD)).isoformat(), at)
        out.append({"id": t["id"], "title": " ".join(str(t["name"]).split())[:120], "occ": t["due"], "day": day,
                    "time": at, "kind": mod.LABEL.get(t["category"], "Reminder")})
    return out, [i["id"] for i in plan if i["status"] == "done"]


def apply(mod, ticks):
    """Mark ticked reminders done. One already finished in Telegram has a new date by now, so it's never finished twice."""
    n = 0
    with mod.store() as db:
        now = mod.now_for(db["config"])
        for x in ticks:
            t = mod.by_id(db, x["id"])
            if t and t["due"] == x["occ"]:
                mod.finish(db, t, now, "done")
                n += 1
    return n


def sync(conf, skip=()):
    data = collect(skip)
    mod, db = reminders()
    data["chores"], data["chores_done"] = chores(mod, db)
    r = send(conf, data)
    if mod and r.get("ticks") and apply(mod, r["ticks"]):
        data["chores"], data["chores_done"] = chores(*reminders())
        r = send(conf, data)
    return r


WISH = "Weekly wishlist prices"     # the job whose answer holds prices


def zone(conf):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(conf["tz"])
    except Exception:
        return None     # this computer's own time zone


def check_now(conf, asked):
    """Someone pressed Check now in The Keep: run the price job once, on its own, then send its answer. It's the only job The Keep can start."""
    if type(asked) is not int or asked <= conf.get("wish_now", 0):
        return
    conf["wish_now"] = asked            # once for each press, whether or not it works
    for name, home in homes():
        f = home / "cron" / "jobs.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        for j in (d["jobs"] if isinstance(d, dict) else d):
            if j.get("name") == WISH and j.get("enabled") and re.fullmatch(r"[A-Za-z0-9_-]+", str(j.get("id"))):
                exe = os.environ.get("KEEP_SYNC_HERMES") or shutil.which("hermes") or "/opt/hermes/bin/hermes"
                subprocess.Popen(["sh", "-c", '"$0" -p "$1" cron run "$2" && exec "$3" "$4"', exe, name, j["id"], sys.executable, os.path.abspath(__file__)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return


def confirmed(prices):
    """Prices checked on the stores' own pages, if keep_wish.py is here and new enough. Otherwise as the search found them."""
    code = Path(__file__).resolve().parent / "keep_wish.py"
    try:
        spec = importlib.util.spec_from_file_location("keep_wish", code)
        mod = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        spec.loader.exec_module(mod)
        return mod.confirm(copy.deepcopy(prices))
    except Exception:
        return prices


def wish(conf):
    """Pass the newest price check on, once. The job itself can only search the web; this is what reaches The Keep."""
    for name, home in homes():
        f = home / "cron" / "jobs.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        for j in (d["jobs"] if isinstance(d, dict) else d):
            jid = re.sub(r"[^A-Za-z0-9_.-]", "", str(j.get("id")))
            runs = sorted((home / "cron" / "output" / jid).glob("*.md")) if j.get("name") == WISH and jid.strip(".") else []
            runs = [f for f in runs[-8:] if "## Response" in f.read_text(encoding="utf-8")]      # days with nothing to look up have no answer
            if not runs or conf.get("wish") == runs[-1].name:
                continue
            text = runs[-1].read_text(encoding="utf-8")
            conf["wish"] = runs[-1].name        # good or bad, each answer is read once
            day = datetime.datetime.strptime(runs[-1].name[:19], "%Y-%m-%d_%H-%M-%S").astimezone(zone(conf)).date().isoformat()
            a = text.rpartition("## Response")[2]
            try:
                prices = json.loads(a[a.index("{"):a.rindex("}") + 1])["prices"]
            except (ValueError, KeyError, TypeError):
                return "The latest wishlist prices came back in a form The Keep can't read. It will try again at the next check."
            try:
                send(conf, {"day": day, "prices": confirmed(prices)}, "/api/hermes/wish")
            except urllib.error.HTTPError as e:
                if e.code != 404:               # 404: The Keep is older than this script
                    raise
    return ""


def usage(conf):
    """What Hermes used, if keep_usage.py is here. Its own update, so a problem there never holds up tasks or reminders."""
    code = Path(__file__).resolve().parent / "keep_usage.py"
    if not code.exists():
        return
    spec = importlib.util.spec_from_file_location("keep_usage", code)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    data = mod.collect(list(homes()), conf, CONF.with_name("keep-usage.json"))
    try:
        send(conf, data, "/api/hermes/usage")
    except urllib.error.HTTPError as e:
        if e.code == 400:               # The Keep is one version behind
            send(conf, mod.older(data), "/api/hermes/usage")
        elif e.code != 404:             # 404: older still. The totals are saved here meanwhile
            raise


class NoRedirect(urllib.request.HTTPRedirectHandler):   # never carry the key to another address
    def redirect_request(self, *a):
        return None


def send(conf, data, path="/api/hermes/sync"):
    req = urllib.request.Request(conf["url"] + path, data=json.dumps(data).encode(), method="POST", headers={
        "Content-Type": "application/json", "X-PV": "1", "Authorization": "Bearer " + conf["key"], "User-Agent": "keep-sync"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
        return json.loads(r.read())


def save(conf):
    tmp = CONF.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(conf, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONF)


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        return "The Keep didn't accept the key. Make a new one in its Settings and run the setup again." if e.code == 401 else "The Keep answered with error %d." % e.code
    if isinstance(e, (urllib.error.URLError, OSError)) and not isinstance(e, FileNotFoundError):
        return "The Keep couldn't be reached at the saved address."
    return "A Hermes file couldn't be read (%s)." % type(e).__name__


def main():
    if "--setup" in sys.argv:
        url = input("Address of The Keep (like http://192.168.1.20:8095): ").strip().rstrip("/")
        if not re.fullmatch(r"https?://[^/\s]+", url):
            sys.exit("That doesn't look like an address. Include http:// and the port, with nothing after it.")
        conf = {"url": url, "key": getpass.getpass("Key from The Keep (hidden as you paste): ").strip(), "ok": int(time.time()), "said": 0, "skip": []}
        try:
            r = sync(conf)
        except Exception as e:
            sys.exit("Not connected. " + why(e))
        save(conf)
        print("Connected. Sent %d tasks, %d reminders and %d projects." % (r["tasks"], r.get("chores", 0), r["projects"]))
        return
    if not CONF.exists():
        return                      # not set up yet
    conf = json.loads(CONF.read_text())
    try:
        r = sync(conf, conf.get("skip") or ())
        conf.update(ok=int(time.time()), said=0)
        say = ""
        try:
            say = wish(conf)
        except Exception:
            conf.pop("wish", None)              # try again next time
        try:
            check_now(conf, r.get("wish_now"))
        except Exception:
            pass                                # The Keep offers the button again after a while
        try:
            usage(conf)
        except Exception:
            pass                                # the page itself says when its numbers are old
        save(conf)
        if say:
            print(say)
    except Exception as e:
        if time.time() - conf.get("ok", 0) > NAG and not conf.get("said"):
            conf["said"] = 1
            save(conf)
            print("The Keep hasn't received your Hermes tasks for a few hours. " + why(e))


if __name__ == "__main__":
    main()
