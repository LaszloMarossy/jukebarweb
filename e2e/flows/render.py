"""The jukebars.com pages of an Internet session, in headless Chromium (phone-sized): guest
request, admin sign-in + approve, bartender pairing. The host stays the source of truth, so each
change is also checked on the kiosk's own LAN API after its next 5 s sync.
Needs the kiosk running an Internet session (wizard --profile licensed-internet).
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import time

from playwright.sync_api import sync_playwright

from ..drivers import Driver
from ..report import Report
from .requests import Api
from .web import PHONE, _shot

RELAY = "https://jukebars.com"


def bar_link(d: Driver, rep: Report) -> tuple[str | None, str | None, str]:
    shot = d.shot(rep.path("kiosk-qr"))
    out = subprocess.run(["zbarimg", "-q", shot], capture_output=True, text=True).stdout
    for q in out.split():
        m = re.search(r"jukebars\.com/bar/([^?/\s]+)\?s=([^&\s]+)", q)
        if m:
            return m.group(1), m.group(2), shot
    return None, None, shot


def _until(fn, secs=20, step=2):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return fn()


def run(d: Driver, rep: Report, lan: str, admin_pin: str, bartender_pin: str, bar_name: str) -> bool:
    """`lan` is unused: in an Internet session the kiosk runs no LAN server; the relay carries
    the host's own echo, so the checks read it there after the next sync."""
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    jid, s, shot = bar_link(d, rep)
    if not rep.check("kiosk QR points at jukebars.com/bar/…", bool(jid), shot=shot):
        return False
    relay = Api(RELAY)
    R = lambda p: f"/api/bar/{jid}{p}{'&' if '?' in p else '?'}s={s}"
    sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
    code, a0 = relay.call("POST", R("/authenticate"), {"pin_hash": sha(admin_pin), "role": "admin"})
    adm = (a0 or {}).get("token") if isinstance(a0, dict) else None
    if not rep.check("relay admin sign-in (API)", bool(adm), f"HTTP {code}"):
        return False
    T = lambda p: R(p) + f"&token={adm}"
    reqs = lambda: (relay.call("GET", T("/requests"))[1] or {})
    code, cat = relay.call("GET", R("/catalog"))
    songs = (cat or {}).get("catalog", []) if code == 200 else []
    rep.check("relay has the bar's catalog", len(songs) >= 3, f"HTTP {code}, {len(songs)} songs")
    disp = relay.call("GET", R("/display"))[1] or {}
    np = disp.get("now_playing") or {}
    playing = str(np.get("persistent_id") or np.get("id") or "")
    song = next((x for x in songs if str(x.get("id")) != playing and "'" not in x.get("title", "")), None)
    if not song:
        return rep.check("a song to request", False)

    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            # ── guest ───────────────────────────────────────────────────────────
            g = b.new_page(**PHONE)
            g.goto(f"{RELAY}/bar/{jid}?s={s}"); g.wait_for_timeout(3500)
            rep.check("guest page on jukebars.com: bar name", bar_name in g.inner_text("body"), "",
                      _shot(g, rep, "guest-home"))
            g.get_by_text("Browse & Request").first.click(); g.wait_for_timeout(1200)
            g.get_by_placeholder("Search songs or artists…").fill(song["title"]); g.wait_for_timeout(1500)
            g.get_by_text(f"{song['title']} — {song['artist']}").first.click(); g.wait_for_timeout(800)
            g.get_by_placeholder("Your name").fill("Render Guest")
            g.locator("button", has_text=re.compile(r"^\s*Submit")).first.click(); g.wait_for_timeout(3000)
            rep.check("guest page: request submitted", "submitted" in g.inner_text("body").lower(), "",
                      _shot(g, rep, "guest-submitted"))
            find = lambda: next((x for x in reqs().get("requests", []) if x.get("requester_name") == "Render Guest"), None)
            req = _until(find, 15)
            auto = bool(req) and req.get("status") != "pending"
            rep.check("the request is listed for staff" + (" (auto-accepted: Up Next)" if auto else " (to approve)"),
                      bool(req), f"status {req.get('status') if req else None}")
            if auto:
                req = None

            # ── admin ───────────────────────────────────────────────────────────
            a = b.new_page(**PHONE)
            a.goto(f"{RELAY}/admin/{jid}?s={s}"); a.wait_for_timeout(2500)
            a.fill("#pin-input", admin_pin); a.click("#pin-btn"); a.wait_for_timeout(4000)
            ok = a.get_by_text("Render Guest").count() > 0
            rep.check("admin page: signed in, the request is listed", ok, "", _shot(a, rep, "admin-requests"))
            if ok and req:
                a.evaluate("""() => { const rows=[...document.querySelectorAll('*')].filter(e=>e.childElementCount
                    && e.innerText && e.innerText.includes('Render Guest') && e.querySelector('button'));
                    const row=rows.sort((x,y)=>x.innerText.length-y.innerText.length)[0];
                    [...row.querySelectorAll('button')].find(x=>x.textContent.trim()==='✓').click(); }""")
                st = lambda: next((x.get("status") for x in reqs().get("requests", [])
                                   if x.get("id", x.get("request_id")) == req.get("id", req.get("request_id"))
                                   and x.get("status") != "pending"), None)
                got = _until(st, 25)
                rep.check("admin ✓ → approved (the kiosk's echo)", got in ("approved", "approved_jump", "playing", "played"),
                          f"status {got}", _shot(a, rep, "admin-approved"))
            for tab in ("Actions", "Reports", "Sessions"):
                loc = a.locator(f"[onclick=\"switchTab('{tab.lower()}')\"]")
                if loc.count() and loc.first.is_visible():
                    loc.first.click(); a.wait_for_timeout(1200)
                    path = rep.path(f"admin-{tab}"); a.screenshot(path=path, full_page=True)
                    rep.note(f"admin page: {tab} tab", path)
                    if tab == "Actions":
                        manual = "active" in (a.get_attribute("#am-label-manual", "class") or "")
                        mx, rs = a.input_value("#am-max-input"), a.input_value("#am-restart-input")
                        rep.check("Actions: auto-manage reads Manually, Stop at / Resume at 10 / 5",
                                  manual and (mx, rs) == ("10", "5"), f"manual {manual}, {mx} / {rs}")

            # ── bartender ───────────────────────────────────────────────────────
            code, _ = relay.call("POST", T("/settings"), {"bartender_pin_hash": sha(bartender_pin)})
            on = _until(lambda: relay.call("GET", f"/bartender/{jid}")[0] == 200, 25)
            if not rep.check("bartender PIN set from admin reaches the kiosk and back", on, f"settings HTTP {code}"):
                return rep.failed == 0
            t = b.new_page(**PHONE)
            t.goto(f"{RELAY}/bartender/{jid}?s={s}"); t.wait_for_timeout(2500)
            t.fill("#name-input", "Render Tender"); t.fill("#pin-input", bartender_pin)
            t.click("#pin-btn"); t.wait_for_timeout(5000)
            m = re.search(r"Up Next: (\d+) songs?", t.inner_text("body"))
            want = reqs().get("up_next_count")
            rep.check("bartender page: paired, Up Next line matches the kiosk",
                      bool(m) and (want is None or int(m.group(1)) == want),
                      f"page {m.group(0) if m else 'no Up Next line'}; kiosk {want}", _shot(t, rep, "bartender"))
            g.wait_for_timeout(3000)
            rep.note("guest page after approval", _shot(g, rep, "guest-after"))
        finally:
            b.close()
    return rep.failed == 0
