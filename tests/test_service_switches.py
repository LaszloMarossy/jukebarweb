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


# ---------------------------------------------------------------------------
# Operator page /ops (user, 2026-12-24): live switches, disconnect, key change
# ---------------------------------------------------------------------------
OPS = "test-ops-key-123456"


@pytest.fixture
def ops(monkeypatch, switches):
    monkeypatch.setattr(main, "OPS_KEY", OPS)
    for k in ("RELAY_ACCEPTING", "RELAY_MAX_BARS", "RELAY_MESSAGE", "COMMUNITY_ACCEPTING",
              "COMMUNITY_MESSAGE", "OPS_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPS_KEY", OPS)
    main._ops_fails.clear()
    yield
    main._ops_fails.clear()


def H(key=OPS, ip="10.9.9.9"):
    return {"X-Ops-Key": key, "X-Test-IP": ip}


def test_ops_is_404_without_a_key(client, monkeypatch):
    monkeypatch.setattr(main, "OPS_KEY", "")
    assert client.get("/ops").status_code == 404
    assert client.get("/api/ops/state", headers=H()).status_code == 404


def test_ops_wrong_key_then_lockout(client, ops):
    assert client.get("/ops").status_code == 200
    for _ in range(5):
        assert client.get("/api/ops/state", headers=H("nope")).status_code == 401
    # Even the right key is refused from that address now; another address still works.
    assert client.get("/api/ops/state", headers=H()).status_code == 429
    assert client.get("/api/ops/state", headers=H(ip="10.9.9.10")).status_code == 200


def test_ops_close_relay_live_running_bar_carries_on(client, ops):
    host = FakeHost(client)
    host.start_session()
    r = client.post("/api/ops/switches", headers=H(), json={"relay_accepting": False,
                                                            "relay_message": "Relay ends."})
    assert r.status_code == 200
    j = r.json()
    assert j["relay"]["access"] == "closed" and j["relay"]["message"] == "Relay ends."
    assert [b["jukebar_id"] for b in j["bars"]] == [host.jukebar_id]
    # The status the apps read changes at once; the running bar re-registers and syncs.
    assert client.get("/api/service-status").json()["relay"]["access"] == "closed"
    host.register()
    host.sync()
    assert raw_register(client, str(uuid.uuid4()), "s").status_code == 503
    # Render instructions: RELAY_ACCEPTING → 0, RELAY_MESSAGE → the text; others OK.
    env = {r["name"]: r for r in j["env"]}
    assert env["RELAY_ACCEPTING"] == {"name": "RELAY_ACCEPTING", "render": "", "want": "0", "ok": False}
    assert env["RELAY_MESSAGE"]["want"] == "Relay ends." and not env["RELAY_MESSAGE"]["ok"]
    assert env["COMMUNITY_ACCEPTING"]["ok"] and env["RELAY_MAX_BARS"]["ok"] and env["OPS_KEY"]["ok"]


def test_ops_env_rows_match_after_render_is_updated(client, ops, monkeypatch):
    monkeypatch.setenv("RELAY_ACCEPTING", "off")
    monkeypatch.setenv("RELAY_MAX_BARS", "3")
    client.post("/api/ops/switches", headers=H(), json={"relay_accepting": False, "relay_max_bars": 3})
    env = {r["name"]: r for r in client.get("/api/ops/state", headers=H()).json()["env"]}
    assert env["RELAY_ACCEPTING"]["ok"] and env["RELAY_MAX_BARS"]["ok"]
    # Reopening: the variable should then be deleted (on is the default).
    client.post("/api/ops/switches", headers=H(), json={"relay_accepting": True, "relay_max_bars": 0})
    env = {r["name"]: r for r in client.get("/api/ops/state", headers=H()).json()["env"]}
    assert env["RELAY_ACCEPTING"]["want"] == "" and not env["RELAY_ACCEPTING"]["ok"]
    assert env["RELAY_MAX_BARS"]["want"] == "" and not env["RELAY_MAX_BARS"]["ok"]


def test_ops_cap_and_community_live(client, ops):
    FakeHost(client).start_session()
    j = client.post("/api/ops/switches", headers=H(), json={"relay_max_bars": 1,
                    "community_accepting": False, "community_message": "Map paused."}).json()
    assert client.get("/api/service-status?jukebar_id=other").json()["relay"]["access"] == "full"
    assert j["community"] == {"accepting": False, "access": "closed", "message": "Map paused."}
    assert client.get("/api/map").json()["community_closed"] is True


def test_ops_switches_validate(client, ops):
    for body in ({"relay_accepting": "no"}, {"relay_max_bars": -1}, {"relay_max_bars": True},
                 {"relay_max_bars": 1.5}, {"relay_message": "x" * 501}):
        assert client.post("/api/ops/switches", headers=H(), json=body).status_code == 422
    assert main.RELAY_ACCEPTING is True and main.RELAY_MAX_BARS == 0


def test_ops_disconnect_needs_closed_relay_then_drops_everyone(client, ops):
    a, b = FakeHost(client), FakeHost(client)
    a.start_session(); b.start_session()
    assert client.post("/api/ops/disconnect-relay", headers=H()).status_code == 409
    client.post("/api/ops/switches", headers=H(), json={"relay_accepting": False})
    j = client.post("/api/ops/disconnect-relay", headers=H()).json()
    assert j["disconnected"] == 2 and j["bars"] == []
    a.sync(expect=404)                                   # the kiosk finds its session gone
    r = raw_register(client, a.jukebar_id, a.session)    # and can't come back while closed
    assert r.status_code == 503 and r.json()["detail"]["error"] == "relay_closed"


def test_ops_change_key(client, ops):
    assert client.post("/api/ops/key", headers=H(), json={"new_key": "short"}).status_code == 422
    new = "a-brand-new-ops-key"
    j = client.post("/api/ops/key", headers=H(), json={"new_key": new}).json()
    env = {r["name"]: r for r in j["env"]}
    assert not env["OPS_KEY"]["ok"]                       # Render still has the old one
    assert client.get("/api/ops/state", headers=H()).status_code == 401
    assert client.get("/api/ops/state", headers=H(new, ip="10.9.9.11")).status_code == 200
