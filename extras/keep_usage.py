#!/usr/bin/env python3
"""Adds up what Hermes used, for the AI usage page in The Keep. keep_sync.py runs it; put both in the same folder.
It reads token counts, times, model names and chat titles from each profile's state.db, and three settings from config.yaml.
It never reads what was said in a chat, and it changes nothing in Hermes.
Profiles in "usage_skip" (keep-sync.json) are never opened. Without that setting, "trackers" is skipped.
Hermes deletes old chats, so daily totals are kept in keep-usage.json next to keep-sync.json."""
import datetime, hashlib, json, os, shutil, sqlite3, subprocess, time
from pathlib import Path

DAYS = 90               # daily totals kept
CHAT_DAYS = 30          # a chat stays listed this long after it was last used
LIMITS_EVERY = 3600     # plan limits are asked for once an hour. That uses no tokens
BREAK = 3600            # after an hour, the provider's saved copy of a chat is gone
KINDS = {"prompt_suggestion": "suggest", "cache_warm": "warm"}
FIELDS = "api_call_count, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, estimated_cost_usd"


def zone(conf):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(conf["tz"])
    except Exception:
        return None     # this computer's own time zone


def day(ts, tz):
    return datetime.datetime.fromtimestamp(ts, tz).date().isoformat()


def share(con, sid, a, b, tz):
    """The days after a, up to b, weighted by how many replies each had. Counters only give one total for a whole chat."""
    n = {}
    for (t,) in con.execute("SELECT timestamp FROM messages WHERE session_id=? AND role='assistant' AND timestamp>? AND timestamp<=?", (sid, a, b + 1)):
        d = day(t, tz)
        n[d] = n.get(d, 0) + 1
    total = sum(n.values())
    return {d: x / total for d, x in n.items()} if total else {day(b, tz): 1.0}


def returns(con, sid):
    """How often someone wrote in this chat again after more than an hour of quiet."""
    return con.execute("SELECT COUNT(*) FROM (SELECT role, timestamp - LAG(timestamp) OVER (ORDER BY timestamp, id) AS gap FROM messages "
                       "WHERE session_id=?) WHERE role='user' AND gap>?", (sid, BREAK)).fetchone()[0]


def read(name, home, led, tz):
    con = sqlite3.connect("file:%s?mode=ro" % (home / "state.db"), uri=True, timeout=5)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_model_usage'").fetchone():
            return
        here, chats = set(), {}
        for sid, source, title, model, task, first, last, *v in con.execute(
                "SELECT u.session_id, s.source, s.title, u.model, u.task, u.first_seen, u.last_seen, " + ", ".join("SUM(u.%s)" % f for f in FIELDS.split(", ")) +
                " FROM session_model_usage u JOIN sessions s ON s.id=u.session_id GROUP BY u.session_id, u.model, u.task"):
            first, last, v = first or 0, last or first or 0, [x or 0 for x in v]
            if not last:
                continue
            key = "|".join((name, sid, model, task))
            here.add(key)
            old = led["seen"].get(key)
            new = [x - y for x, y in zip(v, old["v"])] if old else v
            kind = KINDS.get(task, "helper") if task else "job" if source == "cron" else "chat"
            if any(x > 0 for x in new) and all(x > -1e-6 for x in new):       # a counter that went down was reset: start again from it
                for d, part in share(con, sid, old["at"] + 1 if old else first - 1, last, tz).items():
                    row = led["days"].setdefault(d, {}).setdefault("|".join((name, model, kind)), [0] * 6)
                    for i, x in enumerate(new):
                        row[i] += x * part
            led["seen"][key] = {"v": v, "at": last}
            if not task and v[0]:
                c = chats.setdefault(sid, {"title": " ".join(str(title or "").split())[:80], "kind": kind, "last": 0, "m": {}})
                c["last"], c["m"][model] = max(c["last"], last), v
        for sid, c in chats.items():
            cid = hashlib.sha256((name + "|" + sid).encode()).hexdigest()[:16]
            was = led["chats"].get(cid)
            if was and was["last"] == int(c["last"]) and was["title"] == c["title"]:
                continue
            model, v = max(c["m"].items(), key=lambda x: (x[1][5], x[1][0]))       # the model that did most of the work
            led["chats"][cid] = {"title": c["title"], "who": name, "model": model, "kind": c["kind"], "calls": v[0], "size": round((v[1] + v[3] + v[4]) / v[0]),
                                 "out": v[2], "cost": round(v[5], 4), "back": returns(con, sid) if c["kind"] == "chat" else 0, "last": int(c["last"])}
        for k in [k for k in led["seen"] if k.startswith(name + "|") and k not in here]:
            del led["seen"][k]
    finally:
        con.close()


def settings(home):
    """The three settings the page can suggest. None when the file can't be read."""
    try:
        import yaml
        c = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8")) or {}
        z, d = c.get("compression") or {}, c.get("display") or {}
        return {"cap": int(z.get("threshold_tokens") or 0), "idle": int(z.get("idle_compact_after_seconds") or 0), "suggest": d.get("prompt_suggestions", True) is not False}
    except Exception:
        return None


def limits(led, now):
    """How much of the plan is used, from Hermes' own usage command."""
    if now - led.get("asked", 0) < LIMITS_EVERY - 60:
        return
    led["asked"] = int(now)
    exe = os.environ.get("KEEP_SYNC_HERMES") or shutil.which("hermes") or "/opt/hermes/bin/hermes"
    try:
        r = json.loads(subprocess.run([exe, "usage", "--json"], capture_output=True, text=True, timeout=60).stdout)
        W = [{"label": str(w["label"])[:40], "used": float(w["used_percent"]), "resets": int(datetime.datetime.fromisoformat(w["resets_at"]).timestamp())}
             for w in r.get("windows") or [] if w.get("used_percent") is not None and w.get("resets_at")]
    except Exception:
        return          # keep the last reading; the page shows how old it is
    if W:
        led["limits"] = {"at": int(now), "windows": W}
    for w in W:
        if "week" in w["label"].lower():
            k = "%s|%d" % (w["label"], round(w["resets"] / 3600))
            led["weeks"][k] = max(led["weeks"].get(k, 0), w["used"])
    led["weeks"] = dict(sorted(led["weeks"].items(), key=lambda x: int(x[0].rpartition("|")[2]))[-12:])


def collect(homes, conf, path, now=None):
    now, tz, path = now or time.time(), zone(conf), Path(path)
    led = {"seen": {}, "days": {}, "chats": {}, "weeks": {}}
    if path.exists():
        led.update(json.loads(path.read_text(encoding="utf-8")))
    skip = conf.get("usage_skip", ["trackers"])
    used = [(n, h) for n, h in homes if n not in skip and (h / "state.db").exists()]
    for name, home in used:
        read(name, home, led, tz)
    limits(led, now)
    oldest = day(now - DAYS * 86400, tz)
    led["days"] = {d: r for d, r in led["days"].items() if d >= oldest}
    led["chats"] = {k: c for k, c in led["chats"].items() if c["last"] > now - CHAT_DAYS * 86400}
    tmp = path.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(led, f)
    os.chmod(tmp, 0o600)        # folders with inherited permissions can widen the line above
    os.replace(tmp, path)
    days = [[d, *k.split("|"), *[round(x) for x in v[:5]], round(v[5], 4)] for d, r in sorted(led["days"].items()) for k, v in sorted(r.items())]
    chats = sorted(led["chats"].items(), key=lambda x: (-x[1]["cost"], -x[1]["calls"] * x[1]["size"]))[:60]
    return {"v": 1, "today": day(now, tz), "days": days[-3000:], "chats": [{"id": k, **c} for k, c in chats], "limits": led.get("limits"),
            "weeks": [[int(k.rpartition("|")[2]) * 3600, k.rpartition("|")[0], u] for k, u in led["weeks"].items()],
            "set": {n: s for n, s in ((n, settings(h)) for n, h in used) if s}, "skipped": sorted(skip)}
