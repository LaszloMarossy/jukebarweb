"""Admin/bartender PINs, lockouts and tokens (master plan §15)."""
from conftest import login, sha, token


def test_wrong_pin_then_lockout_after_three(client, host):
    for _ in range(3):
        assert login(client, host, pin="0000", ip="10.0.0.9").status_code == 403
    r = login(client, host, ip="10.0.0.9")  # even the right PIN is refused now
    assert r.status_code == 429
    assert "Too many attempts" in r.json()["detail"]


def test_lockout_is_per_ip_and_per_role(client, host):
    for _ in range(3):
        login(client, host, role="bartender", pin="0000", name="Mallory", ip="10.0.0.9")
    assert login(client, host, role="bartender", name="Barbara", ip="10.0.0.9").status_code == 429
    # Another device can still pair, and the admin PIN still works from the locked IP.
    assert login(client, host, role="bartender", name="Barbara", ip="10.0.0.10").status_code == 200
    assert login(client, host, role="admin", ip="10.0.0.9").status_code == 200


def test_admin_can_clear_a_lockout(client, host):
    for _ in range(3):
        login(client, host, role="bartender", pin="0000", name="Barbara", ip="10.0.0.9")
    admin = token(client, host)
    r = client.post(f"/api/bar/{host.jukebar_id}/bartender_sessions/clear_lockout",
                    params={"s": host.session, "token": admin}, json={"ip": "10.0.0.9"})
    assert r.status_code == 200
    assert login(client, host, role="bartender", name="Barbara", ip="10.0.0.9").status_code == 200


def test_bartender_role_off_when_no_bartender_pin(client, host):
    host.settings["bartender_pin_hash"] = ""
    host.register()
    r = login(client, host, role="bartender", name="Barbara")
    assert r.status_code == 404  # "not enabled", not a wrong-PIN 403


def test_bartender_name_required_and_unique(client, host):
    assert login(client, host, role="bartender", name="B").status_code == 400
    assert login(client, host, role="bartender", name="Barbara").status_code == 200
    assert login(client, host, role="bartender", name="barbara ").status_code == 409


def test_action_endpoints_need_a_token(client, host):
    jid, s = host.jukebar_id, host.session
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": "nope"}).status_code == 401
    assert client.post(f"/api/bar/{jid}/control", params={"s": s, "token": "nope"},
                       json={"action": "pause"}).status_code == 401


def test_bartender_token_cannot_do_admin_only_actions(client, host):
    bt = token(client, host, role="bartender")
    jid, s = host.jukebar_id, host.session
    assert client.get(f"/api/bar/{jid}/bartender_sessions",
                      params={"s": s, "token": bt}).status_code == 403
    assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                       json={"bartender_pin_hash": sha("9999")}).status_code == 403
    assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                       json={"auto_manage_requests": True}).status_code == 403
    # Plain toggles are allowed for bartenders.
    assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                       json={"accepting_requests": False}).status_code == 200


def test_kill_revokes_a_bartender_token(client, host):
    bt = token(client, host, role="bartender")
    admin = token(client, host)
    jid, s = host.jukebar_id, host.session
    sessions = client.get(f"/api/bar/{jid}/bartender_sessions",
                          params={"s": s, "token": admin}).json()["sessions"]
    assert [x["name"] for x in sessions] == ["Barbara"]
    assert "token" not in sessions[0]  # the real bearer token never leaves the relay
    r = client.post(f"/api/bar/{jid}/bartender_sessions/kill", params={"s": s, "token": admin},
                    json={"session_id": sessions[0]["session_id"]})
    assert r.status_code == 200
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": bt}).status_code == 401
    # The freed-up name can be used again right away.
    assert login(client, host, role="bartender", name="Barbara").status_code == 200


def test_turning_bartender_access_off_purges_bartender_tokens_only(client, host):
    bt = token(client, host, role="bartender")
    admin = token(client, host)
    host.settings["bartender_pin_hash"] = ""
    host.sync()
    jid, s = host.jukebar_id, host.session
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": bt}).status_code == 401
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": admin}).status_code == 200
