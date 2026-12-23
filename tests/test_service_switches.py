"""Service switches (user, 2026-12-23; docs/service_switches.md): the relay and the community
extras can each be closed to new kiosks, and the relay can be capped (pilot throttle)."""
import uuid

import pytest

import main
from conftest import CATALOG, FakeHost


@pytest.fixture
def switches(monkeypatch):
    """Set the switches for one test; the module reads them as plain globals."""
    def set_(**kw):
        for k, v in kw.items():
            monkeypatch.setattr(main, k, v)
    set_(RELAY_ACCEPTING=True, RELAY_MAX_BARS=0, RELAY_MESSAGE="",
         COMMUNITY_ACCEPTING=True, COMMUNITY_MESSAGE="")
    return set_


def raw_register(client, jid, session):
    return client.post("/api/host/register", json={
        "jukebar_id": jid, "session": session, "bar_name": "B", "catalog": CATALOG})


def test_status_open_by_default(client, switches):
    j = client.get("/api/service-status").json()
    assert j["relay"]["accepting"] and j["relay"]["access"] == "open"
    assert j["community"]["accepting"]


def test_closed_relay_refuses_new_sessions_but_not_the_running_one(client, switches):
    host = FakeHost(client)
    host.start_session()
    switches(RELAY_ACCEPTING=False, RELAY_MESSAGE="Relay ended.")
    j = client.get("/api/service-status").json()
    assert j["relay"] == {"accepting": False, "access": "closed", "message": "Relay ended."}
    # The running session re-registers (a settings change) and syncs as before.
    host.register()
    host.sync()
    # A new session, even for the same bar, is refused with the reason.
    r = raw_register(client, host.jukebar_id, str(uuid.uuid4()))
    assert r.status_code == 503
    assert r.json()["detail"]["error"] == "relay_closed"


def test_cap_counts_bars_and_a_listed_bar_keeps_its_place(client, switches):
    switches(RELAY_MAX_BARS=1)
    a = FakeHost(client)
    a.start_session()
    assert client.get("/api/service-status").json()["relay"]["access"] == "full"
    assert client.get(f"/api/service-status?jukebar_id={a.jukebar_id}").json()["relay"]["accepting"]
    r = raw_register(client, str(uuid.uuid4()), str(uuid.uuid4()))
    assert r.status_code == 503 and r.json()["detail"]["error"] == "relay_full"
    a.start_session()   # bar A restarting: a new session replaces its own place
    a.end_session()
    assert raw_register(client, str(uuid.uuid4()), str(uuid.uuid4())).status_code == 200


def test_closed_community(client, switches):
    switches(COMMUNITY_ACCEPTING=False)
    assert not client.get("/api/service-status").json()["community"]["accepting"]
    r = client.post("/api/map/register", json={"jukebar_id": "m1", "playlist_name": "P",
                                                "artists": [{"name": "X", "song_count": 1}]})
    assert r.status_code == 503 and r.json()["detail"]["error"] == "community_closed"
    m = client.get("/api/map").json()
    assert m["bars"] == [] and m["community_closed"]
    assert client.get("/api/bar/m1/genres").status_code == 404
