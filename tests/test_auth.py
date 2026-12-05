"""Admin/bartender PINs, lockouts and tokens (master plan §15)."""
import main
from conftest import customer_request, login, sha, token


def test_wrong_pin_then_lockout_after_three(client, host):
    for _ in range(3):
        assert login(client, host, pin="0000", ip="10.0.0.9").status_code == 403
    r = login(client, host, ip="10.0.0.9")  # even the right PIN is refused now
    assert r.status_code == 429
    assert r.json()["detail"] == "Too many attempts — try again in 15 min."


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
    # Master plan §15 "core regression test": the customer link's session token alone must never
    # reach a bartender/admin action — missing token → 422 (FastAPI: required param), garbage → 401.
    jid, s = host.jukebar_id, host.session
    rid = customer_request(client, host, ["song1"]).json()["request_id"]
    calls = [
        ("post", "approve", {"request_id": rid}), ("post", "deny", {"request_id": rid}),
        ("post", "control", {"action": "pause"}), ("post", "settings", {"accepting_requests": False}),
        ("get", "requests", None), ("get", "history", None),
        ("get", "reports", None), ("post", "reports/generate", {}),
    ]
    for method, path, body in calls:
        for params in ({"s": s}, {"s": s, "token": "nope"}):
            kw = {"params": params} if body is None else {"params": params, "json": body}
            code = getattr(client, method)(f"/api/bar/{jid}/{path}", **kw).status_code
            assert code in (401, 422) if "token" not in params else code == 401, (path, params, code)
    # and nothing changed
    bar = main._bars[jid]
    assert bar.requests[rid].status == "pending" and bar.accepting_requests and not bar.desired_settings


def test_bartender_token_cannot_do_admin_only_actions(client, host):
    bt = token(client, host, role="bartender")
    jid, s = host.jukebar_id, host.session
    assert client.get(f"/api/bar/{jid}/bartender_sessions",
                      params={"s": s, "token": bt}).status_code == 403
    assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                       json={"bartender_pin_hash": sha("9999")}).status_code == 403
    assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                       json={"auto_manage_requests": True}).status_code == 403
    for field, v in (("auto_manage_max", 3), ("auto_manage_restart", 1)):
        assert client.post(f"/api/bar/{jid}/settings", params={"s": s, "token": bt},
                           json={field: v}).status_code == 403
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


def test_a_successful_pairing_resets_the_failure_count(client, host):
    # Master plan §15: a right PIN before the 3rd miss clears that IP's counter.
    for _ in range(2):
        assert login(client, host, role="bartender", pin="0000", name="Ted", ip="10.0.0.9").status_code == 403
    assert login(client, host, role="bartender", name="Ted", ip="10.0.0.9").status_code == 200
    for _ in range(2):
        assert login(client, host, role="bartender", pin="0000", name="Tom", ip="10.0.0.9").status_code == 403
    assert login(client, host, role="bartender", name="Tom", ip="10.0.0.9").status_code == 200


def test_bartender_page_is_a_real_404_with_no_bartender_pin(client, host):
    # Master plan §15: with the PIN unset, /bartender/{id} is a 404 (friendly page), not the shell.
    assert client.get(f"/bartender/{host.jukebar_id}").status_code == 200
    host.settings["bartender_pin_hash"] = ""
    host.register()
    assert client.get(f"/bartender/{host.jukebar_id}").status_code == 404


def test_bartender_sessions_tab(client, host):
    # Master plan §15 Bartender Sessions tab: admin-only (QR included), sign-in order even within
    # one second, Waiting-to-Retry rows, and Retry Now.
    jid, s = host.jukebar_id, host.session
    admin = token(client, host)
    bts = [token(client, host, "bartender", name=n, ip=f"10.0.0.{20 + i}") for i, n in enumerate(["Ann", "Bob", "Cy", "Di"])]
    for t in ("nope", bts[0]):
        # unknown token → 401, a real bartender token → 403
        assert client.get(f"/api/bar/{jid}/bartender_sessions", params={"s": s, "token": t}).status_code in (401, 403)
        assert client.get(f"/api/bar/{jid}/bartender_qr.png", params={"s": s, "token": t}).status_code in (401, 403)
    qr = client.get(f"/api/bar/{jid}/bartender_qr.png", params={"s": s, "token": admin})
    assert qr.status_code == 200 and qr.content[:4] == b"\x89PNG"

    def tab():
        return client.get(f"/api/bar/{jid}/bartender_sessions", params={"s": s, "token": admin}).json()

    assert [x["name"] for x in tab()["sessions"]] == ["Ann", "Bob", "Cy", "Di"]
    login(client, host, "bartender", pin="0000", name="Typo", ip="10.0.0.9")
    [row] = tab()["lockouts"]
    assert (row["ip"], row["attempts"], row["last_name"], row["locked"]) == ("10.0.0.9", 1, "Typo", False)
    for _ in range(2):
        login(client, host, "bartender", pin="0000", name="Typo2", ip="10.0.0.9")
    [row] = tab()["lockouts"]
    assert row["locked"] and row["attempts"] == 3
    assert login(client, host, "bartender", name="Eve", ip="10.0.0.9").status_code == 429
    client.post(f"/api/bar/{jid}/bartender_sessions/clear_lockout", params={"s": s, "token": admin}, json={"ip": "10.0.0.9"})
    assert login(client, host, "bartender", name="Eve", ip="10.0.0.9").status_code == 200
    assert tab()["lockouts"] == [] and [x["name"] for x in tab()["sessions"]][-1] == "Eve"
