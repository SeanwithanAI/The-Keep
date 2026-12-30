#!/usr/bin/env python3
"""The Keep's price check, first half: prints the wishlist items to look up, for the Hermes job that runs next.
Schedule it daily. On Sundays it lists everything; on other days only items that are new or got a new link, and with none it
tells Hermes to skip the day, which uses no AI. It uses the key keep_sync.py saved.
If an item has a link, this script opens that page itself and passes on the product name and price. The AI never opens it."""
import datetime, gzip, html, ipaddress, json, os, re, socket, urllib.parse, urllib.request
from pathlib import Path

CONF = Path(os.environ.get("KEEP_SYNC_CONF", "/opt/data/profiles/coder/keep-sync.json"))
MOST = 6_000_000        # bytes read from one page


def ask(conf, body):
    class NoRedirect(urllib.request.HTTPRedirectHandler):       # never carry the key to another address
        def redirect_request(self, *a):
            return None
    req = urllib.request.Request(conf["url"] + "/api/hermes/wish", data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "X-PV": "1", "Authorization": "Bearer " + conf["key"], "User-Agent": "keep-sync"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
        return json.loads(r.read())


def public(url):
    """Only ordinary https pages on the internet, never something on the home network."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.port not in (None, 443):
        raise ValueError("not a public page")
    if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)):
        raise ValueError("not a public page")
    return url


class Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, public(newurl))


def offers(x):
    """(price, address) for everything in stock the page sells in US dollars, from the data stores publish for search engines."""
    if isinstance(x, list):
        for y in x:
            yield from offers(y)
    elif isinstance(x, dict):
        if x.get("price") is not None and str(x.get("priceCurrency") or "").upper() == "USD" and "OutOfStock" not in str(x.get("availability")):
            yield str(x["price"]), str(x.get("url") or "")
        for k in ("@graph", "mainEntity", "offers", "hasVariant"):       # not related products or reviews
            yield from offers(x.get(k))


def read(t, link=""):
    """(product name, price) from a page. The price is None unless there's exactly one that makes sense. When a page sells several
    sizes or colors and the link names one (variant=...), only that one counts."""
    m = re.search(r"<title[^>]*>([^<]*)", t, re.I)
    name, found, L = " ".join(html.unescape(m[1]).split())[:150] if m else "", set(), []
    if re.search(r"robot|captcha|access denied|just a moment|attention required", name, re.I):
        return "", None
    for b in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", t, re.S | re.I):
        try:
            L += offers(json.loads(b))
        except ValueError:
            pass
    one = re.search(r"[?&]variant=(\d+)", link)
    if one:
        L = [x for x in L if re.search(r"[?&]variant=%s(?!\d)" % one[1], x[1])]
        if not L:
            return name, None
    found.update(p for p, _ in L)
    if not found and re.search(r'property="(?:product|og):price:currency"\s+content="USD"', t):
        found.update(re.findall(r'property="(?:product|og):price:amount"\s+content="([^"]+)"', t))
    if not found and name.startswith("Amazon.com"):
        m = re.search(r'id="corePrice.{0,6000}?class="a-offscreen">\s*\$([\d,.]+)', t, re.S)
        found.update([m[1]] if m else [])
    try:
        P = {round(float(p.replace(",", "")), 2) for p in found}
        cents = any("." not in p and float(p.replace(",", "")) >= 10000 for p in found)      # some stores publish 44900 for $449
    except ValueError:
        return name, None
    one = min(P) if len(P) == 1 and not cents else 0
    return name, one if 0 < one < 1000000 else None


def page(url):
    try:
        req = urllib.request.Request(public(url), headers={"User-Agent": "Mozilla/5.0 (compatible; TheKeep-wishlist/1.0)", "Accept": "text/html",
                                                           "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip"})
        with urllib.request.build_opener(Careful).open(req, timeout=15) as r:
            b = r.read(MOST)
            if r.headers.get("Content-Encoding") == "gzip":
                b = gzip.decompress(b)
        name, price = read(b.decode("utf-8", "replace"), url)
        return {"name": name, "price": price} if name else None
    except Exception:
        return None         # many stores turn scripts away. The address alone still says which product it is


def today(conf):
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(conf["tz"])).date()
    except Exception:
        return datetime.date.today()


def due(items, day):
    """Everything on Sundays, unless Sunday's check already ran. An older Keep doesn't say what was checked, so then only Sundays count."""
    done = [x["at"] for x in items if x.get("at")]
    sunday, out = day.weekday() == 6 and sum(d >= day.isoformat() for d in done) * 2 <= len(done), []
    for x in items:
        checked = x.pop("at", None)
        if sunday or checked == "":
            out.append(x)
    return out


if __name__ == "__main__":
    try:
        conf = json.loads(CONF.read_text())
        items = due(ask(conf, {})["items"], today(conf))
        for x in items:
            if x.get("link"):
                x["page"] = page(x["link"])
    except Exception:
        items = []
    print(json.dumps({"items": items}, ensure_ascii=False, indent=1) if items else json.dumps({"wakeAgent": False}))
