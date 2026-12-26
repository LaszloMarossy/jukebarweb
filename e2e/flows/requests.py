"""Requests end to end against a running kiosk (WiFi/Hotspot): the same calls the guest, admin
and bartender pages make, plus kiosk screenshots. Works on both hosts (same LAN API).

Needs: the kiosk on screen (its QR gives the session token) and the admin PIN of that session
(ADMIN_PIN in .env.local, or the latest wizard run's test_pin.txt).
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
import ssl
try:
    import certifi
    _SSL = ssl.create_default_context(cafile=certifi.where())
except ImportError:                       # plain python.org builds lack a CA bundle; certifi fixes it
    _SSL = ssl.create_default_context()

from ..drivers import Driver
from ..report import Report


class Api:
    def __init__(self, base: str):
        self.base = base

    def call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"Content-Type": "application/json",
                                            "User-Agent": "jukebar-e2e/1.0"})   # Cloudflare 1010 blocks Python-urllib
        try:
            with urllib.request.urlopen(r, timeout=20, context=_SSL) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)
        except urllib.error.URLError as e:
            if not isinstance(e, urllib.error.HTTPError):
                return 0, f"unreachable: {e.reason}"       # server down (e.g. after End Session)
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw.decode(errors="replace")
        except (ConnectionError, TimeoutError) as e:
            return 0, f"unreachable: {e}"
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw.decode(errors="replace")


def session_token(d: Driver, rep: Report) -> tuple[str | None, str]:
    shot = d.shot(rep.path("kiosk-qr"))
    out = subprocess.run(["zbarimg", "-q", shot], capture_output=True, text=True).stdout
    for q in out.split():
        if "/request?s=" in q:
            return q.split("s=", 1)[1], shot
    return None, shot


def run(d: Driver, rep: Report, base: str, admin_pin: str, bartender_pin: str) -> bool:
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    s, shot = session_token(d, rep)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    G = lambda p: f"{p}{'&' if '?' in p else '?'}s={s}"

    # catalog
    code, cat = api.call("GET", G("/api/catalog"))
    songs = (cat or {}).get("songs", []) if code == 200 else []
    rep.check("guest catalog lists songs", len(songs) >= 4, f"{len(songs)} songs")
    np0 = api.call("GET", G("/api/nowplaying"))[1]
    playing = np0.get("persistent_id")
    pick = [x["id"] for x in songs if x["id"] != playing][:4]

    # admin sign-in
    code, auth = api.call("POST", "/api/admin/auth", {"pin": admin_pin})
    adm = (auth or {}).get("token") if code == 200 else None
    if not rep.check("admin signs in with the session PIN", bool(adm), f"HTTP {code}"):
        return False
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    api.call("POST", A("/api/admin/settings"), {"accepting_requests": True})
    # start clean: the per-guest limit also counts by address, and every call here comes from this Mac
    for x in api.call("GET", A("/api/requests"))[1].get("requests", []):
        if x.get("status") == "pending" and x.get("payment_method") == "free":
            api.call("POST", A("/api/request/deny"), {"request_id": x["request_id"]})

    # guest request → pending → approve → Up Next
    code, r1 = api.call("POST", G("/api/request"),
                        {"customer_id": "e2e-guest-1", "requester_name": "E2E Guest", "song_ids": [pick[0]]})
    rid = (r1 or {}).get("request_id")
    # (Android answers {"status": "pending"}, iOS {"ok": true, "price": …}; the list is what counts)
    lst = api.call("GET", A("/api/requests"))[1]
    row = next((x for x in lst.get("requests", []) if x.get("request_id") == rid), None)
    rep.check("guest request accepted, waiting for approval", code == 200 and bool(row) and row.get("status") == "pending",
              f"HTTP {code} {r1}")
    rep.check("admin list shows it with the guest's name", bool(row) and row.get("requester_name") == "E2E Guest",
              json.dumps(row)[:160] if row else "missing")
    code, _ = api.call("POST", A("/api/request/approve"), {"request_id": rid})
    rep.check("admin approves", code == 200, f"HTTP {code}")
    time.sleep(3)
    np = api.call("GET", G("/api/nowplaying"))[1]
    rep.check("guest page Up Next has the song", any(pick[0] in json.dumps(x) for x in np.get("requests", [])),
              f"up_next_count {np.get('up_next_count')}")
    rep.note("kiosk with the approved request", d.shot(rep.path("kiosk-upnext")))

    # per-guest limit: with 3 songs already waiting, a guest's next request is refused
    code, r2 = api.call("POST", G("/api/request"),
                        {"customer_id": "e2e-guest-2", "requester_name": "Greedy", "song_ids": pick[1:3]})
    code3, r3 = api.call("POST", G("/api/request"),
                         {"customer_id": "e2e-guest-2", "requester_name": "Greedy", "song_ids": [pick[3]]})
    code4, r4x = api.call("POST", G("/api/request"),
                          {"customer_id": "e2e-guest-2", "requester_name": "Greedy", "song_ids": [pick[0]]})
    rep.check("per-guest limit: 3 waiting songs allowed, the next request refused",
              code == 200 and code3 == 200 and code4 == 429,
              f"2 songs → {code}; 3rd → {code3}; 4th → {code4} {r4x}")
    for r in (r2, r3):
        if (r or {}).get("request_id"):
            code, _ = api.call("POST", A("/api/request/deny"), {"request_id": r["request_id"]})
    rep.check("admin denies free waiting requests", code == 200, f"HTTP {code}")

    # bartender: set PIN → pair → approve → kill
    code, _ = api.call("POST", A("/api/admin/settings"), {"bartender_pin": bartender_pin})
    rep.check("admin sets a bartender PIN", code == 200, f"HTTP {code}")
    code, pr = api.call("POST", "/api/bartender/pair", {"pin": "000000" if bartender_pin != "000000" else "111111",
                                                         "name": "E2E Wrong"})
    rep.check("bartender pairing with a wrong PIN is refused", code in (401, 403), f"HTTP {code}")
    code, pr = api.call("POST", "/api/bartender/pair", {"pin": bartender_pin, "name": "E2E Tender"})
    bt = (pr or {}).get("bartender_id") if code == 200 else None
    rep.check("bartender pairs with the PIN", bool(bt), f"HTTP {code}")
    if bt:
        B = lambda p: f"{p}{'&' if '?' in p else '?'}token={bt}"
        code, r4 = api.call("POST", G("/api/request"),
                            {"customer_id": "e2e-guest-3", "requester_name": "Bar Guest", "song_ids": [pick[1]]})
        code, _ = api.call("POST", B("/api/request/approve"), {"request_id": (r4 or {}).get("request_id")})
        rep.check("bartender approves a request", code == 200, f"HTTP {code}")
        code, ss = api.call("GET", A("/api/bartender/sessions"))
        sess = [x for x in (ss or {}).get("sessions", []) if x.get("name") == "E2E Tender"] if code == 200 else []
        rep.check("admin Sessions lists the bartender", bool(sess), f"HTTP {code}")
        if sess:
            code, _ = api.call("POST", A("/api/bartender/sessions/kill"), {"session_id": sess[0].get("session_id")})
            code2, _ = api.call("GET", B("/api/requests"))
            rep.check("Kill: the bartender's next call is refused", code == 200 and code2 == 401,
                      f"kill HTTP {code}, next call HTTP {code2}")

    # play the requests, then a report
    for _ in range(3):
        api.call("POST", A(f"/api/player/next?s={s}"), {}); time.sleep(2.5)
    code, rp = api.call("POST", A("/api/reports/generate"), {})
    files = [x.get("filename") or x.get("name") for x in (rp or {}).get("reports", [])] if code == 200 else []
    rep.check("report generated", code == 200 and bool(files), f"HTTP {code} created={(rp or {}).get('created')}")
    if files:
        code, body = api.call("GET", A(f"/api/reports/{urllib.request.quote(files[0])}"))
        text = body.decode(errors="replace") if isinstance(body, bytes) else str(body)
        rep.check("report lists the played request", code == 200 and "E2E Guest" in text, f"HTTP {code}, {len(text)} bytes")
    return rep.failed == 0
