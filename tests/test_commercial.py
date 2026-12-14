"""Commercial mode (Soundtrack, Venue app — design: docs/commercial_mode_design.md, test plan A).

Every request is free and staff-approved: Stripe and auto-accept are refused, prices read as 0.
The flag is host-only (register + every sync echo); the Soundtrack credential never reaches us."""
import json

import main
from conftest import CATALOG, token as _token


def _settings(client, host, tok, **fields):
    return client.post(f"/api/bar/{host.jukebar_id}/settings?s={host.session}&token={tok}", json=fields)


def _commercial(host):
    host.settings.update(music_mode="commercial", bartender_enabled=True, stripe_enabled=False)
    host.register()
    return main._bars[host.jukebar_id]


def test_register_stores_mode_and_sync_keeps_it(client, host):
    bar = _commercial(host)
    assert bar.music_mode == "commercial" and bar.require_approval
    host.sync()
    assert main._bars[host.jukebar_id].music_mode == "commercial"
    # The echo is the truth: a host back in Licensed mode clears it.
    host.settings["music_mode"] = ""
    host.sync()
    assert main._bars[host.jukebar_id].music_mode == ""


def test_stripe_and_auto_accept_refused(client, host):
    _commercial(host)
    tok = _token(client, host)
    for fields in ({"stripe_enabled": True}, {"bartender_enabled": False}):
        r = _settings(client, host, tok, **fields)
        assert r.status_code == 409 and r.json()["detail"] == "commercial"
    assert main._bars[host.jukebar_id].desired_settings == {}
    # Unrelated toggles still work.
    assert _settings(client, host, tok, accepting_requests=False).status_code == 200
    r = client.post(f"/api/bar/{host.jukebar_id}/create-payment-intent?s={host.session}",
                    json={"song_ids": [CATALOG[0]["id"]]})
    assert r.status_code == 409 and r.json()["detail"] == "commercial"


def test_requests_free_and_pending(client, host):
    _commercial(host)
    r = client.post(f"/api/bar/{host.jukebar_id}/request?s={host.session}",
                    json={"song_ids": [CATALOG[0]["id"], CATALOG[1]["id"]], "customer_id": "g1",
                          "requester_name": "Guest"})
    assert r.status_code == 200 and r.json()["status"] == "pending"
    req = main._bars[host.jukebar_id].requests[r.json()["request_id"]]
    assert req.price == 0.0 and req.payment_method == "free"
    host.sync()
    assert host.requests[req.id]["status"] == "pending"   # host doesn't auto-accept
    cat = client.get(f"/api/bar/{host.jukebar_id}/catalog?s={host.session}").json()
    assert cat["price_per_song"] == 0 and cat["price_for_three"] == 0
    assert cat["music_mode"] == "commercial" and cat["require_approval"] is True
    disp = client.get(f"/api/bar/{host.jukebar_id}/display?s={host.session}").json()
    assert disp["music_mode"] == "commercial"


def test_map_and_reports_allowed(client, host):
    _commercial(host)
    tok = _token(client, host)
    r = client.post(f"/api/bar/{host.jukebar_id}/reports/generate?s={host.session}&token={tok}")
    assert r.status_code == 200
    r = client.post("/api/map/register", json={
        "jukebar_id": host.jukebar_id, "bar_name": "Test Bar", "lat": 47.5, "lng": 19.0,
        "artists": [{"name": "Dismember", "song_count": 2}], "music_mode": "commercial"})
    assert r.status_code == 200, r.text


def test_credential_never_in_payloads(client, host):
    """Even if a host wrongly sent its Soundtrack credential, nothing echoes it anywhere."""
    secret = "SOUNDTRACK-SECRET-xyz"
    host.settings.update(music_mode="commercial")
    host.register(soundtrack_token=secret)
    data = host.sync()
    tok = _token(client, host)
    bodies = [json.dumps(data),
              client.get(f"/api/bar/{host.jukebar_id}/catalog?s={host.session}").text,
              client.get(f"/api/bar/{host.jukebar_id}/display?s={host.session}").text,
              client.get(f"/api/bar/{host.jukebar_id}/requests?s={host.session}&token={tok}").text]
    assert all(secret not in b for b in bodies)


def test_music_warning_reaches_every_page(client, host):
    """E5: the host's Soundtrack warning text reaches /nowplaying (admin/bartender), /display
    (customer) and /requests; an empty push clears it."""
    _commercial(host)
    tok = _token(client, host)
    def push(text):
        client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                                 "now_playing": None, "is_playing": True, "music_warning": text})
    base = f"/api/bar/{host.jukebar_id}"
    pages = lambda: [client.get(f"{base}/nowplaying?s={host.session}").json()["music_warning"],
                     client.get(f"{base}/display?s={host.session}").json()["music_warning"],
                     client.get(f"{base}/requests?s={host.session}&token={tok}").json()["music_warning"]]
    assert pages() == ["", "", ""]
    push("Soundtrack player is offline — open the Soundtrack app on this device.")
    assert all(p.startswith("Soundtrack player is offline") for p in pages())
    push("")
    assert pages() == ["", "", ""]
