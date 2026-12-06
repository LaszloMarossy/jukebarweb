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


def _v6(i, net="2001:db8:1:2"):
    return f"{net}::{i:x}"


def test_ipv6_network_lockout_catches_address_rotation(client, host):
    # 2026-12-05: one /64 can switch addresses at will, so wrong PINs also count per /64 —
    # 10 within 15 min lock the whole network, even for the right PIN from a fresh address.
    for i in range(1, 10):   # 9 addresses, 1 wrong PIN each: none reaches the per-address 3
        assert login(client, host, role="bartender", pin="0000", name="Rot", ip=_v6(i)).status_code == 403
    assert login(client, host, role="bartender", name="Fresh1", ip=_v6(50)).status_code == 200  # 9 < 10
    assert login(client, host, role="bartender", pin="0000", name="Rot", ip=_v6(10)).status_code == 403
    r = login(client, host, role="bartender", name="Fresh2", ip=_v6(99))
    assert r.status_code == 429 and r.json()["detail"] == "Too many attempts — try again in 15 min."
    # Another network, IPv4 and the admin role are unaffected.
    assert login(client, host, role="bartender", name="Other", ip=_v6(1, "2001:db8:1:3")).status_code == 200
    assert login(client, host, role="bartender", name="Four", ip="10.0.0.44").status_code == 200
    assert login(client, host, role="admin", ip=_v6(99)).status_code == 200


def test_network_count_is_not_reset_by_a_correct_pin_but_expires(client, host, monkeypatch):
    t = [1_000_000.0]
    monkeypatch.setattr(main.time, "time", lambda: t[0])
    for i in range(1, 10):
        login(client, host, role="bartender", pin="0000", name="Rot", ip=_v6(i))
    assert login(client, host, role="bartender", name="Legit", ip=_v6(77)).status_code == 200
    assert login(client, host, role="bartender", pin="0000", name="Rot", ip=_v6(10)).status_code == 403
    assert login(client, host, role="bartender", name="Legit2", ip=_v6(78)).status_code == 429
    t[0] += 15 * 60 + 1                          # lock over and window gone
    assert login(client, host, role="bartender", name="Legit2", ip=_v6(78)).status_code == 200


def test_ipv4_and_mapped_addresses_have_no_network_count(client, host):
    for i in range(1, 12):
        login(client, host, role="bartender", pin="0000", name="V4", ip=f"10.0.1.{i}")
    assert login(client, host, role="bartender", name="V4ok", ip="10.0.1.200").status_code == 200
    assert main._ipv6_network("::ffff:10.0.0.1") is None
    assert main._ipv6_network("2001:db8:1:2::abcd") == "2001:db8:1:2::/64"


def test_locked_network_shows_in_sessions_tab_and_retry_now_lifts_it(client, host):
    jid, s = host.jukebar_id, host.session
    admin = token(client, host)
    for i in range(1, 11):
        login(client, host, role="bartender", pin="0000", name="Rot", ip=_v6(i))
    rows = client.get(f"/api/bar/{jid}/bartender_sessions", params={"s": s, "token": admin}).json()["lockouts"]
    net_row = [r for r in rows if r["ip"] == "2001:db8:1:2::/64"]
    assert net_row and net_row[0]["locked"] and net_row[0]["attempts"] == 10
    # Let Retry Now on one address of that network lets that device in.
    client.post(f"/api/bar/{jid}/bartender_sessions/clear_lockout", params={"s": s, "token": admin},
                json={"ip": _v6(3)})
    assert login(client, host, role="bartender", name="Back", ip=_v6(3)).status_code == 200


def test_kiosk_pin_reset_reaches_render_and_ends_old_admin_sessions(client, host):
    # B38 (2026-12-06): a kiosk Forgot-PIN reset mid-session must stop render accepting the old
    # admin PIN, and end admin sessions opened with it; bartender sessions are untouched.
    admin = token(client, host)
    bt = token(client, host, role="bartender")
    host.settings["pin_hash"] = sha("9876")
    host.sync()
    jid, s = host.jukebar_id, host.session
    assert login(client, host).status_code == 403                  # old PIN
    assert login(client, host, pin="9876").status_code == 200       # new PIN
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": admin}).status_code == 401
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": bt}).status_code == 200


def test_unchanged_or_missing_pin_hash_keeps_admin_sessions(client, host):
    admin = token(client, host)
    host.sync()                                                     # same hash echoed
    host.settings.pop("pin_hash")
    host.sync()                                                     # older host: no pin_hash
    host.settings["pin_hash"] = ""
    host.sync()                                                     # empty never clears the PIN
    jid, s = host.jukebar_id, host.session
    assert client.get(f"/api/bar/{jid}/requests", params={"s": s, "token": admin}).status_code == 200
    assert login(client, host).status_code == 200
