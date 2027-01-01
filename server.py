#!/usr/bin/env python3
"""
PageVault - a tiny self-hosted home for your HTML pages.

* Sign in (multi-user, first account becomes admin)
* Upload a single .html file or a .zip of a whole site
* Admins upload apps and create accounts; people sign in and pick from their apps
* Every app gets a stable link:  /a/<app-name>/
* Pages can save data on the server, kept separately for each signed-in user.
  Pages that use localStorage work unchanged - it is transparently redirected
  to server storage.

Pure Python standard library. No pip installs needed.
"""
import base64
import calendar
import datetime
import errno
import hashlib
import hmac
import html
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "2026-12-31 mk5"   # bump with every update: the day, then mk1, mk2, mk3... for each update that day
LINK_MAX = 1 << 20   # biggest value one app can share with the person's other apps (PageStore.links)

# --------------------------------------------------------------------------- config
DATA_DIR = os.environ.get("DATA_DIR", "/data")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
# Size limits in MB. 0 (the default for people's data) means no limit: the only limit is the
# free space on the data dataset. Set a number to cap it, e.g. STORE_QUOTA_MB=500.
NO_LIMIT = 1 << 62


def env_mb(name, default):
    try:
        v = float(os.environ.get(name, default) or 0)
    except ValueError:
        v = float(default)
    return int(v * 1024 * 1024) if v > 0 else NO_LIMIT


MAX_UPLOAD = env_mb("MAX_UPLOAD_MB", "0")
MAX_UNZIPPED = int(os.environ.get("MAX_UNZIPPED_MB", "500")) * 1024 * 1024
MAX_ZIP_FILES = int(os.environ.get("MAX_ZIP_FILES", "5000"))
STORE_QUOTA = env_mb("STORE_QUOTA_MB", "0")
# "Want the standalone versions?" link at the bottom of the launcher (blank hides it)
STANDALONE_URL = os.environ.get("STANDALONE_URL", "https://github.com/SeanwithanAI?tab=repositories")
MAX_VALUE = env_mb("MAX_VALUE_MB", "0")
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
SESSION_DAYS = int(os.environ.get("SESSION_DAYS", "30"))
VIEW_TOKEN_HOURS = int(os.environ.get("VIEW_TOKEN_HOURS", "24"))

APP_DIR = os.path.dirname(os.path.realpath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
SECTIONS_DIR = os.path.join(APP_DIR, "sections")   # the sections this version came with
# The name people see. Only the wording changes: folders, the image and saved data keep their own names.
APP_NAME = os.environ.get("APP_NAME", "").strip()
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .-]{0,23}", APP_NAME):
    APP_NAME = "The Keep"
# Apps (uploaded HTML) and user data can live on different datasets if you like.
PAGES_DIR = os.environ.get("APPS_DIR") or os.path.join(DATA_DIR, "pages")
TMP_DIR = os.path.join(PAGES_DIR, ".tmp")  # same filesystem as PAGES_DIR so swaps are atomic
ICON_DIR = os.path.join(PAGES_DIR, ".icons")  # custom app images
FILES_DIR = os.path.join(DATA_DIR, "files")   # files apps save for each person (e.g. receipts)
MAX_FILE = env_mb("MAX_FILE_MB", "0")
MAX_ICON = env_mb("MAX_IMAGE_MB", "25")   # the page shrinks photos to 512 px first; this only catches odd files
ICON_TYPES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif",
              "webp": "image/webp", "svg": "image/svg+xml"}
DB_PATH = os.path.join(DATA_DIR, "pagevault.db")

GITHUB_API = os.environ.get("GITHUB_API", "https://api.github.com").rstrip("/")

COOKIE = os.environ.get("COOKIE_NAME", "pv_session")   # a second copy on the same address needs its own name
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,31}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
VISIBILITIES = ("private", "selected", "users", "public")

# Uploaded pages run in a sandbox with an opaque origin, so they can never
# touch the dashboard, your session cookie, or another page's data.
PAGE_CSP = ("sandbox allow-scripts allow-forms allow-popups "
            "allow-popups-to-escape-sandbox allow-modals allow-downloads")
APP_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
           "script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")

for ext, typ in ((".wasm", "application/wasm"), (".mjs", "text/javascript"),
                 (".js", "text/javascript"), (".webmanifest", "application/manifest+json"),
                 (".svg", "image/svg+xml"), (".json", "application/json"),
                 (".woff2", "font/woff2"), (".woff", "font/woff")):
    mimetypes.add_type(typ, ext)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0, must_change INTEGER NOT NULL DEFAULT 0,
  created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pages(
  id INTEGER PRIMARY KEY, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  visibility TEXT NOT NULL DEFAULT 'selected',
  entry TEXT NOT NULL, files INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
  created INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS page_access(
  page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY(page_id, user_id));
CREATE TABLE IF NOT EXISTS kv(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  k TEXT NOT NULL, v TEXT NOT NULL, updated INTEGER NOT NULL, ver INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY(user_id, page_id, k));
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS page_files(
  id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  name TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS user_prefs(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS app_usage(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  opens INTEGER NOT NULL DEFAULT 0, last INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(user_id, page_id));
CREATE TABLE IF NOT EXISTS update_log(
  id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, page_id INTEGER, title TEXT NOT NULL,
  version TEXT NOT NULL, path TEXT NOT NULL, how TEXT NOT NULL);CREATE TABLE IF NOT EXISTS spaces(
  id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  name TEXT NOT NULL, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  created INTEGER NOT NULL, seq INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS space_members(
  space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'member', invited_by INTEGER, since INTEGER NOT NULL,
  PRIMARY KEY(space_id, user_id));
CREATE TABLE IF NOT EXISTS space_kv(
  space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  k TEXT NOT NULL, v TEXT NOT NULL, updated INTEGER NOT NULL, ver INTEGER NOT NULL, by_user INTEGER,
  PRIMARY KEY(space_id, k));
CREATE TABLE IF NOT EXISTS space_gone(
  space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  k TEXT NOT NULL, ver INTEGER NOT NULL, PRIMARY KEY(space_id, k));
CREATE TABLE IF NOT EXISTS user_links(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, v TEXT NOT NULL, updated INTEGER NOT NULL,
  from_page INTEGER REFERENCES pages(id) ON DELETE SET NULL,
  PRIMARY KEY(user_id, name));
CREATE TABLE IF NOT EXISTS hermes_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  key_hash TEXT NOT NULL UNIQUE, created INTEGER NOT NULL, updated INTEGER NOT NULL DEFAULT 0, v TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS hermes_usage(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  updated INTEGER NOT NULL, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cal_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL, v TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS ha_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL, v TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS agent_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL, v TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS agent_chats(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  who TEXT NOT NULL, sid TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(user_id, who, sid));
CREATE TABLE IF NOT EXISTS price_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS price_cache(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  k TEXT NOT NULL, at INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(user_id, k));
CREATE TABLE IF NOT EXISTS award_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL, calls INTEGER, calls_at INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS price_alerts(
  id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
  v TEXT NOT NULL, st TEXT NOT NULL DEFAULT '{}', next INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bank_links(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enc TEXT NOT NULL, created INTEGER NOT NULL, last INTEGER NOT NULL DEFAULT 0, calls TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS bank_cache(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  at INTEGER NOT NULL, start INTEGER NOT NULL, pending INTEGER NOT NULL, body TEXT NOT NULL);
"""


class HTTPError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


# --------------------------------------------------------------------------- helpers
def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_storage():
    for d in (DATA_DIR, PAGES_DIR, TMP_DIR, ICON_DIR, FILES_DIR):
        os.makedirs(d, exist_ok=True)
    for name in os.listdir(TMP_DIR):  # leftovers from a crash
        shutil.rmtree(os.path.join(TMP_DIR, name), ignore_errors=True)
    c = db()
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    # upgrade databases created by earlier versions
    for table, col, ddl in (("users", "must_change", "INTEGER NOT NULL DEFAULT 0"),
                            ("kv", "ver", "INTEGER NOT NULL DEFAULT 1"),
                            ("pages", "icon", "TEXT NOT NULL DEFAULT ''"),
                            ("pages", "source_key", "TEXT NOT NULL DEFAULT ''"),
                            ("pages", "source_path", "TEXT NOT NULL DEFAULT ''"),
                            ("pages", "source_sha", "TEXT NOT NULL DEFAULT ''"),
                            ("pages", "source_version", "TEXT NOT NULL DEFAULT ''")):
        if col not in [r[1] for r in c.execute("PRAGMA table_info(%s)" % table)]:
            c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, ddl))
    c.commit()
    c.close()
    key = os.path.join(DATA_DIR, "secret.key")
    if not os.path.exists(key):
        with open(key, "wb") as f:
            f.write(secrets.token_bytes(32))
        os.chmod(key, 0o600)
    with open(key, "rb") as f:
        return f.read()


SECRET = b""


def now():
    return int(time.time())


def next_ver(old):
    """Version stamp for a saved value: always increases, never reused after a delete."""
    return max((old or 0) + 1, int(time.time() * 1000))


def hash_pw(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$%s$%s" % (salt.hex(), h.hex())


def check_pw(pw, stored):
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


NO_USER_PW = hash_pw(secrets.token_hex(16))   # matches no password anyone could type


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_view_token(uid, pid):
    payload = "%d.%d.%d" % (uid, pid, now() + VIEW_TOKEN_HOURS * 3600)
    sig = b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest()[:18])
    return payload + "." + sig


def token_expiry(tok):
    """When a view token (already checked by parse_view_token) stops being valid, as a Unix time."""
    try:
        return int(tok.split(".")[2])
    except (IndexError, ValueError):
        return 0


def parse_view_token(tok):
    """Returns (uid, pid, expired) or None if forged."""
    parts = tok.split(".")
    if len(parts) != 4 or not all(p.isdigit() for p in parts[:3]):
        return None
    payload = ".".join(parts[:3])
    good = b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest()[:18])
    if not hmac.compare_digest(good, parts[3]):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2]) < now()


def sniff_image(b):
    """Identify an image by its first bytes (never trust the file name)."""
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if b.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    head = b[:4096].lstrip().lower()
    if head.startswith((b"<?xml", b"<svg", b"<!--")) and b"<svg" in head:
        return "svg"
    return None


def parse_multipart(ctype, body):
    """Minimal, binary-safe multipart/form-data parser -> (fields, files)."""
    m = re.search(r'boundary="?([^";]+)"?', ctype or "")
    if not m:
        raise HTTPError(400, "bad form")
    sep = b"--" + m.group(1).encode()
    fields, files = {}, {}
    for chunk in body.split(sep)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        head, _, data = chunk.partition(b"\r\n\r\n")
        if data.endswith(b"\r\n"):
            data = data[:-2]
        h = head.decode("utf-8", "replace")
        name = re.search(r'(?<![a-z])name="([^"]*)"', h)
        if not name:
            continue
        fn = re.search(r'filename="([^"]*)"', h)
        ct = re.search(r'(?im)^content-type:\s*([^\r\n;]+)', h)
        if fn:
            files[name.group(1)] = (fn.group(1), (ct.group(1).strip() if ct else "application/octet-stream"), data)
        else:
            fields[name.group(1)] = data.decode("utf-8", "replace")
    return fields, files


def usage(conn, uid, pid=None):
    """Bytes a person has saved (data + files), overall or for one app."""
    q, a = ("", (uid,)) if pid is None else (" AND page_id=?", (uid, pid))
    data = conn.execute("SELECT COALESCE(SUM(LENGTH(k)+LENGTH(v)),0) FROM kv WHERE user_id=?" + q, a).fetchone()[0]
    files = conn.execute("SELECT COALESCE(SUM(size),0) FROM page_files WHERE user_id=?" + q, a).fetchone()[0]
    return data + files


def file_path(uid, pid, fid):
    return os.path.join(FILES_DIR, str(int(uid)), str(int(pid)), fid)


def drop_files(conn, uid=None, pid=None):
    """Delete stored files for a person and/or an app (rows are removed by the caller or cascade)."""
    if uid is not None and pid is not None:
        shutil.rmtree(os.path.join(FILES_DIR, str(int(uid)), str(int(pid))), ignore_errors=True)
    elif uid is not None:
        shutil.rmtree(os.path.join(FILES_DIR, str(int(uid))), ignore_errors=True)
    elif pid is not None and os.path.isdir(FILES_DIR):
        for u in os.listdir(FILES_DIR):
            shutil.rmtree(os.path.join(FILES_DIR, u, str(int(pid))), ignore_errors=True)


SAFE_INLINE = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/heic",
               "application/pdf", "text/plain", "text/csv", "image/svg+xml"}


def remove_icon_files(pid):
    for ext in ICON_TYPES:
        try:
            os.unlink(os.path.join(ICON_DIR, "%d.%s" % (int(pid), ext)))
        except FileNotFoundError:
            pass


def strip_byline(stem):
    """'A_Better_Ledger_2026-11-11_mk5_by_SeanwithanAI' -> 'A_Better_Ledger_2026-11-11_mk5'"""
    return re.sub(r"[-_ .]+by[-_ .]+[^-_ .][^/]*$", "", stem, flags=re.I)


def pretty_name(filename):
    """'A-Better-PTO-Tracker-2026-11-11-mk2.html' -> 'A Better PTO Tracker'"""
    stem = strip_byline(os.path.splitext(os.path.basename(filename))[0])
    stem = re.sub(r"[-_ .]*\d{4}-\d{2}-\d{2}([-_ .]*mk\d+)?$", "", stem, flags=re.I)  # date version
    stem = re.sub(r"[-_ .]*(v|ver|version)?[-_ ]?\d+(\.\d+)+$", "", stem, flags=re.I)  # v1.2.3
    stem = re.sub(r"[-_ .]*(mk|rev)\d+$", "", stem, flags=re.I)
    name = re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", stem)).strip()
    if name and name == name.lower():
        name = name.title()
    return name or "Untitled app"


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:64].strip("-") or "page"


def can_view(conn, user, page):
    """public: anyone | users: any signed-in person | selected: people you picked | private: admins only"""
    if page["visibility"] == "public":
        return True
    if user is None:
        return False
    if user["is_admin"] or page["visibility"] == "users":
        return True
    if page["visibility"] == "selected":
        return conn.execute("SELECT 1 FROM page_access WHERE page_id=? AND user_id=?",
                            (page["id"], user["id"])).fetchone() is not None
    return False


def safe_name(text):
    """A file or folder name that works everywhere: letters (any language), digits, spaces and . _ -"""
    t = re.sub(r"[^\w .-]+", " ", str(text or ""), flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip(" .")[:80]


EXPORT_README = """PageVault backup for {user}, made {day}

Each folder is one app:
  <app name>.html    the app itself. Double-click it to open it in a browser, no PageVault needed.
                     (Apps made of several files are in an "app" folder instead; open the .html file inside.)
  data.json          everything you saved in that app on PageVault.
  files/             attachments you saved in the app (receipts, photos...). files.json lists them.
  shared spaces.json data you share with other people in that app (for example a household budget).

Putting data back into PageVault:
  open PageVault, tap the app's ... menu, choose "Import my data from a backup" and pick that app's data.json.

Using the data in the plain HTML app on its own:
  use the app's own backup or import feature if it has one. data.json holds the same values the app keeps
  in the browser, one entry per saved item.

backup.json lists every app with its version, and home screen settings.json has your app order and pins.
"""


def page_dir(pid):
    return os.path.join(PAGES_DIR, str(int(pid)))


def get_setting(conn, k, default=""):
    r = conn.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default


def set_setting(conn, k, v):
    conn.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def pick_entry(rels):
    lower = {r.lower(): r for r in rels}
    for name in ("index.html", "index.htm"):
        if name in lower:
            return lower[name]
    htmls = [r for r in rels if r.lower().endswith((".html", ".htm"))]
    if not htmls:
        raise HTTPError(400, "The zip has no .html file in it.")
    htmls.sort(key=lambda r: (r.count("/"), "index" not in r.lower(), r.lower()))
    return htmls[0]


def extract_zip(src, dest):
    try:
        z = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise HTTPError(400, "That file is not a valid zip.")
    with z:
        items = []
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if not parts or parts[0] == "__MACOSX" or parts[-1] == ".DS_Store" or parts[-1].startswith("._"):
                continue
            if name.startswith("/") or ".." in parts or ":" in parts[0]:
                raise HTTPError(400, "The zip contains an unsafe file path.")
            items.append((info, parts))
        if not items:
            raise HTTPError(400, "The zip is empty.")
        if len(items) > MAX_ZIP_FILES:
            raise HTTPError(400, "The zip has too many files.")
        # Strip a single wrapping folder (e.g. my-site/index.html -> index.html)
        if len({p[0] for _, p in items}) == 1 and all(len(p) > 1 for _, p in items):
            items = [(i, p[1:]) for i, p in items]
        written = 0
        for info, parts in items:
            out = os.path.join(dest, *parts)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as r, open(out, "wb") as w:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_UNZIPPED:
                        raise HTTPError(400, "The zip is too large once unpacked.")
                    w.write(chunk)
        rels = ["/".join(p) for _, p in items]
        return pick_entry(rels), len(items), written


def inject_sdk(html, cfg, data, vers):
    boot = json.dumps({"cfg": cfg, "data": data, "vers": vers}).replace("<", "\\u003c")
    snippet = ('<script>window.__PV=%s;</script><script src="/sdk.js"></script>' % boot).encode()
    for pat in (rb"<head(?:\s[^>]*)?>", rb"<html(?:\s[^>]*)?>", rb"<!doctype[^>]*>"):
        m = re.search(pat, html[:65536], re.I)
        if m:
            return html[:m.end()] + snippet + html[m.end():]
    return snippet + html


def unique_slug(conn, base, exclude=None):
    slug, n = base, 2
    while conn.execute("SELECT 1 FROM pages WHERE slug=? AND id IS NOT ?", (slug, exclude)).fetchone():
        suffix = "-%d" % n
        slug = base[:64 - len(suffix)] + suffix
        n += 1
    return slug


def install_bundle(conn, src, ext, size, page_id=None, new=None):
    """Install an uploaded/downloaded .html or .zip as a new app (new=dict) or over page_id.
    Updates keep the link, image, access and everyone's saved data. Returns the app id."""
    staging = tempfile.mkdtemp(dir=TMP_DIR)
    try:
        if ext == ".zip":
            entry, nfiles, nbytes = extract_zip(src, staging)
        else:
            shutil.copyfile(src, os.path.join(staging, "index.html"))
            entry, nfiles, nbytes = "index.html", 1, size
        ts = now()
        if page_id:
            conn.execute("UPDATE pages SET entry=?, files=?, bytes=?, updated=? WHERE id=?",
                         (entry, nfiles, nbytes, ts, page_id))
            pid = page_id
        else:
            cur = conn.execute(
                "INSERT INTO pages(owner_id,slug,title,description,visibility,entry,files,bytes,created,updated) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (new["owner_id"], unique_slug(conn, slugify(new.get("slug") or new["title"])), new["title"],
                 new.get("description", ""), new.get("visibility", "selected"), entry, nfiles, nbytes, ts, ts))
            pid = cur.lastrowid
            for uid in new.get("access") or []:
                conn.execute("INSERT OR IGNORE INTO page_access(page_id,user_id) SELECT ?, id FROM users WHERE id=?",
                             (pid, int(uid)))
        final = page_dir(pid)
        old = None
        if os.path.exists(final):
            old = final + ".old-" + secrets.token_hex(4)
            os.rename(final, old)
        os.rename(staging, final)
        conn.commit()
        if old:
            shutil.rmtree(old, ignore_errors=True)
        return pid
    finally:
        shutil.rmtree(staging, ignore_errors=True)


# --------------------------------------------------------------------------- GitHub updates
VERSION_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[-_ .]*mk(\d+))?$", re.I)
UPDATE_LOCK = threading.RLock()


class UpdateError(Exception):
    pass


def parse_version(filename):
    """'A-Better-PTO-Tracker-2026-11-11-mk2.html' -> ('2026-11-11 mk2', ('2026-11-11', 2))"""
    stem = strip_byline(os.path.splitext(os.path.basename(filename))[0])
    m = VERSION_RE.search(stem)
    if not m:
        return "", ("", 0)
    mk = int(m.group(2)) if m.group(2) else 0   # plain date = first release of the day, then mk1, mk2...
    return m.group(1) + (" mk%d" % mk if m.group(2) else ""), (m.group(1), mk)


def version_key(label):
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?: mk(\d+))?$", label or "")
    return (m.group(1), int(m.group(2)) if m.group(2) else 0) if m else ("", 0)


def gh_config(conn):
    g = lambda k, d="": get_setting(conn, "gh_" + k, d)
    return {"repo": g("repo"), "repos": [r for r in g("repo").split() if r],
            "branch": g("branch", "main") or "main", "folder": g("folder"),
            "token": g("token"), "auto": g("auto", "0") == "1", "interval": int(g("interval", "60") or 60)}


GH_TOKENS_URL = "https://github.com/settings/personal-access-tokens"
TOKEN_SEEN = {}   # what GitHub last told us about the token: {"expires": ts or None, "rejected": bool}


def note_token_headers(headers):
    """GitHub sends the token's expiry date with every reply; remember it."""
    raw = headers.get("GitHub-Authentication-Token-Expiration") if headers else None
    if raw:
        try:
            TOKEN_SEEN["expires"] = calendar.timegm(time.strptime(raw.replace(" UTC", "").strip(), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            pass


def gh_request(cfg, path, raw=False):
    req = urllib.request.Request(GITHUB_API + path, headers={
        "Authorization": "Bearer " + cfg["token"],
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "PageVault"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            note_token_headers(r.headers)
            TOKEN_SEEN["rejected"] = False
            return r.read()
    except urllib.error.HTTPError as e:
        note_token_headers(e.headers)
        if e.code == 401:
            TOKEN_SEEN["rejected"] = True
        raise UpdateError({
            401: "GitHub rejected the token. It may have expired - create a new one.",
            403: "The token isn't allowed to read this repo. Check its repository access and 'Contents: Read'.",
            404: "Repo or branch not found. Check the spelling, and that the token has access to this repo.",
        }.get(e.code, "GitHub returned error %d." % e.code))
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError("Can't reach GitHub (%s)." % getattr(e, "reason", e))


REPO_CACHE = {"key": None, "at": 0, "groups": None}   # the last repo listing, so an install right after a check doesn't list every repo again


def repo_versions(cfg):
    """Group every .html/.zip in the repo(s) by app name, newest version first.
    All repos are listed at the same time, so a check takes about as long as the slowest repo."""
    folder = cfg["folder"].strip("/")
    branch = urllib.parse.quote(cfg["branch"], safe="")

    def tree_of(repo):
        try:
            return json.loads(gh_request(cfg, "/repos/%s/git/trees/%s?recursive=1" % (repo, branch)))
        except UpdateError as e:
            raise UpdateError("%s: %s" % (repo, e))

    with ThreadPoolExecutor(max_workers=max(1, min(8, len(cfg["repos"])))) as pool:
        trees = list(pool.map(tree_of, cfg["repos"]))   # re-raises the first repo's error, in repo order
    groups = {}
    for repo, tree in zip(cfg["repos"], trees):
        collect_versions(repo, tree, folder, groups)
    for key in bundled_sections():
        groups.pop(key, None)       # these update with The Keep itself, never one file at a time
    for g in groups.values():
        g["versions"].sort(key=lambda v: (v["vkey"], v["path"]), reverse=True)
    out = sorted(groups.values(), key=lambda g: g["name"].lower())
    REPO_CACHE.update(key=cache_key(cfg), at=time.time(), groups=out)
    return out


def cache_key(cfg):
    return (tuple(cfg["repos"]), cfg["branch"], cfg["folder"], hashlib.sha256(cfg["token"].encode()).hexdigest())


def cached_repo_versions(cfg, max_age=900):
    """The listing from the last check if it's recent and for the same repos, otherwise list them again."""
    if REPO_CACHE["groups"] is not None and REPO_CACHE["key"] == cache_key(cfg) and time.time() - REPO_CACHE["at"] < max_age:
        return REPO_CACHE["groups"]
    return repo_versions(cfg)


def collect_versions(repo, tree, folder, groups):
    for item in tree.get("tree", []):
        path = item.get("path", "")
        if item.get("type") != "blob" or not path.lower().endswith((".html", ".htm", ".zip")):
            continue
        if folder and not path.startswith(folder + "/"):
            continue
        if path.lower().startswith("docs/") or os.path.basename(path).lower() in ("index.html", "index.htm"):
            continue   # the repo's own web page (GitHub Pages) and screenshots, not app versions
        if path in ("static/app.html", "static/login.html"):
            continue   # The Keep's own pages, when its repo is in the list
        name = pretty_name(path)
        label, vkey = parse_version(path)
        g = groups.setdefault(name.lower(), {"key": name.lower(), "name": name, "versions": []})
        g["versions"].append({"repo": repo, "path": path, "sha": item["sha"], "version": label or item["sha"][:7],
                              "vkey": vkey, "size": item.get("size", 0)})


def linked_app(conn, key, name):
    r = conn.execute("SELECT * FROM pages WHERE source_key=? ORDER BY id LIMIT 1", (key,)).fetchone()
    if r:
        return r
    return conn.execute("SELECT * FROM pages WHERE source_key='' AND (lower(title)=? OR slug=?) ORDER BY id LIMIT 1",
                        (key, slugify(name))).fetchone()


def build_report(conn, groups):
    report = []
    for g in groups:
        latest = g["versions"][0]
        app = linked_app(conn, g["key"], g["name"])
        status = "new"
        if app:
            if app["source_sha"] == latest["sha"]:
                status = "current"
            elif not app["source_sha"] and app["source_version"] and \
                    version_key(app["source_version"]) >= latest["vkey"] > ("", 0):
                status = "current"
            elif version_key(app["source_version"]) > latest["vkey"]:
                status = "current"             # an older file in a repo is never an update
            else:
                status = "update"
        report.append({
            "key": g["key"], "name": g["name"], "status": status,
            "latest": {k: latest[k] for k in ("repo", "path", "sha", "version")},
            "versions": [{k: v[k] for k in ("repo", "path", "sha", "version")} for v in g["versions"]],
            "app": {"id": app["id"], "title": app["title"],
                    "version": app["source_version"] or "unknown"} if app else None})
    return report


def find_version(groups, group_key, sha):
    g = next((x for x in groups if x["key"] == group_key), None)
    return g, next((v for v in (g["versions"] if g else []) if v["sha"] == sha), None)


def install_from_repo(conn, cfg, group_key, sha, page_id=None, owner_id=None, how="manual", groups=None):
    """Download one version from GitHub and install it (as an update, or as a new hidden app).
    Uses the listing from the last check when it has this version, so only the app itself is downloaded."""
    g, ver = find_version(groups or cached_repo_versions(cfg), group_key, sha)
    if not ver and groups is None:
        g, ver = find_version(repo_versions(cfg), group_key, sha)   # the listing was stale: look again once
    if not ver:
        raise UpdateError("That version is no longer in the repo. Check again.")
    data = gh_request(cfg, "/repos/%s/git/blobs/%s" % (ver["repo"], sha), raw=True)
    ext = os.path.splitext(ver["path"].lower())[1]
    if ext == ".htm":
        ext = ".html"
    fd, tmp = tempfile.mkstemp(dir=TMP_DIR)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        if page_id is None:
            app = linked_app(conn, g["key"], g["name"])
            page_id = app["id"] if app else None
        new = None if page_id else {"owner_id": owner_id, "title": g["name"], "visibility": "private"}
        pid = install_bundle(conn, tmp, ext, len(data), page_id=page_id, new=new)
    finally:
        os.unlink(tmp)
    conn.execute("UPDATE pages SET source_key=?, source_path=?, source_sha=?, source_version=? WHERE id=?",
                 (g["key"], ver["path"], sha, ver["version"], pid))
    title = conn.execute("SELECT title FROM pages WHERE id=?", (pid,)).fetchone()[0]
    conn.execute("INSERT INTO update_log(ts,page_id,title,version,path,how) VALUES(?,?,?,?,?,?)",
                 (now(), pid, title, ver["version"], ver["path"], "new" if new else how))
    conn.execute("DELETE FROM update_log WHERE id NOT IN (SELECT id FROM update_log ORDER BY id DESC LIMIT 100)")
    conn.commit()
    return pid


def run_update_check(conn, auto_install):
    """Check GitHub; when auto_install, install every available update for apps already linked."""
    cfg = gh_config(conn)
    if not cfg["repos"] or not cfg["token"]:
        raise UpdateError("Add your repo and token first.")
    with UPDATE_LOCK:
        # Save the time and finish the write straight away: a write left open while waiting on GitHub
        # would hold the whole database, so signing in or out, or saving, would hang until the check ends.
        set_setting(conn, "gh_last_check", str(now()))
        conn.commit()
        TOKEN_SEEN.clear()
        try:
            groups = repo_versions(cfg)
            installed = []
            if auto_install:
                for item in build_report(conn, groups):
                    if item["status"] == "update":
                        install_from_repo(conn, cfg, item["key"], item["latest"]["sha"],
                                          page_id=item["app"]["id"], how="auto", groups=groups)
                        installed.append(item["name"])
            report = build_report(conn, groups)
            set_setting(conn, "gh_last_error", "")
            set_setting(conn, "gh_report", json.dumps(report))
            save_token_state(conn)
            conn.commit()
            return report, installed
        except UpdateError as e:
            set_setting(conn, "gh_last_error", str(e))
            save_token_state(conn)
            conn.commit()
            raise


def installed_version(app):
    """The version of an installed section: what was noted when it was added, or what its own file says."""
    if version_key(app["source_version"]) > ("", 0):
        return version_key(app["source_version"])
    try:
        with open(os.path.join(page_dir(app["id"]), app["entry"]), encoding="utf-8", errors="replace") as f:
            m = re.search(r"\bAPP_VERSION\s*=\s*['\"]([^'\"]{1,40})['\"]", f.read())
        return version_key(m.group(1)) if m else ("", 0)
    except OSError:
        return ("", 0)


def bundled_sections():
    """The sections this program came with, newest version of each: {key: (name, file name, version, version key)}"""
    out = {}
    for fn in sorted(os.listdir(SECTIONS_DIR)) if os.path.isdir(SECTIONS_DIR) else []:
        label, vkey = parse_version(fn)
        if fn.lower().endswith(".html") and vkey != ("", 0):
            name = pretty_name(fn)
            if name.lower() not in out or out[name.lower()][3] < vkey:
                out[name.lower()] = (name, fn, label, vkey)
    return out


def install_section(conn, key, page_id=None, owner_id=None, how="auto"):
    """Put a section this program came with into The Keep: over page_id, or as a new one only admins can open."""
    name, fn, label, _ = bundled_sections()[key]
    path = os.path.join(SECTIONS_DIR, fn)
    with open(path, "rb") as f:
        data = f.read()
    new = None if page_id else {"owner_id": owner_id, "title": name, "visibility": "private"}
    pid = install_bundle(conn, path, ".html", len(data), page_id=page_id, new=new)
    sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()   # the same id GitHub gives this file
    conn.execute("UPDATE pages SET source_key=?, source_path=?, source_sha=?, source_version=? WHERE id=?",
                 (key, "sections/" + fn, sha, label, pid))
    title = conn.execute("SELECT title FROM pages WHERE id=?", (pid,)).fetchone()[0]
    conn.execute("INSERT INTO update_log(ts,page_id,title,version,path,how) VALUES(?,?,?,?,?,?)",
                 (now(), pid, title, label, "sections/" + fn, "new" if new else how))
    conn.commit()
    return pid


def section_list(conn):
    out = []
    for key, (name, _, label, vkey) in sorted(bundled_sections().items()):
        app = linked_app(conn, key, name)
        day, mk = installed_version(app) if app else ("", 0)
        out.append({"key": key, "name": name, "version": label, "behind": bool(app) and (day, mk) < vkey,
                    "app": {"id": app["id"], "title": app["title"],
                            "version": day + (" mk%d" % mk if mk else "") if day else "unknown"} if app else None})
    return out


def update_sections():
    """Bring installed sections up to the versions this program came with. Only ones already here, only to a
    newer version, and saved data isn't touched. One with an unknown version is left alone."""
    conn, out = db(), []
    try:
        with UPDATE_LOCK:
            for key, (name, _, label, vkey) in bundled_sections().items():
                app = linked_app(conn, key, name)
                if not app or not ("", 0) < installed_version(app) < vkey:
                    continue
                install_section(conn, key, page_id=app["id"])
                out.append("%s %s" % (app["title"], label))
    finally:
        conn.close()
    return out


def save_token_state(conn):
    if "expires" in TOKEN_SEEN:
        set_setting(conn, "gh_token_expires", str(TOKEN_SEEN["expires"]))
    if "rejected" in TOKEN_SEEN:
        set_setting(conn, "gh_token_rejected", "1" if TOKEN_SEEN["rejected"] else "0")


def token_alert(conn, ignore_snooze=False):
    """None, or what to warn the admin about: the GitHub token is expiring, expired or rejected."""
    if not get_setting(conn, "gh_token"):
        return None
    expires = int(get_setting(conn, "gh_token_expires", "0") or 0)
    rejected = get_setting(conn, "gh_token_rejected", "0") == "1"
    t = now()
    if expires and expires <= t:
        state = "expired"                      # past the date GitHub gave us
    elif rejected:
        state = "rejected"                     # GitHub refused it (expired early, deleted or regenerated)
    elif expires and expires - t <= 7 * 86400:
        state = "expiring"                     # a week's warning
    else:
        return None
    if not ignore_snooze and int(get_setting(conn, "gh_alert_snooze", "0") or 0) > t:
        return None
    return {"state": state, "expires": expires or None,
            "days_left": max(0, (expires - t) // 86400) if expires else None,
            "github_url": GH_TOKENS_URL}


def update_loop():
    """Background: every few minutes, see whether an automatic check is due."""
    while True:
        time.sleep(60)
        conn = None
        try:
            conn = db()
            cfg = gh_config(conn)
            last = int(get_setting(conn, "gh_last_check", "0") or 0)
            if cfg["auto"] and cfg["repos"] and cfg["token"] and now() - last >= max(5, cfg["interval"]) * 60:
                _, installed = run_update_check(conn, auto_install=True)
                if installed:
                    print("Auto-updated: %s" % ", ".join(installed), flush=True)
        except UpdateError as e:
            print("Update check failed: %s" % e, flush=True)
        except Exception:
            traceback.print_exc()
        finally:
            if conn:
                conn.close()


LOGIN_FAILS = {}
LOGIN_LOCK = threading.Lock()


# ---------------------------------------------------------------- launcher: per-person prefs + weather
SORTS = ("category", "custom", "name", "recent", "most")


def clean_prefs(d):
    """Only the launcher settings we know about, with sane types and sizes."""
    d = d if isinstance(d, dict) else {}
    ids = lambda v: [int(x) for x in (v if isinstance(v, list) else []) if str(x).isdigit()][:500]
    out = {"sort": d.get("sort") if d.get("sort") in SORTS else "category",
           "order": ids(d.get("order")), "fav": ids(d.get("fav")), "hidden": ids(d.get("hidden")),
           "units": "c" if d.get("units") == "c" else "f",
           "clock": d.get("clock") if d.get("clock") in ("12", "24") else "auto",
           "weather": d.get("weather") is not False,
           "theme": d.get("theme") if d.get("theme") in ("dark", "day", "auto") else "dark"}
    if isinstance(d.get("cards"), list):   # Home cards, in order
        out["cards"] = list(dict.fromkeys(x for x in d["cards"] if isinstance(x, str) and re.fullmatch(r"[a-z0-9:._-]{1,140}", x)))[:24]
    if isinstance(d.get("cats"), dict):    # apps this person moved to another category: {app id: name}
        cats = {str(int(k)): " ".join(v.split())[:30].strip() for k, v in list(d["cats"].items())[:500]
                if re.fullmatch(r"[0-9]{1,12}", str(k), re.A) and isinstance(v, str)}
        out["cats"] = {k: v for k, v in cats.items() if v}
    if isinstance(d.get("budgets"), dict):    # AI usage: monthly amount and the day it starts over, for each service
        out["budgets"] = {k: {"amt": round(float(b["amt"]), 2), "day": b["day"]} for k, b in list(d["budgets"].items())[:30]
                          if isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", k) and isinstance(b, dict) and type(b.get("day")) is int and 1 <= b["day"] <= 31
                          and type(b.get("amt")) in (int, float) and 0 < b["amt"] <= 100000}
    nav = d.get("nav")
    if isinstance(nav, dict):
        try:
            out["nav"] = {"side": "right" if nav.get("side") == "right" else "left",
                          "y": min(0.95, max(0.05, float(nav.get("y", 0.85))))}
        except (TypeError, ValueError):
            pass
    loc = d.get("loc")
    if isinstance(loc, dict):
        try:
            lat, lon = float(loc.get("lat")), float(loc.get("lon"))
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                out["loc"] = {"name": str(loc.get("name") or "")[:80], "lat": round(lat, 4), "lon": round(lon, 4)}
        except (TypeError, ValueError):
            pass
    return out


def nav_apps(conn, viewer, current, token):
    """The apps this person can open, in their launcher order, for the in-app switcher."""
    prefs = get_prefs(conn, viewer["id"])
    rows = conn.execute("SELECT p.*, u.username AS owner FROM pages p LEFT JOIN users u ON u.id=p.owner_id").fetchall()
    use = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT page_id, opens, last FROM app_usage WHERE user_id=?", (viewer["id"],))}
    pos = {pid: i for i, pid in enumerate(prefs["order"])}
    fav, hidden, sort = set(prefs["fav"]), set(prefs["hidden"]), prefs["sort"]
    apps = [p for p in rows if can_view(conn, viewer, p) and (p["id"] not in hidden or p["id"] == current["id"])]
    def key(p):
        o, last = use.get(p["id"], (0, 0))
        k = {"category": (), "custom": (pos.get(p["id"], 10 ** 6),), "name": (), "recent": (-last,), "most": (-o, -last)}[sort]
        return (p["id"] not in fav,) + k + (p["title"].lower(),)
    apps.sort(key=key)
    return [{"title": p["title"], "url": "/a/%s/" % p["slug"], "current": p["id"] == current["id"],
             "icon": "/v/%s/__icon__/%d?v=%s" % (token, p["id"], p["icon"].split(".")[-1]) if p["icon"] else None}
            for p in apps]


def get_prefs(conn, uid):
    r = conn.execute("SELECT v FROM user_prefs WHERE user_id=?", (uid,)).fetchone()
    try:
        return clean_prefs(json.loads(r[0]) if r else {})
    except ValueError:
        return clean_prefs({})


# ---------------------------------------------------------------- Home: what a person's apps share with it
# "house-upkeep" is A Better House Tracker's reminder list. Any app can also publish a link named "home-<app>":
#   {"kind":"home-summary","v":1,"items":[{"id","label","value","unit","note","tone","pct","until"}],
#    "todos":[{"id","title","due","info"}],"chart":{"label","value","points","days","goal","note","tone","until"}}
UPKEEP, UPKEEP_DONE, HOME_DONE = "house-upkeep", "house-upkeep-done", "home-upkeep-done"
DAY_RE = re.compile(r"\d{4}-\d\d-\d\d")


def link_json(conn, uid, name):
    r = conn.execute("SELECT v, updated, from_page FROM user_links WHERE user_id=? AND name=?", (uid, name)).fetchone()
    try:
        v = json.loads(r["v"]) if r else None
    except ValueError:
        v = None
    return (v if isinstance(v, dict) else {}), (r["updated"] if r else 0), (r["from_page"] if r else None)


def upkeep_done(conn, uid):
    """Upkeep ticked off in another app and on Home, together. They're stored apart because an app
    replaces its whole list each time, which would wipe out ticks made on Home."""
    out, seen, latest = [], set(), 0
    for name, by in ((UPKEEP_DONE, "app"), (HOME_DONE, "home")):
        v, updated, _ = link_json(conn, uid, name)
        latest = max(latest, updated)
        for x in v.get("done") if isinstance(v.get("done"), list) else []:
            if isinstance(x, dict) and isinstance(x.get("id"), str) and DAY_RE.fullmatch(str(x.get("date"))) and (x["id"], x["date"]) not in seen:
                seen.add((x["id"], x["date"]))
                out.append({"id": x["id"], "date": x["date"], "by": by})
    return out, latest


# ---------------------------------------------------------------- Hermes: scheduled tasks and projects
# A small script next to Hermes sends task names, run times and project names with a key made for one person.
# The key can only do that: it can't sign in or read anything. Only its hash is kept here.
HERMES_KEEP = 7 * 86400     # a reminder that went off stays on the to-do list this long unless it's ticked


def hermes_state(conn, uid):
    r = conn.execute("SELECT v, updated FROM hermes_links WHERE user_id=?", (uid,)).fetchone()
    try:
        v = json.loads(r["v"]) if r else {}
    except ValueError:
        v = {}
    return {"connected": bool(r), "updated": r["updated"] if r else 0, "tasks": v.get("tasks", []), "projects": v.get("projects", []),
            "todo": v.get("todo", {}), "done": v.get("done", []), "fired": v.get("fired", []),
            "chores": v.get("chores", []), "chores_done": v.get("chores_done", []), "ticks": v.get("ticks", [])}


def hermes_save(conn, uid, st, touch=False):
    conn.execute("UPDATE hermes_links SET v=?" + (", updated=%d" % now() if touch else "") + " WHERE user_id=?",
                 (json.dumps({k: st[k] for k in ("tasks", "projects", "todo", "done", "fired", "chores", "chores_done", "ticks")}), uid))


def hermes_clean(d):
    """Only the fields we know, with sane types and sizes. Raises ValueError so a broken update never replaces a good one."""
    if not isinstance(d, dict) or not isinstance(d.get("tasks"), list) or not isinstance(d.get("projects"), list):
        raise ValueError("tasks and projects must be lists")
    tasks, projects, seen = [], [], set()
    for t in d["tasks"][:300]:
        tid, nxt = str(t.get("id") or ""), t.get("next")
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", tid) or tid in seen or not (nxt is None or (type(nxt) is int and 0 < nxt < 1 << 34)):
            raise ValueError("bad task")
        seen.add(tid)
        tasks.append({"id": tid, "title": str(t.get("title") or "Scheduled task")[:120], "next": nxt, "profile": str(t.get("profile") or "")[:40],
                      "often": t.get("often") is True, "paused": t.get("paused") is True})
    for p in d["projects"][:100]:
        projects.append({"name": str(p.get("name") or "Project")[:80], "profile": str(p.get("profile") or "")[:40]})
    return tasks, projects


def chores_clean(d):
    """The reminder list, or None from an older sync script. Same rule: one bad entry refuses the whole update."""
    if "chores" not in d:
        return None, []
    out, seen = [], set()
    for t in d["chores"][:500]:
        cid, occ, day, at = t.get("id"), str(t.get("occ")), str(t.get("day")), str(t.get("time"))
        if type(cid) is not int or cid in seen or not DAY_RE.fullmatch(occ) or not DAY_RE.fullmatch(day) or not re.fullmatch(r"[0-2]\d:[0-5]\d", at):
            raise ValueError("bad reminder")
        seen.add(cid)
        out.append({"id": cid, "title": str(t.get("title") or "Reminder")[:120], "occ": occ, "day": day, "time": at, "kind": str(t.get("kind") or "Reminder")[:20]})
    return out, [x for x in d.get("chores_done") or [] if type(x) is int]


def chores_merge(st, new, finished):
    """An occurrence that has left the list was ticked here, or finished in Telegram. Moved, skipped or deleted ones just go."""
    left, asked = {(x["id"], x["occ"]) for x in new}, {(x["id"], x["occ"]) for x in st["ticks"]}
    for x in st["chores"]:
        k = (x["id"], x["occ"])
        if k not in left and (k in asked or x["id"] in finished):
            st["chores_done"].append({**x, "at": now()})
    st["chores_done"] = [x for x in st["chores_done"] if x["at"] > now() - 2 * 86400][-200:]
    st["ticks"] = [{"id": i, "occ": o, "given": True} for i, o in sorted(asked & left)]
    st["chores"] = new


def usage_clean(d):
    """What Hermes used: token counts, estimated cost and chat titles. Same rule: one bad entry refuses the whole update."""
    def num(x, top=1e15):
        if type(x) not in (int, float) or not 0 <= x <= top:     # also refuses NaN
            raise ValueError("bad number")
        return x

    def text(x, n):
        if not isinstance(x, str):
            raise ValueError("bad text")
        return x[:n]

    def name(x):
        if not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", x):     # these end up in commands people copy
            raise ValueError("bad profile")
        return x

    def date(x):
        if not isinstance(x, str) or not DAY_RE.fullmatch(x):
            raise ValueError("bad day")
        datetime.date.fromisoformat(x)
        return x
    if d.get("v") != 1 or any(not isinstance(d.get(k), list) for k in ("days", "chats", "weeks", "skipped")) or any(not isinstance(d.get(k), dict) for k in ("set", "accounts", "billed", "names")):
        raise ValueError("bad update")
    return {"today": date(d.get("today")),
            "days": [[date(r[0]), name(r[1]), text(r[2], 80), text(r[3], 12), name(r[4]), *[num(x) for x in r[5:10]], num(r[10])] for r in d["days"][:3000]],
            "chats": [{"id": text(c["id"], 32), "title": text(c["title"], 80), "who": name(c["who"]), "model": text(c["model"], 80), "kind": text(c["kind"], 12),
                       **{k: num(c[k]) for k in ("calls", "size", "out", "cost", "back", "load", "save_back", "save_size", "last")}} for c in d["chats"][:60]],
            "accounts": {name(k): {"at": num(a["at"]), "notes": [text(x, 120) for x in a["notes"][:4]], "windows": [
                {"label": text(w["label"], 40), "note": text(w["note"], 80), "used": num(w["used"], 1000), "resets": num(w["resets"], 1 << 34)} for w in a["windows"][:6]]} for k, a in list(d["accounts"].items())[:30]},
            "billed": {name(k): {"at": num(b["at"]), "err": text(b["err"], 8), "days": [[date(x[0]), num(x[1])] for x in b["days"][:100]]} for k, b in list(d["billed"].items())[:30]},
            "names": {name(k): text(v, 40) for k, v in list(d["names"].items())[:60]},
            "weeks": [[num(w[0], 1 << 34), text(w[1], 40), num(w[2], 1000), name(w[3])] for w in d["weeks"][-24:]],
            "set": {name(k): {"cap": num(s["cap"]), "idle": num(s["idle"]), "suggest": s["suggest"] is True} for k, s in list(d["set"].items())[:30]},
            "skipped": [name(x) for x in d["skipped"][:30]]}


# ---------------------------------------------------------------- Wishlist prices
# Budget shares the names of the items planned for this year and next (link wish-list). A weekly Hermes job looks prices up,
# and its script posts them here. History is kept here, so a week can be compared with the past year. Prices are only data:
# Budget decides what's a deal.
WISH_KEEP = 400     # days of history


WISH_URL = re.compile(r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s\"'<>\\]*)?")


def wish_items(conn, uid):
    v, _, _ = link_json(conn, uid, "wish-list")
    out, seen = [], set()
    for x in v.get("items") if isinstance(v.get("items"), list) else []:
        if isinstance(x, dict) and isinstance(x.get("id"), str) and re.fullmatch(r"[A-Za-z0-9_-]{1,60}", x["id"]) and x["id"] not in seen and str(x.get("name") or "").strip():
            seen.add(x["id"])
            link = str(x.get("link") or "")
            out.append({"id": x["id"], "name": str(x["name"])[:120], "used": x.get("used") is True,
                        **({"link": link} if len(link) < 600 and WISH_URL.fullmatch(link) else {})})
    return out[:40]


def wish_checks(conn, uid):
    """The items with "at": when each was last checked under this name and link. Empty means it's still waiting for a check."""
    old = link_json(conn, uid, "wish-deals")[0].get("items")
    old, out = old if isinstance(old, dict) else {}, []
    for x in wish_items(conn, uid):
        w = old.get(x["id"]) or {}
        out.append({**x, "at": w.get("at", "") if w.get("name") == x["name"] and w.get("link", "") == x.get("link", "") else ""})
    return out


def wish_now(conn, uid):
    """When someone last pressed Check now, or 0 when nothing is waiting for a price."""
    at = link_json(conn, uid, "wish-list")[0].get("now")
    return at if type(at) is int and 0 < at <= now() + 300 and any(not x["at"] for x in wish_checks(conn, uid)) else 0


def wish_choices(L):
    """Products the name could mean, for the person to pick from. Each needs a name and a page."""
    out = []
    for x in L[:8] if isinstance(L, list) else []:
        name, url = " ".join(str(x.get("name") or "").split())[:120] if isinstance(x, dict) else "", str(x.get("url") or "") if isinstance(x, dict) else ""
        if name and len(url) < 600 and WISH_URL.fullmatch(url) and name not in [y["name"] for y in out]:
            out.append({"name": name, "url": url, "p": (wish_price(x) or {}).get("p")})
    return out[:4]


def wish_stores(r):
    """New prices from different stores, cheapest first, one for each store. ok: read from the store's own page, not only from a search.
    With three or more, a price far under the others that nobody confirmed is most likely a different product, so it's left out."""
    by = {}
    for x in [y for y in (r.get("stores") if isinstance(r.get("stores"), list) else [])[:12] if isinstance(y, dict)] + [r.get("new")]:
        p = wish_price(x)
        if not p or not p["url"]:
            continue
        host = re.sub(r"^www\.", "", p["url"].split("/")[2].lower())
        p["ok"] = x.get("ok") is True
        if host not in by or (not p["ok"], p["p"]) < (not by[host]["ok"], by[host]["p"]):
            by[host] = p
    L = sorted(by.values(), key=lambda p: (p["p"], not p["ok"]))
    mid = L[len(L) // 2]["p"] if len(L) > 2 else 0
    return [p for p in L if p["ok"] or p["p"] >= mid * .6][:6]


def wish_price(x, dated=False):
    """One reported price, or None. Anything odd is dropped, never guessed at."""
    if not isinstance(x, dict) or type(x.get("price")) not in (int, float) or not 0 < x["price"] < 1000000:
        return None
    url = str(x.get("url") or "")
    out = {"p": round(x["price"], 2), "store": " ".join(str(x.get("store") or "").split())[:60],
           "url": url if len(url) < 600 and WISH_URL.fullmatch(url) else ""}
    if dated:
        try:
            datetime.date.fromisoformat(str(x.get("date")))
        except ValueError:
            return None
        if not DAY_RE.fullmatch(str(x["date"])):
            return None
        out["d"] = x["date"]
        try:        # how far back the page's own history goes; without it the low can't vouch for a whole year
            out["since"] = min(datetime.date.fromisoformat(str(x.get("since"))).isoformat(), x["date"])
        except ValueError:
            out["since"] = x["date"]
    return out


def wish_merge(old, items, report, day):
    got = {x["id"]: x for x in report if isinstance(x, dict) and isinstance(x.get("id"), str)}
    first = (datetime.date.fromisoformat(day) - datetime.timedelta(days=WISH_KEEP)).isoformat()
    out = {}
    for it in items:
        was = old.get(it["id"]) if isinstance(old.get(it["id"]), dict) else {}
        if was.get("name") != it["name"]:
            was = {}                # a different product: its old prices don't count
        r = got.get(it["id"])
        if r is None:
            if was:
                out[it["id"]] = was
            continue
        stores = wish_stores(r)
        new, used = stores[0] if stores else wish_price(r.get("new")), wish_price(r.get("used")) if it["used"] else None
        low = wish_price(r.get("low"), dated=True)
        lows = [x for x in (low, was.get("low")) if x and first <= x["d"] <= day]
        low = {**min(lows, key=lambda x: x["p"]), "since": min(x.get("since", x["d"]) for x in lows)} if lows else None     # a lower price already found isn't forgotten
        usual = r.get("usual") if type(r.get("usual")) in (int, float) and 0 < r["usual"] < 1000000 else None
        hist = [h for h in was.get("hist", []) if first <= h[0] and h[0] != day] + ([[day, new["p"] if new else 0, used["p"] if used else 0]] if new or used else [])
        out[it["id"]] = {"name": it["name"], "link": it.get("link", ""), "at": day, "new": new, "stores": stores, "used": used, "low": low, "usual": usual, "hist": sorted(hist)[-120:],
                         "choices": [] if new or used else wish_choices(r.get("choices"))}
    return out


def hermes_is_todo(st, t):
    """Tasks named like a reminder go on the to-do list; the person can change that for each task."""
    v = st["todo"].get(t["id"])
    return not t["often"] and (v if isinstance(v, bool) else bool(re.search(r"\bremind", t["title"], re.I)))


# ---------------------------------------------------------------- calendar (CalDAV, made for Fastmail). View only.
# Only PROPFIND and REPORT are ever sent, so nothing in the calendar can change. The app password and the saved
# events are both encrypted with secret.key, and the password never goes back to a browser.
CALDAV = os.environ.get("CALDAV_URL", "https://caldav.fastmail.com").rstrip("/")
CAL_DAYS = 31
CAL_MAX_BYTES = 8 << 20
CAL_REUSE = 60        # seconds between automatic updates, however many pages are open
DNS, CNS = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"


class CalError(Exception):
    def __init__(self, kind, msg):
        Exception.__init__(self, msg)
        self.kind = kind


class _NoRedirect(urllib.request.HTTPRedirectHandler):   # never carry the password to another address
    def redirect_request(self, *a):
        return None


def cal_dav(method, path, user, pw, body, depth):
    assert method in ("PROPFIND", "REPORT")
    cred = base64.b64encode(("%s:%s" % (user, pw)).encode()).decode()
    req = urllib.request.Request(CALDAV + path, data=body.encode(), method=method, headers={
        "Authorization": "Basic " + cred, "Depth": depth, "Content-Type": "application/xml; charset=utf-8", "User-Agent": "TheKeep/%s" % VERSION})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=25) as r:
            raw = r.read(CAL_MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise CalError("auth", "Fastmail didn't accept that email and app password. Use your main Fastmail address and an app password, not your normal password.")
        if e.code == 403:
            raise CalError("auth", "Fastmail refused calendar access. Check that the app password includes Calendars.")
        if e.code == 404:
            raise CalError("missing", "Fastmail has no calendars at that address. Use your main Fastmail address, not an alias.")
        raise CalError("server", "Fastmail answered with an error (%d). Try again later." % e.code)
    except Exception:
        raise CalError("network", "Couldn't reach Fastmail from your server.")
    if len(raw) > CAL_MAX_BYTES:
        raise CalError("server", "That calendar is too large to show.")
    if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:
        raise CalError("server", "Fastmail sent back something unexpected.")
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        raise CalError("server", "Fastmail sent back something unexpected.")


def cal_list(user, pw):
    base = "/dav/calendars/user/%s/" % urllib.parse.quote(user, safe="@")
    x = cal_dav("PROPFIND", base, user, pw, '<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
                '<d:displayname/><d:resourcetype/><c:supported-calendar-component-set/></d:prop></d:propfind>', "1")
    out = []
    for r in x.iter(DNS + "response"):
        path = urllib.parse.urlsplit(r.findtext(DNS + "href") or "").path
        if r.find(".//%sresourcetype/%scalendar" % (DNS, CNS)) is None or not path.startswith("/dav/calendars/") or ".." in path:
            continue
        kinds = [c.get("name", "").upper() for c in r.iter(CNS + "comp")]
        if kinds and "VEVENT" not in kinds:      # a task list
            continue
        out.append({"id": hashlib.sha256(path.encode()).hexdigest()[:16], "path": path, "name": (r.findtext(".//%sdisplayname" % DNS) or "Calendar").strip()[:60]})
    return sorted(out, key=lambda c: c["name"].lower())[:40]


def ics_time(value, params):
    """-> "2026-12-31" for a day, a Unix time for an instant, or "2026-12-31T09:00" when no time zone is given."""
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?", value.strip())
    if not m:
        raise ValueError("bad time")
    if m.group(4) is None:
        return datetime.date(*map(int, m.group(1, 2, 3))).isoformat()
    d = datetime.datetime(*map(int, m.group(1, 2, 3, 4, 5)), min(59, int(m.group(6))))
    if m.group(7):
        return int(d.replace(tzinfo=datetime.timezone.utc).timestamp())
    if params.get("TZID"):
        try:
            return int(d.replace(tzinfo=zoneinfo.ZoneInfo(params["TZID"])).timestamp())
        except Exception:
            pass
    return d.strftime("%Y-%m-%dT%H:%M")


def ics_add(t, dur):
    m = re.fullmatch(r"\+?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", dur.strip())
    if not m:
        return t
    w, d, h, mi, sec = (int(g or 0) for g in m.groups())
    delta = datetime.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=sec)
    if isinstance(t, int):
        return t + int(delta.total_seconds())
    if "T" in t:
        return (datetime.datetime.strptime(t, "%Y-%m-%dT%H:%M") + delta).strftime("%Y-%m-%dT%H:%M")
    return (datetime.date.fromisoformat(t) + delta).isoformat()


def ics_events(text):
    """[{title, where, start, end, day}], and whether a repeating event came back without its repeats worked out."""
    out, cur, depth, raw = [], None, 0, False
    unesc = lambda v: " ".join(re.sub(r"\\([\\;,nN])", lambda m: " " if m.group(1) in "nN" else m.group(1), v).split())
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        m = re.match(r'([A-Za-z0-9-]+)((?:;[A-Za-z0-9-]+=(?:"[^"]*"|[^;:"]*)(?:,(?:"[^"]*"|[^;:"]*))*)*):(.*)$', line)
        if not m:
            continue
        k, v = m.group(1).upper(), m.group(3)
        if k == "BEGIN":
            if cur is not None:
                depth += 1          # an alarm inside the event
            elif v.strip().upper() == "VEVENT":
                cur, depth = {}, 0
        elif k == "END" and cur is not None:
            if depth:
                depth -= 1
                continue
            e, cur = cur, None
            if "start" not in e or e.get("off"):
                continue
            day = isinstance(e["start"], str) and "T" not in e["start"]
            end = e.get("end") or (ics_add(e["start"], e["dur"]) if e.get("dur") else ics_add(e["start"], "P1D") if day else e["start"])
            if type(end) is not type(e["start"]) or end < e["start"]:
                end = e["start"]
            raw = raw or e.get("rule", False)
            out.append({"title": e.get("title") or "Untitled event", "where": e.get("where", ""), "start": e["start"], "end": end, "day": day})
        elif cur is not None and not depth:
            p = {a.upper(): b.strip('"') for a, b in re.findall(r';([A-Za-z0-9-]+)=("[^"]*"|[^;:]*)', m.group(2))}
            try:
                if k == "DTSTART":
                    cur["start"] = ics_time(v, p)
                elif k == "DTEND":
                    cur["end"] = ics_time(v, p)
            except ValueError:
                pass
            if k == "DURATION":
                cur["dur"] = v
            elif k == "SUMMARY":
                cur["title"] = unesc(v)[:140]
            elif k == "LOCATION":
                cur["where"] = unesc(v)[:100]
            elif k == "STATUS" and v.strip().upper() == "CANCELLED":
                cur["off"] = True
            elif k == "RRULE":
                cur["rule"] = True
    return out, raw


def cal_events(user, pw, cals):
    t0 = datetime.datetime.now(datetime.timezone.utc)
    a, b = ((t0 + datetime.timedelta(days=n)).strftime("%Y%m%dT000000Z") for n in (-1, CAL_DAYS + 1))
    body = ('<?xml version="1.0"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><c:calendar-data>'
            '<c:expand start="%s" end="%s"/></c:calendar-data></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
            '<c:time-range start="%s" end="%s"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>' % (a, b, a, b))
    out, partial = [], False
    for cal in cals:
        for d in cal_dav("REPORT", cal["path"], user, pw, body, "1").iter(CNS + "calendar-data"):
            ev, raw = ics_events(d.text or "")
            partial = partial or raw
            out += [dict(e, cal=cal["id"]) for e in ev]
    key = lambda e: e["start"] if isinstance(e["start"], int) else calendar.timegm(time.strptime(e["start"][:10], "%Y-%m-%d"))
    out.sort(key=key)
    return out[:600], partial


def cal_state(row):
    st = {"cals": [], "off": [], "events": [], "updated": 0, "tried": 0, "err": "", "msg": "", "partial": False}
    try:
        st.update(json.loads(unseal(row["v"])) if row and row["v"] else {})
    except Exception:
        pass
    return st


def cal_view(row):
    st = cal_state(row)
    return {"connected": bool(row), "updated": st["updated"], "err": st["err"], "msg": st["msg"], "partial": st["partial"], "events": st["events"],
            "cals": [{"id": x["id"], "name": x["name"], "on": x["id"] not in st["off"]} for x in st["cals"]]}


# ---------------------------------------------------------------- smart home (Home Assistant)
# The access token is encrypted with secret.key and never goes back to a browser. The Keep can switch lights and plugs
# and look at cameras and power readings. Locks, garage doors and alarms are left out on purpose.
HA_MAX_BYTES = 12 << 20
HA_ID = re.compile(r"(light|switch|camera|sensor)\.[a-z0-9_]{1,120}")
HA_ROLES = ("solar", "grid", "battery", "battery_level", "ev", "home")


class HAError(Exception):
    def __init__(self, kind, msg):
        Exception.__init__(self, msg)
        self.kind = kind


def ha_url(text):
    """An http(s) address with nothing but a host and port, or None."""
    try:
        u = urllib.parse.urlsplit(str(text or "").strip())
        port = u.port
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        return None
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,200}", u.hostname):
        return None
    return "%s://%s%s" % (u.scheme, u.hostname, ":%d" % port if port else "")


def ha_call(k, path, data=None, timeout=10):
    """One request to Home Assistant. Returns (bytes, content type)."""
    req = urllib.request.Request(k["url"] + path, data=None if data is None else json.dumps(data).encode(), method="GET" if data is None else "POST",
                                 headers={"Authorization": "Bearer " + k["token"], "Content-Type": "application/json", "User-Agent": "TheKeep/%s" % VERSION})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            raw, ctype = r.read(HA_MAX_BYTES + 1), r.headers.get("Content-Type") or ""
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise HAError("auth", "Home Assistant didn't accept that access token. Make a new one and connect again.")
        raise HAError("server", "Home Assistant answered with an error (%d)." % e.code)
    except Exception:
        raise HAError("network", "Couldn't reach Home Assistant from your server. Check the address and that it's running.")
    if len(raw) > HA_MAX_BYTES:
        raise HAError("server", "Home Assistant sent back too much to read.")
    return raw, ctype


def ha_states(k):
    try:
        d = json.loads(ha_call(k, "/api/states")[0])
    except ValueError:
        raise HAError("server", "That address answered, but not like Home Assistant does.")
    if not isinstance(d, list):
        raise HAError("server", "That address answered, but not like Home Assistant does.")
    return [x for x in d if isinstance(x, dict) and HA_ID.fullmatch(str(x.get("entity_id") or ""))]


def ha_view(states, v):
    """Only what the House page shows: lights, plugs, cameras and power readings."""
    out = {"devices": [], "cameras": [], "sensors": [], "energy": {}}
    rooms, roles = v.get("rooms") or {}, v.get("roles") or {}
    for x in states:
        eid, a = x["entity_id"], x.get("attributes") if isinstance(x.get("attributes"), dict) else {}
        kind, st = eid.split(".")[0], str(x.get("state") or "")
        name, up = str(a.get("friendly_name") or eid)[:80], st not in ("unavailable", "unknown", "")
        if kind in ("light", "switch"):
            b, modes = a.get("brightness"), a.get("supported_color_modes")
            out["devices"].append({"id": eid, "kind": kind, "name": name, "on": st == "on", "up": up, "room": rooms.get(eid, ""),
                                   "dim": kind == "light" and isinstance(modes, list) and any(m != "onoff" for m in modes),
                                   "level": round(b / 2.55) if st == "on" and isinstance(b, (int, float)) else None})
        elif kind == "camera":
            out["cameras"].append({"id": eid, "name": name, "up": up})
        elif a.get("device_class") in ("power", "battery"):
            try:
                n = float(st)
                n = n if n == n and abs(n) < 1e9 else None
            except ValueError:
                n = None
            unit = str(a.get("unit_of_measurement") or "")
            if a["device_class"] == "power":
                if unit not in ("W", "kW"):
                    continue
                n = n * 1000 if n is not None and unit == "kW" else n
            out["sensors"].append({"id": eid, "name": name, "kind": a["device_class"], "value": n})
    by = {x["id"]: x for x in out["sensors"]}
    for role, eid in roles.items():
        if role in HA_ROLES and eid in by:
            out["energy"][role] = by[eid]["value"]
    for q in ("devices", "cameras", "sensors"):
        out[q] = sorted(out[q], key=lambda x: x["name"].lower())[:300]
    out["roles"] = {r: e for r, e in roles.items() if e in by}
    return out


# ---- Asking Hermes. Fixed rules pick the agent, so no AI reads the question first to decide where it goes. Only an agent
# with every tool turned off for API requests is used: a question from here can get an answer, never run anything.
# The address and key are encrypted with secret.key and never go back to a browser.
AGENT_TOPICS = {"private": "trackers", "language": "study", "fun": "default"}
AGENT_KINDS = [(r"language", "language"), (r"\bbook|backlog", "fun"), (r"ledger|\btax|\bpto\b|health|maint|house|coin|travel", "private")]
AGENT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
AGENT_WAIT = int(os.environ.get("AGENT_WAIT", "300"))
AGENT_SYSTEM = ("You are answering a question from The Keep, the user's private home app. You have no tools here, so answer only from what's below. "
                "Names may be codes such as \"Bill A\": use them exactly as written. If the message asks for a specific reply format, follow it exactly.")
AGENT_JOBS = {}
AGENT_LOCK = threading.Lock()


class AgentError(Exception):
    pass


def agent_kind(title):
    """Which rule a section falls under. Anything unknown is treated as private."""
    return next((k for rx, k in AGENT_KINDS if re.search(rx, title, re.I)), "private")


def agent_call(k, who, path, data=None, timeout=15, seen=None):
    req = urllib.request.Request("%s/p/%s/v1/%s" % (k["url"], who, path), data=None if data is None else json.dumps(data).encode(),
                                 headers={"Authorization": "Bearer " + k["key"], "Content-Type": "application/json", "User-Agent": "TheKeep/%s" % VERSION})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            raw = r.read((2 << 20) + 1)
            if seen:
                seen(r.headers.get("X-Hermes-Session-Id") or "")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise AgentError("Hermes didn't accept the key for the %s agent." % who)
        if e.code == 404:
            raise AgentError("Hermes has no agent called %s at that address." % who)
        if e.code == 429:
            raise AgentError("Hermes is busy. Try again in a minute.")
        raise AgentError("Hermes answered with an error (%d)." % e.code)
    except TimeoutError:
        raise AgentError("Hermes took too long to answer. Try again.")
    except Exception as e:
        if "timed out" in str(e):
            raise AgentError("Hermes took too long to answer. Try again.")
        raise AgentError("Couldn't reach Hermes from your server. Check the address and that its API server is on.")
    try:
        if len(raw) > 2 << 20:
            raise ValueError
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise ValueError
        return d
    except ValueError:
        raise AgentError("That address answered, but not like Hermes does.")


def agent_check(k, who):
    """Refuse an agent that could do anything besides answer. Asked before every question, in case its settings changed."""
    L = agent_call(k, who, "toolsets").get("data")
    if not isinstance(L, list) or not L or not all(isinstance(x, dict) and type(x.get("enabled")) is bool for x in L):
        raise AgentError("Couldn't confirm that the %s agent is answer-only, so nothing was sent." % who)
    if any(x["enabled"] for x in L):
        raise AgentError("The %s agent still has tools turned on for API requests, so nothing was sent." % who)


AGENT_PHOTO = re.compile(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}")
AGENT_PHOTO_MAX = 4 << 20


def agent_messages(L):
    """Text both ways. The first question may also carry one photo: [{type: text}, {type: image_url}], as a data: URL
    only, so nothing here can make Hermes fetch an address."""
    if not isinstance(L, list) or not 1 <= len(L) <= 21 or len(L) % 2 == 0:
        raise HTTPError(400, "That question couldn't be read.")
    out, size = [], 0
    for i, m in enumerate(L):
        t = m.get("content") if isinstance(m, dict) else None
        photo = None
        if i == 0 and isinstance(t, list):
            try:
                (a, b), t = t, None
                if a["type"] == "text" and b["type"] == "image_url":
                    t, photo = a["text"], b["image_url"]["url"]
            except (KeyError, TypeError, ValueError):
                t = None
            if not isinstance(photo, str) or len(photo) > AGENT_PHOTO_MAX:
                raise HTTPError(413 if isinstance(photo, str) else 400, "That photo is too big to send." if isinstance(photo, str) else "That question couldn't be read.")
            if not AGENT_PHOTO.fullmatch(photo):
                raise HTTPError(400, "That photo couldn't be read.")
        if not isinstance(t, str) or not t.strip() or m.get("role") != ("assistant" if i % 2 else "user"):
            raise HTTPError(400, "That question couldn't be read.")
        size += len(t)
        out.append({"role": m["role"], "content": [{"type": "text", "text": t}, {"type": "image_url", "image_url": {"url": photo}}] if photo else t})
    if size > 200000:
        raise HTTPError(413, "That's too much to send at once. Pick fewer topics.")
    return out


AGENT_KEEP_DAYS = max(0, int(os.environ.get("AGENT_KEEP_DAYS", "7")))
AGENT_SID = re.compile(r"[A-Za-z0-9_-]{4,80}")


def agent_note(uid, who, sid):
    """Remember which chat Hermes saved this question in, so exactly that one can be cleared later."""
    if not AGENT_SID.fullmatch(sid):
        return
    c = db()
    try:
        c.execute("INSERT INTO agent_chats(user_id, who, sid, at) VALUES(?,?,?,?) ON CONFLICT(user_id, who, sid) DO UPDATE SET at=excluded.at", (uid, who, sid, now()))
        c.commit()
    except sqlite3.Error:
        pass            # the answer matters more than the note
    finally:
        c.close()


def agent_forget(k, who, sid):
    """Delete one chat The Keep started. True once it's gone."""
    req = urllib.request.Request("%s/p/%s/api/sessions/%s" % (k["url"], who, sid), method="DELETE",
                                 headers={"Authorization": "Bearer " + k["key"], "User-Agent": "TheKeep/%s" % VERSION})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=15):
            return True
    except urllib.error.HTTPError as e:
        return e.code == 404
    except Exception:
        return False


def agent_tidy():
    """Clear questions out of Hermes' history a week after they were last used. One it can't clear now is tried again next time."""
    c = db()
    try:
        rows = c.execute("SELECT a.*, l.enc FROM agent_chats a JOIN agent_links l USING(user_id) WHERE a.at<? LIMIT 200", (now() - AGENT_KEEP_DAYS * 86400,)).fetchall()
        for r in rows:
            try:
                k = json.loads(unseal(r["enc"]))
            except Exception:
                continue
            if agent_forget(k, r["who"], r["sid"]):
                c.execute("DELETE FROM agent_chats WHERE user_id=? AND who=? AND sid=? AND at=?", (r["user_id"], r["who"], r["sid"], r["at"]))
                c.commit()
    finally:
        c.close()


def agent_loop():
    time.sleep(90)
    while True:
        try:
            agent_tidy()
        except Exception as e:
            print("Clearing old Hermes questions failed: %s" % type(e).__name__, flush=True)
        time.sleep(6 * 3600)


def agent_run(job, k, who, messages):
    try:
        agent_check(k, who)
        d = agent_call(k, who, "chat/completions", {"model": who, "stream": False, "messages": [{"role": "system", "content": AGENT_SYSTEM}] + messages}, AGENT_WAIT,
                       lambda sid: agent_note(job["uid"], who, sid))
        try:
            text = d["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            text = None
        if not isinstance(text, str) or not text.strip():
            raise AgentError("Hermes sent back an empty answer. Try again.")
        job.update(state="done", text=text)
    except AgentError as e:
        job.update(state="error", error=str(e))
    except Exception:
        job.update(state="error", error="Something went wrong while asking Hermes.")


AGENT_TALK_MAX = 262144
AGENT_TALK_KEYS = ("q", "key", "apps", "dec", "note", "seen")


def agent_talk_clean(d):
    """What the Ask AI page needs to show a conversation again: the question, the codes for names, and what was decided."""
    if not isinstance(d, dict):
        return None
    d = {x: d[x] for x in AGENT_TALK_KEYS if x in d}
    return d if len(json.dumps(d)) <= AGENT_TALK_MAX else None


def agent_start(uid, k, who, messages, talk=None):
    """Runs on its own, so a locked phone or a slow model doesn't lose the answer. Answers stay in memory for 30 minutes.
    With talk (a question from the Ask AI page) the person's latest conversation stays for a day, so it can be picked up
    after a reload or on another device. Memory only: it's never written to disk and is gone after a restart."""
    with AGENT_LOCK:
        for i in [i for i, j in AGENT_JOBS.items() if j["at"] < now() - (86400 if j.get("talk") else 1800)]:
            del AGENT_JOBS[i]
        if sum(j["uid"] == uid and j["state"] == "wait" for j in AGENT_JOBS.values()) >= 2:
            raise HTTPError(429, "Hermes is still answering your last questions.")
        jid = secrets.token_urlsafe(16)
        if talk is not None:
            for i in [i for i, j in AGENT_JOBS.items() if j["uid"] == uid and j.get("talk") is not None]:
                if AGENT_JOBS[i]["state"] == "wait":
                    AGENT_JOBS[i].update(talk=None, messages=None)     # still running, but no longer the one to come back to
                else:
                    del AGENT_JOBS[i]
        job = AGENT_JOBS[jid] = {"uid": uid, "state": "wait", "at": now(), "who": who, "talk": talk, "messages": messages if talk is not None else None}
    threading.Thread(target=agent_run, args=(job, k, who, messages), daemon=True).start()
    return {"id": jid, "who": who}


def agent_job(uid, jid):
    j = AGENT_JOBS.get(str(jid))
    if not j or j["uid"] != uid:
        raise HTTPError(404, "That answer isn't here any more. Ask again.")
    return {x: j[x] for x in ("state", "who", "text", "error") if x in j}


def agent_talk(uid, change=None):
    """The person's latest conversation, or {} when there is none. change: {"id", and any of dec, note, seen}."""
    with AGENT_LOCK:
        jid, j = next(((i, j) for i, j in AGENT_JOBS.items() if j["uid"] == uid and j.get("talk") is not None and j["at"] > now() - 86400), (None, None))
        if change is not None:
            if not j or change.get("id") != jid:
                raise HTTPError(404, "That conversation isn't here any more.")
            t = agent_talk_clean(dict(j["talk"], **{x: change[x] for x in ("dec", "note", "seen") if x in change}))
            if t is None:
                raise HTTPError(413, "That's too much to keep.")
            j["talk"] = t
            return {"ok": True}
        if not j:
            return {}
        return dict({x: j[x] for x in ("state", "text", "error") if x in j}, id=jid, talk=j["talk"], messages=j["messages"])


WEATHER_CACHE = {}
WEATHER_LOCK = threading.Lock()


def fetch_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "PageVault/" + VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(1 << 20).decode("utf-8"))


NWS_STATIONS = {}       # {place: (looked up at, [(station id, name)])}
NWS_FAR = 40            # km. Farther away than this, a thermometer says little about here


def nws_stations(lat, lon):
    """The closest US weather stations, nearest first. Remembered for a day; none outside the US."""
    key = (lat, lon)
    with WEATHER_LOCK:
        hit = NWS_STATIONS.get(key)
    if hit and time.time() - hit[0] < (86400 if hit[1] else 3600):
        return hit[1]
    out = []
    try:
        url = str(fetch_json("https://api.weather.gov/points/%s,%s" % (lat, lon), 6)["properties"]["observationStations"])
        if url.startswith("https://api.weather.gov/"):
            for f in fetch_json(url, 6)["features"][:20]:
                x, y = f["geometry"]["coordinates"][:2]
                km = math.hypot((y - lat) * 111.2, (x - lon) * 111.2 * math.cos(math.radians(lat)))
                sid = str(f["properties"]["stationIdentifier"])
                if km <= NWS_FAR and re.fullmatch(r"[A-Z0-9]{3,8}", sid):
                    out.append((km, sid, str(f["properties"].get("name") or sid)[:80]))
    except Exception:
        out = []                # not in the US, or the service is down: the estimate is used
    out = [x[1:] for x in sorted(out)[:4]]
    with WEATHER_LOCK:
        if len(NWS_STATIONS) > 500:
            NWS_STATIONS.clear()
        NWS_STATIONS[key] = (time.time(), out)
    return out


def nws_reading(st):
    """What one station measured, in Celsius and km/h, or None if it's old, missing or marked as bad."""
    try:
        p = fetch_json("https://api.weather.gov/stations/%s/observations/latest" % st[0], 6)["properties"]
        at = datetime.datetime.fromisoformat(p["timestamp"].replace("Z", "+00:00")).timestamp()

        def val(k):
            x = p.get(k) or {}
            v = x.get("value")
            return float(v) if isinstance(v, (int, float)) and x.get("qualityControl") not in ("X", "Q", "B") else None
        t = val("temperature")
        if t is None or not -70 < t < 60 or not -600 < time.time() - at < 75 * 60:
            return None
        feels = val("windChill") if val("windChill") is not None else val("heatIndex")
        return {"temp": t, "feels": t if feels is None else feels, "wind": val("windSpeed"), "humidity": val("relativeHumidity"),
                "station": st[1], "seen": int(at)}
    except Exception:
        return None


def nws_now(lat, lon):
    L = nws_stations(lat, lon)
    if not L:
        return None
    with ThreadPoolExecutor(max_workers=len(L)) as pool:
        return next((r for r in pool.map(nws_reading, L) if r), None)      # the nearest one with a good, recent reading


def weather_for(lat, lon, units):
    """Today's weather. The temperature now is what the nearest US weather station measured, since a model's estimate can be
    many degrees off. The forecast, and everything outside the US, is from Open-Meteo. Both are free and need no key.
    Cached 10 minutes per place."""
    key = (round(lat, 2), round(lon, 2), units)
    with WEATHER_LOCK:
        hit = WEATHER_CACHE.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
    q = urllib.parse.urlencode({
        "latitude": key[0], "longitude": key[1], "timezone": "auto", "forecast_days": 1,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day,relative_humidity_2m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "temperature_unit": "fahrenheit" if units == "f" else "celsius",
        "wind_speed_unit": "mph" if units == "f" else "kmh"})
    with ThreadPoolExecutor(max_workers=1) as pool:         # both at once, so this takes as long as the slower one
        near = pool.submit(nws_now, key[0], key[1])
        d = fetch_json("https://api.open-meteo.com/v1/forecast?" + q)
        m = near.result()
    cur, day = d.get("current") or {}, d.get("daily") or {}
    first = lambda k: (day.get(k) or [None])[0]
    out = {"temp": cur.get("temperature_2m"), "feels": cur.get("apparent_temperature"),
           "code": cur.get("weather_code"), "wind": cur.get("wind_speed_10m"), "day": cur.get("is_day", 1),
           "humidity": cur.get("relative_humidity_2m"),
           "hi": first("temperature_2m_max"), "lo": first("temperature_2m_min"),
           "rain": first("precipitation_probability_max"), "sunrise": first("sunrise"), "sunset": first("sunset"),
           "units": units, "tz": d.get("timezone"), "at": int(time.time())}
    if m:
        deg = (lambda c: round(c * 1.8 + 32, 1)) if units == "f" else (lambda c: round(c, 1))
        out.update(temp=deg(m["temp"]), feels=deg(m["feels"]), station=m["station"], seen=m["seen"])
        if m["wind"] is not None:
            out["wind"] = round(m["wind"] / 1.609344 if units == "f" else m["wind"], 1)
        if m["humidity"] is not None:
            out["humidity"] = round(m["humidity"])
        if out["hi"] is not None:           # it can't be warmer now than the day's high, or colder than its low
            out["hi"] = max(out["hi"], out["temp"])
        if out["lo"] is not None:
            out["lo"] = min(out["lo"], out["temp"])
    with WEATHER_LOCK:
        if len(WEATHER_CACHE) > 500:
            WEATHER_CACHE.clear()
        WEATHER_CACHE[key] = (time.time(), out)
    return out


def geocode(q):
    q = q.strip()[:80]
    if not q:
        return []
    params = {"name": q, "count": 6, "language": "en", "format": "json"}
    if re.fullmatch(r"\d{5}", q):        # a US ZIP code
        params["countryCode"] = "US"
    d = fetch_json("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(params))
    out = []
    for r in d.get("results") or []:
        parts = [r.get("name"), r.get("admin1"), r.get("country_code") if r.get("country_code") != "US" else None]
        out.append({"name": ", ".join(x for x in parts if x), "lat": r.get("latitude"), "lon": r.get("longitude")})
    return out


def too_many_fails(ip):
    with LOGIN_LOCK:
        recent = [t for t in LOGIN_FAILS.get(ip, []) if t > time.time() - 300]
        LOGIN_FAILS[ip] = recent
        return len(recent) >= 10


def record_fail(ip):
    with LOGIN_LOCK:
        LOGIN_FAILS.setdefault(ip, []).append(time.time())


# --------------------------------------------------------------------------- relay
# Some services (Steam's Web API) don't let web pages read them directly, and some browsers
# (Brave on iPhone) block an app's own requests. Apps can ask PageVault to fetch an allowed
# address for them: PageStore.relay(url). Only these services and paths can be reached, only
# by signed-in people, and only with GET. Nothing is stored; keys in the address aren't logged.
_SPOT = r"-?\d{1,3}(\.\d{1,5})?,-?\d{1,2}(\.\d{1,5})?"      # a longitude and a latitude
RELAY_RULES = {
    "api.steampowered.com": re.compile(
        r"/(IPlayerService/(GetOwnedGames|GetRecentlyPlayedGames)|ISteamUser/(ResolveVanityURL|GetPlayerSummaries))/v\d+/?"),
    "api.rawg.io": re.compile(
        r"/api/(games|genres|tags|platforms|developers|publishers|stores|creators)(/[A-Za-z0-9_\-]+){0,2}/?"),
    # SteamGridDB: box art. Needs the person's own API key, sent as "Authorization: Bearer <key>".
    "www.steamgriddb.com": re.compile(
        r"/api/v2/(search/autocomplete/[^/]{1,200}|grids/(game|steam)/\d+)/?"),
    # Food lookups for A Better Food Tracker: barcodes and food search
    "world.openfoodfacts.org": re.compile(
        r"/(api/v[0-3]/product/\d{6,14}\.json|cgi/search\.pl)/?"),
    "api.nal.usda.gov": re.compile(
        r"/fdc/v1/(foods/search|food/\d{1,12})/?"),
    # Supplement Facts (vitamins, probiotics...) from the NIH Dietary Supplement Label Database
    "api.ods.od.nih.gov": re.compile(
        r"/dsld/v9/(search-filter|label/\d{1,9})/?"),
    # Book lookups for A Better Book Tracker: Open Library search, work details and ISBNs,
    # and Google Books search for books Open Library doesn't have yet
    "openlibrary.org": re.compile(
        r"/(search\.json|works/OL\d{1,12}W\.json|isbn/[0-9Xx]{10,13}\.json)"),
    "www.googleapis.com": re.compile(
        r"/books/v1/volumes(/[A-Za-z0-9_\-]{1,40})?/?"),
    # Metal prices for A Better Coin Tracker: today's, and past ones for its graph. Only these four metals
    "api.gold-api.com": re.compile(r"/price/(XAU|XAG|XPT|XPD)"),
    "query1.finance.yahoo.com": re.compile(r"/v8/finance/chart/(GC|SI|PL|PA)=F"),
    # Coin pictures for A Better Coin Tracker: Wikipedia searches (only action=query) and the pictures themselves
    "en.wikipedia.org": re.compile(r"/w/api\.php"),
    "upload.wikimedia.org": re.compile(r"/wikipedia/(commons|en)/[^?#]{1,900}\.(?i:jpe?g|png)"),
    "thumb.wikimedia.org": re.compile(r"/wikipedia/(commons|en)/[^?#]{1,900}\.(?i:jpe?g|png)"),
    # Places for A Better Travel Tracker: what a shared Apple Maps guide link points to, one place's page by its Apple
    # number, place search in OpenStreetMap data (Photon), and the map itself (OpenFreeMap)
    "maps.apple": re.compile(r"/ug/[A-Za-z0-9_\-]{1,80}"),
    "maps.apple.com": re.compile(r"/place"),
    "photon.komoot.io": re.compile(r"/(api/?|reverse)"),
    "tiles.openfreemap.org": re.compile(
        r"/(planet|planet/[0-9]{8}_[0-9]{6}_pt/\d{1,2}/\d{1,7}/\d{1,7}\.pbf|fonts/Noto%20Sans%20(Regular|Bold)/\d{1,5}-\d{1,5}\.pbf)"),
    # Trip costs in the same section: driving distance between two points (OSRM) and exchange rates (Frankfurter)
    "router.project-osrm.org": re.compile(r"/route/v1/driving/-?\d{1,3}(\.\d{1,2})?,-?\d{1,2}(\.\d{1,2})?;-?\d{1,3}(\.\d{1,2})?,-?\d{1,2}(\.\d{1,2})?"),
    "api.frankfurter.dev": re.compile(r"/v1/latest"),
    # Day-by-day plans there: walking and driving times between places (OSRM, run by OpenStreetMap Germany) and
    # opening hours in OpenStreetMap (Overpass). Only coordinates are sent
    "routing.openstreetmap.de": re.compile(r"/routed-(foot/(table|route)/v1/foot|car/(table|route)/v1/driving)/" + _SPOT + "(;" + _SPOT + "){1,89}"),
    "overpass-api.de": re.compile(r"/api/interpreter"),
}
RELAY_IMAGE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}   # answered as {"type", "data"}, data in base64
RELAY_AUTH_HOSTS = {"www.steamgriddb.com"}   # the only service that may receive a key in a header
RELAY_NO_QUERY = {"maps.apple", "tiles.openfreemap.org"}
APPLE_PLACE = re.compile(r"place-id=I[0-9A-F]{16}")
RELAY_ONE_QUERY = {"router.project-osrm.org": "overview=false", "api.frankfurter.dev": "base=USD"}
RELAY_MAX_BYTES = 8 << 20
OPEN_HOURS = re.compile(r"data=\[out:json\]\[timeout:25\];\((nwr\(around:150,-?\d{1,2}(\.\d{1,5})?,-?\d{1,3}(\.\d{1,5})?\)\[opening_hours\]\[name\];){1,25}\);out tags center 400;")
RELAY_PER_MIN = int(os.environ.get("RELAY_PER_MIN", "600"))
_relay_lock = threading.Lock()
_relay_hits = {}


def relay_check_url(url):
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    rule = RELAY_RULES.get((u.hostname or "").lower())
    if (u.scheme != "https" or not rule or u.username or u.password or u.port not in (None, 443)
            or not rule.fullmatch(u.path) or len(url) > 4000 or u.fragment):
        return None
    if u.hostname.lower() in RELAY_NO_QUERY and u.query:
        return None
    if u.query != RELAY_ONE_QUERY.get(u.hostname.lower(), u.query):
        return None
    if u.hostname.lower() == "routing.openstreetmap.de" and u.query != ("annotations=duration" if "/table/" in u.path else "overview=simplified&geometries=geojson"):
        return None
    if u.hostname.lower() == "overpass-api.de" and not OPEN_HOURS.fullmatch(urllib.parse.unquote(u.query)):
        return None
    if u.hostname.lower() == "maps.apple.com" and not APPLE_PLACE.fullmatch(u.query):
        return None
    if u.hostname.lower() == "en.wikipedia.org" and urllib.parse.parse_qs(u.query).get("action") != ["query"]:
        return None
    return urllib.parse.urlunsplit(("https", u.hostname.lower(), u.path, u.query, ""))


def relay_allowed(uid):
    t = time.time()
    with _relay_lock:
        hits = [x for x in _relay_hits.get(uid, []) if x > t - 60]
        if len(hits) >= RELAY_PER_MIN:
            _relay_hits[uid] = hits
            return False
        hits.append(t)
        _relay_hits[uid] = hits
        return True


KEEP_AGENT = "TheKeep/%s (https://github.com/SeanwithanAI/The-Keep; self-hosted)" % VERSION.replace(" ", "-")
MAP_DIR = os.path.join(DATA_DIR, "mapcache")   # pieces of the map already fetched. Safe to delete at any time
MAP_CACHE_MAX = int(os.environ.get("MAP_CACHE_MB", "150")) << 20
_map_lock = threading.Lock()
_map_puts = [0]


class _StayPut(urllib.request.HTTPRedirectHandler):   # report where an address leads instead of going there
    def redirect_request(self, *a, **k):
        return None


def travel_get(url, accept="*/*", lang=None, wait=20, extra=None):
    """One request for the Travel section, never following a redirect. -> (status, headers, body)"""
    headers = {"User-Agent": KEEP_AGENT, "Accept": accept, **(extra or {})}
    if lang:
        headers["Accept-Language"] = lang
    try:
        with urllib.request.build_opener(_StayPut).open(urllib.request.Request(url, headers=headers), timeout=wait) as r:
            return r.status, r.headers, r.read(RELAY_MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, b""


def guide_link(url):
    """A short maps.apple/ug/ link -> the long address it leads to, which holds the places themselves."""
    code, headers, _ = travel_get(url)
    to = headers.get("Location") or ""
    try:
        u = urllib.parse.urlsplit(to)
        ok = code in (301, 302, 303, 307, 308) and u.scheme == "https" and u.hostname in ("maps.apple.com", "guides.apple.com")
    except ValueError:
        ok = False
    if not ok:
        if code in (404, 410):
            return 404, {"error": "Apple doesn't know that guide link. Copy it from the guide again."}
        return 502, {"error": "Apple didn't say where that guide link leads (HTTP %d)." % code}
    return 200, {"to": to}


def apple_place(text):
    """Name, coordinates, address and kind of place from a place's public Apple Maps page. None if the page has no place."""
    def meta(prop):
        m = re.search(r'<meta property="%s" content="([^"]*)"' % re.escape(prop), text)
        return html.unescape(m.group(1)).strip() if m else ""

    def after(key):       # the first value stored under a name in the page's own data
        i = text.find('"%s":' % key)
        try:
            return json.JSONDecoder().raw_decode(text, i + len(key) + 3)[0] if i >= 0 else None
        except ValueError:
            return None
    try:
        lat, lon = float(meta("place:location:latitude")), float(meta("place:location:longitude"))
    except ValueError:
        return None
    if not meta("og:title") or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    a, lines, local, kind = after("structuredAddress"), after("formattedAddressLines"), after("secondaryName"), after("mapsCategoryId")
    a = a if isinstance(a, dict) else {}
    lines = [x for x in lines if isinstance(x, str)] if isinstance(lines, list) else []
    word = lambda v: v[:200] if isinstance(v, str) else ""
    return {"name": meta("og:title")[:200], "local": word(local.get("stringValue")) if isinstance(local, dict) else "",
            "lat": lat, "lon": lon, "address": ", ".join(lines)[:400], "region": word(a.get("administrativeArea")),
            "city": word(a.get("locality")), "code": word(a.get("countryCode")), "category": word(kind)}


def map_trim():
    """Keep the saved map pieces under their limit, dropping the ones unused the longest."""
    files = []
    for e in os.scandir(MAP_DIR):
        st = e.stat()
        files.append((st.st_mtime, st.st_size, e.path))
    total = sum(f[1] for f in files)
    for _, size, path in sorted(files):
        if total <= MAP_CACHE_MAX * 0.8:
            break
        os.remove(path)
        total -= size


def map_piece(url):
    """A piece of the map or its lettering, from the saved copies when it's there. -> (status, bytes)"""
    path = os.path.join(MAP_DIR, hashlib.sha256(url.encode()).hexdigest())
    try:
        with open(path, "rb") as f:
            raw = f.read()
        os.utime(path)
        return 200, raw
    except OSError:
        pass
    code, _, raw = travel_get(url)
    if code == 204 or (code == 200 and not raw):      # an empty piece, such as open sea
        code, raw = 200, b""
    if code != 200 or len(raw) > RELAY_MAX_BYTES:
        return (code if code >= 400 else 502), b""
    if MAP_CACHE_MAX > 0:
        try:                                          # a full disk must not stop the map from showing
            with _map_lock:
                os.makedirs(MAP_DIR, exist_ok=True)
                tmp = path + ".part"
                with open(tmp, "wb") as f:
                    f.write(raw)
                os.replace(tmp, path)
                _map_puts[0] += 1
                if _map_puts[0] % 200 == 1:
                    map_trim()
        except OSError:
            pass
    return 200, raw


def travel_fetch(url):
    """The Travel section's services, each answered as JSON."""
    u = urllib.parse.urlsplit(url)
    try:
        if u.hostname == "maps.apple":
            return guide_link(url)
        if u.hostname == "maps.apple.com":
            code, _, raw = travel_get(url, "text/html", "en-US,en;q=0.9")
            if code != 200:
                return code if code >= 400 else 502, {"error": "Apple Maps answered with HTTP %d." % code}
            d = apple_place(raw.decode("utf-8", "replace"))
            return (200, d) if d else (502, {"error": "Apple's page for that place couldn't be read."})
        if u.path.endswith(".pbf"):
            code, raw = map_piece(url)
            return code, ({"data": base64.b64encode(raw).decode("ascii")} if code == 200 else {"error": "That piece of the map didn't load."})
        code, _, raw = travel_get(url, "application/json")
        d = json.loads(raw.decode("utf-8")) if code == 200 and len(raw) <= RELAY_MAX_BYTES else None
        return (200, d) if isinstance(d, dict) else (code if code >= 400 else 502, {"error": "That service answered with HTTP %d." % code})
    except ValueError:
        return 502, {"error": "That service sent back something unexpected."}
    except OSError:       # no connection, timed out, or couldn't be found
        return 502, {"error": "Couldn't reach that service from your server."}


TRAVEL_HOSTS = {"maps.apple", "maps.apple.com", "photon.komoot.io", "tiles.openfreemap.org", "router.project-osrm.org", "api.frankfurter.dev",
                "routing.openstreetmap.de", "overpass-api.de"}


def relay_fetch(url, auth=None):
    if urllib.parse.urlsplit(url).hostname in TRAVEL_HOSTS:
        return travel_fetch(url)
    headers = {"User-Agent": "PageVault/%s (self-hosted)" % VERSION, "Accept": "application/json"}
    if auth:
        headers["Authorization"] = "Bearer " + auth
    host = urllib.parse.urlsplit(url).hostname
    picture = host in RELAY_IMAGE_HOSTS
    if picture or host == "en.wikipedia.org":   # Wikimedia asks apps to say what they are and where to find them
        headers["User-Agent"] = "TheKeep/%s (https://github.com/SeanwithanAI/The-Keep; self-hosted)" % VERSION.replace(" ", "-")
    if picture:
        headers["Accept"] = "image/png, image/jpeg"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            code, raw = r.status, r.read(RELAY_MAX_BYTES + 1)
            kind = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if picture:
            if kind not in ("image/png", "image/jpeg", "image/webp") or len(raw) > RELAY_MAX_BYTES:
                return 502, {"error": "That picture couldn't be used."}
            return 200, {"type": kind, "data": base64.b64encode(raw).decode("ascii")}
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read(RELAY_MAX_BYTES + 1)
    except Exception:
        return 502, {"error": "Couldn't reach that service from the PageVault server."}
    if len(raw) > RELAY_MAX_BYTES:
        return 502, {"error": "That answer was too big to pass along."}
    try:
        return code, json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except ValueError:
        return (code if code >= 400 else 502), {"error": "That service answered with something other than JSON (HTTP %d)." % code}


# --------------------------------------------------------------------------- shared spaces
# An app can keep some of its data in a shared space that several people use together (for example a
# household in A Better Ledger). Each space belongs to one app. People join by invitation: a member
# invites someone by their PageVault username, and that person accepts from inside the app. Every saved
# value gets the space's next sequence number, so an app can ask for "everything changed since N".
SPACE_MAX_PER_USER = 5
SPACE_NAME_MAX = 60


def space_role(conn, sid, uid, pid):
    """The person's status in a space of this app: 'member', 'invited' or None."""
    r = conn.execute("SELECT m.status FROM space_members m JOIN spaces s ON s.id=m.space_id "
                     "WHERE m.space_id=? AND m.user_id=? AND s.page_id=?", (sid, uid, pid)).fetchone()
    return r["status"] if r else None


def space_list(conn, uid, pid):
    out = []
    for s in conn.execute("SELECT s.*, m.status, u.username AS owner FROM spaces s "
                          "JOIN space_members m ON m.space_id=s.id AND m.user_id=? "
                          "LEFT JOIN users u ON u.id=s.owner_id WHERE s.page_id=? ORDER BY s.id", (uid, pid)):
        members = [{"user": r["username"], "status": r["status"]} for r in conn.execute(
            "SELECT u.username, m.status FROM space_members m JOIN users u ON u.id=m.user_id "
            "WHERE m.space_id=? ORDER BY m.since, u.username", (s["id"],))]
        inviter = None
        if s["status"] == "invited":
            r = conn.execute("SELECT u.username FROM space_members m JOIN users u ON u.id=m.invited_by "
                             "WHERE m.space_id=? AND m.user_id=?", (s["id"], uid)).fetchone()
            inviter = r["username"] if r else None
        out.append({"id": s["id"], "name": s["name"], "owner": s["owner"], "me": s["status"],
                    "invitedBy": inviter, "members": members, "created": s["created"]})
    return out


def space_drop_if_empty(conn, sid):
    if not conn.execute("SELECT 1 FROM space_members WHERE space_id=? AND status='member'", (sid,)).fetchone():
        conn.execute("DELETE FROM spaces WHERE id=?", (sid,))


# --------------------------------------------------------------------------- bank sync (SimpleFIN)
# Read-only bank and credit card transactions through SimpleFIN (https://www.simplefin.org). The person
# pastes a setup token from the SimpleFIN Bridge; PageVault claims the access URL and keeps it on the
# server, encrypted with secret.key, so the key that reads their accounts never reaches a browser.
# SimpleFIN allows about 24 requests a day, so PageVault stops at that many per person.
BANK_PER_DAY = 24
BANK_TIMEOUT = 120    # SimpleFIN can take a minute or more when it refreshes several banks
BANK_REUSE = 600      # an answer is kept 10 minutes, so asking again after a dropped connection doesn't use another update
BANK_MAX_BYTES = 16 << 20


def bank_host_ok(u):
    host = (u.hostname or "").lower()
    return u.scheme == "https" and u.port in (None, 443) and (host == "simplefin.org" or host.endswith(".simplefin.org"))


def _bank_keys():
    return (hmac.new(SECRET, b"pagevault bank enc", hashlib.sha256).digest(),
            hmac.new(SECRET, b"pagevault bank mac", hashlib.sha256).digest())


def _keystream(key, nonce, n):
    out, i = bytearray(), 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def seal(text):
    ek, mk = _bank_keys()
    nonce, pt = secrets.token_bytes(16), text.encode()
    ct = bytes(a ^ b for a, b in zip(pt, _keystream(ek, nonce, len(pt))))
    tag = hmac.new(mk, nonce + ct, hashlib.sha256).digest()[:16]
    return base64.b64encode(nonce + ct + tag).decode()


def unseal(blob):
    ek, mk = _bank_keys()
    raw = base64.b64decode(blob)
    nonce, ct, tag = raw[:16], raw[16:-16], raw[-16:]
    if not hmac.compare_digest(tag, hmac.new(mk, nonce + ct, hashlib.sha256).digest()[:16]):
        raise ValueError("bank key doesn't match secret.key")
    return bytes(a ^ b for a, b in zip(ct, _keystream(ek, nonce, len(ct)))).decode()


# --------------------------------------------------------------------------- flight and hotel prices (Travel)
# Each person can save a key for a price service. It's encrypted with secret.key like the bank key and never goes back to
# a browser. A service is five functions with the same answers, so another one can be added to PRICE_SOURCES later:
#   account(key) -> {"left", "limit", "renews"}
#   flights(key, {from, to, out, back}) -> [{"name", "usd", "stops", "mins", "leaves", "from"}], round trip for one adult; from can be "COU,STL"
#   calendar(key, {from, to, start, end, nights}) -> [{"out", "back", "usd"}], the lowest fare for each day it could start
#   explore(key, {from, country, out, back}) -> [{"name", "to", "usd", "stops", "mins", "out", "back"}], many cities in one search
#   hotels(key, {where, in, out, adults}) -> [{"name", "usd", "stars", "score", "tax"}], one room for one night
SERPAPI = os.environ.get("SERPAPI_URL", "https://serpapi.com").rstrip("/")
PRICE_REUSE = 6 * 3600        # the same question within 6 hours gets the saved answer and uses no search
PRICE_KEEP = 30 * 86400
_price_locks = {}


def serp_get(path, params, wait=75):
    """One SerpApi request. The address holds the key, so neither it nor the library's own error is ever passed on."""
    try:
        code, _, raw = travel_get(SERPAPI + path + "?" + urllib.parse.urlencode(params), "application/json", wait=wait)
        d = json.loads(raw.decode("utf-8")) if code == 200 else {}
    except (OSError, ValueError):
        raise HTTPError(502, "Couldn't reach SerpApi from your server. Nothing was changed.") from None
    if code in (401, 403):
        raise HTTPError(409, "SerpApi didn't accept the key. Check it in Travel's price settings.")
    if code == 429:
        raise HTTPError(429, "SerpApi says you're out of searches for now. Its free plan allows 50 an hour and 250 a month.")
    if code != 200 or not isinstance(d, dict):
        raise HTTPError(502, "SerpApi answered with HTTP %d. Nothing was changed." % code)
    return d


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0 else None


def serp_rows(d, keys):
    err = str(d.get("error") or "")
    if err and "any results" not in err:
        raise HTTPError(502, "SerpApi couldn't finish that search. Nothing was changed.")
    return [x for k in keys for x in (d.get(k) if isinstance(d.get(k), list) else []) if isinstance(x, dict)]


def serp_account(key):
    d = serp_get("/account.json", {"api_key": key}, 20)
    whole = lambda k: d[k] if isinstance(d.get(k), int) else None
    return {"left": whole("total_searches_left"), "limit": whole("searches_per_month"), "renews": str(d.get("plan_renewal_date") or "")[:10]}


def serp_flights(key, q):
    d = serp_get("/search.json", {"engine": "google_flights", "type": "1", "departure_id": q["from"], "arrival_id": q["to"],
                                  "outbound_date": q["out"], "return_date": q["back"], "adults": "1", "currency": "USD",
                                  "hl": "en", "gl": "us", "api_key": key, **({"travel_class": CABINS[q["cabin"]][1]} if q.get("cabin") else {})})
    out = []
    for x in serp_rows(d, ("best_flights", "other_flights")):
        legs = [f for f in x.get("flights") or [] if isinstance(f, dict)]
        if _num(x.get("price")) and legs:
            names = list(dict.fromkeys(str(f.get("airline") or "") for f in legs))
            out.append({"name": ", ".join(n for n in names if n)[:80] or "Airline not given", "usd": x["price"], "stops": len(legs) - 1,
                        "mins": _num(x.get("total_duration")) or 0, "leaves": str((legs[0].get("departure_airport") or {}).get("time") or "")[:16],
                        "from": str((legs[0].get("departure_airport") or {}).get("id") or "")[:3]})
    out.sort(key=lambda x: x["usd"])
    most, seen, keep = (12 if "," not in q["from"] else 5), {}, []       # with several airports, each one keeps its own cheapest flights
    for x in out:
        seen[x["from"]] = seen.get(x["from"], 0) + 1
        if (seen[x["from"]] if "," in q["from"] else len(keep) + 1) <= most:
            keep.append(x)
    return keep


def _iso(v):
    return v if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v) else ""


def serp_calendar(key, q):
    d = serp_get("/search.json", {"engine": "google_flights_calendar", "type": "1", "departure_id": q["from"], "arrival_id": q["to"],
                                  "date_range_start": q["start"], "date_range_end": q["end"], "round_trip_days": str(q["nights"]),
                                  "adults": "1", "currency": "USD", "hl": "en", "gl": "us", "api_key": key})
    return [{"out": _iso(x.get("outbound_date")), "back": _iso(x.get("return_date")), "usd": x["price"]} for x in serp_rows(d, ("prices",))
            if _num(x.get("price")) and _iso(x.get("outbound_date")) and _iso(x.get("return_date"))][:200]


def serp_explore(key, q):
    d = serp_get("/search.json", {"engine": "google_travel_explore", "type": "1", "departure_id": q["from"], "arrival_area_id": COUNTRY_IDS[q["country"]],
                                  "outbound_date": q["out"], "return_date": q["back"], "adults": "1", "currency": "USD", "hl": "en", "gl": "us", "api_key": key})
    out = []
    for x in serp_rows(d, ("destinations",)):
        to = str((x.get("destination_airport") if isinstance(x.get("destination_airport"), dict) else {}).get("code") or "")
        if _num(x.get("flight_price")) and re.fullmatch(r"[A-Z]{3}", to):
            out.append({"name": str(x.get("airline") or "Airline not given")[:80], "to": to, "usd": x["flight_price"], "stops": _num(x.get("number_of_stops")) or 0,
                        "mins": _num(x.get("flight_duration")) or 0, "out": _iso(x.get("start_date")), "back": _iso(x.get("end_date"))})
    return out[:150]


def serp_hotels(key, q):
    d = serp_get("/search.json", {"engine": "google_hotels", "q": "hotels in " + q["where"], "check_in_date": q["in"], "check_out_date": q["out"],
                                  "adults": str(q["adults"]), "currency": "USD", "hl": "en", "gl": "us", "api_key": key})
    out = []
    for x in serp_rows(d, ("properties",)):
        r = x.get("rate_per_night") if isinstance(x.get("rate_per_night"), dict) else {}
        full = _num(r.get("extracted_after_taxes_fees"))
        usd = full or _num(r.get("extracted_lowest"))
        if usd and x.get("name") and x.get("type", "hotel") == "hotel":
            out.append({"name": str(x["name"])[:100], "usd": usd, "stars": _num(x.get("extracted_hotel_class")) or 0,
                        "score": _num(x.get("overall_rating")) or 0, "tax": bool(full)})
    return sorted(out, key=lambda x: x["usd"])[:20]


PRICE_SOURCES = {"serpapi": {"name": "SerpApi", "account": serp_account, "flights": serp_flights, "hotels": serp_hotels,
                             "calendar": serp_calendar, "explore": serp_explore}}
# Google's own number for each country (Wikidata, public domain), which the explore search needs
COUNTRY_IDS = {x[:2]: x[2:] for x in (
    "AD/m/0hg5 AE/m/0j1z8 AF/m/0jdd AG/m/0l3h AI/m/0n3g AL/m/0jdx AM/m/0jgx AN/m/05byy AO/m/0j4b AQ/m/0jfx AR/m/0jgd "
    "AS/m/0h8d AT/m/0h7x AU/m/0chghy AW/m/0j11 AX/m/014mxp AZ/m/0jhd BA/m/0166b BB/m/0162v BD/m/0162b BE/m/0154j BF/m/01699 "
    "BG/m/015qh BH/m/0161c BI/m/0169t BJ/m/0164v BL/m/0h7f9 BM/m/0165b BN/m/0167v BO/m/0165v BQ/m/0bwhs8r BR/m/015fr "
    "BS/m/0160w BT/m/07bxhl BV/m/0167b BW/m/0166v BY/m/0163v BZ/m/0164b CA/m/0d060g CC/m/01p6l CD/m/088xp CF/m/01nyl "
    "CG/m/01rxw CH/m/06mzp CI/m/0fv4v CK/m/020p1 CL/m/01p1v CM/m/01nln CN/m/0d05w3 CO/m/01ls2 CP/m/01p62 CQ/m/0ms01 "
    "CR/m/01p8s CU/m/0d04z6 CV/m/01nqj CW/m/0hbgh CX/m/01p5l CY/m/01ppq CZ/m/01mjq DD/m/03f2w DE/m/0345h DG/m/02ddv "
    "DJ/m/027jk DK/m/0k6nt DM/m/027nb DO/m/027rn DZ/m/0h3y EC/m/02k1b EE/m/02kmm EG/m/02k54 EH/m/082qk ER/m/02khs "
    "ES/m/06mkj ET/m/019pcs FI/m/02vzc FJ/m/02wt0 FK/m/02wmy FM/m/03188 FO/m/02w9s FR/m/0f8l9c GA/m/03548 GB/m/07ssc "
    "GD/m/035yg GE/m/0d0kn GF/m/02x21 GH/m/035dk GI/m/035hm GL/m/035v3 GM/m/0hdx8 GN/m/03676 GP/m/037nm GQ/m/02kcz "
    "GR/m/035qy GS/m/06tnn GT/m/0345_ GU/m/034tl GW/m/036b_ GY/m/034m8 HK/m/03h64 HM/m/03h1f HN/m/03h2c HR/m/01pj7 "
    "HT/m/03gyl HU/m/03gj2 ID/m/03ryn IE/m/03rt9 IL/m/03spz IM/m/03t1s IN/m/03rk0 IO/m/0168b IQ/m/0d05q4 IR/m/03shp "
    "IS/m/03rj0 IT/m/03rjj JE/m/03_xj JM/m/03_r3 JO/m/03__y JP/m/03_3d KE/m/019rg5 KG/m/0jt3tjf KH/m/01xbgx KI/m/047t_ "
    "KM/m/01n6c KN/m/06ryl KP/m/05b7q KR/m/06qd3 KW/m/047yc KY/m/01nty KZ/m/047lj LA/m/04hhv LB/m/04hqz LC/m/06s0l "
    "LI/m/04j53 LK/m/06m_5 LR/m/04hzj LS/m/04hvw LT/m/04gzd LU/m/04g61 LV/m/04g5k LY/m/04gqr MA/m/04wgh MC/m/04w58 "
    "MD/m/04w4s ME/m/056vv MF/m/02phy_9 MG/m/04sj3 MH/m/04v6v MK/m/0bjv6 ML/m/04v09 MM/m/04xn_ MN/m/04w8f MO/m/04thp "
    "MP/m/05cnr MQ/m/04vg8 MR/m/04vjh MS/m/04wcf MT/m/04v3q MU/m/04vs9 MV/m/04ty8 MW/m/04tr1 MX/m/0b90_r MY/m/09pmkv "
    "MZ/m/04wlh NA/m/05bmq NC/m/05c17 NE/m/05cc1 NF/m/05cqm NG/m/05cgv NI/m/05c74 NL/m/049nq NO/m/05b4w NP/m/016zwt "
    "NR/m/05br2 NU/m/05b2h NZ/m/0ctw_b OM/m/05l8y PA/m/05qx1 PC/m/07ndb PE/m/016wzw PF/m/02wzv PG/m/05qkp PH/m/05v8c "
    "PK/m/05sb1 PL/m/05qhw PM/m/06s4c PN/m/05vd5 PR/m/05r7t PS/m/01k0p4 PT/m/05r4w PW/m/05tr7 PY/m/05v10 QA/m/0697s "
    "RE/m/0lxhj RO/m/06c1y RS/m/077qn RU/m/06bnz RW/m/06dfg SA/m/01z215 SB/m/01n8qg SC/m/06sw9 SD/m/06tw8 SE/m/0d0vqn "
    "SG/m/06t2t SH/m/080pfr5 SI/m/06t8v SJ/m/01glxj SK/m/06npd SL/m/06s_2 SM/m/06sff SN/m/06srk SO/m/06tgw SR/m/06nnj "
    "SS/m/05rznz ST/m/0j681 SU/m/05vz3zq SV/m/02k8k SX/m/02phz12 SY/m/06vbd SZ/m/06v36 TC/m/07fr_ TD/m/01p1b TF/m/02x1k "
    "TG/m/07f5x TH/m/07f1x TJ/m/07dvs TK/m/07f9q TL/m/02lx0 TM/m/01c4pv TN/m/07fj_ TO/m/07fb6 TR/m/01znc_ TT/m/09lxtg "
    "TV/m/07fsv TW/m/06f32 TZ/m/07dzf UA/m/07t21 UG/m/07tp2 UM/m/07x4w US/m/09c7w0 UY/m/07twz UZ/m/07t_x VA/m/07ytt "
    "VC/m/06s6l VE/m/07ylj VG/m/0168t VI/m/07ww5 VN/m/01crd5 VU/m/07z5n WF/m/082nw WS/m/06s9y XK/m/04fh3 YE/m/01z88t "
    "YT/m/04vws YU/m/087vz ZA/m/0hzlz ZM/m/088vb ZW/m/088q4 "
).split()}


def price_question(d):
    """What the app asked, checked and reduced to only what a search needs. -> (kind, question)"""
    def day(k):
        try:
            return datetime.date.fromisoformat(str(d.get(k) or ""))
        except ValueError:
            raise HTTPError(400, "Set the trip's dates first.")
    kind = d.get("a")
    a, b = (day("out"), day("back")) if kind in ("flights", "explore") else (day("start"), day("end")) if kind == "calendar" else (day("in"), day("out"))
    if a < datetime.date.today() - datetime.timedelta(days=1):
        raise HTTPError(400, "The trip has to start today or later to look up prices.")
    if not 0 <= (b - a).days <= (199 if kind == "calendar" else 90) or (d.get("a") == "hotels" and b == a):
        raise HTTPError(400, "Those dates don't work for a price search.")
    if kind == "explore":
        src, land = str(d.get("from") or ""), str(d.get("country") or "")
        if not re.fullmatch(r"[A-Z]{3}", src) or land not in COUNTRY_IDS:
            raise HTTPError(400, "That search needs an airport and a country.")
        return kind, {"from": src, "country": land, "out": a.isoformat(), "back": b.isoformat()}
    if kind in ("flights", "calendar"):
        ends = [str(d.get(k) or "") for k in ("from", "to")]
        many = r"[A-Z]{3}(,[A-Z]{3}){0,3}" if kind == "flights" else r"[A-Z]{3}"
        if not re.fullmatch(many, ends[0]) or not re.fullmatch(r"[A-Z]{3}", ends[1]) or ends[1] in ends[0].split(","):
            raise HTTPError(400, "Pick two different airports first.")
        if kind == "calendar":
            n = d.get("nights")
            if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= 60:
                raise HTTPError(400, "Set how many days the trip is.")
            return kind, {"from": ends[0], "to": ends[1], "start": a.isoformat(), "end": b.isoformat(), "nights": n}
        cabin = d.get("cabin") or "economy"
        if cabin not in CABINS:
            raise HTTPError(400, "Pick a cabin.")
        return "flights", {"from": ends[0], "to": ends[1], "out": a.isoformat(), "back": b.isoformat(), **({"cabin": cabin} if cabin != "economy" else {})}
    where = re.sub(r"\s+", " ", str(d.get("where") or "")).strip()[:120]
    if not where:
        raise HTTPError(400, "That stop needs a city first.")
    adults = d.get("adults") if isinstance(d.get("adults"), int) else 2
    return "hotels", {"where": where, "in": a.isoformat(), "out": b.isoformat(), "adults": max(1, min(6, adults))}


# ---- award flights: seats.aero. Needs a Pro account with API access. Results are ones it saw earlier, never live
SEATS = os.environ.get("SEATS_URL", "https://seats.aero/partnerapi").rstrip("/")
CABINS = {"economy": ("Y", "1"), "premium": ("W", "2"), "business": ("J", "3"), "first": ("F", "4")}      # seats.aero's letter, Google Flights' number


def seats_get(key, params):
    """One seats.aero search -> (rows, calls left today or None). The key goes in a header, and its own error text is never passed on."""
    try:
        code, headers, raw = travel_get(SEATS + "/search?" + urllib.parse.urlencode(params), "application/json", wait=45, extra={"Partner-Authorization": key})
        d = json.loads(raw.decode("utf-8")) if code == 200 else {}
    except (OSError, ValueError):
        raise HTTPError(502, "Couldn't reach seats.aero from your server. Nothing was changed.") from None
    left = str((headers.get("X-RateLimit-Remaining") if headers else "") or "")
    if code in (401, 403):
        raise HTTPError(409, "seats.aero didn't accept the key. Check it, and that your Pro account has an API tab in its settings. Not every account does.")
    if code == 429:
        raise HTTPError(429, "You've used today's seats.aero calls. They come back at midnight UTC.")
    if code != 200 or not isinstance(d, dict) or not isinstance(d.get("data"), list):
        raise HTTPError(502, "seats.aero answered with HTTP %d. Nothing was changed." % code)
    return [x for x in d["data"] if isinstance(x, dict)], (int(left) if left.isdigit() else None)


def _count(v):
    """A count that arrives as 12500 or "12500". Anything else, or zero, is None: seats.aero uses 0 for "not known"."""
    n = int(v) if isinstance(v, str) and v.isdigit() else v
    return int(n) if _num(n) else None


def _when(v):
    try:
        return int(datetime.datetime.fromisoformat(re.sub(r"(\.\d+)?Z$", "+00:00", str(v))).timestamp())
    except ValueError:
        return 0


def seats_awards(key, q):
    """-> (rows, calls left). One way, for one person. seats, tax and stops are None when the program doesn't say."""
    found, left = seats_get(key, {"origin_airport": q["from"], "destination_airport": q["to"], "start_date": q["start"], "end_date": q["end"],
                                  "cabins": q["cabin"], "order_by": "lowest_mileage", "take": "100", "include_trips": "true", "minify_trips": "true"})
    c, out = CABINS[q["cabin"]][0], []
    for x in found:
        route = x.get("Route") if isinstance(x.get("Route"), dict) else {}
        base = {"date": str(x.get("Date") or "")[:10], "program": str(x.get("Source") or route.get("Source") or "")[:30], "at": _when(x.get("UpdatedAt"))}
        if x.get(c + "Available") is not True or not q["start"] <= base["date"] <= q["end"] or not base["program"] or not base["at"]:
            continue
        trips = [t for t in (x.get("AvailabilityTrips") if isinstance(x.get("AvailabilityTrips"), list) else [])
                 if isinstance(t, dict) and str(t.get("Cabin") or "").startswith(q["cabin"]) and _count(t.get("MileageCost"))]
        for t in sorted(trips, key=lambda t: _count(t["MileageCost"]))[:4]:
            cur = str(t.get("TaxesCurrency") or "")
            tax = _count(t.get("TotalTaxes")) if re.fullmatch(r"[A-Z]{3}", cur) else None        # no currency: the number can't be trusted
            out.append({**base, "miles": _count(t["MileageCost"]), "seats": _count(t.get("RemainingSeats")), "stops": t["Stops"] if isinstance(t.get("Stops"), int) else None,
                        "mins": _count(t.get("TotalDuration")), "by": str(t.get("Carriers") or x.get(c + "Airlines") or "")[:60], "tax": tax, "cur": cur if tax else ""})
        if not trips and _count(x.get(c + "MileageCost")):
            out.append({**base, "miles": _count(x[c + "MileageCost"]), "seats": _count(x.get(c + "RemainingSeats")), "stops": 0 if x.get(c + "Direct") is True else None,
                        "mins": None, "by": str(x.get(c + "Airlines") or "")[:60], "tax": None, "cur": ""})
    return sorted(out, key=lambda r: (r["miles"], -r["at"]))[:60], left


def award_question(d):
    try:
        a, b = (datetime.date.fromisoformat(str(d.get(k) or "")) for k in ("start", "end"))
    except ValueError:
        raise HTTPError(400, "Set the trip's dates first.")
    if a < datetime.date.today() - datetime.timedelta(days=1) or not 0 <= (b - a).days <= 7:
        raise HTTPError(400, "Those dates don't work for an award search.")
    f, t = str(d.get("from") or ""), str(d.get("to") or "")
    if not re.fullmatch(r"[A-Z]{3}", f) or not re.fullmatch(r"[A-Z]{3}", t) or f == t:
        raise HTTPError(400, "Pick two different airports first.")
    if d.get("cabin") not in CABINS:
        raise HTTPError(400, "Pick a cabin.")
    return {"from": f, "to": t, "start": a.isoformat(), "end": b.isoformat(), "cabin": d["cabin"]}


def saved_key(c, uid, table, name):
    row = c.execute("SELECT enc FROM %s WHERE user_id=?" % table, (uid,)).fetchone()
    if not row:
        raise HTTPError(409, "Add a %s key in Travel's price settings first." % name)
    try:
        return unseal(row["enc"])
    except Exception:
        raise HTTPError(409, "The saved %s key can't be read (secret.key changed). Add it again." % name)


def price_ask(c, uid, kind, q, fetch):
    """The saved answer if the same question was asked in the last 6 hours, else a new one. -> (at, saved, rows)"""
    k = kind + json.dumps(q, sort_keys=True)
    with _relay_lock:
        lock = _price_locks.setdefault(uid, threading.Lock())
    with lock:                             # the same question asked twice at once uses one search
        hit = c.execute("SELECT at, body FROM price_cache WHERE user_id=? AND k=?", (uid, k)).fetchone()
        if hit and hit["at"] > now() - PRICE_REUSE:
            return hit["at"], True, json.loads(hit["body"])
        rows, at = fetch(), now()
        if rows:
            c.execute("INSERT INTO price_cache(user_id, k, at, body) VALUES(?,?,?,?) "
                      "ON CONFLICT(user_id, k) DO UPDATE SET at=excluded.at, body=excluded.body", (uid, k, at, json.dumps(rows)))
        c.execute("DELETE FROM price_cache WHERE at<?", (now() - PRICE_KEEP,))
        c.commit()
    return at, False, rows


def award_ask(c, uid, q):
    key = saved_key(c, uid, "award_links", "seats.aero")

    def fetch():
        rows, left = seats_awards(key, q)
        c.execute("UPDATE award_links SET calls=?, calls_at=? WHERE user_id=?", (left, now(), uid))
        return rows
    return price_ask(c, uid, "awards", q, fetch)


def award_view(c, uid):
    r = c.execute("SELECT calls, calls_at FROM award_links WHERE user_id=?", (uid,)).fetchone()
    today = now() // 86400 * 86400             # the daily allowance starts again at midnight UTC
    return {"connected": bool(r), "left": r["calls"] if r and r["calls_at"] >= today else None}


# ---- price alerts. The server checks them itself, so Travel doesn't have to be open. A hit shows in Travel and on Home
ALERTS_MAX, ALERT_KEEP_SEARCHES, ALERT_FRESH = 20, 20, 3 * 86400       # searches never spent on alerts; oldest award result that counts
ALERT_TICK = int(os.environ.get("ALERT_TICK", "300"))
HOME_ALERTS = "home-travel-alerts"


def alert_step(st, limit, val, say, t):
    """What one check changes. Tells the person when the price first reaches the limit, and again only if it drops another 5%.
    It can tell them afresh once the price has been more than 5% over the limit, so a price hovering at the limit isn't news every day."""
    st = {**st, "at": t, "val": val, "say": say, "err": ""}
    hit, told = st.get("hit"), st.get("told")
    if val is None:
        if hit:
            st["hit"] = {**hit, "gone": True}
    elif val <= limit:
        if told is None or val <= told * .95:
            st.update(told=val, hit={"at": t, "val": val, "say": say, "seen": False, "gone": False})
        elif hit and not hit.get("seen"):
            st["hit"] = {**hit, "val": val, "say": say, "gone": False}
    elif val > limit * 1.05:
        st.update(told=None, hit=None)
    elif hit:
        st["hit"] = {**hit, "gone": True}
    return st


def alert_price(c, uid, v):
    """-> (price or points for one person's round trip, or None when nothing was found, and what it was)"""
    if v["kind"] == "cash":
        key, src = saved_key(c, uid, "price_links", "SerpApi"), PRICE_SOURCES["serpapi"]
        left = src["account"](key)["left"]
        if left is not None and left <= ALERT_KEEP_SEARCHES:
            raise HTTPError(429, "Paused: you have %d searches left, and alerts don't use the last %d." % (left, ALERT_KEEP_SEARCHES))
        kind, q = price_question({"a": "flights", **{k: v[k] for k in ("from", "to", "out", "back", "cabin")}})
        rows = price_ask(c, uid, kind, q, lambda: src[kind](key, q))[2]
        best = min(rows, key=lambda r: r["usd"]) if rows else None
        return (best["usd"], best["name"]) if best else (None, "")
    total, names = 0, []
    for a, b, d in ((v["from"], v["to"], v["out"]), (v["to"], v["from"], v["back"])):
        rows = award_ask(c, uid, award_question({"from": a, "to": b, "start": d, "end": d, "cabin": v["cabin"]}))[2]
        ok = [r for r in rows if r["at"] > now() - ALERT_FRESH and (r["seats"] is None or r["seats"] >= v["people"])]
        if not ok:
            return None, ""
        total, names = total + ok[0]["miles"], names + [ok[0]["program"]]
    return total, " out, ".join(names) + " back" if names[0] != names[1] else names[0]


def alert_clean(d):
    kind, every, limit, off = d.get("kind"), d.get("every"), _num(d.get("max")), d.get("off")
    if kind not in ("cash", "points") or every not in (1, 3, 7) or d.get("cabin") not in CABINS:
        raise HTTPError(400, "That alert is missing something.")
    if not limit or limit > (100000 if kind == "cash" else 10000000):
        raise HTTPError(400, "Type the most you'd pay, above zero.")
    q = price_question({**{k: d.get(k) for k in ("from", "to", "out", "back", "cabin")}, "a": "flights"})[1]
    if "," in q["from"]:
        raise HTTPError(400, "An alert watches one departure airport.")
    return {"trip": str(d.get("trip") or "")[:40], "kind": kind, **q, "cabin": d["cabin"], "max": limit, "every": every,
            "people": d["people"] if isinstance(d.get("people"), int) and 1 <= d["people"] <= 12 else 1,
            "off": off if isinstance(off, int) and abs(off) <= 840 else 0}


def alert_over(v, t=None):
    return v["out"] < time.strftime("%Y-%m-%d", time.gmtime((t or now()) + v["off"] * 60))


def alerts_home(c, uid):
    """Puts hits nobody has dismissed on Home's to-do list, and takes the rest off."""
    todos, page = [], None
    for r in c.execute("SELECT id, page_id, v, st FROM price_alerts WHERE user_id=? ORDER BY id", (uid,)).fetchall():
        v, hit = json.loads(r["v"]), json.loads(r["st"]).get("hit")
        if hit and not hit["seen"] and not hit["gone"] and not alert_over(v):
            n = ("$%s" if v["kind"] == "cash" else "%s points") % format(round(hit["val"]), ",")
            todos.append({"id": "alert-" + r["id"], "title": "Flight alert: %s to %s is %s a person" % (v["from"], v["to"], n),
                          "due": time.strftime("%Y-%m-%d", time.gmtime(hit["at"] + v["off"] * 60))})
            page = r["page_id"]
    if todos:
        c.execute("INSERT INTO user_links(user_id, name, v, updated, from_page) VALUES(?,?,?,?,?) "
                  "ON CONFLICT(user_id, name) DO UPDATE SET v=excluded.v, updated=excluded.updated, from_page=excluded.from_page",
                  (uid, HOME_ALERTS, json.dumps({"kind": "home-summary", "v": 1, "items": [], "todos": todos}), now(), page))
    else:
        c.execute("DELETE FROM user_links WHERE user_id=? AND name=?", (uid, HOME_ALERTS))
    c.commit()


def alert_check(c, r):
    """Checks one alert and saves what it found, unless the person changed or removed it meanwhile."""
    v, st, t = json.loads(r["v"]), json.loads(r["st"]), now()
    wait = v["every"] * 86400
    try:
        st = alert_step(st, v["max"], *alert_price(c, r["user_id"], v), t)
    except HTTPError as e:
        st, wait = {**st, "tried": t, "err": e.msg}, 43200 if e.code == 429 else 21600
    fresh = c.execute("SELECT st FROM price_alerts WHERE id=? AND v=?", (r["id"], r["v"])).fetchone()
    if fresh and st.get("hit") and (json.loads(fresh["st"]).get("hit") or {}).get("at") == st["hit"]["at"]:
        st["hit"]["seen"] = json.loads(fresh["st"])["hit"]["seen"]              # dismissed while this check was running
    c.execute("UPDATE price_alerts SET st=?, next=? WHERE id=? AND v=?", (json.dumps(st), t + wait, r["id"], r["v"]))
    c.commit()
    alerts_home(c, r["user_id"])


def alerts_view(c, uid):
    out = []
    for r in c.execute("SELECT id, v, st, next FROM price_alerts WHERE user_id=? ORDER BY rowid", (uid,)).fetchall():
        v, st = json.loads(r["v"]), json.loads(r["st"])
        out.append({"id": r["id"], **v, "next": r["next"], "over": alert_over(v), **{k: st.get(k) for k in ("at", "val", "say", "err", "hit")}})
    return {"alerts": out}


def alerts_due(c):
    for r in c.execute("SELECT * FROM price_alerts WHERE next<=? ORDER BY next LIMIT 20", (now(),)).fetchall():
        v = json.loads(r["v"])
        if alert_over(v, now() - 30 * 86400):
            c.execute("DELETE FROM price_alerts WHERE id=?", (r["id"],))
            c.commit()
        elif alert_over(v):
            c.execute("UPDATE price_alerts SET next=? WHERE id=?", (now() + 86400, r["id"]))
            c.commit()
            alerts_home(c, r["user_id"])
        else:
            alert_check(c, r)


def alert_loop():
    while True:
        time.sleep(ALERT_TICK)
        c = None
        try:
            c = db()
            alerts_due(c)
        except Exception as e:
            print("Checking price alerts failed: %s" % type(e).__name__, flush=True)
        finally:
            if c:
                c.close()


def bank_split(access):
    """https://user:pass@host/path -> (url without credentials, Basic auth header)."""
    u = urllib.parse.urlsplit(access)
    if not bank_host_ok(u) or not u.username or u.password is None:
        raise ValueError("not a SimpleFIN access URL")
    host = u.hostname + (":%d" % u.port if u.port else "")
    plain = urllib.parse.urlunsplit((u.scheme, host, u.path.rstrip("/"), "", ""))
    cred = base64.b64encode(("%s:%s" % (urllib.parse.unquote(u.username), urllib.parse.unquote(u.password))).encode()).decode()
    return plain, "Basic " + cred


def bank_claim(token):
    """A setup token (base64 of a claim URL) or an access URL pasted directly -> access URL."""
    token = re.sub(r"\s+", "", token or "")
    if token.lower().startswith("https://") and "@" in token:
        bank_split(token)
        return token
    try:
        claim = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_" if ("-" in token or "_" in token) else None).decode()
    except Exception:
        raise HTTPError(400, "That doesn't look like a SimpleFIN setup token. Copy the whole token from the SimpleFIN Bridge.")
    u = urllib.parse.urlsplit(claim)
    if not bank_host_ok(u):
        raise HTTPError(400, "That token doesn't point to SimpleFIN, so PageVault won't use it.")
    req = urllib.request.Request(claim, data=b"", method="POST", headers={"User-Agent": "PageVault/%s" % VERSION, "Content-Length": "0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            access = r.read(4096).decode().strip()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise HTTPError(400, "SimpleFIN says this setup token was already used or has expired. Make a new one in the SimpleFIN Bridge.")
        raise HTTPError(502, "SimpleFIN answered with an error (HTTP %d). Try again in a minute." % e.code)
    except Exception:
        raise HTTPError(502, "Couldn't reach SimpleFIN from the PageVault server. Check that it can reach the internet.")
    try:
        bank_split(access)
    except ValueError:
        raise HTTPError(502, "SimpleFIN sent back something unexpected. Make a new setup token and try again.")
    return access


def bank_accounts(access, start, end=None, pending=False):
    plain, auth = bank_split(access)
    q = {"start-date": str(int(start))}
    if end:
        q["end-date"] = str(int(end))
    if pending:
        q["pending"] = "1"
    req = urllib.request.Request(plain + "/accounts?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": auth, "Accept": "application/json", "User-Agent": "PageVault/%s" % VERSION})
    try:
        with urllib.request.urlopen(req, timeout=BANK_TIMEOUT) as r:
            raw = r.read(BANK_MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise HTTPError(409, "SimpleFIN no longer accepts this connection (it was removed or expired). Connect again with a new setup token.")
        if e.code == 402:
            raise HTTPError(402, "Your SimpleFIN subscription needs attention. Check your account at the SimpleFIN Bridge.")
        raise HTTPError(502, "SimpleFIN answered with an error (HTTP %d). Try again later." % e.code)
    except Exception:
        raise HTTPError(502, "Couldn't reach SimpleFIN from the PageVault server. Check that it can reach the internet.")
    if len(raw) > BANK_MAX_BYTES:
        raise HTTPError(502, "SimpleFIN sent more than PageVault will pass along. Pick a shorter date range.")
    try:
        d = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise HTTPError(502, "SimpleFIN sent back something other than JSON.")
    accts = []
    for a in d.get("accounts") or []:
        if not isinstance(a, dict):
            continue
        org = a.get("org") or {}
        txs = []
        for t in a.get("transactions") or []:
            if isinstance(t, dict):
                txs.append({k: t.get(k) for k in ("id", "posted", "amount", "description", "payee", "memo", "pending", "transacted_at") if k in t})
        accts.append({"id": a.get("id"), "name": a.get("name"), "org": org.get("name") or org.get("domain") or "",
                      "currency": a.get("currency"), "balance": a.get("balance"),
                      "available": a.get("available-balance"), "balanceDate": a.get("balance-date"), "transactions": txs})
    errs = [str(e)[:300] for e in (d.get("errors") or [])][:20]
    return {"accounts": accts, "errors": errs}


# --------------------------------------------------------------------------- handler
class Handler(BaseHTTPRequestHandler):
    server_version = "PageVault/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        sys.stdout.write("%s %s\n" % (self.address_string(), fmt % args))

    # ---- verbs
    def do_GET(self): self.dispatch("GET")
    def do_HEAD(self): self.dispatch("HEAD")
    def do_POST(self): self.dispatch("POST")
    def do_PUT(self): self.dispatch("PUT")
    def do_PATCH(self): self.dispatch("PATCH")
    def do_DELETE(self): self.dispatch("DELETE")
    def do_OPTIONS(self): self.dispatch("OPTIONS")

    def dispatch(self, method):
        self.extra_headers = {}
        self.conn = None
        self.form_rid = None
        try:
            u = urllib.parse.urlsplit(self.path)
            self.query = u.query
            self.qs = urllib.parse.parse_qs(u.query)
            self.conn = db()
            self.route(method, u.path)
        except HTTPError as e:
            self.send_json({"error": e.msg}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            traceback.print_exc()
            full = (isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT)) or \
                   (isinstance(e, sqlite3.OperationalError) and "full" in str(e).lower())
            if full:
                # nothing was saved; what's already stored is untouched (the database rolls back)
                try:
                    if self.conn:
                        self.conn.rollback()
                    self.send_json({"error": "The server is out of storage space, so this wasn't saved. "
                                             "Ask the PageVault admin to free up space on the NAS."}, 507)
                except Exception:
                    pass
                return
            try:
                self.send_json({"error": "Internal server error"}, 500)
            except Exception:
                pass
        finally:
            if self.conn:
                self.conn.close()

    # ---- responses
    def respond(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in {**self.extra_headers, **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, code=200, headers=None):
        rid = getattr(self, "form_rid", None)
        if rid:  # request came from the form fallback: hand the answer to the app with postMessage
            page = ('<!doctype html><meta charset="utf-8"><script>parent.postMessage({pvForm:%s,status:%d,body:%s},"*")</script>'
                    % (json.dumps(rid), code, json.dumps(obj).replace("<", "\\u003c"))).encode()
            return self.respond(200, page, "text/html; charset=utf-8",
                                {"Content-Security-Policy": "sandbox allow-scripts", "Cache-Control": "no-store"})
        self.respond(code, json.dumps(obj).encode(), "application/json", headers)

    def form_mode(self):
        """Set up the form fallback (used when a browser blocks fetch(), e.g. Brave on iPhone)."""
        self.form_rid = None
        if self.q("via") == "form" and re.fullmatch(r"[A-Za-z0-9_]{1,48}", self.q("rid") or ""):
            self.form_rid = self.q("rid")
        return self.form_rid

    def redirect(self, location, code=302):
        self.respond(code, b"", headers={"Location": location, "Cache-Control": "no-store"})

    def not_found(self):
        self.respond(404, b"Not found", headers={"Cache-Control": "no-store"})

    def send_static(self, rel):
        path = os.path.realpath(os.path.join(STATIC_DIR, rel))
        if not path.startswith(STATIC_DIR + os.sep) or not os.path.isfile(path):
            return self.not_found()
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(path, "rb") as f:
            body = f.read()
        if APP_NAME != "PageVault" and rel.endswith((".html", ".js", ".webmanifest")):
            body = body.replace(b"PageVault", APP_NAME.encode())
        self.respond(200, body, ctype, {"Cache-Control": "no-cache", "Content-Security-Policy": APP_CSP,
                                        "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin"})

    # ---- request input
    def body_length(self, limit):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HTTPError(400, "Bad Content-Length")
        if n > limit:
            raise HTTPError(413, "Too large (limit %d MB)" % (limit // 1048576))
        return n

    def read_body(self, limit=1 << 20):
        n = self.body_length(limit)
        return self.rfile.read(n) if n else b""

    def read_json(self, limit=1 << 20):
        raw = self.read_body(limit)
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            raise HTTPError(400, "Invalid JSON")

    def body_to_tempfile(self, limit):
        n = self.body_length(limit)
        if not n:
            raise HTTPError(400, "Empty upload")
        fd, path = tempfile.mkstemp(dir=TMP_DIR)
        with os.fdopen(fd, "wb") as f:
            left = n
            while left:
                chunk = self.rfile.read(min(left, 1 << 16))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        return path, n

    def q(self, k):
        return (self.qs.get(k) or [""])[0]

    # ---- auth
    def current_user(self):
        raw = self.headers.get("Cookie") or ""
        tok = None
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                tok = v
        if not tok:
            return None
        h = hashlib.sha256(tok.encode()).hexdigest()
        return self.conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?",
            (h, now())).fetchone()

    def start_session(self, uid):
        tok = secrets.token_urlsafe(32)
        self.conn.execute("DELETE FROM sessions WHERE expires<?", (now(),))
        self.conn.execute("INSERT INTO sessions(token,user_id,expires) VALUES(?,?,?)",
                          (hashlib.sha256(tok.encode()).hexdigest(), uid, now() + SESSION_DAYS * 86400))
        self.conn.commit()
        cookie = "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (COOKIE, tok, SESSION_DAYS * 86400)
        if COOKIE_SECURE:
            cookie += "; Secure"
        self.extra_headers["Set-Cookie"] = cookie

    # ---- routing
    def route(self, method, path):
        if path == "/healthz":
            return self.respond(200, b"ok")
        if path.startswith("/v/"):
            return self.route_view(method, path)
        if path.startswith("/a/"):
            return self.route_public(method, path)
        if path.startswith("/api/"):
            return self.route_api(method, path)
        if method not in ("GET", "HEAD"):
            raise HTTPError(405, "Method not allowed")
        if path == "/sdk.js":
            return self.send_static("sdk.js")
        if path.startswith("/static/"):
            return self.send_static(path[len("/static/"):])
        m = re.fullmatch(r"/icon/(\d+)", path)
        if m:
            return self.serve_icon(int(m.group(1)))
        if path == "/favicon.ico":
            return self.send_static("favicon.svg")
        if path in ("/login", "/login/"):
            return self.send_static("login.html")
        if path == "/":
            if not self.current_user():
                return self.redirect("/login")
            return self.send_static("app.html")
        return self.not_found()

    # ---- page viewing
    PAGE_SELECT = "SELECT p.*, u.username AS owner FROM pages p LEFT JOIN users u ON u.id=p.owner_id "

    def page_by_slug(self, slug):
        return self.conn.execute(self.PAGE_SELECT + "WHERE p.slug=?", (slug,)).fetchone()

    def page_by_id(self, pid):
        return self.conn.execute(self.PAGE_SELECT + "WHERE p.id=?", (pid,)).fetchone()

    def serve_icon(self, pid):
        page = self.page_by_id(pid)
        if not page or not page["icon"] or not can_view(self.conn, self.current_user(), page):
            return self.not_found()
        ext = page["icon"].split(".")[0]
        try:
            with open(os.path.join(ICON_DIR, "%d.%s" % (pid, ext)), "rb") as f:
                body = f.read()
        except FileNotFoundError:
            return self.not_found()
        self.respond(200, body, ICON_TYPES.get(ext, "application/octet-stream"), {
            "Cache-Control": "private, max-age=31536000, immutable",  # URL changes when the image does
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        })

    def route_public(self, method, path):
        if method not in ("GET", "HEAD"):
            raise HTTPError(405, "Method not allowed")
        m = re.fullmatch(r"/a/([^/]+)(/.*)?", path)
        if not m:
            return self.not_found()
        slug, rest = m.groups()
        page = self.page_by_slug(slug)
        if not page:
            return self.not_found()
        qs = ("?" + self.query) if self.query else ""
        if rest is None:
            return self.redirect(path + "/" + qs, 301)
        rel = rest[1:]
        viewer = self.current_user()
        if viewer and viewer["must_change"]:
            return self.redirect("/")
        if viewer and can_view(self.conn, viewer, page):
            if rel == "" and self.q("pv") != "1":   # opening the app (not one of its files): count it for the launcher's sort
                self.conn.execute("INSERT INTO app_usage(user_id,page_id,opens,last) VALUES(?,?,1,?) "
                                  "ON CONFLICT(user_id,page_id) DO UPDATE SET opens=opens+1, last=excluded.last",
                                  (viewer["id"], page["id"], now()))
                self.conn.commit()
            tok = make_view_token(viewer["id"], page["id"])
            return self.redirect("/v/%s/%s%s" % (tok, rel, qs))
        if page["visibility"] == "public":
            return self.serve_page_file(page, rel, None, None)
        if not viewer:
            return self.redirect("/login?next=" + urllib.parse.quote(path + qs))
        return self.not_found()

    def route_view(self, method, path):
        m = re.fullmatch(r"/v/([^/]+)(/.*)?", path)
        if not m:
            return self.not_found()
        token, rest = m.groups()
        tok = parse_view_token(token)
        if rest is None:
            return self.redirect(path + "/")
        rel = rest[1:]
        if rel == "__store__" or rel.startswith("__store__/"):
            self.form_mode()
            return self.route_store(method, tok, rel[len("__store__"):].lstrip("/"))
        if rel.startswith("__icon__/") and method in ("GET", "HEAD") and tok and not tok[2]:
            other = self.page_by_id(int(rel[9:])) if rel[9:].isdigit() else None
            viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (tok[0],)).fetchone()
            if not other or not other["icon"] or not viewer or not can_view(self.conn, viewer, other):
                return self.not_found()
            ext = other["icon"].split(".")[0]
            try:
                with open(os.path.join(ICON_DIR, "%d.%s" % (other["id"], ext)), "rb") as f:
                    body = f.read()
            except FileNotFoundError:
                return self.not_found()
            return self.respond(200, body, ICON_TYPES.get(ext, "application/octet-stream"), {
                "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})
        if rel == "__relay__":
            self.form_mode()
            return self.route_relay(method, tok)
        if rel == "__space__":
            self.form_mode()
            return self.route_space(method, tok)
        if rel == "__bank__":
            self.form_mode()
            return self.route_bank(method, tok)
        if rel == "__prices__":
            self.form_mode()
            return self.route_prices(method, tok)
        if rel == "__link__":
            self.form_mode()
            return self.route_link(method, tok)
        if rel == "__agent__":
            self.form_mode()
            return self.route_agent(method, tok)
        if rel == "__source__" and method in ("GET", "HEAD"):
            # the app's own file, exactly as stored (without PageVault's additions), for "Download this app"
            if not tok:
                raise HTTPError(401, "Expired")
            page = self.page_by_id(tok[1])
            if not page:
                return self.not_found()
            if tok[2]:
                # An app left open past its link's 24 hours still asks for its own file (the same page that's
                # already open). Allow a genuine expired link for up to 30 days, if that person can still open the app.
                viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (tok[0],)).fetchone()
                if not viewer or viewer["must_change"] or not can_view(self.conn, viewer, page) \
                        or token_expiry(token) < now() - 30 * 86400:
                    raise HTTPError(401, "Expired")
            path = os.path.join(page_dir(page["id"]), page["entry"])
            if page["files"] != 1 or not os.path.isfile(path):   # only single-file apps
                return self.not_found()
            with open(path, "rb") as f:
                body = f.read()
            name = os.path.basename(page["source_path"] or "") or page["slug"] + ".html"
            return self.respond(200, body, "application/octet-stream", {
                "Content-Disposition": "attachment; filename*=UTF-8''%s" % urllib.parse.quote(name),
                "Cache-Control": "no-store", "Access-Control-Allow-Origin": "*"})   # the app fetches it to put in its "app + data" zip
        if rel == "__nav__" and method in ("POST", "OPTIONS"):
            self.extra_headers.update({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
                                       "Access-Control-Allow-Headers": "Content-Type", "Cache-Control": "no-store"})
            if method == "OPTIONS":
                return self.respond(204)
            if not tok or tok[2]:
                raise HTTPError(401, "Expired")
            d = self.read_json(limit=4096)
            if isinstance(d.get("pv_body"), str):
                try:
                    d = json.loads(d["pv_body"])
                except ValueError:
                    d = {}
            cur = get_prefs(self.conn, tok[0])
            cur["nav"] = d
            p = clean_prefs(cur)
            self.conn.execute("INSERT INTO user_prefs(user_id, v) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET v=excluded.v",
                              (tok[0], json.dumps(p)))
            self.conn.commit()
            return self.send_json({"ok": True})
        if rel == "__files__" or rel.startswith("__files__/"):
            if self.form_mode() and method == "POST" and self.q("_method") == "DELETE":
                method = "DELETE"
            return self.route_files(method, tok, rel[len("__files__"):].lstrip("/"))
        if method not in ("GET", "HEAD"):
            raise HTTPError(405, "Method not allowed")
        if not tok:
            return self.not_found()
        uid, pid, expired = tok
        page = self.page_by_id(pid)
        if not page:
            return self.not_found()
        if expired:  # bounce through /a/ to get a fresh link
            qs = ("?" + self.query) if self.query else ""
            return self.redirect("/a/%s/%s%s" % (page["slug"], rel, qs))
        viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not viewer or not can_view(self.conn, viewer, page):
            return self.not_found()
        self.serve_page_file(page, rel, token, viewer)

    def serve_page_file(self, page, rel, token, viewer):
        base = os.path.realpath(page_dir(page["id"]))
        rel = urllib.parse.unquote(rel)
        if rel == "" and page["entry"] != "index.html":
            return self.redirect(urllib.parse.quote(page["entry"]) + ("?" + self.query if self.query else ""))
        path = os.path.realpath(os.path.join(base, rel))
        if path != base and not path.startswith(base + os.sep):
            return self.not_found()
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.isfile(path):
            return self.not_found()
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            body = f.read()
        if ctype == "text/html":
            data, vers = {}, {}
            if token:
                rows = self.conn.execute("SELECT k, v, ver FROM kv WHERE user_id=? AND page_id=?",
                                         (viewer["id"], page["id"])).fetchall()
                data = {r["k"]: r["v"] for r in rows}
                vers = {r["k"]: r["ver"] for r in rows}
            cfg = {"persist": bool(token),
                   "store": "/v/%s/__store__" % token if token else None,
                   "files": "/v/%s/__files__" % token if token else None,
                   "relay": "/v/%s/__relay__" % token if token else None,
                   "space": "/v/%s/__space__" % token if token else None,
                   "bank": "/v/%s/__bank__" % token if token else None,
                   "prices": "/v/%s/__prices__" % token if token else None,
                   "link": "/v/%s/__link__" % token if token else None,
                   "source": "/v/%s/__source__" % token if token and page["files"] == 1 else None,
                   "user": viewer["username"] if viewer else None,
                   "page": page["slug"],
                   "home": "/a/%s/" % page["slug"]}
            if token and self.q("keep") in ("dark", "light"):     # shown inside The Keep's own menu, in its colors
                cfg["embed"] = self.q("keep")
                if self.agent_link(viewer["id"])[0]:
                    cfg["agent"] = "/v/%s/__agent__" % token
            elif token and viewer:
                cfg["nav"] = {"home": "/", "apps": nav_apps(self.conn, viewer, page, token),
                              "pos": get_prefs(self.conn, viewer["id"]).get("nav"), "save": "/v/%s/__nav__" % token}
            body = inject_sdk(body, cfg, data, vers)
        if ctype.startswith("text/") or ctype.endswith("javascript") or ctype.endswith("json"):
            ctype += "; charset=utf-8"
        self.respond(200, body, ctype, {
            "Content-Security-Policy": PAGE_CSP,
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store" if ctype.startswith("text/html") else "no-cache",
        })

    # ---- per-user files (attachments) saved by an app, e.g. receipts
    def route_files(self, method, tok, fid):
        self.extra_headers.update({
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-Filename",
            "Access-Control-Max-Age": "86400",
        })
        if method == "OPTIONS":
            return self.respond(204)
        if not tok:
            raise HTTPError(401, "invalid")
        uid, pid, expired = tok
        if expired:
            raise HTTPError(401, "expired")
        page = self.page_by_id(pid)
        viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not page or not viewer or viewer["must_change"] or not can_view(self.conn, viewer, page):
            raise HTTPError(403, "forbidden")
        c = self.conn
        if fid and not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", fid):
            raise HTTPError(404, "not found")
        if method == "POST" and not fid and (self.headers.get("Content-Type") or "").startswith("multipart/form-data"):
            _, files = parse_multipart(self.headers.get("Content-Type"), self.read_body(MAX_FILE + 65536))
            if "file" not in files or not files["file"][2]:
                raise HTTPError(400, "empty file")
            name, ctype, data = files["file"]
            if len(data) > MAX_FILE:
                raise HTTPError(413, "file too large")
            if usage(c, uid) + len(data) > STORE_QUOTA:
                raise HTTPError(413, "storage quota exceeded")
            fid = secrets.token_urlsafe(12)
            name = (self.q("name") or name or "file")[:200]
            ctype = (ctype or "application/octet-stream").lower()[:100]
            dest = file_path(uid, pid, fid)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
            c.execute("INSERT INTO page_files(id,user_id,page_id,name,type,size,created) VALUES(?,?,?,?,?,?,?)",
                      (fid, uid, pid, name, ctype, len(data), now()))
            c.commit()
            return self.send_json({"id": fid, "name": name, "type": ctype, "size": len(data)})
        if method == "POST" and not fid:
            n = self.body_length(MAX_FILE)
            if not n:
                raise HTTPError(400, "empty file")
            if usage(c, uid) + n > STORE_QUOTA:
                raise HTTPError(413, "storage quota exceeded")
            fid = secrets.token_urlsafe(12)
            name = urllib.parse.unquote(self.headers.get("X-Filename") or "file")[:200]
            ctype = (self.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip().lower()[:100]
            dest = file_path(uid, pid, fid)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest + ".part", "wb") as f:
                left = n
                while left:
                    chunk = self.rfile.read(min(left, 1 << 16))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                os.unlink(dest + ".part")
                raise HTTPError(400, "upload interrupted")
            os.rename(dest + ".part", dest)
            c.execute("INSERT INTO page_files(id,user_id,page_id,name,type,size,created) VALUES(?,?,?,?,?,?,?)",
                      (fid, uid, pid, name, ctype, n, now()))
            c.commit()
            return self.send_json({"id": fid, "name": name, "type": ctype, "size": n})
        row = c.execute("SELECT * FROM page_files WHERE id=? AND user_id=? AND page_id=?", (fid, uid, pid)).fetchone()
        if not row:
            raise HTTPError(404, "not found")
        if method == "DELETE":
            c.execute("DELETE FROM page_files WHERE id=?", (fid,))
            c.commit()
            try:
                os.unlink(file_path(uid, pid, fid))
            except FileNotFoundError:
                pass
            return self.send_json({"ok": True})
        if method not in ("GET", "HEAD"):
            raise HTTPError(405, "Method not allowed")
        path = file_path(uid, pid, fid)
        try:
            size = os.path.getsize(path)
        except FileNotFoundError:
            raise HTTPError(404, "not found")
        ctype = row["type"] if row["type"] in SAFE_INLINE else "application/octet-stream"
        disp = "inline" if ctype in SAFE_INLINE else "attachment"
        headers = {"Content-Disposition": "%s; filename*=UTF-8''%s" % (disp, urllib.parse.quote(row["name"])),
                   "Cache-Control": "private, max-age=86400", "Referrer-Policy": "no-referrer"}
        if ctype != "application/pdf":  # PDFs need the browser's viewer; everything else is sandboxed
            headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox"
        # sent a piece at a time, so big attachments don't have to fit in memory
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in {**self.extra_headers, **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            with open(path, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 16)

    # ---- per-user page storage (called by sdk.js from inside the sandboxed page)
    def route_relay(self, method, tok):
        self.extra_headers.update({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
                                   "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "86400",
                                   "Cache-Control": "no-store"})
        if method == "OPTIONS":
            return self.respond(204)
        if method != "POST":
            raise HTTPError(405, "Method not allowed")
        if not tok or tok[2]:
            raise HTTPError(401, "expired")
        uid, pid, _ = tok
        page = self.page_by_id(pid)
        viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not page or not viewer or viewer["must_change"] or not can_view(self.conn, viewer, page):
            raise HTTPError(403, "forbidden")
        if (self.headers.get("Content-Type") or "").startswith("multipart/form-data"):
            fields, _ = parse_multipart(self.headers.get("Content-Type"), self.read_body(65536))
            raw = fields.get("pv_body") or "{}"
        else:
            raw = self.read_body(65536).decode("utf-8", "replace") or "{}"
        try:
            d = json.loads(raw)
        except ValueError:
            d = {}
        url = relay_check_url(str(d.get("url") or "")) if isinstance(d, dict) else None
        if not url:
            return self.send_json({"error": "PageVault can't pass requests along to that address."}, 400)
        auth = d.get("auth") if isinstance(d.get("auth"), str) else None
        if auth is not None:
            if urllib.parse.urlsplit(url).hostname not in RELAY_AUTH_HOSTS or not re.fullmatch(r"[A-Za-z0-9_\-]{8,128}", auth):
                return self.send_json({"error": "PageVault can't send a key to that address."}, 400)
        if not relay_allowed(uid):
            return self.send_json({"error": "Too many requests at once. Wait a minute and try again."}, 429)
        code, body = relay_fetch(url, auth) if auth else relay_fetch(url)
        return self.send_json(body, code)

    # ---- shared spaces and bank sync: JSON messages, like the relay
    def app_message(self, method, tok, limit=65536):
        """Common start for an app's POSTed JSON message: CORS, sign-in and access checks. -> (viewer, page, message)"""
        self.extra_headers.update({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
                                   "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "86400",
                                   "Cache-Control": "no-store"})
        if method == "OPTIONS":
            self.respond(204)
            return None
        if method != "POST":
            raise HTTPError(405, "Method not allowed")
        if not tok or tok[2]:
            raise HTTPError(401, "expired")
        uid, pid, _ = tok
        page = self.page_by_id(pid)
        viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not page or not viewer or viewer["must_change"] or not can_view(self.conn, viewer, page):
            raise HTTPError(403, "forbidden")
        if (self.headers.get("Content-Type") or "").startswith("multipart/form-data"):
            fields, _ = parse_multipart(self.headers.get("Content-Type"), self.read_body(limit))
            raw = fields.get("pv_body") or "{}"
        else:
            raw = self.read_body(limit).decode("utf-8", "replace") or "{}"
        try:
            d = json.loads(raw)
        except ValueError:
            raise HTTPError(400, "Invalid JSON")
        if not isinstance(d, dict):
            raise HTTPError(400, "Invalid message")
        return viewer, page, d

    def route_agent(self, method, tok):
        """A section's own question for Hermes. The section's name decides which agent gets it, not the section itself."""
        got = self.app_message(method, tok, AGENT_PHOTO_MAX + (1 << 20))
        if not got:
            return
        viewer, page, d = got
        try:
            if d.get("a") == "get":
                return self.send_json(agent_job(viewer["id"], d.get("id")))
            return self.send_json(self.agent_ask(viewer, [agent_kind(page["title"])], d.get("messages")))
        except HTTPError as e:
            return self.send_json({"error": e.msg if hasattr(e, "msg") else str(e)}, getattr(e, "code", 400))

    def route_link(self, method, tok):
        """Links: small named values one person's apps share with each other (for example A Better Language
        Tracker publishing a study plan that another app reads). Only that person's own apps can
        read or change them; other people never see them."""
        got = self.app_message(method, tok, LINK_MAX + 4096)
        if not got:
            return
        viewer, page, d = got
        c, uid, a = self.conn, viewer["id"], d.get("a")
        name = str(d.get("name") or "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", name):
            return self.send_json({"error": "A link name is 1–64 lowercase letters, digits, dots, dashes or underscores."}, 400)
        if a == "get" and name == UPKEEP_DONE:
            done, updated = upkeep_done(c, uid)
            if not updated:
                return self.send_json({"value": None})
            return self.send_json({"value": json.dumps({"kind": UPKEEP_DONE, "v": 1, "updated": updated * 1000,
                "done": [{"id": x["id"], "date": x["date"]} for x in done]}), "updated": updated, "from": "Home"})
        if a == "get":
            r = c.execute("SELECT l.v, l.updated, p.title FROM user_links l LEFT JOIN pages p ON p.id=l.from_page "
                          "WHERE l.user_id=? AND l.name=?", (uid, name)).fetchone()
            if not r:
                return self.send_json({"value": None})
            return self.send_json({"value": r["v"], "updated": r["updated"], "from": r["title"]})
        if a == "put":
            v = d.get("value")
            if not isinstance(v, str):
                return self.send_json({"error": "A link's value must be text (use JSON.stringify for objects)."}, 400)
            if len(v.encode("utf-8")) > LINK_MAX:
                return self.send_json({"error": "That's too big to share between apps (the limit is 1 MB)."}, 413)
            t = now()
            c.execute("INSERT INTO user_links(user_id, name, v, updated, from_page) VALUES(?,?,?,?,?) "
                      "ON CONFLICT(user_id, name) DO UPDATE SET v=excluded.v, updated=excluded.updated, from_page=excluded.from_page",
                      (uid, name, v, t, page["id"]))
            c.commit()
            return self.send_json({"ok": True, "updated": t})
        if a == "remove":
            c.execute("DELETE FROM user_links WHERE user_id=? AND name=?", (uid, name))
            c.commit()
            return self.send_json({"ok": True})
        return self.send_json({"error": "Unknown action"}, 400)

    def route_space(self, method, tok):
        got = self.app_message(method, tok, max(MAX_VALUE * 4, 32 << 20) if MAX_VALUE else 64 << 20)
        if not got:
            return
        viewer, page, d = got
        c, uid, pid, a = self.conn, viewer["id"], page["id"], d.get("a")
        try:
            sid = int(d.get("id") or 0)
        except (TypeError, ValueError):
            sid = 0
        err = lambda msg, code=400: self.send_json({"error": msg}, code)
        if a == "list":
            return self.send_json({"spaces": space_list(c, uid, pid), "me": viewer["username"]})
        if a == "create":
            name = str(d.get("name") or "").strip()[:SPACE_NAME_MAX] or "Shared"
            n = c.execute("SELECT COUNT(*) FROM space_members m JOIN spaces s ON s.id=m.space_id "
                          "WHERE m.user_id=? AND s.page_id=?", (uid, pid)).fetchone()[0]
            if n >= SPACE_MAX_PER_USER:
                return err("You're already in %d shared spaces for this app. Leave one first." % n)
            cur = c.execute("INSERT INTO spaces(page_id, name, owner_id, created, seq) VALUES(?,?,?,?,0)", (pid, name, uid, now()))
            c.execute("INSERT INTO space_members(space_id, user_id, status, invited_by, since) VALUES(?,?, 'member', NULL, ?)",
                      (cur.lastrowid, uid, now()))
            c.commit()
            return self.send_json({"id": cur.lastrowid, "spaces": space_list(c, uid, pid)})
        role = space_role(c, sid, uid, pid)
        if not role:
            return err("That shared space doesn't exist, or you're not in it anymore.", 404)
        if a == "accept":
            c.execute("UPDATE space_members SET status='member', since=? WHERE space_id=? AND user_id=?", (now(), sid, uid))
            c.commit()
            return self.send_json({"spaces": space_list(c, uid, pid)})
        if a == "leave":
            c.execute("DELETE FROM space_members WHERE space_id=? AND user_id=?", (sid, uid))
            space_drop_if_empty(c, sid)
            c.commit()
            return self.send_json({"spaces": space_list(c, uid, pid)})
        if role != "member":
            return err("Accept the invitation first.", 403)
        if a == "invite":
            who = str(d.get("user") or "").strip()
            u = c.execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", (who,)).fetchone() if who else None
            if not u or not can_view(c, u, page):
                return err("No one named “%s” can open this app in PageVault. Check the username, and make sure "
                           "an admin has given them this app." % who[:60])
            if u["id"] == uid:
                return err("That's you. Invite the other person by their PageVault username.")
            c.execute("INSERT OR IGNORE INTO space_members(space_id, user_id, status, invited_by, since) VALUES(?,?, 'invited', ?, ?)",
                      (sid, u["id"], uid, now()))
            c.commit()
            return self.send_json({"spaces": space_list(c, uid, pid)})
        if a == "remove":
            who = str(d.get("user") or "")
            s = c.execute("SELECT owner_id FROM spaces WHERE id=?", (sid,)).fetchone()
            u = c.execute("SELECT id FROM users WHERE username=? COLLATE NOCASE", (who,)).fetchone()
            if not u:
                return err("No one by that name is in this space.")
            target = c.execute("SELECT status FROM space_members WHERE space_id=? AND user_id=?", (sid, u["id"])).fetchone()
            if not target:
                return err("No one by that name is in this space.")
            if target["status"] == "member" and s["owner_id"] != uid:
                return err("Only the person who set up this space can remove someone. They can leave on their own.", 403)
            c.execute("DELETE FROM space_members WHERE space_id=? AND user_id=?", (sid, u["id"]))
            c.commit()
            return self.send_json({"spaces": space_list(c, uid, pid)})
        if a == "rename":
            name = str(d.get("name") or "").strip()[:SPACE_NAME_MAX]
            if name:
                c.execute("UPDATE spaces SET name=? WHERE id=?", (name, sid))
                c.commit()
            return self.send_json({"spaces": space_list(c, uid, pid)})
        if a == "get":
            try:
                since = max(0, int(d.get("since") or 0))
            except (TypeError, ValueError):
                since = 0
            seq = c.execute("SELECT seq FROM spaces WHERE id=?", (sid,)).fetchone()["seq"]
            if since > seq:
                since = 0   # the space was rebuilt; send everything
            items = {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM space_kv WHERE space_id=? AND ver>?", (sid, since))}
            gone = [r["k"] for r in c.execute("SELECT k FROM space_gone WHERE space_id=? AND ver>?", (sid, since))] if since else []
            return self.send_json({"items": items, "gone": gone, "ver": seq, "full": not since})
        if a == "put":
            sets, removes = d.get("set") or {}, d.get("remove") or []
            if not isinstance(sets, dict) or not isinstance(removes, list):
                return err("Invalid change")
            c.execute("BEGIN IMMEDIATE")
            seq = c.execute("SELECT seq FROM spaces WHERE id=?", (sid,)).fetchone()["seq"]
            for k, v in sets.items():
                k, v = str(k)[:512], v if isinstance(v, str) else json.dumps(v)
                if MAX_VALUE and len(v) > MAX_VALUE:
                    c.rollback()
                    return err("A saved value is too large.", 413)
                seq += 1
                c.execute("INSERT INTO space_kv(space_id,k,v,updated,ver,by_user) VALUES(?,?,?,?,?,?) "
                          "ON CONFLICT(space_id,k) DO UPDATE SET v=excluded.v, updated=excluded.updated, ver=excluded.ver, "
                          "by_user=excluded.by_user", (sid, k, v, now(), seq, uid))
                c.execute("DELETE FROM space_gone WHERE space_id=? AND k=?", (sid, k))
            for k in removes:
                k = str(k)[:512]
                if c.execute("DELETE FROM space_kv WHERE space_id=? AND k=?", (sid, k)).rowcount:
                    seq += 1
                    c.execute("INSERT INTO space_gone(space_id,k,ver) VALUES(?,?,?) ON CONFLICT(space_id,k) DO UPDATE SET ver=excluded.ver",
                              (sid, k, seq))
            c.execute("UPDATE spaces SET seq=? WHERE id=?", (seq, sid))
            c.commit()
            return self.send_json({"ok": True, "ver": seq})
        return err("Unknown request")

    def route_prices(self, method, tok):
        got = self.app_message(method, tok)
        if not got:
            return
        viewer, page, d = got
        c, uid, a = self.conn, viewer["id"], d.get("a")
        src = PRICE_SOURCES["serpapi"]
        if a == "connect":
            key = str(d.get("key") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9]{20,128}", key):
                raise HTTPError(400, "That doesn't look like a SerpApi key. Copy the whole key from your SerpApi account page.")
            acc = src["account"](key)          # refuses a wrong key, and asking uses no search
            c.execute("INSERT INTO price_links(user_id, enc, created) VALUES(?,?,?) "
                      "ON CONFLICT(user_id) DO UPDATE SET enc=excluded.enc, created=excluded.created", (uid, seal(key), now()))
            c.commit()
            return self.send_json({"connected": True, "source": src["name"], **acc})
        if a == "disconnect":
            c.execute("DELETE FROM price_links WHERE user_id=?", (uid,))
            c.execute("DELETE FROM price_cache WHERE user_id=?", (uid,))
            c.commit()
            return self.send_json({"connected": False})
        if a == "award-status":
            return self.send_json(award_view(c, uid))
        if a == "award-connect":
            key = str(d.get("key") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{12,200}", key):
                raise HTTPError(400, "That doesn't look like a seats.aero key. Copy the whole key from the API tab of your seats.aero settings.")
            soon = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
            left = seats_get(key, {"origin_airport": "JFK", "destination_airport": "LHR", "start_date": soon, "end_date": soon, "take": "10"})[1]     # refuses a wrong key
            c.execute("INSERT INTO award_links(user_id, enc, created, calls, calls_at) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                      "enc=excluded.enc, created=excluded.created, calls=excluded.calls, calls_at=excluded.calls_at", (uid, seal(key), now(), left, now()))
            c.commit()
            return self.send_json(award_view(c, uid))
        if a == "award-disconnect":
            c.execute("DELETE FROM award_links WHERE user_id=?", (uid,))
            c.execute("DELETE FROM price_cache WHERE user_id=? AND k LIKE 'awards%'", (uid,))
            c.commit()
            return self.send_json(award_view(c, uid))
        if a == "awards":
            at, saved, rows = award_ask(c, uid, award_question(d))
            return self.send_json({"at": at, "saved": saved, "source": "seats.aero", "rows": rows, **award_view(c, uid)})
        if a == "alerts":
            return self.send_json(alerts_view(c, uid))
        if a in ("alert-save", "alert-remove", "alert-seen", "alert-check"):
            aid = str(d.get("id") or "")
            row = c.execute("SELECT * FROM price_alerts WHERE id=? AND user_id=?", (aid, uid)).fetchone()
            if aid and not row:
                raise HTTPError(404, "That alert isn't there any more.")
            if a == "alert-save":
                v = alert_clean(d)
                saved_key(c, uid, *(("price_links", "SerpApi") if v["kind"] == "cash" else ("award_links", "seats.aero")))
                if not row and c.execute("SELECT COUNT(*) FROM price_alerts WHERE user_id=?", (uid,)).fetchone()[0] >= ALERTS_MAX:
                    raise HTTPError(400, "You have %d alerts, which is the most. Remove one first." % ALERTS_MAX)
                aid = aid or secrets.token_hex(8)
                c.execute("INSERT INTO price_alerts(id, user_id, page_id, v, st, next) VALUES(?,?,?,?,'{}',?) "
                          "ON CONFLICT(id) DO UPDATE SET v=excluded.v, st='{}', next=excluded.next, page_id=excluded.page_id", (aid, uid, page["id"], json.dumps(v), now()))
            elif not row:
                raise HTTPError(404, "That alert isn't there any more.")
            elif a == "alert-remove":
                c.execute("DELETE FROM price_alerts WHERE id=?", (aid,))
            elif a == "alert-seen":
                st = json.loads(row["st"])
                if st.get("hit"):
                    st["hit"]["seen"] = True
                    c.execute("UPDATE price_alerts SET st=? WHERE id=?", (json.dumps(st), aid))
            c.commit()
            if a in ("alert-save", "alert-check") and not alert_over(json.loads((row or {"v": '{"out":"9","off":0}'})["v"]) if a == "alert-check" else v):
                alert_check(c, c.execute("SELECT * FROM price_alerts WHERE id=?", (aid,)).fetchone())
            else:
                alerts_home(c, uid)
            return self.send_json({**alerts_view(c, uid), "id": aid})
        if a not in ("status", "flights", "hotels", "calendar", "explore"):
            raise HTTPError(400, "Unknown request")
        row = c.execute("SELECT enc FROM price_links WHERE user_id=?", (uid,)).fetchone()
        if not row:
            if a == "status":
                return self.send_json({"connected": False})
            raise HTTPError(409, "Add a SerpApi key in Travel's price settings first.")
        try:
            key = unseal(row["enc"])
        except Exception:
            raise HTTPError(409, "The saved SerpApi key can't be read (secret.key changed). Add it again.")
        if a == "status":
            try:
                return self.send_json({"connected": True, "source": src["name"], **src["account"](key)})
            except HTTPError as e:
                return self.send_json({"connected": True, "source": src["name"], "left": None, "limit": None, "renews": "", "error": e.msg})
        kind, q = price_question(d)
        at, saved, rows = price_ask(c, uid, kind, q, lambda: src[kind](key, q))
        return self.send_json({"at": at, "saved": saved, "source": src["name"], "rows": rows})

    def route_bank(self, method, tok):
        got = self.app_message(method, tok)
        if not got:
            return
        viewer, page, d = got
        c, uid, a = self.conn, viewer["id"], d.get("a")
        row = c.execute("SELECT * FROM bank_links WHERE user_id=?", (uid,)).fetchone()
        status = lambda r: {"connected": bool(r), "since": r["created"] if r else None, "last": (r["last"] or None) if r else None,
                            "left": BANK_PER_DAY - len([x for x in json.loads(r["calls"] or "[]") if x > now() - 86400]) if r else BANK_PER_DAY}
        if a == "status":
            return self.send_json(status(row))
        if a == "connect":
            access = bank_claim(str(d.get("token") or ""))
            c.execute("INSERT INTO bank_links(user_id, enc, created, last, calls) VALUES(?,?,?,0,'[]') "
                      "ON CONFLICT(user_id) DO UPDATE SET enc=excluded.enc, created=excluded.created",
                      (uid, seal(access), now()))
            c.execute("DELETE FROM bank_cache WHERE user_id=?", (uid,))
            c.commit()
            return self.send_json(status(c.execute("SELECT * FROM bank_links WHERE user_id=?", (uid,)).fetchone()))
        if a == "disconnect":
            c.execute("DELETE FROM bank_links WHERE user_id=?", (uid,))
            c.execute("DELETE FROM bank_cache WHERE user_id=?", (uid,))
            c.commit()
            return self.send_json(status(None))
        if a == "fetch":
            if not row:
                return self.send_json({"error": "Bank sync isn't connected yet."}, 409)
            calls = [x for x in json.loads(row["calls"] or "[]") if x > now() - 86400]
            if len(calls) >= BANK_PER_DAY:
                return self.send_json({"error": "SimpleFIN allows about %d updates a day, and you've used them. Try again tomorrow." % BANK_PER_DAY}, 429)
            try:
                start = int(d.get("start") or (now() - 30 * 86400))
                end = int(d["end"]) if d.get("end") else None
            except (TypeError, ValueError):
                return self.send_json({"error": "Invalid dates"}, 400)
            start = max(start, now() - 366 * 86400)
            pend = 1 if d.get("pending") else 0
            # the same request answered in the last 10 minutes (the app's connection dropped while SimpleFIN was slow):
            # hand that answer back instead of asking SimpleFIN again
            hit = c.execute("SELECT * FROM bank_cache WHERE user_id=?", (uid,)).fetchone()
            if hit and not end and hit["at"] > now() - BANK_REUSE and hit["start"] <= start and hit["pending"] >= pend:
                out = json.loads(hit["body"]); out["status"] = status(row); out["reused"] = True
                return self.send_json(out)
            try:
                access = unseal(row["enc"])
            except Exception:
                return self.send_json({"error": "PageVault can't read the saved bank key (secret.key changed). Connect again."}, 409)
            calls.append(now())
            c.execute("UPDATE bank_links SET calls=? WHERE user_id=?", (json.dumps(calls), uid))
            c.commit()
            out = bank_accounts(access, start, end, bool(pend))
            if not end:
                c.execute("INSERT INTO bank_cache(user_id, at, start, pending, body) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                          "at=excluded.at, start=excluded.start, pending=excluded.pending, body=excluded.body", (uid, now(), start, pend, json.dumps(out)))
            c.execute("UPDATE bank_links SET last=? WHERE user_id=?", (now(), uid))
            c.commit()
            out["status"] = status(c.execute("SELECT * FROM bank_links WHERE user_id=?", (uid,)).fetchone())
            return self.send_json(out)
        return self.send_json({"error": "Unknown request"}, 400)

    def route_store(self, method, tok, key):
        self.extra_headers.update({
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "86400",
            "Cache-Control": "no-store",
        })
        if method == "OPTIONS":
            return self.respond(204)
        if not tok:
            raise HTTPError(401, "invalid")
        uid, pid, expired = tok
        if expired:
            raise HTTPError(401, "expired")
        page = self.page_by_id(pid)
        viewer = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not page or not viewer or viewer["must_change"] or not can_view(self.conn, viewer, page):
            raise HTTPError(403, "forbidden")
        key = urllib.parse.unquote(key)
        if len(key) > 512:
            raise HTTPError(400, "key too long")
        c, ts = self.conn, now()

        if method in ("GET", "HEAD"):
            if not key:
                rows = c.execute("SELECT k, v FROM kv WHERE user_id=? AND page_id=?", (uid, pid)).fetchall()
                return self.send_json({r["k"]: r["v"] for r in rows})
            r = c.execute("SELECT v FROM kv WHERE user_id=? AND page_id=? AND k=?", (uid, pid, key)).fetchone()
            if not r:
                raise HTTPError(404, "not found")
            return self.respond(200, r["v"].encode(), "text/plain; charset=utf-8")

        if method == "PUT" and key:
            value = self.read_body(MAX_VALUE).decode("utf-8", "replace")
            ops = {"set": {key: value}}
        elif method == "DELETE":
            ops = {"remove": [key]} if key else {"clear": True}
        elif method == "POST" and not key:
            if (self.headers.get("Content-Type") or "").startswith("multipart/form-data"):
                fields, _ = parse_multipart(self.headers.get("Content-Type"), self.read_body(MAX_VALUE * 4))
                try:
                    ops = json.loads(fields.get("pv_body") or "{}")
                except ValueError:
                    raise HTTPError(400, "Invalid JSON")
            else:
                ops = self.read_json(MAX_VALUE * 4)
            if not isinstance(ops, dict):
                raise HTTPError(400, "bad batch")
        else:
            raise HTTPError(405, "Method not allowed")

        # Conflict protection: if the app says which version it last saw ("base"), refuse
        # the write when the server copy has changed since (another tab/device saved first).
        c.execute("BEGIN IMMEDIATE")
        base = ops.get("base")
        if isinstance(base, dict):
            touched = set(map(str, (ops.get("set") or {}).keys())) | set(map(str, ops.get("remove") or []))
            current = {r["k"]: r["ver"] for r in c.execute(
                "SELECT k, ver FROM kv WHERE user_id=? AND page_id=?", (uid, pid))}
            conflicts = [k for k in touched if current.get(k, 0) != int(base.get(k, 0) or 0)]
            if conflicts:
                c.rollback()
                return self.send_json({"error": "conflict", "conflicts": conflicts[:50]}, 409)
        if ops.get("clear"):
            c.execute("DELETE FROM kv WHERE user_id=? AND page_id=?", (uid, pid))
        for k in ops.get("remove") or []:
            c.execute("DELETE FROM kv WHERE user_id=? AND page_id=? AND k=?", (uid, pid, str(k)[:512]))
        new_vers = {}
        for k, v in (ops.get("set") or {}).items():
            k = str(k)[:512]
            v = v if isinstance(v, str) else json.dumps(v)
            if len(v) > MAX_VALUE:
                c.rollback()
                raise HTTPError(413, "value too large")
            old = c.execute("SELECT ver FROM kv WHERE user_id=? AND page_id=? AND k=?", (uid, pid, k)).fetchone()
            ver = next_ver(old[0] if old else 0)
            c.execute("INSERT INTO kv(user_id,page_id,k,v,updated,ver) VALUES(?,?,?,?,?,?) "
                      "ON CONFLICT(user_id,page_id,k) DO UPDATE SET v=excluded.v, updated=excluded.updated, "
                      "ver=excluded.ver", (uid, pid, k, v, ts, ver))
            new_vers[k] = ver
        used = usage(c, uid)
        if used > STORE_QUOTA:
            c.rollback()
            raise HTTPError(413, "storage quota exceeded")
        c.commit()
        self.send_json({"ok": True, "vers": new_vers})

    # ---- dashboard API
    def route_api(self, method, path):
        if method not in ("GET", "HEAD"):
            # CSRF protection: custom header + same-origin check
            if self.headers.get("X-PV") != "1":
                raise HTTPError(403, "Missing X-PV header")
            origin = self.headers.get("Origin")
            if origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"):
                raise HTTPError(403, "Cross-origin request refused")
        c = self.conn

        if path == "/api/me":
            u = self.current_user()
            users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            return self.send_json({
                "user": {"id": u["id"], "username": u["username"], "is_admin": bool(u["is_admin"]),
                         "must_change": bool(u["must_change"])} if u else None,
                "first_run": users == 0,
                "registration_open": users == 0 or get_setting(c, "registration_open", "0") == "1",
                "token_alert": token_alert(c) if u and u["is_admin"] and not u["must_change"] else None,
                "version": VERSION,
            })

        if path == "/api/hermes/sync" and method == "POST":   # from the script, with its own key instead of a sign-in
            return self.api_hermes_sync()
        if path == "/api/hermes/wish" and method == "POST":
            return self.api_hermes_wish()
        if path == "/api/hermes/usage" and method == "POST":
            return self.api_hermes_usage()

        if path == "/api/login" and method == "POST":
            ip = self.client_address[0]
            if too_many_fails(ip):
                raise HTTPError(429, "Too many attempts. Try again in a few minutes.")
            d = self.read_json()
            u = c.execute("SELECT * FROM users WHERE username=?",
                          (str(d.get("username", "")).strip().lower(),)).fetchone()
            # check a password even for an unknown name, so the wait doesn't show which names exist
            if not check_pw(str(d.get("password", "")), u["pw"] if u else NO_USER_PW) or not u:
                record_fail(ip)
                raise HTTPError(401, "Wrong username or password.")
            self.start_session(u["id"])
            return self.send_json({"ok": True})

        if path == "/api/register" and method == "POST":
            d = self.read_json()
            count = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count and get_setting(c, "registration_open", "0") != "1":
                raise HTTPError(403, "Sign-ups are closed. Ask the admin for an account.")
            uid = self.create_user(d.get("username"), d.get("password"), is_admin=(count == 0))
            self.start_session(uid)
            return self.send_json({"ok": True})

        if path == "/api/logout" and method == "POST":
            raw = self.headers.get("Cookie") or ""
            for part in raw.split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    c.execute("DELETE FROM sessions WHERE token=?", (hashlib.sha256(v.encode()).hexdigest(),))
                    c.commit()
            self.extra_headers["Set-Cookie"] = "%s=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax" % COOKIE
            return self.send_json({"ok": True})

        user = self.current_user()
        if not user:
            raise HTTPError(401, "Please sign in.")
        if user["must_change"] and path != "/api/account/password":
            raise HTTPError(403, "Please choose a new password first.")

        # ---- everyone: the app launcher
        if path == "/api/apps" and method in ("GET", "HEAD"):
            return self.api_list_apps(user)

        m = re.fullmatch(r"/api/apps/(\d+)/data", path)
        if m:
            page = self.page_by_id(int(m.group(1)))
            if not page or not can_view(self.conn, user, page):
                raise HTTPError(404, "App not found")
            return self.api_page_data(method, user, page)

        if path == "/api/export" and method in ("GET", "HEAD"):
            return self.api_export_all(user)

        if path == "/api/prefs" and method in ("POST", "PUT"):
            p = clean_prefs(self.read_json(limit=32768))
            self.conn.execute("INSERT INTO user_prefs(user_id, v) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET v=excluded.v",
                              (user["id"], json.dumps(p)))
            self.conn.commit()
            return self.send_json({"ok": True, "prefs": p})

        if path == "/api/home" and method in ("GET", "HEAD"):
            return self.api_home(user)

        if path == "/api/ask" and method in ("GET", "HEAD"):
            return self.api_ask(user)

        if path.startswith("/api/calendar") and method in ("GET", "HEAD", "POST"):
            return self.api_calendar(method, path, user)

        if path.startswith("/api/house") and method in ("GET", "HEAD", "POST"):
            return self.api_house(method, path, user)
        if path.startswith("/api/agent") and method in ("GET", "HEAD", "POST"):
            return self.api_agent(method, path, user)
        if path.startswith("/api/hermes") and method in ("GET", "HEAD", "POST"):
            return self.api_hermes(method, path, user)

        if path == "/api/home/upkeep" and method == "POST":
            return self.api_home_tick(user)

        if path == "/api/weather" and method in ("GET", "HEAD"):
            try:
                lat, lon = float(self.q("lat")), float(self.q("lon"))
            except ValueError:
                raise HTTPError(400, "Bad location")
            try:
                return self.send_json(weather_for(lat, lon, "c" if self.q("units") == "c" else "f"))
            except Exception:
                raise HTTPError(502, "Couldn't reach the weather service.")

        if path == "/api/geocode" and method in ("GET", "HEAD"):
            try:
                return self.send_json({"results": geocode(self.q("q"))})
            except Exception:
                raise HTTPError(502, "Couldn't reach the place search.")

        if path == "/api/account/password" and method == "POST":
            d = self.read_json()
            # right after signing in with a temporary password we don't ask for it again
            if not user["must_change"] and not check_pw(str(d.get("current", "")), user["pw"]):
                raise HTTPError(400, "Current password is wrong.")
            if check_pw(str(d.get("new", "")), user["pw"]):
                raise HTTPError(400, "Pick a password different from your current one.")
            self.set_password(user["id"], d.get("new"))
            c.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))   # sign out every other device
            self.start_session(user["id"])                                     # and keep this one signed in
            return self.send_json({"ok": True})

        if path.startswith("/api/admin/"):
            if not user["is_admin"]:
                raise HTTPError(403, "Admins only")
            return self.route_admin(method, path, user)

        raise HTTPError(404, "Unknown API endpoint")

    def create_user(self, username, password, is_admin=False, must_change=False):
        username = str(username or "").strip().lower()
        if not USERNAME_RE.match(username):
            raise HTTPError(400, "Username must be 2-32 characters: letters, numbers, dot, dash or underscore.")
        password = str(password or "")
        if len(password) < 8:
            raise HTTPError(400, "Password must be at least 8 characters.")
        try:
            cur = self.conn.execute("INSERT INTO users(username,pw,is_admin,must_change,created) VALUES(?,?,?,?,?)",
                                    (username, hash_pw(password), 1 if is_admin else 0, 1 if must_change else 0, now()))
        except sqlite3.IntegrityError:
            raise HTTPError(409, "That username is taken.")
        self.conn.commit()
        return cur.lastrowid

    def set_password(self, uid, password, must_change=False):
        password = str(password or "")
        if len(password) < 8:
            raise HTTPError(400, "Password must be at least 8 characters.")
        self.conn.execute("UPDATE users SET pw=?, must_change=? WHERE id=?",
                          (hash_pw(password), 1 if must_change else 0, uid))
        self.conn.commit()

    def page_json(self, p, user, admin=False):
        keys = self.conn.execute("SELECT COUNT(*) FROM kv WHERE user_id=? AND page_id=?",
                                 (user["id"], p["id"])).fetchone()[0]
        used = (usage(self.conn, user["id"], p["id"]), keys)
        d = {"id": p["id"], "title": p["title"], "slug": p["slug"], "description": p["description"],
             "visibility": p["visibility"], "files": p["files"], "bytes": p["bytes"],
             "created": p["created"], "updated": p["updated"], "url": "/a/%s/" % p["slug"],
             "data_bytes": used[0], "data_keys": used[1],
             "icon": "/icon/%d?v=%s" % (p["id"], p["icon"].split(".")[-1]) if p["icon"] else None}
        if admin:
            d["uploaded_by"] = p["owner"]
            d["entry"] = p["entry"]
            d["version"] = p["source_version"]
            d["access"] = [r[0] for r in self.conn.execute(
                "SELECT user_id FROM page_access WHERE page_id=?", (p["id"],))]
        return d

    def api_home(self, user):
        c, uid, shared = self.conn, user["id"], []
        for r in c.execute("SELECT name FROM user_links WHERE user_id=? AND (name=? OR name LIKE 'home-%') ORDER BY name",
                           (uid, UPKEEP)).fetchall():
            if r["name"] == HOME_DONE:
                continue
            v, updated, pid = link_json(c, uid, r["name"])
            page = self.page_by_id(pid) if pid else None
            if not v or not page or not can_view(c, user, page):   # app deleted, or no longer theirs to open
                continue
            shared.append({"name": r["name"], "data": v, "updated": updated, "app": page["id"]})
        self.send_json({"shared": shared, "done": upkeep_done(c, uid)[0], "hermes": self.hermes_view(uid),
                        "calendar": cal_view(self.cal_row(uid))})

    def api_ask(self, user):
        """The short summaries this person's apps prepared for the Ask AI page. Only ever sent back to that person."""
        c, out = self.conn, []
        for r in c.execute("SELECT name FROM user_links WHERE user_id=? AND name LIKE 'ask-%' ORDER BY name", (user["id"],)).fetchall():
            v, updated, pid = link_json(c, user["id"], r["name"])
            page = self.page_by_id(pid) if pid else None
            if v and page and can_view(c, user, page) and v.get("kind") == "ask-summary":
                out.append({"app": page["id"], "updated": updated, "data": v})
        self.send_json({"apps": out})

    def cal_row(self, uid):
        return self.conn.execute("SELECT * FROM cal_links WHERE user_id=?", (uid,)).fetchone()

    def cal_update(self, row, st):
        """Fetch and save. A failure keeps the events we already have and says why. Saves only if the connection is still the same one."""
        c, st["tried"] = self.conn, now()
        try:
            try:
                k = json.loads(unseal(row["enc"]))
            except Exception:
                raise CalError("auth", "The saved password can't be read any more. Connect again.")
            st["cals"] = cal_list(k["user"], k["pw"])
            st["events"], st["partial"] = cal_events(k["user"], k["pw"], [x for x in st["cals"] if x["id"] not in st["off"]])
            st.update(updated=now(), err="", msg="")
        except CalError as e:
            st.update(err=e.kind, msg=str(e))
        c.execute("UPDATE cal_links SET v=? WHERE user_id=? AND enc=?", (seal(json.dumps(st)), row["user_id"], row["enc"]))
        c.commit()

    def api_calendar(self, method, path, user):
        c, uid = self.conn, user["id"]
        row = self.cal_row(uid)
        if path == "/api/calendar" and method != "POST":
            return self.send_json(cal_view(row))
        d = self.read_json(limit=4096) if method == "POST" else {}
        c.commit()          # nothing stays locked while we wait for Fastmail
        if path == "/api/calendar/connect" and method == "POST":
            who, pw = str(d.get("email") or "").strip(), re.sub(r"\s+", "", str(d.get("password") or ""))
            if not re.fullmatch(r"[^\s@/:?#]+@[^\s@/:?#]+", who) or not pw:
                raise HTTPError(400, "Enter your full Fastmail address and an app password.")
            try:
                cals = cal_list(who, pw)
            except CalError as e:
                raise HTTPError(400 if e.kind in ("auth", "missing") else 502, str(e))
            if not cals:
                raise HTTPError(400, "Signed in, but there are no calendars to show.")
            c.execute("INSERT INTO cal_links(user_id, enc, created) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET enc=excluded.enc, created=excluded.created, v=''",
                      (uid, seal(json.dumps({"user": who, "pw": pw})), now()))
            c.commit()
            row = self.cal_row(uid)
            self.cal_update(row, cal_state(row))
        elif path == "/api/calendar/disconnect" and method == "POST":
            c.execute("DELETE FROM cal_links WHERE user_id=?", (uid,))
            c.commit()
        elif path in ("/api/calendar/refresh", "/api/calendar/show") and method == "POST":
            if not row:
                raise HTTPError(409, "The calendar isn't connected.")
            st, show = cal_state(row), path.endswith("show")
            if show:
                cid = d.get("id")
                if not any(x["id"] == cid for x in st["cals"]):
                    raise HTTPError(400, "That calendar isn't there any more. Reload the page.")
                st["off"] = [x for x in st["off"] if x != cid] + ([] if d.get("on") is True else [cid])
                st["events"] = [e for e in st["events"] if e["cal"] not in st["off"]]
            # a refused password isn't tried again by itself, so Fastmail never sees a string of failed sign-ins
            if show or d.get("force") is True or (st["err"] != "auth" and st["tried"] < now() - CAL_REUSE):
                self.cal_update(row, st)
        else:
            raise HTTPError(404, "Not found")
        self.send_json(cal_view(self.cal_row(uid)))

    def api_house(self, method, path, user):
        c, uid = self.conn, user["id"]
        row = c.execute("SELECT * FROM ha_links WHERE user_id=?", (uid,)).fetchone()
        d = self.read_json(limit=8192) if method == "POST" else {}
        if not isinstance(d, dict):
            raise HTTPError(400, "That couldn't be read.")
        c.commit()          # nothing stays locked while we wait for the house
        if path == "/api/house/connect" and method == "POST":
            if not user["is_admin"]:      # the server will open this address, so only the owner may choose it
                raise HTTPError(403, "Only the admin can connect the house.")
            url, token = ha_url(d.get("url")), re.sub(r"\s+", "", str(d.get("token") or ""))
            if not url:
                raise HTTPError(400, "Enter the address like http://192.168.1.50:8123")
            if not re.fullmatch(r"[A-Za-z0-9._-]{20,1000}", token):
                raise HTTPError(400, "Paste the whole access token from Home Assistant.")
            k = {"url": url, "token": token}
            try:
                ha_states(k)
            except HAError as e:
                raise HTTPError(400 if e.kind == "auth" else 502, str(e))
            c.execute("INSERT INTO ha_links(user_id, enc, created) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET enc=excluded.enc, created=excluded.created",
                      (uid, seal(json.dumps(k)), now()))
            c.commit()
            row = c.execute("SELECT * FROM ha_links WHERE user_id=?", (uid,)).fetchone()
        elif path == "/api/house/disconnect" and method == "POST":
            c.execute("DELETE FROM ha_links WHERE user_id=?", (uid,))
            c.commit()
            row = None
        elif path not in ("/api/house", "/api/house/cam", "/api/house/set", "/api/house/place", "/api/house/role") or (method == "POST") != (path.split("/")[-1] in ("set", "place", "role")):
            raise HTTPError(404, "Not found")
        if not row:
            if path in ("/api/house", "/api/house/disconnect"):
                return self.send_json({"connected": False})
            raise HTTPError(409, "The house isn't connected.")
        try:
            v = json.loads(row["v"])
        except ValueError:
            v = {}
        eid = str((d.get("id") if method == "POST" else self.q("id")) or "")
        kind = eid.split(".")[0] if HA_ID.fullmatch(eid) else ""
        if path in ("/api/house/place", "/api/house/role"):
            if path.endswith("place"):
                room = str(d.get("room") or "")
                if kind not in ("light", "switch") or not re.fullmatch(r"[a-z0-9_-]{0,40}", room):
                    raise HTTPError(400, "That can't be placed.")
                m = v.setdefault("rooms", {})
                m.pop(eid, None)
                if room and len(m) < 500:
                    m[eid] = room
            else:
                if d.get("role") not in HA_ROLES or (eid and kind != "sensor"):
                    raise HTTPError(400, "That can't be used for energy.")
                m = v.setdefault("roles", {})
                m.pop(d["role"], None)
                if eid:
                    m[d["role"]] = eid
            c.execute("UPDATE ha_links SET v=? WHERE user_id=?", (json.dumps(v), uid))
            c.commit()
        try:
            try:
                k = json.loads(unseal(row["enc"]))
            except Exception:
                raise HAError("auth", "The saved token can't be read any more. Connect again.")
            if path == "/api/house/cam":
                if kind != "camera":
                    raise HTTPError(400, "That isn't a camera.")
                img, ctype = ha_call(k, "/api/camera_proxy/" + eid, timeout=15)
                ctype = ctype.split(";")[0].strip().lower()
                if ctype not in ("image/jpeg", "image/png", "image/webp"):
                    raise HAError("server", "The camera didn't send a picture.")
                return self.respond(200, img, ctype, {"Cache-Control": "no-store"})
            if path == "/api/house/set":
                if kind not in ("light", "switch") or type(d.get("on")) is not bool:
                    raise HTTPError(400, "The Keep can only switch lights and plugs.")
                body, level = {"entity_id": eid}, d.get("level")
                if kind == "light" and d["on"] and type(level) is int and 1 <= level <= 100:
                    body["brightness_pct"] = level
                ha_call(k, "/api/services/%s/turn_%s" % (kind, "on" if d["on"] else "off"), body)
                return self.send_json({"ok": True})
            self.send_json({"connected": True, "err": "", "msg": "", **ha_view(ha_states(k), v)})
        except HAError as e:
            if path in ("/api/house/cam", "/api/house/set"):
                raise HTTPError(502, str(e))
            self.send_json({"connected": True, "err": e.kind, "msg": str(e), "devices": [], "cameras": [], "sensors": [], "energy": {}, "roles": {}})

    def agent_link(self, uid):
        r = self.conn.execute("SELECT * FROM agent_links WHERE user_id=?", (uid,)).fetchone()
        if not r:
            return None, {}
        try:
            v = json.loads(r["v"])
        except ValueError:
            v = {}
        routes = {t: v[t] if isinstance(v.get(t), str) and AGENT_NAME.fullmatch(v[t]) else w for t, w in AGENT_TOPICS.items()}
        try:
            return json.loads(unseal(r["enc"])), routes
        except Exception:
            return None, routes

    def agent_ask(self, user, kinds, messages, talk=None):
        """More than one kind of topic, or none, goes to the private agent."""
        k, routes = self.agent_link(user["id"])
        if not k:
            raise HTTPError(409, "Connect Hermes for answers in Settings first.")
        kinds, msgs = set(kinds), agent_messages(messages)
        self.conn.commit()
        return agent_start(user["id"], k, routes[kinds.pop() if len(kinds) == 1 else "private"], msgs, talk)

    def api_agent(self, method, path, user):
        c, uid = self.conn, user["id"]
        view = lambda: self.send_json({"connected": bool(self.agent_link(uid)[0]), "routes": self.agent_link(uid)[1] or dict(AGENT_TOPICS), "admin": bool(user["is_admin"]), "days": AGENT_KEEP_DAYS})
        if path == "/api/agent" and method != "POST":
            return view()
        if path == "/api/agent/job" and method != "POST":
            return self.send_json(agent_job(uid, self.q("id")))
        if path == "/api/agent/talk" and method != "POST":
            return self.send_json(agent_talk(uid))
        if method != "POST":
            raise HTTPError(404, "Not found")
        d = self.read_json(limit=1 << 20)
        if not isinstance(d, dict):
            raise HTTPError(400, "That couldn't be read.")
        if path == "/api/agent/ask":
            pages = [self.page_by_id(i) for i in (d.get("apps") if isinstance(d.get("apps"), list) else [])[:50] if type(i) is int]
            return self.send_json(self.agent_ask(user, [agent_kind(p["title"]) for p in pages if p and can_view(c, user, p)], d.get("messages"), agent_talk_clean(d.get("talk"))))
        if path == "/api/agent/talk":
            return self.send_json(agent_talk(uid, d))
        if path == "/api/agent/disconnect":
            with AGENT_LOCK:
                for i in [i for i, j in AGENT_JOBS.items() if j["uid"] == uid and j.get("talk") is not None and j["state"] != "wait"]:
                    del AGENT_JOBS[i]
            k, old = self.agent_link(uid)[0], c.execute("SELECT who, sid FROM agent_chats WHERE user_id=?", (uid,)).fetchall()
            c.execute("DELETE FROM agent_links WHERE user_id=?", (uid,))
            c.execute("DELETE FROM agent_chats WHERE user_id=?", (uid,))
            c.commit()
            if k and old:           # last chance: after this the key is gone
                threading.Thread(target=lambda: [agent_forget(k, r["who"], r["sid"]) for r in old], daemon=True).start()
            return view()
        if path not in ("/api/agent/connect", "/api/agent/routes"):
            raise HTTPError(404, "Not found")
        if not user["is_admin"]:          # the server will open this address, so only the owner may choose it
            raise HTTPError(403, "Only the admin can connect Hermes.")
        k, routes = self.agent_link(uid)
        r = d.get("routes") if isinstance(d.get("routes"), dict) else {}
        routes = {t: str(r.get(t) or routes.get(t) or w).strip().lower() for t, w in AGENT_TOPICS.items()}
        if not all(AGENT_NAME.fullmatch(w) for w in routes.values()):
            raise HTTPError(400, "Use an agent's name as Hermes shows it, like trackers.")
        if path.endswith("connect"):
            k = {"url": ha_url(d.get("url")), "key": re.sub(r"\s+", "", str(d.get("key") or ""))}
            if not k["url"]:
                raise HTTPError(400, "Enter the address like http://192.168.1.50:8642")
            if not re.fullmatch(r"[\x21-\x7e]{16,500}", k["key"]):
                raise HTTPError(400, "Paste the whole API key. It has at least 16 characters.")
        elif not k:
            raise HTTPError(409, "Connect Hermes first.")
        c.commit()
        try:
            for who in sorted(set(routes.values())):
                agent_check(k, who)
        except AgentError as e:
            t = str(e).replace(", so nothing was sent.", ".")
            raise HTTPError(400, t + (" In Hermes, set platform_toolsets, api_server to [] for that agent, then try again." if "tools" in t else ""))
        c.execute("INSERT INTO agent_links(user_id, enc, created, v) VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET enc=excluded.enc, v=excluded.v",
                  (uid, seal(json.dumps(k)), now(), json.dumps(routes)))
        c.commit()
        return view()

    def hermes_view(self, uid):
        st = hermes_state(self.conn, uid)
        for t in st["tasks"]:
            t["todo"] = hermes_is_todo(st, t)
        del st["todo"]
        return st

    def api_hermes_wish(self):
        """The weekly price check: with no prices it answers with the names to look up; with prices it stores them."""
        d, c = self.read_json(limit=262144), self.conn
        key = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{20,100})", self.headers.get("Authorization") or "")
        r = c.execute("SELECT user_id FROM hermes_links WHERE key_hash=?", (hashlib.sha256(key.group(1).encode()).hexdigest() if key else "",)).fetchone()
        if not r:
            raise HTTPError(401, "That key isn't connected.")
        uid = r["user_id"]
        if not isinstance(d, dict) or "prices" not in d:
            return self.send_json({"items": wish_checks(c, uid)})
        day, today = str(d.get("day")), datetime.date.today()
        try:
            ago = (today - datetime.date.fromisoformat(day)).days
        except ValueError:
            ago = 999
        if not DAY_RE.fullmatch(day) or not -1 <= ago <= 14 or not isinstance(d["prices"], list):
            raise HTTPError(400, "That update couldn't be read.")
        c.commit()
        c.execute("BEGIN IMMEDIATE")
        old, _, _ = link_json(c, uid, "wish-deals")
        out = wish_merge(old.get("items") if isinstance(old.get("items"), dict) else {}, wish_items(c, uid), d["prices"][:100], day)
        c.execute("INSERT INTO user_links(user_id, name, v, updated, from_page) VALUES(?,?,?,?,NULL) "
                  "ON CONFLICT(user_id, name) DO UPDATE SET v=excluded.v, updated=excluded.updated, from_page=NULL",
                  (uid, "wish-deals", json.dumps({"kind": "wish-deals", "v": 1, "at": max(day, str(old.get("at") or "")), "items": out}), now()))
        c.commit()
        self.send_json({"ok": True, "items": sum(1 for x in out.values() if x["at"] == day)})

    def api_hermes_usage(self):
        d, c = self.read_json(limit=1 << 20), self.conn
        key = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{20,100})", self.headers.get("Authorization") or "")
        r = c.execute("SELECT user_id FROM hermes_links WHERE key_hash=?", (hashlib.sha256(key.group(1).encode()).hexdigest() if key else "",)).fetchone()
        if not r:
            raise HTTPError(401, "That key isn't connected.")
        try:
            v = json.dumps(usage_clean(d))
        except (ValueError, AttributeError, TypeError, KeyError, IndexError):
            raise HTTPError(400, "That update couldn't be read.")
        c.execute("INSERT INTO hermes_usage(user_id, updated, v) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET updated=excluded.updated, v=excluded.v", (r["user_id"], now(), v))
        c.commit()
        self.send_json({"ok": True})

    def api_hermes_sync(self):
        d, c = self.read_json(limit=262144), self.conn
        key = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{20,100})", self.headers.get("Authorization") or "")
        h = hashlib.sha256(key.group(1).encode()).hexdigest() if key else ""
        r = c.execute("SELECT user_id FROM hermes_links WHERE key_hash=?", (h,)).fetchone()
        if not r:
            raise HTTPError(401, "That key isn't connected.")
        try:
            tasks, projects = hermes_clean(d)
            chores, finished = chores_clean(d)
        except (ValueError, AttributeError, TypeError):
            raise HTTPError(400, "That update couldn't be read.")
        c.commit()
        c.execute("BEGIN IMMEDIATE")
        st, t0 = hermes_state(c, r["user_id"]), now()
        new, gone = {t["id"]: t for t in tasks}, {(x["id"], x["at"]) for x in st["done"]}
        # a reminder that has gone off moves on to its next date (or disappears), so keep the one that's due until it's ticked
        for t in st["tasks"]:
            at, n = t["next"], new.get(t["id"])
            if hermes_is_todo(st, t) and not t["paused"] and at and at <= t0 and (not n or n["next"] != at) and (t["id"], at) not in gone:
                st["fired"] = [x for x in st["fired"] if x["id"] != t["id"]] + [{"id": t["id"], "title": t["title"], "at": at, "profile": t["profile"]}]
        st["fired"] = [x for x in st["fired"] if x["at"] > t0 - HERMES_KEEP][-100:]
        st["done"] = [x for x in st["done"] if x["at"] > t0 - HERMES_KEEP][-300:]
        st["tasks"], st["projects"] = tasks, projects
        if chores is not None:
            chores_merge(st, chores, finished)
        hermes_save(c, r["user_id"], st, touch=True)
        c.commit()
        self.send_json({"ok": True, "tasks": len(tasks), "projects": len(projects), "chores": len(chores or []), "wish_now": wish_now(c, r["user_id"]),
                        "ticks": [{"id": x["id"], "occ": x["occ"]} for x in st["ticks"]] if chores is not None else []})

    def api_hermes(self, method, path, user):
        c, uid = self.conn, user["id"]
        if path == "/api/hermes" and method != "POST":
            return self.send_json(self.hermes_view(uid))
        if path == "/api/hermes/usage" and method != "POST":
            r = c.execute("SELECT updated, v FROM hermes_usage WHERE user_id=?", (uid,)).fetchone()
            return self.send_json({"connected": hermes_state(c, uid)["connected"], "updated": r["updated"] if r else 0, "usage": json.loads(r["v"]) if r else None})
        d = self.read_json(limit=4096) if method == "POST" else {}
        if path == "/api/hermes/connect" and method == "POST":   # a new key replaces the old one
            key = secrets.token_urlsafe(32)
            c.execute("INSERT INTO hermes_links(user_id, key_hash, created) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET key_hash=excluded.key_hash, created=excluded.created",
                      (uid, hashlib.sha256(key.encode()).hexdigest(), now()))
            c.commit()
            return self.send_json({"key": key}, headers={"Cache-Control": "no-store"})
        if path == "/api/hermes/disconnect" and method == "POST":
            c.execute("DELETE FROM hermes_links WHERE user_id=?", (uid,))
            c.execute("DELETE FROM hermes_usage WHERE user_id=?", (uid,))
            c.commit()
            return self.send_json(self.hermes_view(uid))
        if path == "/api/hermes/chore" and method == "POST":
            c.commit()
            c.execute("BEGIN IMMEDIATE")
            st, k, on = hermes_state(c, uid), (d.get("id"), d.get("occ")), d.get("on") is True
            mine = [x for x in st["ticks"] if (x["id"], x["occ"]) == k]
            if not any((x["id"], x["occ"]) == k for x in st["chores"]):
                c.rollback()
                raise HTTPError(409, "Hermes has already marked this done." if any((x["id"], x["occ"]) == k for x in st["chores_done"]) else "That reminder has changed. Reload the page.")
            if not on and mine and mine[0]["given"]:
                c.rollback()
                raise HTTPError(409, "Hermes is already marking this done, so it can't be undone here.")
            if on and not mine:
                st["ticks"].append({"id": k[0], "occ": k[1], "given": False})
            elif not on:
                st["ticks"] = [x for x in st["ticks"] if x not in mine]
            hermes_save(c, uid, st)
            c.commit()
            return self.send_json(self.hermes_view(uid))
        if path in ("/api/hermes/tick", "/api/hermes/todo") and method == "POST":
            c.commit()
            c.execute("BEGIN IMMEDIATE")
            st, tid, on = hermes_state(c, uid), d.get("id"), d.get("on") is True
            if path.endswith("todo"):
                if not any(t["id"] == tid for t in st["tasks"]):
                    c.rollback()
                    raise HTTPError(400, "That task isn't there any more. Reload the page.")
                st["todo"] = {k: v for k, v in st["todo"].items() if any(t["id"] == k for t in st["tasks"])}
                st["todo"][tid] = on
                if not on:
                    st["fired"] = [x for x in st["fired"] if x["id"] != tid]
            else:
                at = d.get("at")
                if not any(x["id"] == tid and at == x.get("next", x.get("at")) for x in st["tasks"] + st["fired"]) or type(at) is not int:
                    c.rollback()
                    raise HTTPError(400, "That reminder isn't there any more. Reload the page.")
                st["done"] = [x for x in st["done"] if (x["id"], x["at"]) != (tid, at)] + ([{"id": tid, "at": at}] if on else [])
            hermes_save(c, uid, st)
            c.commit()
            return self.send_json(self.hermes_view(uid))
        raise HTTPError(404, "Not found")

    def api_home_tick(self, user):
        d, c, uid = self.read_json(limit=4096), self.conn, user["id"]
        tid, date, on = d.get("id"), str(d.get("date")), d.get("on") is True
        tasks = link_json(c, uid, UPKEEP)[0].get("tasks")
        if not DAY_RE.fullmatch(date) or not any(isinstance(t, dict) and t.get("id") == tid for t in (tasks if isinstance(tasks, list) else [])):
            raise HTTPError(400, "That job isn't on your list any more. Reload the page.")
        cut = time.strftime("%Y-%m-%d", time.gmtime(now() - 120 * 86400))
        mine = [{"id": x["id"], "date": x["date"]} for x in upkeep_done(c, uid)[0]
                if x["by"] == "home" and x["date"] >= cut and (x["id"], x["date"]) != (tid, date)]
        if on:
            mine.append({"id": tid, "date": date})
        c.execute("INSERT INTO user_links(user_id, name, v, updated, from_page) VALUES(?,?,?,?,NULL) "
                  "ON CONFLICT(user_id, name) DO UPDATE SET v=excluded.v, updated=excluded.updated",
                  (uid, HOME_DONE, json.dumps({"kind": UPKEEP_DONE, "v": 1, "done": mine}), now()))
        c.commit()
        self.send_json({"ok": True, "done": upkeep_done(c, uid)[0]})

    def api_list_apps(self, user):
        rows = self.conn.execute(self.PAGE_SELECT + "ORDER BY p.title COLLATE NOCASE").fetchall()
        apps = [self.page_json(p, user) for p in rows if can_view(self.conn, user, p)]
        use = {r[0]: (r[1], r[2]) for r in self.conn.execute(
            "SELECT page_id, opens, last FROM app_usage WHERE user_id=?", (user["id"],))}
        for a in apps:
            a["opens"], a["last_open"] = use.get(a["id"], (0, 0))
        used = usage(self.conn, user["id"])
        self.send_json({"apps": apps, "storage": {"used": used, "quota": 0 if STORE_QUOTA == NO_LIMIT else STORE_QUOTA},
                        "prefs": get_prefs(self.conn, user["id"]), "standalone": STANDALONE_URL})

    def unique_slug(self, base, exclude=None):
        return unique_slug(self.conn, base, exclude)

    def set_access(self, pid, user_ids):
        self.conn.execute("DELETE FROM page_access WHERE page_id=?", (pid,))
        for uid in user_ids:
            self.conn.execute("INSERT OR IGNORE INTO page_access(page_id,user_id) "
                              "SELECT ?, id FROM users WHERE id=?", (pid, int(uid)))

    def api_upload(self, user):
        fname = urllib.parse.unquote(self.headers.get("X-Filename") or "")
        ext = os.path.splitext(fname.lower())[1]
        if ext not in (".html", ".htm", ".zip"):
            raise HTTPError(400, "Upload an .html file or a .zip of your site.")
        replace = self.q("replace")
        page = None
        if replace:
            page = self.page_by_id(int(replace)) if replace.isdigit() else None
            if not page:
                raise HTTPError(404, "App not found")
        vis = self.q("visibility") or "selected"
        if vis not in VISIBILITIES:
            raise HTTPError(400, "Bad visibility")
        try:
            access = [int(x) for x in self.q("access").split(",") if x.strip()]
        except ValueError:
            raise HTTPError(400, "Bad access list")
        upload, size = self.body_to_tempfile(MAX_UPLOAD)
        try:
            new = None
            if not page:
                new = {"owner_id": user["id"], "title": (self.q("title").strip() or pretty_name(fname))[:120],
                       "slug": self.q("slug"), "description": self.q("description").strip()[:300],
                       "visibility": vis, "access": access}
            pid = install_bundle(self.conn, upload, ext if ext != ".htm" else ".html", size,
                                 page_id=page["id"] if page else None, new=new)
            # remember which file this came from, so GitHub updates can find it later
            label, _ = parse_version(fname)
            key = (page["source_key"] if page and page["source_key"] else "") or pretty_name(fname).lower()
            self.conn.execute("UPDATE pages SET source_key=?, source_path=?, source_sha='', source_version=? "
                              "WHERE id=?", (key, fname, label, pid))
            self.conn.commit()
            self.send_json(self.page_json(self.page_by_id(pid), user, admin=True))
        finally:
            os.unlink(upload)

    def api_edit_page(self, user, page):
        d = self.read_json()
        title, slug, vis, desc = page["title"], page["slug"], page["visibility"], page["description"]
        if "title" in d:
            title = str(d["title"]).strip()[:120] or title
        if "description" in d:
            desc = str(d["description"]).strip()[:300]
        if "visibility" in d:
            if d["visibility"] not in VISIBILITIES:
                raise HTTPError(400, "Bad visibility")
            vis = d["visibility"]
        if "slug" in d:
            slug = str(d["slug"]).strip().lower()
            if not SLUG_RE.match(slug):
                raise HTTPError(400, "Link name can use lowercase letters, numbers and dashes.")
            if self.unique_slug(slug, page["id"]) != slug:
                raise HTTPError(409, "Another app already uses that link.")
        self.conn.execute("UPDATE pages SET title=?, slug=?, description=?, visibility=?, updated=? WHERE id=?",
                          (title, slug, desc, vis, now(), page["id"]))
        if isinstance(d.get("access"), list):
            self.set_access(page["id"], d["access"])
        self.conn.commit()
        self.send_json(self.page_json(self.page_by_id(page["id"]), user, admin=True))

    def api_page_data(self, method, user, page):
        c, uid, pid = self.conn, user["id"], page["id"]
        if method in ("GET", "HEAD"):
            rows = c.execute("SELECT k, v FROM kv WHERE user_id=? AND page_id=? ORDER BY k", (uid, pid)).fetchall()
            body = json.dumps({r["k"]: r["v"] for r in rows}, indent=2).encode()
            return self.respond(200, body, "application/json", {
                "Content-Disposition": 'attachment; filename="%s-data.json"' % page["slug"]})
        if method == "DELETE":
            c.execute("DELETE FROM kv WHERE user_id=? AND page_id=?", (uid, pid))
            c.execute("DELETE FROM page_files WHERE user_id=? AND page_id=?", (uid, pid))
            c.commit()
            drop_files(c, uid=uid, pid=pid)
            return self.send_json({"ok": True})
        if method == "POST":  # import (replaces everything)
            d = self.read_json(MAX_UPLOAD)
            if not isinstance(d, dict):
                raise HTTPError(400, "Import file must be a JSON object of key/value pairs.")
            c.execute("DELETE FROM kv WHERE user_id=? AND page_id=?", (uid, pid))
            ts = now()
            for k, v in d.items():
                v = v if isinstance(v, str) else json.dumps(v)
                c.execute("INSERT INTO kv(user_id,page_id,k,v,updated,ver) VALUES(?,?,?,?,?,?)",
                          (uid, pid, str(k)[:512], v, ts, next_ver(0)))
            used = usage(c, uid)
            if used > STORE_QUOTA:
                c.rollback()
                raise HTTPError(413, "That would go over the storage quota.")
            c.commit()
            return self.send_json({"ok": True, "keys": len(d)})
        raise HTTPError(405, "Method not allowed")

    def api_export_all(self, user):
        """One zip with every app this person can open: the app itself (opens as a plain HTML file),
        their saved data in the same format as the ⋯ menu's export, their attachments and the shared
        spaces they belong to. Built in a temporary folder and sent in pieces, so big backups are fine."""
        c, uid = self.conn, user["id"]
        pages = [p for p in c.execute(self.PAGE_SELECT + "ORDER BY p.title COLLATE NOCASE").fetchall()
                 if can_view(c, user, p)]
        day = time.strftime("%Y-%m-%d")
        root = "PageVault backup %s %s" % (safe_name(user["username"]), day)
        work = tempfile.mkdtemp(dir=TMP_DIR)
        try:
            zpath = os.path.join(work, "backup.zip")
            packed = (".html", ".htm", ".json", ".js", ".mjs", ".css", ".txt", ".svg", ".csv", ".md", ".xml", ".wasm")
            manifest = {"made": day, "user": user["username"], "pagevault": VERSION, "apps": []}
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                def add_bytes(name, data):
                    z.writestr(root + "/" + name, data)

                def add_file(name, src):
                    how = zipfile.ZIP_DEFLATED if src.lower().endswith(packed) else zipfile.ZIP_STORED
                    z.write(src, root + "/" + name, compress_type=how)

                used = set()
                for p in pages:
                    folder = safe_name(p["title"]) or ("app-%d" % p["id"])
                    while folder.lower() in used:
                        folder += " (%d)" % p["id"]
                    used.add(folder.lower())
                    keys = p.keys()
                    info = {"title": p["title"], "folder": folder,
                            "version": (p["source_version"] if "source_version" in keys else None) or None}
                    # the app itself
                    d = page_dir(p["id"])
                    if os.path.isdir(d):
                        files = []
                        for base, dirs, names in os.walk(d):
                            dirs[:] = [x for x in dirs if not x.startswith(".")]
                            files += [os.path.join(base, n) for n in names]
                        if len(files) == 1 and p["entry"].lower().endswith((".html", ".htm")):
                            info["open"] = folder + ".html"
                            add_file(folder + "/" + info["open"], files[0])
                        else:
                            info["open"] = "app/" + p["entry"]
                            for f in files:
                                add_file(folder + "/app/" + os.path.relpath(f, d).replace(os.sep, "/"), f)
                    # saved data (same format the ⋯ menu exports and imports)
                    rows = c.execute("SELECT k, v FROM kv WHERE user_id=? AND page_id=? ORDER BY k",
                                     (uid, p["id"])).fetchall()
                    if rows:
                        add_bytes(folder + "/data.json", json.dumps({r["k"]: r["v"] for r in rows}, indent=2))
                    info["keys"] = len(rows)
                    # attachments
                    att, names = [], set()
                    for r in c.execute("SELECT id, name, type, size, created FROM page_files WHERE user_id=? AND page_id=? "
                                       "ORDER BY created", (uid, p["id"])):
                        src = file_path(uid, p["id"], r["id"])
                        if not os.path.isfile(src):
                            continue
                        stem, ext = os.path.splitext(safe_name(r["name"]) or r["id"])
                        name, n = stem + ext, 2
                        while name.lower() in names:
                            name, n = "%s (%d)%s" % (stem, n, ext), n + 1
                        names.add(name.lower())
                        add_file(folder + "/files/" + name, src)
                        att.append({"id": r["id"], "name": r["name"], "saved_as": "files/" + name,
                                    "type": r["type"], "size": r["size"], "created": r["created"]})
                    if att:
                        add_bytes(folder + "/files.json", json.dumps(att, indent=2))
                    info["files"] = len(att)
                    # shared spaces this person belongs to
                    spaces = []
                    for sp in c.execute("SELECT s.id, s.name FROM spaces s JOIN space_members m ON m.space_id=s.id "
                                        "WHERE s.page_id=? AND m.user_id=? AND m.status='member' ORDER BY s.id",
                                        (p["id"], uid)).fetchall():
                        members = [r[0] for r in c.execute(
                            "SELECT u.username FROM space_members m JOIN users u ON u.id=m.user_id "
                            "WHERE m.space_id=? AND m.status='member' ORDER BY u.username", (sp["id"],))]
                        items = {r["k"]: r["v"] for r in c.execute(
                            "SELECT k, v FROM space_kv WHERE space_id=? ORDER BY k", (sp["id"],))}
                        spaces.append({"name": sp["name"], "members": members, "items": items})
                    if spaces:
                        add_bytes(folder + "/shared spaces.json", json.dumps(spaces, indent=2))
                    info["shared_spaces"] = len(spaces)
                    manifest["apps"].append(info)
                links = {r["name"]: {"value": r["v"], "updated": r["updated"]}
                         for r in c.execute("SELECT name, v, updated FROM user_links WHERE user_id=? ORDER BY name", (uid,))}
                if links:
                    add_bytes("app links.json", json.dumps(links, indent=2))
                add_bytes("home screen settings.json", json.dumps(get_prefs(c, uid), indent=2))
                add_bytes("backup.json", json.dumps(manifest, indent=2))
                add_bytes("README.txt", EXPORT_README.replace("{user}", user["username"]).replace("{day}", day))
            size = os.path.getsize(zpath)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", 'attachment; filename="%s.zip"; filename*=UTF-8\'\'%s.zip'
                             % (root.encode("ascii", "replace").decode(), urllib.parse.quote(root)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in self.extra_headers.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                with open(zpath, "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1024 * 1024)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def route_updates(self, method, path, me):
        c = self.conn
        if path == "/api/admin/updates" and method in ("GET", "HEAD"):
            cfg = gh_config(c)
            log = [dict(r) for r in c.execute("SELECT ts, page_id, title, version, path, how FROM update_log "
                                              "ORDER BY id DESC LIMIT 20")]
            return self.send_json({
                "config": {"repo": cfg["repo"], "branch": cfg["branch"], "folder": cfg["folder"],
                           "has_token": bool(cfg["token"]), "auto": cfg["auto"], "interval": cfg["interval"]},
                "last_check": int(get_setting(c, "gh_last_check", "0") or 0),
                "last_error": get_setting(c, "gh_last_error", ""),
                "token_expires": int(get_setting(c, "gh_token_expires", "0") or 0) or None,
                "token_alert": token_alert(c, ignore_snooze=True),
                "report": [r for r in json.loads(get_setting(c, "gh_report", "[]") or "[]")
                           if r.get("key") not in bundled_sections()],
                "sections": section_list(c),
                "log": log})
        if path == "/api/admin/updates/section" and method == "POST":
            key = str(self.read_json().get("key", ""))
            with UPDATE_LOCK:
                have = bundled_sections().get(key)
                if not have:
                    raise HTTPError(404, "The Keep doesn't come with that section")
                app = linked_app(c, key, have[0])
                if app and installed_version(app) >= have[3]:
                    raise HTTPError(400, "You already have that section")
                pid = install_section(c, key, page_id=app["id"] if app else None, owner_id=me["id"], how="manual")
            return self.send_json({"ok": True, "app_id": pid})
        if path == "/api/admin/updates/config" and method == "POST":
            d = self.read_json()
            repos = []
            for line in re.split(r"[\s,]+", str(d.get("repo", ""))):
                r = re.sub(r"^(https?://)?(www\.)?github\.com/", "", line.strip().strip("/")).removesuffix(".git")
                if not r:
                    continue
                if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", r):
                    raise HTTPError(400, "Each repo should look like your-name/repo-name (got '%s')" % r)
                if r not in repos:
                    repos.append(r)
            set_setting(c, "gh_repo", "\n".join(repos))
            set_setting(c, "gh_branch", str(d.get("branch") or "main").strip())
            set_setting(c, "gh_folder", str(d.get("folder") or "").strip().strip("/"))
            set_setting(c, "gh_auto", "1" if d.get("auto") else "0")
            try:
                interval = max(5, min(1440, int(d.get("interval") or 60)))
            except (TypeError, ValueError):
                raise HTTPError(400, "Check interval must be a number of minutes.")
            set_setting(c, "gh_interval", str(interval))
            if d.get("token"):
                set_setting(c, "gh_token", str(d["token"]).strip())
                for k in ("gh_token_expires", "gh_token_rejected", "gh_alert_snooze"):  # new token: start fresh
                    set_setting(c, k, "")
            if d.get("clear_token"):
                set_setting(c, "gh_token", "")
            set_setting(c, "gh_report", "[]")
            c.commit()
            return self.send_json({"ok": True})
        if path == "/api/admin/updates/snooze" and method == "POST":
            set_setting(c, "gh_alert_snooze", str(now() + 86400))
            c.commit()
            return self.send_json({"ok": True})
        if path == "/api/admin/updates/check" and method == "POST":
            try:
                report, _ = run_update_check(c, auto_install=False)
            except UpdateError as e:
                raise HTTPError(400, str(e))
            return self.send_json({"report": report})
        if path == "/api/admin/updates/install" and method == "POST":
            d = self.read_json()
            cfg = gh_config(c)
            try:
                with UPDATE_LOCK:
                    pid = install_from_repo(c, cfg, str(d.get("key", "")), str(d.get("sha", "")),
                                            page_id=int(d["app_id"]) if d.get("app_id") else None,
                                            owner_id=me["id"])
                report = build_report(c, cached_repo_versions(cfg))
                set_setting(c, "gh_report", json.dumps(report))
                save_token_state(c)
                c.commit()
            except UpdateError as e:
                raise HTTPError(400, str(e))
            return self.send_json({"ok": True, "app_id": pid, "report": report})
        raise HTTPError(404, "Unknown updates endpoint")

    def admin_count(self, exclude=None):
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE is_admin=1 AND id IS NOT ?",
                                 (exclude,)).fetchone()[0]

    def route_admin(self, method, path, me):
        c = self.conn
        # -- apps
        if path == "/api/admin/apps":
            if method in ("GET", "HEAD"):
                rows = c.execute(self.PAGE_SELECT + "ORDER BY p.title COLLATE NOCASE").fetchall()
                users = c.execute("SELECT id, username, is_admin FROM users ORDER BY username").fetchall()
                return self.send_json({"apps": [self.page_json(p, me, admin=True) for p in rows],
                                       "users": [dict(u) for u in users],
                                       "limits": {"upload": 0 if MAX_UPLOAD == NO_LIMIT else MAX_UPLOAD}})
            if method == "POST":
                return self.api_upload(me)
        m = re.fullmatch(r"/api/admin/apps/(\d+)", path)
        if m:
            page = self.page_by_id(int(m.group(1)))
            if not page:
                raise HTTPError(404, "App not found")
            if method == "PATCH":
                return self.api_edit_page(me, page)
            if method == "DELETE":
                c.execute("DELETE FROM pages WHERE id=?", (page["id"],))
                c.commit()
                shutil.rmtree(page_dir(page["id"]), ignore_errors=True)
                remove_icon_files(page["id"])
                drop_files(c, pid=page["id"])
                return self.send_json({"ok": True})
        m = re.fullmatch(r"/api/admin/apps/(\d+)/icon", path)
        if m:
            page = self.page_by_id(int(m.group(1)))
            if not page:
                raise HTTPError(404, "App not found")
            if method == "POST":
                body = self.read_body(MAX_ICON)
                ext = sniff_image(body)
                if not ext:
                    raise HTTPError(400, "Use a PNG, JPG, GIF, WebP or SVG image.")
                remove_icon_files(page["id"])
                with open(os.path.join(ICON_DIR, "%d.%s" % (page["id"], ext)), "wb") as f:
                    f.write(body)
                c.execute("UPDATE pages SET icon=? WHERE id=?", ("%s.%d" % (ext, time.time() * 1000), page["id"]))
                c.commit()
                return self.send_json(self.page_json(self.page_by_id(page["id"]), me, admin=True))
            if method == "DELETE":
                remove_icon_files(page["id"])
                c.execute("UPDATE pages SET icon='' WHERE id=?", (page["id"],))
                c.commit()
                return self.send_json({"ok": True})

        # -- GitHub updates
        if path.startswith("/api/admin/updates"):
            return self.route_updates(method, path, me)

        # -- people
        if path == "/api/admin/users" and method in ("GET", "HEAD"):
            rows = c.execute(
                "SELECT u.id, u.username, u.is_admin, u.must_change, u.created, "
                "(SELECT COALESCE(SUM(LENGTH(k)+LENGTH(v)),0) FROM kv WHERE kv.user_id=u.id) + "
                "(SELECT COALESCE(SUM(size),0) FROM page_files f WHERE f.user_id=u.id) AS data_bytes "
                "FROM users u ORDER BY u.username").fetchall()
            users = []
            for r in rows:
                d = dict(r)
                d["apps"] = [x[0] for x in c.execute("SELECT page_id FROM page_access WHERE user_id=?", (r["id"],))]
                users.append(d)
            apps = c.execute("SELECT id, title, visibility FROM pages ORDER BY title COLLATE NOCASE").fetchall()
            return self.send_json({"users": users, "apps": [dict(a) for a in apps],
                                   "registration_open": get_setting(c, "registration_open", "0") == "1"})
        if path == "/api/admin/users" and method == "POST":
            d = self.read_json()
            uid = self.create_user(d.get("username"), d.get("password"), bool(d.get("is_admin")), must_change=True)
            for pid in d.get("apps") or []:
                c.execute("INSERT OR IGNORE INTO page_access(page_id,user_id) SELECT id, ? FROM pages WHERE id=?",
                          (uid, int(pid)))
            c.commit()
            return self.send_json({"ok": True, "id": uid})
        if path == "/api/admin/settings" and method in ("POST", "PATCH"):
            d = self.read_json()
            if "registration_open" in d:
                set_setting(c, "registration_open", "1" if d["registration_open"] else "0")
            c.commit()
            return self.send_json({"ok": True})
        m = re.fullmatch(r"/api/admin/users/(\d+)(/password)?", path)
        if m:
            uid = int(m.group(1))
            if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
                raise HTTPError(404, "No such user")
            if m.group(2) and method == "POST":
                self.set_password(uid, self.read_json().get("password"), must_change=uid != me["id"])
                c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
                c.commit()
                return self.send_json({"ok": True})
            if not m.group(2) and method == "PATCH":
                d = self.read_json()
                if "is_admin" in d:
                    if not d["is_admin"] and self.admin_count(exclude=uid) == 0:
                        raise HTTPError(400, "There must be at least one admin.")
                    c.execute("UPDATE users SET is_admin=? WHERE id=?", (1 if d["is_admin"] else 0, uid))
                if isinstance(d.get("apps"), list):
                    c.execute("DELETE FROM page_access WHERE user_id=?", (uid,))
                    for pid in d["apps"]:
                        c.execute("INSERT OR IGNORE INTO page_access(page_id,user_id) "
                                  "SELECT id, ? FROM pages WHERE id=?", (uid, int(pid)))
                c.commit()
                return self.send_json({"ok": True})
            if not m.group(2) and method == "DELETE":
                if uid == me["id"]:
                    raise HTTPError(400, "You can't delete your own account.")
                c.execute("DELETE FROM users WHERE id=?", (uid,))  # their saved data goes with them
                c.commit()
                drop_files(c, uid=uid)
                return self.send_json({"ok": True})
        raise HTTPError(404, "Unknown admin endpoint")


def main():
    global SECRET
    SECRET = init_storage()
    try:
        done = update_sections()
        if done:
            print("Sections updated: %s" % ", ".join(done), flush=True)
    except Exception:
        traceback.print_exc()       # an update that fails must never keep The Keep from starting
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=update_loop, daemon=True).start()
    threading.Thread(target=agent_loop, daemon=True).start()
    threading.Thread(target=alert_loop, daemon=True).start()
    print("PageVault %s listening on http://%s:%d  (data in %s)" % (VERSION, HOST, PORT, DATA_DIR), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
