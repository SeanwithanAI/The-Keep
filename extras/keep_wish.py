#!/usr/bin/env python3
"""The Keep's price check, first half: prints the wishlist items to look up, for the Hermes job that runs next.
Schedule it daily. On Sundays it lists everything; on other days only items that are new or got a new link, and with none it
tells Hermes to skip the day, which uses no AI. It uses the key keep_sync.py saved.
If an item has a link, this script opens that page itself and passes on the product name and price. The AI never opens it.
keep_sync.py uses confirm() here afterwards, to open the store pages the search found and check their prices."""
import concurrent.futures, datetime, gzip, html, ipaddress, json, os, re, socket, time, urllib.error, urllib.parse, urllib.request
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
    """(price, address, in stock) for everything the page sells in US dollars, from the data stores publish for search engines."""
    if isinstance(x, list):
        for y in x:
            yield from offers(y)
    elif isinstance(x, dict):
        if x.get("price") is not None and str(x.get("priceCurrency") or "").upper() == "USD":
            yield str(x["price"]), str(x.get("url") or ""), not re.search(r"OutOfStock|SoldOut|Discontinued", str(x.get("availability")))
        for k in ("@graph", "mainEntity", "offers", "hasVariant"):       # not related products or reviews
            yield from offers(x.get(k))


def listed(t, link=""):
    """What the page sells, in stock or not. When the link names one size or color (variant=...), only that one."""
    L = []
    for b in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", t, re.S | re.I):
        try:
            L += offers(json.loads(b))
        except ValueError:
            pass
    if re.match(r"https://(www\.)?walmart\.com/", link):
        return walmart(t, link)
    one = re.search(r"[?&]variant=(\d+)", link)
    return [x for x in L if re.search(r"[?&]variant=%s(?!\d)" % one[1], x[1])] if one else L


def walmart(t, link):
    """Walmart keeps its price elsewhere. Only for the item number in the link, since the page can show another one instead."""
    m, n = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S), re.search(r"/ip/(?:[^/?]+/)?(\d+)", link)
    try:
        x = json.loads(m[1])["props"]["pageProps"]["initialData"]["data"]["product"]
        p = x["priceInfo"]["currentPrice"]
        if n and str(x["usItemId"]) == n[1] and p.get("currencyUnit", "USD") == "USD":
            return [(str(p["price"]), link, x["availabilityStatus"] == "IN_STOCK")]
    except (TypeError, KeyError, ValueError):
        pass
    return []


def read(t, link=""):
    """(product name, price) from a page. The price is None unless there's exactly one that makes sense. When a page sells several
    sizes or colors and the link names one (variant=...), only that one counts."""
    m = re.search(r"<title[^>]*>([^<]*)", t, re.I)
    name = " ".join(html.unescape(m[1]).split())[:150] if m else ""
    if re.search(r"robot|captcha|access denied|just a moment|attention required", name, re.I):
        return "", None
    L = listed(t, link)
    found = {x[0] for x in L if x[2]}
    if not found and (L or re.search(r"[?&]variant=\d+", link)):
        return name, None           # sold out, or the size in the link isn't on the page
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


def page(url, turned=None):
    """The page's product name and price, or None. turned collects the stores that refused, so they aren't asked again."""
    host = urllib.parse.urlsplit(url).hostname
    if turned is not None and host in turned:
        return None
    try:
        req = urllib.request.Request(public(url), headers={"User-Agent": "Mozilla/5.0 (compatible; TheKeep-wishlist/1.0)", "Accept": "text/html",
                                                           "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip"})
        with urllib.request.build_opener(Careful).open(req, timeout=15) as r:
            b = r.read(MOST)
            if r.headers.get("Content-Encoding") == "gzip":
                b = gzip.decompress(b)
        t = b.decode("utf-8", "replace")
        name, price = read(t, url)
        L = listed(t, url) if name else []
        return {"name": name, "price": price, **({"soldout": True} if L and not any(x[2] for x in L) else {})} if name else None
    except Exception as e:
        if turned is not None and not (isinstance(e, urllib.error.HTTPError) and e.code in (404, 410)):
            turned.add(host)
        return None         # many stores turn scripts away. The address alone still says which product it is


def checked(x, turned, until):
    """One price the search found, after opening its page: the page's own price wins. None when it's sold out or a different price altogether."""
    p, url = x.get("price"), x.get("url")
    x = {k: v for k, v in x.items() if k != "ok"}          # only this script says a price is confirmed
    if type(p) not in (int, float) or p <= 0 or not isinstance(url, str) or time.time() > until:
        return x
    g = page(url, turned)
    if not g:
        return x
    if g.get("soldout"):
        return None
    if g["price"] is None:
        return x
    return {**x, "price": g["price"], "ok": True} if .6 <= g["price"] / p <= 1.67 else None


def confirm(prices, seconds=75):
    """Open the store pages the search found and check each price. One request at a time to any store, one try for a store that
    refuses, and it stops starting new pages after a while. Prices it couldn't check stay, just not marked as confirmed."""
    P = [x for x in prices if isinstance(x, dict)] if isinstance(prices, list) else []
    turned, until, by = set(), time.time() + seconds, {}
    for r in P[:100]:
        r["stores"] = [x for x in r.get("stores") if isinstance(x, dict)][:8] if isinstance(r.get("stores"), list) else []
        for n, x in enumerate(r["stores"]):
            by.setdefault(urllib.parse.urlsplit(str(x.get("url") or "").split("[")[0]).hostname, []).append((r, n))

    def store(L):
        for r, n in L:
            r["stores"][n] = checked(r["stores"][n], turned, until)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        list(pool.map(store, by.values()))
    for r in P:
        r["stores"] = [x for x in r.get("stores") or [] if x]
        best = [x for x in r["stores"] if type(x.get("price")) in (int, float) and x["price"] > 0]
        if best:
            r["new"] = min(best, key=lambda x: x["price"])       # an older Keep only reads this one
    return P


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
