#!/usr/bin/env python3
"""Adds up what Hermes used, for the AI usage page in The Keep. keep_sync.py runs it; put both in the same folder.
It reads token counts, times, model names and chat titles from each profile's state.db, the size of each AI call from the
"API call" lines in agent.log, three settings from config.yaml, and prices from Hermes' model catalog.
It never reads what was said in a chat, and it changes nothing in Hermes.
Profiles in "usage_skip" (keep-sync.json) are never opened. Without that setting, "trackers" is skipped.
Profiles in "usage_totals_only" are counted, but their chat titles are never read.
Optional, for exact Tinfoil charges:   python3 keep_usage.py --key tinfoil   (asks for an admin key, hidden as you paste)
Hermes deletes old chats, so daily totals are kept in keep-usage.json next to keep-sync.json."""
import datetime, getpass, hashlib, json, os, re, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

DAYS = 90               # daily totals kept
CHAT_DAYS = 30          # a chat stays listed this long after it was last used
LIMITS_EVERY = 3600     # plan limits are asked for once an hour. That uses no tokens
PAUSE = 300             # saved copies of a chat last 5 minutes or an hour, so a reload sooner than this has another cause
CARRY = 20000           # tokens a new chat needs to pick up where the old one left off
CAP, TAIL = 200000, 40000       # the suggested size limit, and what Hermes keeps when a chat reaches it
CALL = re.compile(r"^(\S+ \S+),(\d+) INFO (?:\[([^\]]+)\] )?agent\.conversation_loop: API call #\d+: model=(\S+) provider=\S+ in=(\d+) out=(\d+) total=\d+ latency=\S+"
                  r"(?: cache=(\d+)/\d+ \(\d+%\))?(?: write=(\d+))?")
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


def catalog(root):
    try:
        return json.loads((root / "models_dev_cache.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def services(cat):
    """Web address -> service, from the catalog. A service added there later is recognized without changing this script."""
    out = {}
    for k, p in cat.items():
        h = urllib.parse.urlsplit(p.get("api") or "").hostname if isinstance(p, dict) else None
        if h:
            out.setdefault(h, k)
    return out


def service(cat, hosts, conf, provider, url, model):
    """Which service a call went to. Names can be set by hand in keep-sync.json: "usage_providers": {"custom": "tinfoil"}."""
    named = conf.get("usage_providers", {}).get(provider, provider)
    if named in cat:
        return named
    h = urllib.parse.urlsplit(url or "").hostname or ""
    if h in hosts:
        return hosts[h]
    if named == "local" or h == "localhost" or h.endswith(".local") or re.match(r"(127|10|192\.168|172\.(1[6-9]|2\d|3[01]))\.", h):
        return "local"
    return re.sub(r"[^A-Za-z0-9_-]", "-", named or h)[:40] or ("anthropic" if model.startswith("claude") else "unknown")


def rates(cat, provider, model):
    """List price per million tokens: (new, answer, saved copy read), or None."""
    p = (((cat.get(provider) or {}).get("models") or {}).get(model) or {}).get("cost") or {}
    return None if p.get("input") is None or p.get("output") is None or p.get("tiers") else (p["input"], p["output"], p.get("cache_read", p["input"]))


def replay(home, seen, tz):
    """Go through each new AI call in the log, in order. It measures full reloads after a pause, and works out how big each
    chat would have been with the suggested limit. Returns what each chat used per day since the last run."""
    at, files, days = seen.get("at", 0), [], {}
    for n in ("", ".1", ".2", ".3"):
        f = home / "logs" / ("agent.log" + n)
        if f.exists() and f.stat().st_mtime > at:
            files.insert(0, f)
    top = at
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                m = CALL.match(line) if "API call #" in line else None
                if not m or not m[3]:
                    continue
                t = datetime.datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S").timestamp() + int(m[2]) / 1000
                if t <= at:
                    continue
                top, size, out, hit, write = max(top, t), int(m[5]), int(m[6]), int(m[7] or 0), int(m[8] or 0)
                key, d = m[3] + "|" + m[4], day(t, tz)
                w = days.setdefault(key, {})
                w[d] = w.get(d, 0) + (size - hit - write) + out * 5 + hit * .05 + write * 2     # the usual price ratios
                c = seen["chats"].setdefault(key, {"t": t, "size": size, "first": size, "sim": size, "n": 0, "load": 0, "over": 0, "cuts": 0, "read": 0, "calls": 0})
                loaded, c["first"] = size - hit, min(c["first"], size)
                if t - c["t"] >= PAUSE and loaded > size / 2 and size > c["first"] + CARRY and size > c["size"] * .7:
                    c["n"] += 1
                    c["load"] += loaded - c["first"] - CARRY if loaded > c["first"] + CARRY else 0
                    again = True
                else:
                    again = False
                c["sim"] = min(size, c["sim"] + size - c["size"]) if size >= c["size"] else min(size, c["sim"])
                if c["sim"] > CAP:                      # Hermes would have summarized here: it reads the chat once and saves a short copy
                    c["cuts"], c["read"], c["sim"] = c["cuts"] + 1, c["read"] + c["sim"], c["first"] + TAIL
                if not again:                           # a reload is already counted above
                    c["over"] += max(0, hit - c["sim"])
                c["t"], c["size"], c["calls"] = t, size, c["calls"] + 1
    seen["at"] = top
    return days


def share(con, sid, a, b, tz):
    """The days after a, up to b, weighted by how many replies each had. For side tasks, which the log doesn't list one by one."""
    n = {}
    for (t,) in con.execute("SELECT timestamp FROM messages WHERE session_id=? AND role='assistant' AND timestamp>? AND timestamp<=?", (sid, a, b + 1)):
        d = day(t, tz)
        n[d] = n.get(d, 0) + 1
    total = sum(n.values())
    return {d: x / total for d, x in n.items()} if total else {day(b, tz): 1.0}


def savings(model, v, p, c):
    """Dollars from the replay: loading chats again after a pause, and size over the limit. v holds the chat's totals."""
    new, answer, saved = p
    paid = (v[5] - (v[1] * new + v[2] * answer + v[3] * saved) / 1e6) * 1e6 / v[4] if v[4] else new
    write = min(2 * new, max(1.25 * new, paid)) if v[4] else new        # Claude charges 1.25 or 2 times for saving; this is what the chat really paid
    size = c["over"] * saved / 1e6 - c["cuts"] * (TAIL + c["first"]) * write / 1e6 - c["read"] * .5 / 1e6 - c["cuts"] * .03     # less what summarizing costs
    return round(c["load"] * write / 1e6, 4), round(max(0, size), 4) if abs(c["calls"] - v[0]) <= v[0] * .02 else 0     # side tasks mixed into the log would spoil it


def read(name, home, led, tz, cat, conf, now):
    hosts, quiet = services(cat), name in conf.get("usage_totals_only", [])
    con = sqlite3.connect("file:%s?mode=ro" % (home / "state.db"), uri=True, timeout=5)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_model_usage'").fetchone():
            return
        here, chats, calls = set(), {}, led["calls"].setdefault(name, {"chats": {}})
        used = replay(home, calls, tz)
        for sid, source, title, model, task, provider, url, first, last, *v in con.execute(
                "SELECT u.session_id, s.source, " + ("''" if quiet else "s.title") + ", u.model, u.task, u.billing_provider, MAX(u.billing_base_url), u.first_seen, u.last_seen, " + ", ".join("SUM(u.%s)" % f for f in FIELDS.split(", ")) +
                " FROM session_model_usage u JOIN sessions s ON s.id=u.session_id GROUP BY u.session_id, u.model, u.task, u.billing_provider"):
            first, last, v = first or 0, last or first or 0, [x or 0 for x in v]
            if not last:
                continue
            if not provider and not url:                # some side tasks don't say. The same model usually ran at one service
                provider, url = con.execute("SELECT billing_provider, billing_base_url FROM session_model_usage WHERE model=? AND billing_provider<>'' LIMIT 1", (model,)).fetchone() or ("", "")
            at = service(cat, hosts, conf, provider, url, model)
            p = rates(cat, at, model)
            if not v[5] and p:                          # Hermes had no price, but its catalog lists one
                v[5] = ((v[1] + v[4]) * p[0] + v[2] * p[1] + v[3] * p[2]) / 1e6
            key = "|".join((name, sid, model, task, at, provider))
            here.add(key)
            old = led["seen"].get(key)
            new = [x - y for x, y in zip(v, old["v"])] if old else v
            kind = KINDS.get(task, "helper") if task else "job" if source == "cron" else "chat"
            if any(x > 0 for x in new) and all(x > -1e-6 for x in new):       # a counter that went down was reset: start again from it
                w = used.get(sid + "|" + model) if not task else None
                for d, part in ({d: x / sum(w.values()) for d, x in w.items()} if w else share(con, sid, old["at"] + 1 if old else first - 1, last, tz)).items():
                    row = led["days"].setdefault(d, {}).setdefault("|".join((name, model, kind, at)), [0] * 6)
                    for i, x in enumerate(new):
                        row[i] += x * part
            led["seen"][key] = {"v": v, "at": last}
            if not task and v[0]:
                c = chats.setdefault(sid, {"title": " ".join(str(title or "").split())[:80], "kind": kind, "last": 0, "m": {}})
                was = c["m"].get(model)
                c["last"], c["m"][model] = max(c["last"], last), ([x + y for x, y in zip(was[0], v)] if was else v, p or (was and was[1]))
        for sid, c in chats.items():
            cid = hashlib.sha256((name + "|" + sid).encode()).hexdigest()[:16]
            was = led["chats"].get(cid)
            if was and was["last"] == int(c["last"]) and was["title"] == c["title"]:
                continue
            model, (v, _) = max(c["m"].items(), key=lambda x: (x[1][0][5], x[1][0][0]))       # the model that did most of the work
            L = [(calls["chats"][sid + "|" + m], m, *x) for m, x in c["m"].items() if x[1] and sid + "|" + m in calls["chats"] and c["kind"] == "chat"]
            S = [savings(m, x, p, r) for r, m, x, p in L]
            led["chats"][cid] = {"title": c["title"], "who": name, "model": model, "kind": c["kind"], "calls": v[0], "size": round((v[1] + v[3] + v[4]) / v[0]),
                                 "out": v[2], "cost": round(sum(x[0][5] for x in c["m"].values()), 4), "last": int(c["last"]), "back": sum(r["n"] for r, *_ in L),
                                 "load": round(sum(r["load"] for r, *_ in L)), "save_back": sum(s[0] for s in S), "save_size": sum(s[1] for s in S)}
        for k in [k for k in led["seen"] if k.startswith(name + "|") and k not in here]:
            del led["seen"][k]
        for k in [k for k in calls["chats"] if calls["chats"][k]["t"] < now - CHAT_DAYS * 86400]:
            del calls["chats"][k]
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


def account(led, found, now):
    """Plan limits or credits, from Hermes' own usage command. It takes a few seconds, so each run asks about one service at most."""
    A = led["accounts"]
    due = [p for p in found if p not in ("local", "unknown") and now - A.get(p, {}).get("asked", 0) > (LIMITS_EVERY - 60 if A.get(p, {}).get("at") else 86400)]
    if not due:
        return
    p = due[0]
    a = A.setdefault(p, {})
    a["asked"] = int(now)
    exe = os.environ.get("KEEP_SYNC_HERMES") or shutil.which("hermes") or "/opt/hermes/bin/hermes"
    try:
        r = json.loads(subprocess.run([exe, "usage", "--provider", p, "--json"], capture_output=True, text=True, timeout=60).stdout)
        W = [{"label": str(w["label"])[:40], "used": min(1000, max(0, float(w["used_percent"]))), "note": str(w.get("detail") or "")[:80],
              "resets": int(datetime.datetime.fromisoformat(w["resets_at"]).timestamp()) if w.get("resets_at") else 0}
             for w in r.get("windows") or [] if w.get("used_percent") is not None]
        notes = [str(x)[:120] for x in r.get("details") or []][:4]
    except Exception:
        return          # no such report for this service, or not now. The last reading stays, and the page shows how old it is
    if W or notes:
        a.update(at=int(now), windows=W, notes=notes)
    for w in W:
        if w["resets"] and "week" in w["label"].lower():
            k = "%s|%s|%d" % (p, w["label"], round(w["resets"] / 3600))
            led["weeks"][k] = max(led["weeks"].get(k, 0), w["used"])
    led["weeks"] = dict(sorted(led["weeks"].items(), key=lambda x: int(x[0].rpartition("|")[2]))[-24:])


def tinfoil(key, now, tz):
    """What Tinfoil really charged per day, for every use of the account. Its billing API needs an admin key and doesn't give the balance."""
    iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = os.environ.get("KEEP_SYNC_TINFOIL", "https://api.tinfoil.sh") + "/api/billing/usage?" + urllib.parse.urlencode({"start": iso(now - 62 * 86400), "end": iso(now)})
    with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "keep-usage"}), timeout=20) as r:
        d, out = json.loads(r.read()), {}
    for x in d["time_series"]["data_points"]:
        k = day(datetime.datetime.fromisoformat(x["time"].replace("Z", "+00:00")).timestamp(), tz)
        out[k] = out.get(k, 0) + sum(m.get("cost") or 0 for m in x["models"].values())
    if abs(sum(out.values()) - d["cost"]) > .02 + d["cost"] * .02:
        raise ValueError("daily costs don't add up to the total")
    return {k: round(v, 5) for k, v in out.items() if v}


class NoRedirect(urllib.request.HTTPRedirectHandler):   # never carry the key to another address
    def redirect_request(self, *a):
        return None


BILLS = {"tinfoil": tinfoil}        # services that can report the real charges. Add one here with a function like the one above


def billed(led, keys, now, tz):
    """Real charges, for services with a key saved by --key. Without one, costs come from token counts."""
    try:
        K = json.loads(keys.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        K = {}
    B = led["billed"] = {p: b for p, b in led["billed"].items() if p in K}
    for p, key in K.items():
        if p in BILLS and now - B.get(p, {}).get("asked", 0) >= LIMITS_EVERY - 60:
            b = B.setdefault(p, {})
            b["asked"] = int(now)
            try:
                b.update(days=BILLS[p](key, now, tz), at=int(now), err="")
            except urllib.error.HTTPError as e:
                b["err"] = "key" if e.code in (401, 403) else "down"
            except Exception:
                b["err"] = "down"


def collect(homes, conf, path, now=None):
    now, tz, path = now or time.time(), zone(conf), Path(path)
    led = {"v": 2, "seen": {}, "days": {}, "chats": {}, "weeks": {}, "calls": {}, "accounts": {}, "billed": {}}
    if path.exists():
        led.update(json.loads(path.read_text(encoding="utf-8")))
        if led["v"] != 2:
            raise ValueError("keep-usage.json is from another version")
    skip = conf.get("usage_skip", ["trackers"])
    used = [(n, h) for n, h in homes if n not in skip and (h / "state.db").exists()]
    cat = catalog(next((h for n, h in homes if n == "default"), path.parent))
    for name, home in used:
        read(name, home, led, tz, cat, conf, now)
    month, cost = day(now - 30 * 86400, tz), {}
    for d, r in led["days"].items():
        for k, v in r.items():
            if d >= month:
                p = k.rpartition("|")[2]
                cost[p] = cost.get(p, 0) + v[5]
    account(led, sorted(cost, key=lambda p: -cost[p]), now)
    billed(led, path.with_name("keep-usage-keys.json"), now, tz)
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
    return {"v": 1, "today": day(now, tz), "days": days[-3000:], "chats": [{"id": k, **c} for k, c in chats], "accounts": {p: {k: a[k] for k in ("at", "windows", "notes")} for p, a in led["accounts"].items() if a.get("at")},
            "billed": {p: {"at": b.get("at", 0), "err": b.get("err", ""), "days": sorted(b.get("days", {}).items())} for p, b in led["billed"].items()},
            "names": {p: str((cat.get(p) or {}).get("name") or p)[:40] for p in cost},
            "weeks": [[int(h) * 3600, label, u, p] for (p, label, h), u in ((k.split("|"), u) for k, u in led["weeks"].items())],
            "set": {n: s for n, s in ((n, settings(h)) for n, h in used) if s}, "skipped": sorted(skip)}


def older(d):
    """The same numbers in the form The Keep 2026-12-29 mk1 reads."""
    a = next((a for a in d["accounts"].values() if any(w["resets"] for w in a["windows"])), None)
    return {**d, "days": [r[:4] + r[5:] for r in d["days"]], "weeks": [w[:3] for w in d["weeks"]],
            "limits": {"at": a["at"], "windows": [w for w in a["windows"] if w["resets"]]} if a else None}


def main():
    """Save a billing key, after checking that it works."""
    p = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == "--key" else ""
    if p not in BILLS:
        sys.exit("Use: python3 keep_usage.py --key " + "|".join(BILLS))
    f = Path(os.environ.get("KEEP_SYNC_CONF", "/opt/data/profiles/coder/keep-sync.json")).with_name("keep-usage-keys.json")
    key = getpass.getpass("Admin key for %s (hidden as you paste, empty to remove): " % p).strip()
    try:
        K = json.loads(f.read_text()) if f.exists() else {}
        if key:
            spent = sum(BILLS[p](key, time.time(), None).values())
    except urllib.error.HTTPError as e:
        sys.exit("Not saved. %s refused that key (%d)." % (p, e.code))
    except Exception as e:
        sys.exit("Not saved. Couldn't check the key (%s)." % type(e).__name__)
    K.pop(p, None)
    if key:
        K[p] = key
    tmp = f.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
        json.dump(K, o)
    os.chmod(tmp, 0o600)
    os.replace(tmp, f)
    print("Saved. %s charged $%.2f in the last 62 days." % (p, spent) if key else "Removed.")


if __name__ == "__main__":
    main()
