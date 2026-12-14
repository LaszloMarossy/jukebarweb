"""Settings propagation: the single-slot desired_settings design (master plan §5, CLAUDE.md).

A toggle never writes the live field directly: it parks the wanted value in desired_settings, the
host applies it on its next sync, and the host's own echo is what changes the live field and
clears the pending entry.
"""
import main
from conftest import sha, token


def post_settings(client, host, tok, **body):
    return client.post(f"/api/bar/{host.jukebar_id}/settings",
                       params={"s": host.session, "token": tok}, json=body)


def admin_view(client, host, tok):
    return client.get(f"/api/bar/{host.jukebar_id}/requests",
                      params={"s": host.session, "token": tok}).json()


def test_toggle_waits_for_the_host_echo(client, host):
    admin = token(client, host)
    assert post_settings(client, host, admin, accepting_requests=False).status_code == 200

    view = admin_view(client, host, admin)
    assert view["accepting_requests"] is True            # live field untouched
    assert view["settings_pending"] == ["accepting_requests"]  # client toggle stays locked

    host.sync()   # host picks up the desired value and applies it locally...
    assert host.settings["accepting_requests"] is False
    host.sync()   # ...and its next echo updates the live field and clears the pending entry
    view = admin_view(client, host, admin)
    assert view["accepting_requests"] is False
    assert view["settings_pending"] == []


def test_latest_write_wins(client, host):
    admin = token(client, host)
    post_settings(client, host, admin, stripe_enabled=True)
    post_settings(client, host, admin, stripe_enabled=False)
    assert main._bars[host.jukebar_id].desired_settings == {"stripe_enabled": False}
    host.sync()
    host.sync()
    assert admin_view(client, host, admin)["stripe_enabled"] is False
    assert admin_view(client, host, admin)["settings_pending"] == []


def test_stale_echo_does_not_clear_a_newer_wish(client, host):
    """The host echoes its old value before applying: the pending entry must stay."""
    admin = token(client, host)
    post_settings(client, host, admin, bartender_enabled=False)
    host.settings["bartender_enabled"] = True  # host hasn't applied it yet
    body = {"jukebar_id": host.jukebar_id, "session": host.session, "settings": dict(host.settings)}
    data = client.post("/api/host/sync", json=body).json()
    assert data["desired_settings"] == {"bartender_enabled": False}
    assert admin_view(client, host, admin)["settings_pending"] == ["bartender_enabled"]


def test_host_echo_is_truth_even_without_a_request(client, host):
    """A change made on the kiosk itself reaches render on the next tick."""
    admin = token(client, host)
    host.settings.update(auto_manage_requests=True, auto_manage_max=7, auto_manage_restart=3)
    host.sync()
    view = admin_view(client, host, admin)
    assert (view["auto_manage_requests"], view["auto_manage_max"], view["auto_manage_restart"]) == (True, 7, 3)


def test_bartender_pin_change_round_trip(client, host):
    admin = token(client, host)
    post_settings(client, host, admin, bartender_pin_hash=sha("2468"))
    host.sync()
    host.sync()
    r = client.post(f"/api/bar/{host.jukebar_id}/authenticate", params={"s": host.session},
                    json={"pin_hash": sha("2468"), "role": "bartender", "name": "Barbara"})
    assert r.status_code == 200


def test_auto_manage_defaults_on_a_bar_that_never_sent_them(client, host):
    # Master plan §16: a bar that has never touched auto-manage reads Manual with 10/5.
    for k in ("auto_manage_requests", "auto_manage_max", "auto_manage_restart"):
        host.settings.pop(k)
    main._bars.clear()
    host.register()
    view = admin_view(client, host, token(client, host))
    assert (view["auto_manage_requests"], view["auto_manage_max"], view["auto_manage_restart"]) == (False, 10, 5)


def test_auto_manage_rides_the_self_healing_echo(client, host):
    # Master plan §16: if the host never applies the wish, its own values stay the truth on every
    # tick and the wish stays pending; once it applies, the echo clears it.
    admin = token(client, host)
    post_settings(client, host, admin, auto_manage_requests=True, auto_manage_max=3, auto_manage_restart=1)
    for _ in range(3):  # host "drops" the wish: echoes its old values
        body = {"jukebar_id": host.jukebar_id, "session": host.session, "settings": dict(host.settings)}
        client.post("/api/host/sync", json=body)
        view = admin_view(client, host, admin)
        assert (view["auto_manage_requests"], view["auto_manage_max"], view["auto_manage_restart"]) == (False, 10, 5)
        assert sorted(view["settings_pending"]) == ["auto_manage_max", "auto_manage_requests", "auto_manage_restart"]
    host.sync(); host.sync()
    view = admin_view(client, host, admin)
    assert (view["auto_manage_requests"], view["auto_manage_max"], view["auto_manage_restart"]) == (True, 3, 1)
    assert view["settings_pending"] == []


def test_relay_never_flips_accepting_on_its_own(client, host):
    # Master plan §16 "host is bible": the relay only echoes the host's accepting_requests, even
    # when Up Next is past the auto-manage max (evaluation is entirely host-side).
    admin = token(client, host)
    host.settings.update(auto_manage_requests=True, auto_manage_max=2, auto_manage_restart=1, accepting_requests=True)
    body = {"jukebar_id": host.jukebar_id, "session": host.session, "settings": dict(host.settings), "up_next_count": 9}
    client.post("/api/host/sync", json=body)
    assert admin_view(client, host, admin)["accepting_requests"] is True
    host.settings["accepting_requests"] = False
    body["settings"] = dict(host.settings); body["up_next_count"] = 0
    client.post("/api/host/sync", json=body)
    assert admin_view(client, host, admin)["accepting_requests"] is False


# ── Free-only music (2026-12-07) ──────────────────────────────────────────────
# A host whose playlist has personal-use-only music (Apple Music subscription songs, Spotify)
# reports free_only; no surface may then switch Stripe on, and requests never need payment.

def test_free_only_refuses_stripe_and_reaches_admin(client, host):
    host.settings["free_only"] = True
    host.sync()
    admin = token(client, host)
    assert admin_view(client, host, admin)["free_only"] is True
    r = post_settings(client, host, admin, stripe_enabled=True)
    assert r.status_code == 409
    assert admin_view(client, host, admin)["settings_pending"] == []   # nothing left locked
    # Turning Stripe off and the other toggles still work.
    assert post_settings(client, host, admin, stripe_enabled=False).status_code == 200
    assert post_settings(client, host, admin, bartender_enabled=False).status_code == 200


def test_free_only_makes_no_reports(client, host):
    """Personal mode makes no reports (user, 2026-12-10): render won't queue generate_report."""
    host.settings["free_only"] = True
    host.sync()
    admin = token(client, host)
    url = f"/api/bar/{host.jukebar_id}/reports/generate?s={host.session}&token={admin}"
    assert client.post(url).status_code == 409
    assert main._bars[host.jukebar_id].pending_actions == []
    host.settings["free_only"] = False
    host.sync()
    assert client.post(url).status_code == 200


def test_personal_register_is_refused(client, host):
    """Personal mode never runs over the internet (user, 2026-12-11)."""
    r = client.post("/api/host/register", json={"jukebar_id": "personal-1", "session": "s1",
                                                "bar_name": "Home", "catalog": [], "free_only": True})
    assert r.status_code == 409
    assert "personal-1" not in main._bars


def test_free_only_never_counts_stripe_for_approval(client, host):
    # The relay refuses a Personal register now; a free_only sync echo still applies.
    host.settings.update(stripe_enabled=True, bartender_enabled=False)
    host.register()
    host.settings["free_only"] = True
    host.sync()
    bar = main._bars[host.jukebar_id]
    assert bar.free_only is True
    assert bar.require_approval is False   # free auto-accept, even with a stale Stripe flag


def test_free_only_echo_clears(client, host):
    host.settings["free_only"] = True
    host.sync()
    host.settings["free_only"] = False
    host.sync()
    admin = token(client, host)
    assert admin_view(client, host, admin)["free_only"] is False
    assert post_settings(client, host, admin, stripe_enabled=True).status_code == 200


def test_manual_accepting_is_refused_in_auto_mode(client, host):
    """B61 (2026-12-09): in Auto mode the host opens/closes requests itself — a manual toggle
    (render bartender page) never matched the echo, stayed pending forever and flipped requests
    shut every sync. Now 409 unless the same call switches to Manual."""
    host.settings.update(auto_manage_requests=True)
    host.sync()
    bt = token(client, host, role="bartender")
    resp = post_settings(client, host, bt, accepting_requests=False)
    assert resp.status_code == 409 and resp.json()["detail"] == "auto_manage"
    admin = token(client, host)
    assert admin_view(client, host, admin)["settings_pending"] == []
    # switching to Manual in the same call is fine
    assert post_settings(client, host, admin, auto_manage_requests=False, accepting_requests=False).status_code == 200


def test_switching_to_auto_drops_a_pending_manual_accepting(client, host):
    """B61: a manual wish still pending when the bar goes Auto must not linger — it can never
    match the host's echo once Auto owns the field."""
    admin = token(client, host)
    post_settings(client, host, admin, accepting_requests=False)       # Manual, not yet applied
    post_settings(client, host, admin, auto_manage_requests=True)      # then Auto
    assert admin_view(client, host, admin)["settings_pending"] == ["auto_manage_requests"]
    # and if the host goes Auto by itself (kiosk) with a manual wish pending, sync drops it
    post_settings(client, host, admin, auto_manage_requests=False)
    host.sync(); host.sync()
    post_settings(client, host, admin, accepting_requests=False)
    host.settings.update(auto_manage_requests=True)
    body = {"jukebar_id": host.jukebar_id, "session": host.session, "settings": dict(host.settings)}
    client.post("/api/host/sync", json=body)
    assert "accepting_requests" not in admin_view(client, host, admin)["settings_pending"]


def test_auto_manage_defaults_on_a_bar_that_never_sent_them(client, host):
    """§16: a host that never sends the auto-manage fields reads as Manual with 10/5, not blank/0."""
    for k in ("auto_manage_requests", "auto_manage_max", "auto_manage_restart"):
        host.settings.pop(k)
    host.start_session()
    view = admin_view(client, host, token(client, host))
    assert (view["auto_manage_requests"], view["auto_manage_max"], view["auto_manage_restart"]) == (False, 10, 5)
