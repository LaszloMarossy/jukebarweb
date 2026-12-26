"""Request rules against a running kiosk, by edition/kiosk mode:
 - Venue, guest QR shown: pause blocks new requests, manual Accepting off/on, auto-manage
   (Stop at / Resume at, "last call", 409 for a manual toggle while in Auto)
 - Venue Local Only: the guest endpoints are refused, admin still works
 - Personal: no bartender role, no reports, Stripe refused, approve-each-request works
Every setting it changes is put back at the end.
"""
from __future__ import annotations

import time

from ..drivers import Driver
from ..report import Report
from .requests import Api, session_token


def _signin(api: Api, rep: Report, pin: str):
    code, auth = api.call("POST", "/api/admin/auth", {"pin": pin})
    adm = (auth or {}).get("token") if code == 200 else None
    rep.check("admin signs in", bool(adm), f"HTTP {code}")
    return adm


def _clean(api: Api, A):
    for x in api.call("GET", A("/api/requests"))[1].get("requests", []):
        if x.get("status") == "pending" and x.get("payment_method") == "free":
            api.call("POST", A("/api/request/deny"), {"request_id": x["request_id"]})


def venue(d: Driver, rep: Report, base: str, pin: str) -> bool:
    s, shot = session_token(d, rep)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    adm = _signin(api, rep, pin)
    if not adm:
        return False
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    G = lambda p: f"{p}{'&' if '?' in p else '?'}s={s}"
    _clean(api, A)
    songs = api.call("GET", G("/api/catalog"))[1]["songs"]
    ids = [x["id"] for x in songs]
    n = [0]

    def guest(i=0):
        n[0] += 1
        code, r = api.call("POST", G("/api/request"), {"customer_id": f"e2e-rule-{n[0]}",
                                                         "requester_name": "Rule Guest", "song_ids": [ids[i]]})
        if code == 200 and r.get("request_id"):
            api.call("POST", A("/api/request/deny"), {"request_id": r["request_id"]})
        return code

    try:
        # pause
        api.call("POST", A(f"/api/player/pause?s={s}"), {}); time.sleep(2)
        np = api.call("GET", G("/api/nowplaying"))[1]
        rep.check("paused: guest pages say closed", np.get("accepting_requests") is False or not np.get("playing"),
                  f"playing {np.get('playing')}, accepting {np.get('accepting_requests')}, reason {np.get('closed_reason')!r}")
        rep.check("paused: a new request is refused", guest() == 403)
        rep.note("kiosk while paused", d.shot(rep.path("kiosk-paused")))
        api.call("POST", A(f"/api/player/play?s={s}"), {}); time.sleep(2)
        rep.check("playing again: requests accepted", guest(1) == 200)

        # manual Accepting off / on
        api.call("POST", A("/api/admin/settings"), {"accepting_requests": False}); time.sleep(1)
        rep.check("Accepting requests off: a request is refused", guest() == 403)
        rep.note("kiosk with requests off", d.shot(rep.path("kiosk-closed")))
        api.call("POST", A("/api/admin/settings"), {"accepting_requests": True}); time.sleep(1)
        rep.check("Accepting requests on again: accepted", guest(1) == 200)

        # auto-manage: Stop at 1 / Resume at 0 → closes once a song waits in Up Next
        code, _ = api.call("POST", A("/api/admin/settings"),
                           {"auto_manage_requests": True, "auto_manage_max": 1, "auto_manage_restart": 0})
        rep.check("auto-manage on (Stop at 1, Resume at 0)", code == 200, f"HTTP {code}")
        code, _ = api.call("POST", A("/api/admin/settings"), {"accepting_requests": True})
        rep.check("auto-manage: a manual Accepting change is refused (409)", code == 409, f"HTTP {code}")
        n[0] += 1
        code, r = api.call("POST", G("/api/request"), {"customer_id": f"e2e-rule-{n[0]}",
                                                         "requester_name": "Fills Up Next", "song_ids": [ids[2]]})
        api.call("POST", A("/api/request/approve"), {"request_id": (r or {}).get("request_id")}); time.sleep(6)
        np = api.call("GET", G("/api/nowplaying"))[1]
        rep.check("auto-manage: Up Next reached Stop at → requests close",
                  np.get("accepting_requests") is False and guest() == 403,
                  f"up_next {np.get('up_next_count')}, accepting {np.get('accepting_requests')}")
        # "last call": Stop at ≤ Resume at stays closed; raising Stop at reopens
        api.call("POST", A("/api/admin/settings"), {"auto_manage_requests": True, "auto_manage_max": 0, "auto_manage_restart": 0})
        time.sleep(3)
        rep.check("auto-manage last call (0/0): stays closed", guest() == 403)
        api.call("POST", A("/api/admin/settings"), {"auto_manage_requests": True, "auto_manage_max": 10, "auto_manage_restart": 5})
        time.sleep(3)
        rep.check("auto-manage Stop at 10 / Resume at 5: reopens", guest(1) == 200)
    finally:
        api.call("POST", A("/api/admin/settings"), {"auto_manage_requests": False, "auto_manage_max": 10,
                                                    "auto_manage_restart": 5, "accepting_requests": True})
        api.call("POST", A(f"/api/player/play?s={s}"), {})
    return rep.failed == 0


def local_only(d: Driver, rep: Report, base: str, pin: str) -> bool:
    api = Api(base)
    shot = d.shot(rep.path("kiosk-local-only"))
    adm = _signin(api, rep, pin)
    # the guest-only endpoints (catalog / now playing stay open for the kiosk and staff pages)
    for path, method, body in (("/request?s=x", "GET", None),
                               ("/api/request?s=x", "POST", {"customer_id": "x", "requester_name": "x", "song_ids": ["1"]}),
                               ("/api/request/x?s=x", "GET", None),
                               ("/api/create-payment-intent?s=x", "POST", {"song_ids": ["1"]}),
                               ("/api/payment-confirmed?s=x", "POST", {"payment_intent_id": "x"})):
        code, _ = api.call(method, path, body)
        rep.check(f"Local Only: guest {method} {path.split('?')[0]} refused", code in (403, 404, 503), f"HTTP {code}")
    code, _ = api.call("GET", f"/api/requests?token={adm}")
    rep.check("Local Only: admin still works", code == 200, f"HTTP {code}", shot)
    return rep.failed == 0


def personal(d: Driver, rep: Report, base: str, pin: str) -> bool:
    s, shot = session_token(d, rep)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    adm = _signin(api, rep, pin)
    if not adm:
        return False
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    _clean(api, A)
    np = api.call("GET", f"/api/nowplaying?s={s}")[1]
    rep.check("Personal: free_only on the wire", np.get("free_only") is True)
    code, _ = api.call("POST", A("/api/admin/settings"), {"bartender_pin": "246810"})
    rep.check("Personal: setting a bartender PIN refused (409)", code == 409, f"HTTP {code}")
    code, _ = api.call("GET", "/bartender")
    rep.check("Personal: no bartender page", code == 404, f"HTTP {code}")
    code, _ = api.call("POST", A("/api/admin/settings"), {"stripe_enabled": True})
    rep.check("Personal: Stripe refused (409)", code == 409, f"HTTP {code}")
    code, rp = api.call("POST", A("/api/reports/generate"), {})
    rep.check("Personal: no reports", code in (404, 409) or (code == 200 and not (rp or {}).get("created")
              and not (rp or {}).get("reports")), f"HTTP {code} {rp}")
    songs = api.call("GET", f"/api/catalog?s={s}")[1]["songs"]
    code, r = api.call("POST", f"/api/request?s={s}", {"customer_id": "e2e-p", "requester_name": "Family",
                                                         "song_ids": [songs[0]["id"]]})
    row0 = next((x for x in api.call("GET", A("/api/requests"))[1].get("requests", [])
                 if x.get("request_id") == (r or {}).get("request_id")), {})
    rep.check("Personal, approval on: request waits", code == 200 and row0.get("status") == "pending",
              f"HTTP {code}, {row0.get('status')}")
    code, _ = api.call("POST", A("/api/request/approve"), {"request_id": (r or {}).get("request_id")})
    lst = api.call("GET", A("/api/requests"))[1]
    row = next((x for x in lst.get("requests", []) if x.get("request_id") == (r or {}).get("request_id")), {})
    rep.check("Personal: approved, stays free", code == 200 and row.get("payment_method") == "free",
              f"HTTP {code}, {row.get('status')}/{row.get('payment_method')}")
    return rep.failed == 0
