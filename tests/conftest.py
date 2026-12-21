"""Shared fixtures for the relay tests.

The relay keeps all bar state in module-level dicts (`main._bars`, `main._bartender_lockouts`, `main._network_lockouts`,
`main._map_entries`), so every test starts from empty ones. The lifespan (GCS/map loading, the
cleanup loop) is never started: TestClient only runs it inside a `with` block, which we don't use.

`FakeHost` speaks the same host protocol as iOS `AppState.swift` and Android `RelayService.kt`:
register on session start, a sync tick that echoes the host's full state and applies whatever
the relay hands back (new requests, actions, desired settings), and unregister on End Session.
It's a stand-in for the apps, so keep it in step with them when the protocol changes.
"""
import hashlib
import os
import sys
import tempfile
import uuid
from pathlib import Path

os.environ.pop("GCS_BUCKET", None)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="jukebar-test-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import main  # noqa: E402

ADMIN_PIN = "1234"
BARTENDER_PIN = "5678"
CATALOG = [
    {"id": f"song{i}", "title": f"Song {i}", "artist": f"Artist {i % 3}", "album": "Album",
     "duration_seconds": 200}
    for i in range(1, 11)
]


def sha(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()


async def _ip_from_header(scope, receive, send):
    """Lets a test pick the source IP (per-IP lockouts and throttles) with an X-Test-IP header."""
    if scope["type"] == "http":
        for k, v in scope.get("headers", []):
            if k == b"x-test-ip":
                scope = dict(scope, client=(v.decode(), 50000))
                break
    await main.app(scope, receive, send)


@pytest.fixture(autouse=True)
def fresh_relay_state():
    main._bars.clear()
    main._bartender_lockouts.clear()
    main._network_lockouts.clear()
    main._map_entries.clear()
    main._bar_wake.clear()
    yield
    main._bars.clear()
    main._bartender_lockouts.clear()
    main._network_lockouts.clear()
    main._map_entries.clear()


@pytest.fixture
def client():
    return TestClient(_ip_from_header)


class FakeHost:
    """One kiosk app instance. `requests` is its local request store (LocalStorage /
    LocalRequestManager); `settings` its own current settings, which it echoes on every sync."""

    def __init__(self, client, jukebar_id=None, kiosk_mode="localAndRemote"):
        self.c = client
        self.jukebar_id = jukebar_id or str(uuid.uuid4())
        self.session = None
        self.kiosk_mode = kiosk_mode
        self.settings = {
            "bartender_enabled": True, "stripe_enabled": False, "accepting_requests": True,
            "auto_manage_requests": False, "auto_manage_max": 10, "auto_manage_restart": 5,
            "bartender_pin_hash": sha(BARTENDER_PIN),
            # Admin PIN hash, echoed every sync like the settings (2026-12-06, B38) — a kiosk
            # Forgot-PIN reset changes it mid-session.
            "pin_hash": sha(ADMIN_PIN),
            # Music rights (2026-12-07): personal-use-only music → no paid requests; host-only.
            "free_only": False,
            # Commercial mode (2026-12-14, Soundtrack): "commercial" or "" — host-only.
            "music_mode": "",
            # Tip the bar: host-owned settings, normal echo; tip_link = the bar's Stripe
            # Payment Link (2026-12-21). tips_watch: host-only status of its Stripe reading.
            "tips_card": False, "tips_cash": False, "tip_link": "", "tips_watch": "off",
        }
        self.requests = {}
        self.tips = {}   # card tips the host read from Stripe (by Checkout Session id), echoed every sync
        self.up_next = []
        self.actions_seen = []

    # ── session lifecycle ────────────────────────────────────────────────────
    def start_session(self, **overrides):
        """Setup wizard finished: a brand-new session id, then register."""
        self.session = str(uuid.uuid4())
        return self.register(**overrides)

    def register(self, **overrides):
        body = {
            "jukebar_id": self.jukebar_id, "session": self.session, "bar_name": "Test Bar",
            "playlist_name": "Test Playlist", "catalog": CATALOG, "price_per_song": 2.0,
            "price_for_three": 5.0, "currency": "EUR", "pin_hash": sha(ADMIN_PIN),
            "kiosk_mode": self.kiosk_mode, **self.settings, **overrides,
        }
        r = self.c.post("/api/host/register", json=body)
        assert r.status_code == 200, r.text
        return r.json()

    def end_session(self):
        """Kiosk End Session: unregister from the relay, then wipe everything session-scoped."""
        r = self.c.post("/api/host/unregister",
                        json={"jukebar_id": self.jukebar_id, "session": self.session})
        self.requests.clear()
        self.up_next.clear()
        self.tips.clear()
        return r

    # ── 5 s heartbeat ────────────────────────────────────────────────────────
    def sync(self, expect=200):
        body = {
            "jukebar_id": self.jukebar_id, "session": self.session,
            "settings": dict(self.settings),
            "requests": list(self.requests.values()),
            "tips": list(self.tips.values()),
            "up_next": [{"request_id": rid, **{k: r[k] for k in ("song_ids", "jump", "paid")},
                         "requester_name": r["requester_name"], "approved_at": r.get("approved_at", 0)}
                        for rid, r in self.requests.items() if r["status"] in ("approved", "approved_jump")],
            "up_next_count": sum(len(r["song_ids"]) for r in self.requests.values()
                                 if r["status"] in ("approved", "approved_jump")),
        }
        r = self.c.post("/api/host/sync", json=body)
        assert r.status_code == expect, r.text
        if r.status_code != 200:
            return r
        data = r.json()
        # Adopt relay-born requests not yet in the local store (check local existence, never a
        # separate "seen" set — the Android bug noted in CLAUDE.md).
        for nr in data["requests"]:
            if nr["id"] not in self.requests:
                auto = nr["payment_method"] == "stripe" or nr.get("staff") or not (
                    self.settings["bartender_enabled"] or self.settings["stripe_enabled"])
                self.requests[nr["id"]] = {
                    "id": nr["id"], "song_ids": nr["song_ids"], "song_titles": nr["song_titles"],
                    "requester_name": nr["requester_name"], "jump": nr["jump"], "paid": nr["paid"],
                    "payment_method": nr["payment_method"], "price": nr["price"],
                    "status": ("approved_jump" if nr.get("staff") and nr["jump"] else "approved")
                              if auto else "pending",
                    "staff": bool(nr.get("staff")),
                }
        for a in data["actions"]:
            self.actions_seen.append(a)
            req = self.requests.get(a.get("request_id", ""))
            if a["type"] == "approve" and req:
                # B59: approval is the payment only when there was something to pay.
                req.update(status="approved_jump" if a.get("jump") else "approved",
                           paid=req.get("paid") or req.get("price", 0) > 0, approved_at=1.0)
            elif a["type"] == "deny" and req:
                req["status"] = "denied"
        for k, v in data["desired_settings"].items():
            if k == "stripe_enabled" and self.settings["free_only"]:
                v = False   # hosts never turn Stripe on for free-only music
            if self.settings["music_mode"] == "commercial":
                if k == "stripe_enabled": v = False      # no card payments in Commercial
                if k == "bartender_enabled": v = True    # approval always on
            self.settings[k] = v
        return data

    def add_local_request(self, song_ids, name="Kiosk guest", status="pending"):
        """A request made on the kiosk itself or the LAN page: saved host-locally only."""
        rid = str(uuid.uuid4())
        self.requests[rid] = {"id": rid, "song_ids": song_ids, "song_titles": [], "jump": False,
                              "requester_name": name, "customer_id": "HOST", "paid": False,
                              "payment_method": "free", "price": 0.0, "status": status}
        return rid


@pytest.fixture
def host(client):
    h = FakeHost(client)
    h.start_session()
    return h


# ── browser-side helpers (what customer.html / admin.html / bartender.html call) ──
def login(client, host, role="admin", pin=None, name="", ip="10.0.0.5"):
    pin = pin if pin is not None else (ADMIN_PIN if role == "admin" else BARTENDER_PIN)
    return client.post(f"/api/bar/{host.jukebar_id}/authenticate", params={"s": host.session},
                       json={"pin_hash": sha(pin), "role": role, "name": name},
                       headers={"X-Test-IP": ip})


def token(client, host, role="admin", name="", ip="10.0.0.5"):
    if role == "bartender" and not name:
        name = "Barbara"
    r = login(client, host, role, name=name, ip=ip)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def customer_request(client, host, song_ids, customer_id="cust-1", ip="10.0.0.50", name="Guest"):
    return client.post(f"/api/bar/{host.jukebar_id}/request", params={"s": host.session},
                       json={"song_ids": song_ids, "customer_id": customer_id,
                             "requester_name": name}, headers={"X-Test-IP": ip})
