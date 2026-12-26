"""Device drivers for the scripted final round.

Android: adb + uiautomator (no extra installs). iOS: WebDriverAgent over iproxy on port 8100
(start it as in e2e/README.md). Both expose the same small interface so a flow can run on either:

    d.texts()            visible labels, top to bottom
    d.has(text)          a visible label contains text (case-sensitive)
    d.tap(text)          tap the first element whose label equals text (exact=True) or contains it
    d.wait(text, secs)   wait until has(text)
    d.type(text, field)  type into the field whose hint/placeholder/label contains `field`
    d.shot(path)         screenshot to a PNG
    d.swipe_up(), d.back()
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
import urllib.request
import xml.etree.ElementTree as ET

ADB = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")


class NotFound(AssertionError):
    pass


class Driver:
    name = "?"

    def texts(self) -> list[str]: ...
    def tap(self, text: str, exact: bool = False, timeout: float = 8) -> None: ...
    def type(self, text: str, field: str, verify: bool = True) -> None: ...
    def shot(self, path: str) -> str: ...
    def swipe_up(self) -> None: ...
    def swipe_down(self) -> None: ...
    def nudge_up(self) -> None: ...
    def back(self) -> None: ...

    def in_app(self) -> bool:
        """True when the app under test is in front (never read or screenshot another app)."""
        return True

    def wait_in_app(self, timeout: float = 12) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.in_app():
                return True
            time.sleep(1)
        return False

    def field_values(self) -> list[str]:
        return []

    def long_press(self, text: str, secs: float = 1.5) -> None: ...

    def has(self, text: str) -> bool:
        return any(text in t for t in self.texts())

    def wait(self, text: str, timeout: float = 15) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.has(text):
                return True
            time.sleep(0.7)
        return False

    def wait_any(self, texts: list[str], timeout: float = 15) -> str | None:
        end = time.time() + timeout
        while time.time() < end:
            seen = self.texts()
            for t in texts:
                if any(t in s for s in seen):
                    return t
            time.sleep(0.7)
        return None

    def tap_scrolling(self, text: str, exact: bool = False, swipes: int = 4) -> None:
        for _ in range(swipes + 1):
            try:
                return self.tap(text, exact=exact, timeout=1.5)
            except NotFound:
                self.swipe_up()
        raise NotFound(f"{self.name}: no element {'==' if exact else '~'} {text!r} after scrolling")

    def step_caption(self) -> str | None:
        for t in self.texts():
            if re.match(r"Step \d+ of \d+ · ", t):
                return t
        return None


# ── Android ──────────────────────────────────────────────────────────────────────────────────
class Android(Driver):
    def __init__(self, serial: str, package: str):
        self.serial, self.package, self.name = serial, package, f"android:{package}"

    def adb(self, *args: str, check: bool = True, binary: bool = False):
        r = subprocess.run([ADB, "-s", self.serial, *args], capture_output=True, check=check)
        return r.stdout if binary else r.stdout.decode(errors="replace")

    # app lifecycle
    def fresh_install(self, apk: str, grant: list[str] = ()) -> None:
        """Uninstall (wipes all app data, like a new user) and install the APK."""
        self.adb("uninstall", self.package, check=False)
        self.adb("install", "-r", "-g", apk)   # -g grants the runtime permissions it declares
        for p in grant:
            self.adb("shell", "pm", "grant", self.package, p, check=False)

    def launch(self) -> None:
        self.adb("shell", "monkey", "-p", self.package, "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(2)

    def stop(self) -> None:
        self.adb("shell", "am", "force-stop", self.package)

    def in_app(self) -> bool:
        out = self.adb("shell", "dumpsys", "window", check=False)
        m = re.search(r"mCurrentFocus=.*?\s([\w.]+)/", out)
        return bool(m and m.group(1) == self.package)

    # screen
    def _nodes(self):
        for _ in range(3):
            self.adb("shell", "uiautomator", "dump", "/sdcard/e2e.xml", check=False)
            x = self.adb("shell", "cat", "/sdcard/e2e.xml", check=False)
            i = x.find("<?xml")
            if i >= 0:
                try:
                    root = ET.fromstring(x[i:].strip())
                    break
                except ET.ParseError:
                    pass
            time.sleep(0.5)
        else:
            return []
        out = []
        for n in root.iter("node"):
            label = n.get("text") or n.get("content-desc") or ""
            m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
            if not m:
                continue
            a, b, c, d = map(int, m.groups())
            out.append({"label": label, "hint": n.get("hint", ""), "cls": n.get("class", ""),
                        "xy": ((a + c) // 2, (b + d) // 2), "area": (c - a) * (d - b),
                        "checked": n.get("checked") == "true", "checkable": n.get("checkable") == "true", "password": n.get("password") == "true", "focused": n.get("focused") == "true", "enabled": n.get("enabled") == "true"})
        return out

    def texts(self) -> list[str]:
        seen, out = set(), []
        for n in self._nodes():
            t = n["label"].strip()
            if t and t not in seen:
                seen.add(t); out.append(t)
        return out

    def find(self, text: str, exact: bool = False):
        for n in self._nodes():
            lab = n["label"].strip()
            if (lab == text) if exact else (text in lab):
                return n
        return None

    def tap(self, text: str, exact: bool = False, timeout: float = 8) -> None:
        end = time.time() + timeout
        while True:
            n = self.find(text, exact)
            if n:
                self.adb("shell", "input", "tap", str(n["xy"][0]), str(n["xy"][1]))
                time.sleep(0.6)
                return
            if time.time() > end:
                raise NotFound(f"{self.name}: no element {'==' if exact else '~'} {text!r}")
            time.sleep(0.7)

    def type(self, text: str, field: str, verify: bool = True) -> None:
        # An open keyboard can cover the next field: the tap would land on the keyboard and the
        # text go into the previous field (a secret key replaced the Payment Link that way).
        self.hide_keyboard()
        fields = [n for n in self._nodes() if n["cls"].endswith("EditText")]
        n = next((f for f in fields if field in f["hint"] or field in f["label"]), None)
        if n is None and not field.startswith("#"):    # Compose: the placeholder is its own text on the box
            ph = next((t for t in self._nodes() if not t["cls"].endswith("EditText") and field in t["label"]
                       and any(abs(t["xy"][1] - f["xy"][1]) < 40 for f in fields)), None)
            if ph:
                n = min(fields, key=lambda f: abs(f["xy"][1] - ph["xy"][1]))
        if n is None and field.startswith("#") and len(fields) > int(field[1:]):
            n = fields[int(field[1:])]                 # "#0", "#1": the n-th text field
        if n is None and len(fields) == 1:
            n = fields[0]
        if n is None:
            raise NotFound(f"{self.name}: no text field like {field!r}")
        idx = fields.index(n)
        for attempt in range(3):
            self.adb("shell", "input", "tap", str(n["xy"][0]), str(n["xy"][1]))
            time.sleep(0.6)
            now = [f for f in self._nodes() if f["cls"].endswith("EditText")]
            if idx < len(now) and not now[idx]["focused"]:
                raise NotFound(f"{self.name}: field {field!r} didn't take focus — not typing")
            self.adb("shell", "input", "keyevent", "KEYCODE_MOVE_END")
            self.adb("shell", "input", "keyevent", *(["KEYCODE_DEL"] * (len(n["label"]) + 4)))
            if text:
                self.adb("shell", "input", "text", text.replace(" ", "%s"))
            time.sleep(0.6)
            if not verify:              # e.g. a PIN box that unlocks and closes as it fills
                return
            now = [f for f in self._nodes() if f["cls"].endswith("EditText")]
            if idx >= len(now):
                return
            got = now[idx]
            # read back (a masked PIN field reads as dots: compare its length)
            if (got["password"] and len(got["label"]) == len(text)) or got["label"] == text:
                return
            n = got
        raise NotFound(f"{self.name}: typing into {field!r} didn't stick (reads {n['label']!r})")

    def long_press(self, text: str, secs: float = 1.5) -> None:
        n = self.find(text)
        if n is None:
            raise NotFound(f"{self.name}: no element ~ {text!r}")
        x, y = map(str, n["xy"])
        self.adb("shell", "input", "swipe", x, y, x, y, str(int(secs * 1000))); time.sleep(1)

    def tap_above(self, text: str, dy: int = 70) -> None:
        """Tap just above a caption (a button whose label sits underneath it)."""
        n = self.find(text, exact=True)
        if n is None:
            raise NotFound(f"{self.name}: no element == {text!r}")
        self.adb("shell", "input", "tap", str(n["xy"][0]), str(n["xy"][1] - dy)); time.sleep(0.8)

    def set_switch(self, label: str, on: bool) -> bool:
        """Set the switch on the row titled `label`; returns its previous state."""
        nodes = self._nodes()
        t = next((n for n in nodes if label in n["label"]), None)
        if t is None:
            raise NotFound(f"{self.name}: no row {label!r}")
        sw = [n for n in nodes if n["checkable"]]
        if not sw:
            raise NotFound(f"{self.name}: no switch near {label!r}")
        n = min(sw, key=lambda n: abs(n["xy"][1] - t["xy"][1]))
        if n["checked"] != on:
            self.adb("shell", "input", "tap", str(n["xy"][0]), str(n["xy"][1])); time.sleep(0.8)
        return n["checked"]

    def shot(self, path: str) -> str:
        with open(path, "wb") as f:
            f.write(self.adb("exec-out", "screencap", "-p", binary=True))
        return path

    def field_values(self) -> list[str]:
        return [n["label"] for n in self._nodes() if n["cls"].endswith("EditText")]

    def keyboard_up(self) -> bool:
        return "mInputShown=true" in self.adb("shell", "dumpsys", "input_method", check=False)

    def swipe_up(self) -> None:
        self.hide_keyboard()        # a swipe over an open keyboard types on it ("E2E Bar6666")
        self.adb("shell", "input", "swipe", "600", "1100", "600", "400", "300")
        time.sleep(0.6)

    def swipe_down(self) -> None:
        self.hide_keyboard()
        self.adb("shell", "input", "swipe", "600", "500", "600", "1400", "300")
        time.sleep(0.6)

    def nudge_up(self) -> None:
        self.hide_keyboard()
        self.adb("shell", "input", "swipe", "600", "1100", "600", "800", "300")
        time.sleep(0.6)

    def pinned(self) -> bool:
        """Screen Pinning / Lock Task on (the confirmation prompt doesn't take focus)."""
        out = self.adb("shell", "dumpsys activity activities | grep -m1 mLockTaskModeState", check=False)
        return "NONE" not in out and "mLockTaskModeState" in out

    def back(self) -> None:
        self.adb("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(0.6)

    def hide_keyboard(self) -> None:
        if self.keyboard_up():
            self.adb("shell", "input", "keyevent", "KEYCODE_BACK", check=False)   # closes the IME only
            time.sleep(0.6)


# ── iOS (WebDriverAgent) ─────────────────────────────────────────────────────────────────────
class IOS(Driver):
    def __init__(self, udid: str, bundle: str, wda: str = "http://localhost:8100"):
        self.udid, self.bundle, self.wda, self.name = udid, bundle, wda, f"ios:{bundle}"
        self.sid: str | None = None

    def _req(self, method: str, path: str, body: dict | None = None, timeout: float = 30):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.wda + path, data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}").get("value")

    def _s(self, path: str) -> str:
        return f"/session/{self.sid}{path}"

    # app lifecycle
    def fresh_install(self, app_path: str) -> None:
        subprocess.run(["xcrun", "devicectl", "device", "uninstall", "app", "--device", self.udid,
                        self.bundle], capture_output=True)
        subprocess.run(["xcrun", "devicectl", "device", "install", "app", "--device", self.udid,
                        app_path], capture_output=True, check=True)

    def launch(self) -> None:
        """Attach without restarting the app (a session with bundleId relaunches it, and a
        relaunch ends the JukeBar session), then bring it to the front (starts it if needed)."""
        v = self._req("POST", "/session", {"capabilities": {"alwaysMatch": {}}})
        self.sid = v["sessionId"]
        self._req("POST", self._s("/wda/apps/activate"), {"bundleId": self.bundle})
        time.sleep(2)

    def in_app(self) -> bool:
        try:
            return (self._req("GET", "/wda/activeAppInfo", timeout=8) or {}).get("bundleId") == self.bundle
        except Exception:
            return False

    def stop(self) -> None:
        if self.sid:
            self._req("POST", self._s("/wda/apps/terminate"), {"bundleId": self.bundle})

    # system alerts (permission prompts for the app under test)
    def alert_text(self) -> str | None:
        try:
            return self._req("GET", self._s("/alert/text"), timeout=5)
        except Exception:
            return None

    def alert_buttons(self) -> list[str]:
        try:
            return self._req("GET", self._s("/wda/alert/buttons"), timeout=5) or []
        except Exception:
            return []

    def alert_tap(self, button: str) -> None:
        self._req("POST", self._s("/alert/accept"), {"name": button})

    # screen
    def _source(self) -> str:
        return self._req("GET", self._s("/source?format=description"))

    def texts(self) -> list[str]:
        seen, out = set(), []
        for line in self._source().split("\n"):
            m = re.search(r"label: '((?:[^']|'(?!,|$))*)'", line)
            v = re.search(r"value: (.*?)(?:, placeholderValue|$)", line)
            for t in (m.group(1) if m else "", ):
                t = t.strip()
                if t and t not in seen:
                    seen.add(t); out.append(t)
        return out

    def _find(self, text: str, exact: bool) -> str | None:
        q = text.replace("'", "\\'")
        pred = f"label == '{q}'" if exact else f"label CONTAINS '{q}'"
        try:
            v = self._req("POST", self._s("/element"), {"using": "predicate string", "value": pred}, timeout=10)
            return v.get("ELEMENT") or v.get("element-6066-11e4-a52e-4f735466cecf")
        except Exception:
            return None

    def tap(self, text: str, exact: bool = False, timeout: float = 8) -> None:
        end = time.time() + timeout
        while True:
            e = self._find(text, exact)
            if e:
                self._req("POST", self._s(f"/element/{e}/click"))
                time.sleep(0.6)
                return
            if time.time() > end:
                raise NotFound(f"{self.name}: no element {'==' if exact else '~'} {text!r}")
            time.sleep(0.7)

    def type(self, text: str, field: str, verify: bool = True) -> None:
        q = field.replace("'", "\\'")
        kinds = "(type == 'XCUIElementTypeTextField' OR type == 'XCUIElementTypeSecureTextField')"
        def ids(pred):
            try:
                v = self._req("POST", self._s("/elements"), {"using": "predicate string", "value": pred}) or []
                return [x.get("ELEMENT") for x in v]
            except Exception:
                return []
        e = None
        if not field.startswith("#"):
            hit = ids(f"{kinds} AND (placeholderValue CONTAINS '{q}' OR label CONTAINS '{q}' OR name CONTAINS '{q}')")
            e = hit[0] if hit else None
        if e is None:
            allf = ids(kinds)
            if field.startswith("#") and len(allf) > int(field[1:]):
                e = allf[int(field[1:])]
            elif len(allf) == 1:
                # only a box with no placeholder of its own: never a different named box
                # (a secret key once went into the visible Payment Link box this way)
                ph = self._req("GET", self._s(f"/element/{allf[0]}/attribute/placeholderValue"))
                if not ph:
                    e = allf[0]
        if not e:
            raise NotFound(f"{self.name}: no text field like {field!r}")
        self._req("POST", self._s(f"/element/{e}/clear"))
        self._req("POST", self._s(f"/element/{e}/value"), {"text": text})
        time.sleep(0.4)

    def set_switch(self, label: str, on: bool) -> bool:
        """Set the switch on the row whose text contains `label` (nearest switch by height)."""
        q = label.replace("'", "\\'")
        def find_all(pred):
            try:
                return [x.get("ELEMENT") for x in (self._req("POST", self._s("/elements"),
                        {"using": "predicate string", "value": pred}) or [])]
            except Exception:
                return []
        rect = lambda e: self._req("GET", self._s(f"/element/{e}/rect"))
        own = find_all(f"type == 'XCUIElementTypeSwitch' AND label CONTAINS '{q}'")
        sws = find_all("type == 'XCUIElementTypeSwitch'")
        txt = find_all(f"type != 'XCUIElementTypeSwitch' AND label CONTAINS '{q}'")
        if own:                              # a SwiftUI Toggle carries its own label
            e = own[0]
        else:
            if not sws or not txt:
                raise NotFound(f"{self.name}: no switch near {label!r}")
            ty = rect(txt[0]); ty = ty["y"] + ty["height"] / 2
            e = min(sws, key=lambda e: abs(rect(e)["y"] + rect(e)["height"] / 2 - ty))
        val = lambda: str(self._req("GET", self._s(f"/element/{e}/attribute/value"))) == "1"
        cur = val()
        if cur != on:
            self._req("POST", self._s(f"/element/{e}/click")); time.sleep(0.8)
            if val() == cur:                 # a labelled Toggle: the click hit the label, tap the knob
                r = rect(e)
                self._req("POST", self._s("/wda/tap"), {"x": r["x"] + r["width"] - 30,
                                                       "y": r["y"] + r["height"] / 2})
                time.sleep(0.8)
            if val() == cur:
                raise NotFound(f"{self.name}: switch near {label!r} didn't change")
        return cur

    def long_press(self, text: str, secs: float = 1.5) -> None:
        e = self._find(text, False)
        if not e:
            raise NotFound(f"{self.name}: no element ~ {text!r}")
        self._req("POST", self._s(f"/wda/element/{e}/touchAndHold"), {"duration": secs}); time.sleep(1)

    def field_values(self) -> list[str]:
        try:
            els = self._req("POST", self._s("/elements"), {"using": "predicate string",
                            "value": "type == 'XCUIElementTypeTextField'"}) or []
            return [str(self._req("GET", self._s(f"/element/{e['ELEMENT']}/attribute/value")) or "") for e in els]
        except Exception:
            return []

    def shot(self, path: str) -> str:
        with open(path, "wb") as f:
            f.write(base64.b64decode(self._req("GET", self._s("/screenshot"))))
        return path

    def swipe_up(self) -> None:
        self._req("POST", self._s("/wda/swipe"), {"direction": "up"})
        time.sleep(0.6)

    def swipe_down(self) -> None:
        self._req("POST", self._s("/wda/swipe"), {"direction": "down"})
        time.sleep(0.6)

    def nudge_up(self) -> None:
        """A short scroll (a third of the screen): /wda/swipe jumps a whole page past rows."""
        self._req("POST", self._s("/wda/dragfromtoforduration"),
                  {"fromX": 8, "fromY": 480, "toX": 8, "toY": 300, "duration": 0.1})
        time.sleep(0.8)

    def back(self) -> None:
        self.tap("Back", exact=True)

    def hide_keyboard(self) -> None:
        try:
            self._req("POST", self._s("/wda/keyboard/dismiss"), {})
        except Exception:
            pass
        try:                                  # the app's own keyboard toolbar button
            if self._req("POST", self._s("/elements"), {"using": "predicate string",
                         "value": "type == 'XCUIElementTypeKeyboard'"}):
                self.tap("Done", exact=True)
        except Exception:
            pass
