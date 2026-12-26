"""The WiFi web pages in a real browser (headless Chromium, phone-sized): guest request through
the page's own UI, admin sign-in and approve, bartender pairing and its Up Next line.
Same element ids on both hosts' pages, so it runs against the tablet and the iPhone.
Run with the jukebarweb .venv (Playwright lives there).
"""
from __future__ import annotations

import re
import time

from playwright.sync_api import sync_playwright

from ..drivers import Driver
from ..report import Report
from .requests import Api, session_token

PHONE = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)


def run(d: Driver, rep: Report, base: str, admin_pin: str, bartender_pin: str, bar_name: str) -> bool:
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    s, shot = session_token(d, rep)
    if not rep.check("session token from the kiosk QR", bool(s), shot=shot):
        return False
    api = Api(base)
    adm = (api.call("POST", "/api/admin/auth", {"pin": admin_pin})[1] or {}).get("token")
    if not rep.check("admin PIN accepted", bool(adm)):
        return False
    A = lambda p: f"{p}{'&' if '?' in p else '?'}token={adm}"
    for x in api.call("GET", A("/api/requests"))[1].get("requests", []):      # start clean
        if x.get("status") == "pending" and x.get("payment_method") == "free":
            api.call("POST", A("/api/request/deny"), {"request_id": x["request_id"]})
    np = api.call("GET", f"/api/nowplaying?s={s}")[1]
    songs = api.call("GET", f"/api/catalog?s={s}")[1]["songs"]
    song = next(x for x in songs if x["id"] != np.get("persistent_id") and "'" not in x["title"])

    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            # ── guest page ────────────────────────────────────────────────────────────
            g = b.new_page(**PHONE)
            g.goto(f"{base}/request?s={s}")
            g.wait_for_timeout(2500)
            body = g.inner_text("body")
            rep.check("guest page: bar name and now playing", bar_name in body and np.get("title", "") in body,
                      f"bar {bar_name!r} {'✓' if bar_name in body else '✗'}, title {np.get('title')!r}",
                      _shot(g, rep, "guest-home"))
            g.get_by_text("Browse & Request").click(); g.wait_for_timeout(1000)
            g.get_by_placeholder("Search songs or artists…").fill(song["title"]); g.wait_for_timeout(1200)
            g.get_by_text(f"{song['title']} — {song['artist']}").first.click(); g.wait_for_timeout(800)
            g.get_by_placeholder("Your name").fill("Web Guest")
            g.locator("button", has_text=re.compile(r"^\s*Submit")).first.click(); g.wait_for_timeout(2500)
            body = g.inner_text("body")
            rep.check("guest page: request submitted through the page", "submitted" in body.lower(),
                      "", _shot(g, rep, "guest-submitted"))

            # ── admin page ────────────────────────────────────────────────────────────
            a = b.new_page(**PHONE)
            a.goto(f"{base}/admin"); a.wait_for_timeout(1500)
            a.fill("#pin-input", admin_pin); a.click("#pin-btn"); a.wait_for_timeout(3000)
            ok = a.get_by_text("Web Guest").count() > 0
            rep.check("admin page: signed in, the guest's request is listed", ok, "", _shot(a, rep, "admin-requests"))
            if ok:
                a.evaluate("""() => { const rows=[...document.querySelectorAll('*')].filter(e=>e.childElementCount
                    && e.innerText && e.innerText.includes('Web Guest') && e.querySelector('button'));
                    const row=rows.sort((x,y)=>x.innerText.length-y.innerText.length)[0];
                    [...row.querySelectorAll('button')].find(x=>x.textContent.trim()==='✓').click(); }""")
                time.sleep(4)
                np2 = api.call("GET", f"/api/nowplaying?s={s}")[1]
                rep.check("admin page: ✓ approves it — guest Up Next has the song",
                          any(song["id"] in str(x) for x in np2.get("requests", [])),
                          f"up_next_count {np2.get('up_next_count')}", _shot(a, rep, "admin-approved"))
            for tab in ("Actions", "Reports", "Sessions"):
                loc = a.locator(f"[onclick=\"switchTab('{tab.lower()}')\"]")
                if loc.count() and loc.first.is_visible():     # Personal hides Reports
                    loc.first.click(); a.wait_for_timeout(1200)
                    rep.note(f"admin page: {tab} tab", _shot(a, rep, f"admin-{tab}"))
            g.wait_for_timeout(5500)
            rep.note("guest page after approval (Up Next badge)", _shot(g, rep, "guest-upnext"))

            # ── bartender page (none in Personal) ─────────────────────────────────────
            if np.get("free_only"):
                return rep.failed == 0
            code, _ = api.call("POST", A("/api/admin/settings"), {"bartender_pin": bartender_pin})
            t = b.new_page(**PHONE)
            t.goto(f"{base}/bartender"); t.wait_for_timeout(1500)
            t.fill("#inp-name", "Web Tender"); t.fill("#inp-pin", bartender_pin); t.click("#pair-btn")
            t.wait_for_timeout(3500)
            body = t.inner_text("body")
            m = re.search(r"Up Next: (\d+) songs?", body)
            want = api.call("GET", A("/api/requests"))[1].get("up_next_count")
            rep.check("bartender page: paired, Up Next line matches the host", bool(m) and int(m.group(1)) == want,
                      f"page {m.group(0) if m else 'no Up Next line'}; host {want}", _shot(t, rep, "bartender"))
        finally:
            b.close()
    return rep.failed == 0


def _shot(page, rep: Report, name: str) -> str:
    path = rep.path(name)
    page.screenshot(path=path)
    return path
