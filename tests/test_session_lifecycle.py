"""End Session and session rotation: nothing from an ended session survives on the relay.

Automates the master plan's §2 "Session leftovers don't cross sessions" and "End Session destroys
the session everywhere, immediately" (relay side), plus bug B3's regression test.
"""
from conftest import FakeHost, customer_request, login, sha, token


def admin_requests(client, host, tok):
    return client.get(f"/api/bar/{host.jukebar_id}/requests",
                      params={"s": host.session, "token": tok})


def test_new_session_starts_with_no_requests_or_up_next(client, host):
    # Old session: one request still pending (customer web), one approved and in Up Next (kiosk).
    customer_request(client, host, ["song1"])
    host.add_local_request(["song2", "song3"], status="approved")
    host.sync()
    tok = token(client, host)
    before = admin_requests(client, host, tok).json()
    assert len(before["requests"]) == 2 and before["up_next_count"] == 2

    host.end_session()
    host.start_session()
    host.sync()

    tok = token(client, host)
    after = admin_requests(client, host, tok).json()
    assert after["requests"] == []
    assert after["up_next_count"] == 0
    display = client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
    assert display["requests"] == []


def test_new_session_starts_empty_even_if_unregister_was_lost(client, host):
    """The host retries unregister, but a dead network can still drop it: the next register with
    a new session id must build a fresh record, not update the old one."""
    customer_request(client, host, ["song1"])
    host.add_local_request(["song2"], status="approved")
    host.sync()
    old_admin = token(client, host)
    host.requests.clear()        # End Session on the kiosk, but the unregister never arrived
    host.up_next.clear()
    host.start_session()
    host.sync()
    tok = token(client, host)
    view = admin_requests(client, host, tok).json()
    assert view["requests"] == [] and view["up_next_count"] == 0
    assert admin_requests(client, host, old_admin).status_code == 401


def test_end_session_takes_every_page_down_until_a_new_session(client, host):
    old = host.session
    admin = token(client, host)
    bartender = token(client, host, role="bartender")
    host.end_session()

    jid = host.jukebar_id
    for path in ("catalog", "nowplaying", "display"):
        assert client.get(f"/api/bar/{jid}/{path}", params={"s": old}).status_code == 404, path
    for tok in (admin, bartender):
        r = client.get(f"/api/bar/{jid}/requests", params={"s": old, "token": tok})
        assert r.status_code == 404
    assert login(client, host).status_code == 404


def test_old_tokens_and_links_refused_in_the_new_session(client, host):
    old = host.session
    admin = token(client, host)
    bartender = token(client, host, role="bartender")
    host.end_session()
    host.start_session()

    jid = host.jukebar_id
    # Old link (old ?s=): the session check fails before any token is looked at.
    for tok in (admin, bartender):
        assert client.get(f"/api/bar/{jid}/requests", params={"s": old, "token": tok}).status_code == 403
    # Old token on the new link: tokens belonged to the old BarSession and are gone.
    for tok in (admin, bartender):
        assert client.get(f"/api/bar/{jid}/requests",
                          params={"s": host.session, "token": tok}).status_code == 401


def test_new_session_has_no_bartender_sessions(client, host):
    token(client, host, role="bartender", name="Old Barbara")
    host.end_session()
    host.start_session()
    admin = token(client, host)
    r = client.get(f"/api/bar/{host.jukebar_id}/bartender_sessions",
                   params={"s": host.session, "token": admin})
    assert r.status_code == 200
    assert r.json()["sessions"] == []


def test_old_session_link_says_session_ended_not_wrong_pin(client, host):
    """Bug B3: the correct PIN on an ended session's admin page read as 'Incorrect PIN'."""
    old = host.session
    host.end_session()
    host.start_session()
    r = client.post(f"/api/bar/{host.jukebar_id}/authenticate", params={"s": old},
                    json={"pin_hash": sha("1234"), "role": "admin"})
    assert r.status_code == 404
    assert "ended" in r.json()["detail"]
    # The new session's link still tells a wrong PIN apart from the right one.
    assert login(client, host, pin="0000").status_code == 403
    assert login(client, host).status_code == 200


def test_old_session_link_attempts_dont_count_toward_lockout(client, host):
    old = host.session
    host.end_session()
    host.start_session()
    for _ in range(5):
        client.post(f"/api/bar/{host.jukebar_id}/authenticate", params={"s": old},
                    json={"pin_hash": sha("1234"), "role": "admin"}, headers={"X-Test-IP": "10.0.0.5"})
    assert login(client, host, ip="10.0.0.5").status_code == 200


def test_re_register_same_session_keeps_live_state(client, host):
    """A settings change re-registers the same session: requests and Up Next must survive."""
    customer_request(client, host, ["song1"])
    host.add_local_request(["song2"], status="approved")
    host.sync()
    host.register(bar_name="Renamed Bar")
    tok = token(client, host)
    data = admin_requests(client, host, tok).json()
    assert data["bar_name"] == "Renamed Bar"
    assert len(data["requests"]) == 2
    assert data["up_next_count"] == 1


def test_unregister_needs_the_current_session(client, host):
    r = client.post("/api/host/unregister", json={"jukebar_id": host.jukebar_id, "session": "stale"})
    assert r.status_code == 403
    assert client.get(f"/api/bar/{host.jukebar_id}/display").status_code == 200
    assert host.end_session().status_code == 200
    assert host.end_session().status_code == 200  # idempotent: already gone is fine


def test_old_session_sync_is_rejected(client, host):
    """A sync still in flight from the ended session can't write into the new one."""
    old = host.session
    host.end_session()
    host.start_session()
    r = client.post("/api/host/sync", json={"jukebar_id": host.jukebar_id, "session": old,
                                            "requests": [{"id": "ghost", "song_ids": ["song1"],
                                                          "status": "approved"}]})
    assert r.status_code == 403
    import main
    assert "ghost" not in main._bars[host.jukebar_id].requests


def test_wifi_session_then_internet_session_starts_empty(client):
    """WiFi transport never registers with the relay, so an internet session that follows one
    starts from a fresh record (the host wiped its own store at End Session)."""
    h = FakeHost(client)
    h.session = "wifi-session"
    h.add_local_request(["song1"])  # lived only on the LAN host
    h.requests.clear()               # End Session wipes the host's store
    h.start_session()
    h.sync()
    tok = token(client, h)
    assert admin_requests(client, h, tok).json()["requests"] == []


def test_bartender_pin_kept_by_host_works_in_new_session(client, host):
    """Relay side of bug B4: a PIN the host carries into the new session's register works."""
    host.end_session()
    host.start_session()
    assert login(client, host, role="bartender", name="Barbara").status_code == 200


def test_album_art_is_served_once_not_in_every_poll(client, host):
    """2026-12-11 (Render bandwidth): the host's embedded artwork_data_url must not ride every
    /display, /nowplaying and /requests poll; the relay serves it at a cached art_url instead."""
    import base64
    host.start_session()
    jpeg = b"\xff\xd8\xff\xe0fake-jpeg-bytes" * 50
    np = {"id": "s1", "title": "T", "artist": "A",
          "artwork_data_url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}
    r = client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                                    "now_playing": np, "is_playing": True})
    assert r.status_code == 200
    d = client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
    song = d["now_playing"]
    assert "artwork_data_url" not in song and song["title"] == "T"
    art = client.get(song["art_url"])
    assert art.status_code == 200 and art.content == jpeg
    assert art.headers["content-type"] == "image/jpeg" and "max-age" in art.headers["cache-control"]
    assert client.get(f"/api/bar/{host.jukebar_id}/art/0000000000000000").status_code == 404
