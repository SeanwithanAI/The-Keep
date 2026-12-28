#!/usr/bin/env python3
"""The Keep's weekly price check, first half: prints the wishlist items to look up, for the Hermes job that runs next.
It uses the key keep_sync.py saved. With nothing to look up, or The Keep out of reach, it tells Hermes to skip the week."""
import json, os, urllib.request
from pathlib import Path

CONF = Path(os.environ.get("KEEP_SYNC_CONF", "/opt/data/profiles/coder/keep-sync.json"))


def ask(conf, body):
    class NoRedirect(urllib.request.HTTPRedirectHandler):       # never carry the key to another address
        def redirect_request(self, *a):
            return None
    req = urllib.request.Request(conf["url"] + "/api/hermes/wish", data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "X-PV": "1", "Authorization": "Bearer " + conf["key"], "User-Agent": "keep-sync"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    try:
        items = ask(json.loads(CONF.read_text()), {})["items"]
    except Exception:
        items = []
    print(json.dumps({"items": items}, ensure_ascii=False, indent=1) if items else json.dumps({"wakeAgent": False}))
