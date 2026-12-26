"""A long pause keeps Up Next (test plan: "No wipe of existing Up Next"): two approved songs in
Up Next, pause for `minutes`, then the same songs are still waiting and new requests were refused
throughout."""
from __future__ import annotations

import time

from ..drivers import Driver
from ..report import Report
from .requests import Api, session_token


def run(d: Driver, rep: Report, base: str, pin: str, minutes: int = 35) -> bool:
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    s, shot = session_token(d, rep)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    adm = (api.call("POST", "/api/admin/auth", {"pin": pin})[1] or {}).get("token")
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    G = lambda p: f"{p}{'&' if '?' in p else '?'}s={s}"
    songs = api.call("GET", G("/api/catalog"))[1]["songs"]
    playing = api.call("GET", G("/api/nowplaying"))[1].get("persistent_id")
    pick = [x["id"] for x in songs if x["id"] != playing][:2]
    for i, sid in enumerate(pick):
        code, r = api.call("POST", G("/api/request"), {"customer_id": f"e2e-long{i}", "requester_name": f"Long {i}",
                                                       "song_ids": [sid]})
        rid = (r or {}).get("request_id") if isinstance(r, dict) else None
        if rid:
            api.call("POST", A("/api/request/approve"), {"request_id": rid})
    time.sleep(4)
    before = api.call("GET", G("/api/nowplaying"))[1]
    ids = lambda np: sorted(f'{x.get("requester_name")}:{",".join(x.get("song_ids") or [])}' for x in np.get("requests", []))
    b_ids = ids(before)
    rep.check("two approved songs waiting in Up Next", sum(p in str(b_ids) for p in pick) == 2,
              f"up_next_count {before.get('up_next_count')}")
    api.call("POST", A(G("/api/player/pause")), {}); time.sleep(2)
    rep.note("paused", d.shot(rep.path("paused")))
    refused, end = True, time.time() + minutes * 60
    while time.time() < end:
        time.sleep(300)
        code, _ = api.call("POST", G("/api/request"), {"customer_id": "e2e-late", "requester_name": "Late",
                                                        "song_ids": [songs[-1]["id"]]})
        refused &= code == 403
    after = api.call("GET", G("/api/nowplaying"))[1]
    rep.check(f"after {minutes} min paused: new requests were refused throughout", refused)
    rep.check(f"after {minutes} min paused: Up Next unchanged", ids(after) == b_ids,
              f"before {b_ids}, after {ids(after)}",
              d.shot(rep.path("after-pause")))
    api.call("POST", A(G("/api/player/play")), {}); time.sleep(3)
    rep.check("play again: the songs are still queued", ids(api.call("GET", G("/api/nowplaying"))[1]) != [])
    return rep.failed == 0
