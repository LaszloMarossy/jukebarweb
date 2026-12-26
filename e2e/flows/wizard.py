"""Setup wizard, both apps, both editions: walks the steps by their caption
("Step 3 of 12 · Music rights") and answers each from a profile.

Profile keys: kiosk ("Remote Only" | "Local Only" | "Local + Remote"), network ("Bar WiFi" |
"Hotspot" | "Internet"), mode ("Licensed music" | "Personal" | "Soundtrack + own music"),
bar_name, pin, tip_link, stripe_sk (optional), approval (Personal: "Approve each request" …).
An unknown step stops the run with a screenshot and its texts, so a changed wizard is noticed.
"""
from __future__ import annotations

import re
import time

from ..drivers import Driver, NotFound
from ..report import Report


def _next(d: Driver) -> None:
    for label in ("Next →", "Next  →", "Next"):
        try:
            return d.tap_scrolling(label, exact=True, swipes=3)
        except NotFound:
            continue
    raise NotFound("no Next button")


def _title(caption: str) -> str:
    return caption.split(" · ", 1)[1].strip()


class Wizard:
    def __init__(self, d: Driver, rep: Report, profile: dict, platform: str, device: dict):
        self.d, self.rep, self.p, self.platform, self.dev = d, rep, profile, platform, device

    # ── step handlers ────────────────────────────────────────────────────────────────────
    def kiosk_mode(self):
        self.d.tap(self.p["kiosk"], exact=True)

    def customer_connection(self):
        target = self.p["network"]
        if target == "Internet":
            target = "Internet / Relay"           # card title on both platforms
        try:
            self.d.tap_scrolling(target, exact=True, swipes=4)
        except NotFound:                   # the card list may be scrolled past it (Internet is first)
            for _ in range(3):
                self.d.swipe_down()
            self.d.tap_scrolling(target, exact=True, swipes=4)
        time.sleep(1)


    def choose_a_mode(self):
        self.d.tap(self.p["mode"], exact=False)
        if self.d.step_caption() and "Choose a mode" in self.d.step_caption():
            _next(self.d)

    def music_rights(self):
        box = "won't charge for requests" if self.p["mode"] == "Personal" else "I own or have"
        self.d.tap_scrolling(box, swipes=4)
        if "Square" in self.d.texts():            # iOS: the checkbox itself (an unticked "Square")
            self.d.tap("Square", exact=True)
        _next(self.d)

    def own_music_files(self):
        for name in self.dev.get("music_folder", []):
            self.d.tap_scrolling(name, exact=True, swipes=4)
        self.d.tap_scrolling("Use Folder", swipes=2)

    def playlist(self):
        self.d.tap_scrolling(self.dev["playlist"], exact=False, swipes=6)
        if self.d.step_caption() and "Playlist" in self.d.step_caption():
            _next(self.d)

    def bar_name(self):
        if self.d.has("Tap to change"):
            self.d.tap("Tap to change")
        self.d.type(self.p["bar_name"], "#0")          # the step's only box
        self.d.hide_keyboard(); time.sleep(1)
        if self.p["bar_name"] not in self.d.field_values():
            raise NotFound(f"bar name didn't read back as {self.p['bar_name']!r}")
        _next(self.d)
        for _ in range(10):                       # the old page's field must be gone before the PIN
            if "Bar name" not in (self.d.step_caption() or ""):
                break
            time.sleep(0.5)
        time.sleep(1.5)

    def admin_pin(self):
        pin = self.p["pin"]
        self.d.wait("Admin PIN", 5); time.sleep(1)
        self.d.type(pin, "#0")
        try:
            self.d.type(pin, "#1")
        except NotFound:
            pass
        self.d.hide_keyboard()
        _next(self.d)

    def tips(self):
        if self.d.has("Tap to change"):      # saved link/key shown masked: keep them
            self.rep.note("Tips: saved Payment Link and key kept")
            return
        if self.p.get("tip_link"):
            self.d.hide_keyboard()
            for _ in range(3):                               # start from the top of the step
                self.d.swipe_down()
            for attempt in range(8):                         # small screens: switch below the fold
                try:
                    self.d.set_switch("QR code", True)       # boxes appear only when it's on
                    break
                except NotFound:
                    self.d.hide_keyboard(); self.d.nudge_up()
            else:
                raise NotFound(f"{self.d.name}: no tip switch — {" | ".join(self.d.texts())[:300]}")
            time.sleep(1)
            for attempt in range(8):
                try:
                    self.d.type(self.p["tip_link"], "buy.stripe.com", verify=False)
                    break
                except NotFound:
                    self.d.hide_keyboard(); self.d.nudge_up()
            else:
                raise NotFound(f"{self.d.name}: no Payment Link box — {" | ".join(self.d.texts())[:300]}")
            self.rep.note("Tips: Payment Link entered", self.d.shot(self.rep.path("tips-link")))
        if self.p.get("stripe_sk"):
            for attempt in range(8):
                try:
                    self.d.type(self.p["stripe_sk"], "sk_", verify=False)
                    break
                except NotFound:
                    self.d.hide_keyboard(); self.d.nudge_up()
            else:
                raise NotFound(f"{self.d.name}: no secret key box — {" | ".join(self.d.texts())[:300]}")
        self.d.hide_keyboard()
        _next(self.d)

    def payment_methods(self):
        def sw(label, on):
            try:
                return self.d.set_switch(label, on)
            except NotFound:
                self.d.swipe_up()
                return self.d.set_switch(label, on)
        was_s = sw("Stripe", bool(self.p.get("stripe")))
        was_b = sw("bartender", bool(self.p.get("bartender")))
        self.rep.note(f"payment defaults: Stripe {'on' if was_s else 'off'}, bartender {'on' if was_b else 'off'}")
        if not self.p.get("stripe") and self.p["kiosk"] != "Local Only":
            self.rep.check("Stripe off: the step says what Stripe needs (B100)", self.d.has("To take card payments"))
        if self.p.get("fresh"):
            self.rep.check("fresh install: Stripe starts off (user, 2026-12-26)", not was_s)
        _next(self.d)

    def stripe_keys(self):  # noqa: C901
        if not self.p.get("stripe"):            # resumed here from an earlier run: go turn Stripe off
            for _ in range(3):
                self.d.tap("Back"); time.sleep(1)
                if "Payment methods" in (self.d.step_caption() or ""):
                    return self.payment_methods()
            raise NotFound("couldn't get back to Payment methods")
        self.d.type(self.p["stripe_pk"], "pk_", verify=False)
        self.d.type(self.p["stripe_sk"], "sk_", verify=False)
        self.d.hide_keyboard()
        _next(self.d)

    def request_approval(self):
        if self.p.get("approval"):
            try:
                self.d.set_switch(self.p["approval"], True)
            except NotFound:
                self.d.swipe_up(); self.d.set_switch(self.p["approval"], True)
        _next(self.d)

    def screen_security(self):
        for label in ("Skip and finish", "Finish", "Launch", "Next →", "Next"):
            try:
                return self.d.tap_scrolling(label, exact=True, swipes=3)
            except NotFound:
                continue
        raise NotFound("no Finish/Skip on Screen security")

    HANDLERS = {
        "Kiosk mode": kiosk_mode,
        "Customer connection": customer_connection,
        "Connection": customer_connection,            # iOS caption
        "Choose a mode": choose_a_mode,
        "Music rights": music_rights,
        "Own music files": own_music_files,
        "Playlist": playlist,
        "Music library access": lambda s: s.d.tap("Allow Access", exact=True),   # then iOS asks
        "Bar name": bar_name,
        "Admin PIN": admin_pin,
        "Request limits": lambda s: _next(s.d),
        "Payment methods": payment_methods,
        "Stripe keys": stripe_keys,
        "Prices": lambda s: _next(s.d),
        "Tips": tips,
        "Request approval": request_approval,
        "Screen security": screen_security,
    }

    # ── loop ─────────────────────────────────────────────────────────────────────────────
    def run(self, max_steps: int = 20) -> bool:
        last, same = None, 0
        for _ in range(max_steps):
            self.allow_app_permissions()
            if not self.d.wait_in_app():
                return self.rep.check("another app came to the front — stopped (nothing recorded)", False)
            if self.skip_spotify():
                continue
            cap = self.d.step_caption()
            if cap is None:
                self.rep.check("wizard finished", True, shot=self.d.shot(self.rep.path("admin-summary")))
                return self.launch_kiosk()
            title = _title(cap)
            same = same + 1 if cap == last else 0
            if same >= 2:
                return self.rep.check(f"wizard stuck on {cap}", False, " | ".join(self.d.texts()[:25]),
                                      self.d.shot(self.rep.path("stuck")))
            last = cap
            if self.p["mode"] == "Personal" and title in ("Payment methods", "Prices", "Tips", "Stripe keys"):
                self.rep.check(f"Personal never shows {title} (B101)", False, shot=self.d.shot(self.rep.path("personal-payments")))
            h = self.HANDLERS.get(title)
            if h is None:
                return self.rep.check(f"unknown wizard step: {cap}", False, " | ".join(self.d.texts()[:30]),
                                      self.d.shot(self.rep.path("unknown-step")))
            self.rep.note(cap, self.d.shot(self.rep.path(title)))
            try:
                h(self)
            except NotFound as e:
                return self.rep.check(f"{cap}: {e}", False, " | ".join(self.d.texts()[:30]),
                                      self.d.shot(self.rep.path("not-found")))
            time.sleep(1.2)
            if self.d.step_caption() == cap:      # a choice that doesn't move on by itself
                try:
                    _next(self.d); time.sleep(1.2)
                except NotFound:
                    pass
        return self.rep.check("wizard: too many steps", False)

    def skip_spotify(self) -> bool:
        """Android Personal: the Spotify screens are skipped and never screenshotted or recorded
        (Spotify's terms keep its content out of AI tools; the script tests with own files)."""
        texts = self.d.texts()
        if "Skip Spotify  →" in texts or any(t.startswith("Skip Spotify") for t in texts):
            self.d.tap("Skip Spotify"); self.rep.note("Spotify connect screen → Skip Spotify (not recorded)")
            time.sleep(1.5); return True
        cap = next((t for t in texts if re.match(r"Step \d+ of \d+ · Spotify", t)), None)
        if cap:
            self.d.tap("Skip", exact=True); self.rep.note(f"{cap} → Skip (not recorded)")
            time.sleep(1.5); return True
        return False

    def allow_app_permissions(self):
        """iOS asks the app under test for Apple Music / local network access on a fresh install."""
        txt = getattr(self.d, "alert_text", lambda: None)()
        if not txt:
            return
        for b in ("Allow", "OK", "Allow While Using App"):
            if b in self.d.alert_buttons():
                self.rep.note(f"iOS permission prompt: {txt[:80]} → {b}")
                self.d.alert_tap(b); time.sleep(1); return

    def launch_kiosk(self) -> bool:
        """Admin summary → Done → kiosk; the request QR must point at this device's server."""
        import subprocess
        try:
            self.d.tap("Done", exact=True)
        except NotFound:
            pass
        time.sleep(4)
        if self.p["kiosk"] != "Remote Only" and self.platform == "android":
            # Local Only / Local + Remote: Android asks the person to pin the app (Screen Pinning)
            from .. import assist
            ok = self.d.pinned() or assist.ask_user("Tap 'Pin' on the tablet's screen-pinning prompt",
                                                    until=self.d.pinned, timeout=300)
            self.rep.check("Local kiosk: the app is pinned to the screen", ok)
        if not self.d.wait_in_app():
            return self.rep.check("another app came to the front — stopped (nothing recorded)", False)
        shot = self.d.shot(self.rep.path("kiosk"))
        qrs = subprocess.run(["zbarimg", "-q", shot], capture_output=True, text=True).stdout.split()
        qrs = [q.split(":", 1)[1] for q in qrs if ":" in q]
        want = f"http://{self.dev['lan_ip']}:{self.p['port']}/request?s=" if self.p["network"] != "Internet" \
            else "https://jukebars.com/bar/"
        req = [q for q in qrs if q.startswith(want)]
        if req:
            self.session_token = req[0].split("s=", 1)[1]
        shown = [q.split("?")[0] for q in qrs]
        return self.rep.check("kiosk shows the request QR", bool(req) or self.p["kiosk"] == "Local Only",
                              f"QR codes: {shown}", shot)
