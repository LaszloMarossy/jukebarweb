"""Tip the bar with a Stripe TEST card, then the kiosk pop-up, Admin list and report.

Needs TIP_LINK (a buy.stripe.com/test_… Payment Link) in .env.local, and the wizard run with
STRIPE_SK_TEST so the kiosk watches for tips. Refuses anything but a test link. Started by the
user; Claude never reads .env.local.
"""
from __future__ import annotations

import re
import time

from playwright.sync_api import sync_playwright

from ..drivers import Driver
from ..report import Report
from .requests import Api, session_token

TEST_CARD = ("4242 4242 4242 4242", "12 / 34", "123")   # Stripe's published test card


def run(d: Driver, rep: Report, base: str, pin: str, tip_link: str, amount: str = "200") -> bool:
    if not re.match(r"^https://buy\.stripe\.com/test_", tip_link or ""):
        return rep.check("TIP_LINK is a Stripe TEST Payment Link (buy.stripe.com/test_…)", False)
    if not d.wait_in_app():
        return rep.check("app under test not in front — stopped (nothing recorded)", False)
    s, shot = session_token(d, rep)
    api = Api(base)
    adm = (api.call("POST", "/api/admin/auth", {"pin": pin})[1] or {}).get("token")
    before = len(api.call("GET", f"/api/requests?token={adm}")[1].get("tips") or [])
    name, msg = "E2E Tipper", f"Scripted {time.strftime('%H:%M')}"

    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            pg.goto(tip_link); pg.wait_for_timeout(4000)
            def fill(label_re, value):
                loc = pg.get_by_label(re.compile(label_re, re.I))
                if loc.count():
                    loc.first.fill(value); return True
                return False
            fill(r"^(amount|price|pay what)", amount) or fill(r"amount", amount)
            fill(r"^name$", name); fill(r"message", msg)
            fill(r"^email", "e2e@example.com")
            fill(r"card number", TEST_CARD[0]); fill(r"expiration|expiry|mm ?/ ?yy", TEST_CARD[1])
            fill(r"cvc|security code", TEST_CARD[2]); fill(r"cardholder|name on card", name)
            fill(r"zip|postal", "10001")
            rep.note("Stripe test checkout filled", _shot(pg, rep, "stripe-filled"))
            pg.get_by_role("button", name=re.compile(r"^(pay|tip|donate|support)", re.I)).first.click()
            pg.wait_for_timeout(9000)
            rep.note("after paying", _shot(pg, rep, "stripe-paid"))
        finally:
            b.close()

    seen = d.wait("tipped the bar", 90)          # TipWatcher polls Stripe every 20 s
    rep.check("kiosk shows the tip pop-up", seen, shot=d.shot(rep.path("kiosk-tip")) if seen else None)
    lst = api.call("GET", f"/api/requests?token={adm}")[1].get("tips") or []
    rep.check("Admin tip list has the new tip with name and message",
              len(lst) > before and any(name in str(t) and msg in str(t) for t in lst), f"{len(lst)} tips")
    return rep.failed == 0


def _shot(page, rep: Report, name: str) -> str:
    path = rep.path(name)
    page.screenshot(path=path)
    return path
