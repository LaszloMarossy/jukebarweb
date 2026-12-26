"""End Session from the kiosk (long-press the header → admin PIN → End Session → confirm):
afterwards the old session's admin token, bartender pairing, guest token and request are all
refused, and the wizard is back. Run `wizard` again afterwards for a running kiosk.
"""
from __future__ import annotations

import time

from ..drivers import IOS, Driver, NotFound
from ..report import Report
from .requests import Api, session_token


def run(d: Driver, rep: Report, base: str, pin: str, bartender_pin: str, bar_name: str) -> bool:
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    if d.has("END SESSION") and d.has("Done"):       # left on the kiosk Admin screen
        d.tap("Done", exact=True); time.sleep(2)
    s, shot = session_token(d, rep)
    if not s:
        from .render import bar_link
        jid, rs, shot = bar_link(d, rep)
        if jid:
            return _run_internet(d, rep, jid, rs, pin, bar_name)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    adm = (api.call("POST", "/api/admin/auth", {"pin": pin})[1] or {}).get("token")
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    free_only = api.call("GET", f"/api/nowplaying?s={s}")[1].get("free_only")
    bt = None
    if not free_only:
        api.call("POST", A("/api/admin/settings"), {"bartender_pin": bartender_pin})
        bt = (api.call("POST", "/api/bartender/pair", {"pin": bartender_pin, "name": "End Tender"})[1] or {}).get("bartender_id")
    songs = api.call("GET", f"/api/catalog?s={s}")[1]["songs"]
    code, r = api.call("POST", f"/api/request?s={s}", {"customer_id": "e2e-end", "requester_name": "Left Waiting",
                                                         "song_ids": [songs[0]["id"]]})
    rid = (r or {}).get("request_id")

    if not _end_from_kiosk(d, rep, pin, bar_name):
        return False
    back = d.wait("Step 1 of", 15)
    rep.check("End Session → the wizard is back", back, shot=d.shot(rep.path("after-end")))
    time.sleep(3)

    run.old = dict(adm=adm, bt=bt, s=s, rid=rid, song=songs[0]["id"])
    return rep.failed == 0


def _type_pin(d: Driver, pin: str, field: str) -> None:
    """A masked PIN box that may unlock or clear as the digits arrive: no read-back retries."""
    try:
        d.type(pin, field, verify=False)
    except NotFound:
        pass


def check_old(rep: Report, base: str, old: dict) -> bool:
    """After a new session has started: the old session's credentials mean nothing to it."""
    api = Api(base)
    code, _ = api.call("GET", f"/api/requests?token={old['adm']}")
    rep.check("new session: the old admin token is refused", code == 401, f"HTTP {code}")
    if old.get("bt"):
        code, _ = api.call("GET", f"/api/requests?token={old['bt']}")
        rep.check("new session: the old bartender pairing is refused", code in (401, 503), f"HTTP {code}")
    code, _ = api.call("POST", f"/api/request?s={old['s']}", {"customer_id": "e2e-end2", "requester_name": "Late",
                                                                "song_ids": [old["song"]]})
    rep.check("new session: the old guest link can't request", code in (403, 404), f"HTTP {code}")
    if old.get("rid"):
        code, _ = api.call("GET", f"/api/request/{old['rid']}?s={old['s']}")
        rep.check("new session: the old waiting request is gone", code in (403, 404), f"HTTP {code}")
    return rep.failed == 0


def _end_from_kiosk(d: Driver, rep: Report, pin: str, bar_name: str) -> bool:
    # kiosk: long-press the header → PIN → Admin → End Session → confirm
    try:
        d.long_press(bar_name)
        d.wait("Enter PIN", 5) or d.wait("Admin PIN", 3)
        field = "Enter PIN" if isinstance(d, IOS) else "#0"
        wrong = "".join(str((int(c) % 9) + 1) for c in pin)[:len(pin)]
        _type_pin(d, wrong, field); time.sleep(1.5)
        if len(pin) < 6 and not d.has("Incorrect PIN"):    # 4–5 digits: a wrong try counts on Unlock
            d.tap("Unlock", exact=True); time.sleep(1.5)
        rep.check("kiosk Admin: a wrong PIN shows Incorrect PIN", d.has("Incorrect PIN"),
                  shot=d.shot(rep.path("kiosk-wrong-pin")))
        _type_pin(d, pin, field); time.sleep(2)
        rep.check(f"kiosk Admin: the right {len(pin)}-digit PIN unlocks (B102)", d.wait("END SESSION", 6))
        rep.note("kiosk Admin open", d.shot(rep.path("kiosk-admin")))
        if isinstance(d, IOS):
            d.tap("End Session", exact=True)       # the button's own label; "END SESSION" is its caption
        else:
            d.tap_above("END SESSION")             # Android: the ■ button above the caption
        time.sleep(1.2)
        if isinstance(d, IOS) and d.alert_text():
            d.alert_tap("End Session")
        else:
            d.tap("End Session", exact=True)
    except NotFound as e:
        rep.check(f"End Session from the kiosk: {e}", False, " | ".join(d.texts()[:25]), d.shot(rep.path("end-failed")))
        return False
    return True


def _run_internet(d: Driver, rep: Report, jid: str, s: str, pin: str, bar_name: str) -> bool:
    """Internet session: End Session unregisters the bar on jukebars.com at once."""
    import hashlib
    from .render import RELAY
    rep.check("Internet session: kiosk QR points at jukebars.com", True)
    api = Api(RELAY)
    R = lambda p: f"/api/bar/{jid}{p}{'&' if '?' in p else '?'}s={s}"
    adm = (api.call("POST", R("/authenticate"), {"pin_hash": hashlib.sha256(pin.encode()).hexdigest(),
                                                 "role": "admin"})[1] or {})
    adm = adm.get("token") if isinstance(adm, dict) else None
    rep.check("relay admin sign-in before End Session", bool(adm))
    if not _end_from_kiosk(d, rep, pin, bar_name):
        return False
    rep.check("End Session → the wizard is back", d.wait("Step 1 of", 15), shot=d.shot(rep.path("after-end")))
    time.sleep(8)                                   # unregister is retried up to 4×
    code, _ = api.call("GET", R(f"/requests?token={adm}"))
    rep.check("jukebars.com: the old admin token is refused", code in (401, 403, 404), f"HTTP {code}")
    code, _ = api.call("GET", R("/catalog"))
    rep.check("jukebars.com: the old guest link is gone", code in (403, 404), f"HTTP {code}")
    run.old = None
    return rep.failed == 0
