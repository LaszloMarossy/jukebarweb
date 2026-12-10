"""Request lifecycle through the relay (master plan §4, §6, §16 throttle)."""
import main
from conftest import customer_request, token


def admin_view(client, host, tok):
    return client.get(f"/api/bar/{host.jukebar_id}/requests",
                      params={"s": host.session, "token": tok}).json()


def by_id(view, rid):
    return next(r for r in view["requests"] if r["id"] == rid)


def test_bartender_approve_reaches_the_host_and_comes_back_approved(client, host):
    rid = customer_request(client, host, ["song1"]).json()["request_id"]
    host.sync()                                  # host adopts it as pending
    assert host.requests[rid]["status"] == "pending"
    bt = token(client, host, role="bartender")
    client.post(f"/api/bar/{host.jukebar_id}/approve", params={"s": host.session, "token": bt},
                json={"request_id": rid})
    host.sync()                                  # host applies the approve action
    assert host.requests[rid]["status"] == "approved"
    host.sync()                                  # host echoes it back
    r = by_id(admin_view(client, host, bt), rid)
    assert r["status"] == "approved"
    assert r["paid"] is True and r["payment_method"] == "bartender"
    assert r["price"] == 2.0


def test_approving_a_free_request_keeps_it_free_and_cancellable(client, host):
    """B59 (2026-12-09): free approval (Personal mode, price 0) — approving is not a payment, so
    the request stays "free", unpaid, and Up Next's Cancel still works on it."""
    rid = customer_request(client, host, ["song1"]).json()["request_id"]
    main._bars[host.jukebar_id].requests[rid].price = 0.0
    host.sync()
    host.requests[rid]["price"] = 0.0
    bt = token(client, host, role="bartender")
    client.post(f"/api/bar/{host.jukebar_id}/approve", params={"s": host.session, "token": bt},
                json={"request_id": rid})
    host.sync()
    host.sync()
    r = by_id(admin_view(client, host, bt), rid)
    assert r["status"] == "approved"
    assert r["paid"] is False and r["payment_method"] == "free"
    resp = client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": bt},
                       json={"request_id": rid})
    assert resp.status_code == 200


def test_three_songs_use_the_bundle_price_and_free_mode_charges_nothing(client, host):
    rid = customer_request(client, host, ["song1", "song2", "song3"]).json()["request_id"]
    assert main._bars[host.jukebar_id].requests[rid].price == 5.0
    host.settings["bartender_enabled"] = False
    host.sync()
    rid2 = customer_request(client, host, ["song4"], customer_id="cust-2", ip="10.0.0.51").json()["request_id"]
    assert main._bars[host.jukebar_id].requests[rid2].price == 0.0


def test_free_mode_request_shows_as_up_next_not_needing_review(client, host):
    host.settings["bartender_enabled"] = False
    host.sync()
    rid = customer_request(client, host, ["song1"]).json()["request_id"]
    assert by_id(admin_view(client, host, token(client, host)), rid)["status"] == "approved"


def test_host_echo_cannot_rewrite_what_the_relay_recorded(client, host):
    rid = customer_request(client, host, ["song1"], name="Alice").json()["request_id"]
    host.sync()
    host.requests[rid].update(price=99.0, requester_name="Mallory", status="approved")
    host.sync()
    req = main._bars[host.jukebar_id].requests[rid]
    assert (req.price, req.requester_name, req.status) == (2.0, "Alice", "approved")


def test_cancel_only_free_requests(client, host):
    host.settings["bartender_enabled"] = False
    host.sync()
    admin = token(client, host)
    free = customer_request(client, host, ["song1"]).json()["request_id"]
    assert client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": admin},
                       json={"request_id": free}).status_code == 200
    paid = host.add_local_request(["song2"], status="approved")
    host.requests[paid].update(paid=True, payment_method="stripe")
    host.sync()
    assert client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": admin},
                       json={"request_id": paid}).status_code == 403


def test_requests_blocked_when_not_accepting_or_paused(client, host):
    host.settings["accepting_requests"] = False
    host.sync()
    assert customer_request(client, host, ["song1"]).status_code == 403
    host.settings["accepting_requests"] = True
    host.sync()
    client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                             "now_playing": None, "is_playing": False})
    assert customer_request(client, host, ["song1"]).status_code == 403
    # The admin toggle still shows the operator's real preference while paused.
    assert admin_view(client, host, token(client, host))["accepting_requests"] is True


def test_local_only_kiosk_has_no_internet_customer_path(client):
    from conftest import FakeHost
    h = FakeHost(client, kiosk_mode="localOnly")
    h.start_session()
    assert customer_request(client, h, ["song1"]).status_code == 404
    assert token(client, h)  # admin still reachable


def test_per_requester_throttle(client, host):
    assert customer_request(client, host, ["song1", "song2"]).status_code == 200   # 0 pending before
    assert customer_request(client, host, ["song3"]).status_code == 200            # 2 pending: not over
    assert customer_request(client, host, ["song4"]).status_code == 429            # 3 pending: blocked
    # Same person on another network (same customer_id) is still blocked; someone else isn't.
    assert customer_request(client, host, ["song4"], ip="10.9.9.9").status_code == 429
    assert customer_request(client, host, ["song4"], customer_id="cust-2", ip="10.0.0.77").status_code == 200


def test_throttle_frees_up_once_a_bartender_approves(client, host):
    ids = [customer_request(client, host, [s]).json()["request_id"] for s in ("song1", "song2", "song3")]
    assert customer_request(client, host, ["song4"]).status_code == 429
    host.sync()
    bt = token(client, host, role="bartender")
    client.post(f"/api/bar/{host.jukebar_id}/approve", params={"s": host.session, "token": bt},
                json={"request_id": ids[0]})
    host.sync()
    host.sync()
    assert customer_request(client, host, ["song4"]).status_code == 200


def test_kiosk_request_appears_on_render(client, host):
    rid = host.add_local_request(["song5"], name="Kiosk Kate")
    host.sync()
    r = by_id(admin_view(client, host, token(client, host)), rid)
    assert r["requester_name"] == "Kiosk Kate" and r["customer_id"] == "HOST"


def test_unknown_song_id_is_refused(client, host):
    # Bug B12 (2026-12-04): an id the host never registered would be stored and priced but could
    # never be queued. Refused before anything is recorded or charged.
    r = customer_request(client, host, ["not-in-catalog"])
    assert r.status_code == 400
    assert r.json()["detail"] == "Unknown song"
    # Same check in create-payment-intent, before any Stripe call (needs a key to get that far).
    main._bars[host.jukebar_id].stripe_secret_key = "sk_test_dummy"
    pi = client.post(f"/api/bar/{host.jukebar_id}/create-payment-intent", params={"s": host.session},
                     json={"song_ids": ["not-in-catalog"], "customer_id": "c"})
    assert pi.status_code == 400 and pi.json()["detail"] == "Unknown song"


def test_deny_before_the_host_ever_saw_the_request_still_reaches_the_host(client, host):
    # Bug B17 (2026-12-04): a bartender denied an internet request inside the 5 s gap before the
    # host's next sync. The relay stopped offering it (only "pending" rides new_requests) and the
    # host ignored a deny for an id it didn't know, so the denial never reached the host's own
    # request list — and was missing from the kiosk's report.
    rid = customer_request(client, host, ["song1"]).json()["request_id"]
    bt = token(client, host, role="bartender")
    r = client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": bt},
                    json={"request_id": rid})
    assert r.status_code == 200
    host.sync()
    assert host.requests[rid]["status"] == "denied"
    host.sync()   # once the host's echo has it, the relay stops re-offering it
    data = host.sync()
    assert rid not in [nr["id"] for nr in data["requests"]]
    assert main._bars[host.jukebar_id].requests[rid].status == "denied"


def test_customer_pages_get_the_reason_requests_are_closed(client, host):
    # 2026-12-04: customer.html explains why it can't take requests (paused / manual off / auto
    # watermark with when it reopens / last call). bar_display() is the live poll and must use
    # the effective value — it used to send the raw one, so the Request button came back while
    # paused and the submit then 403'd.
    bar = main._bars[host.jukebar_id]

    def view():
        d = client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
        c = client.get(f"/api/bar/{host.jukebar_id}/catalog", params={"s": host.session}).json()
        assert (c["accepting_requests"], c["closed_reason"]) == (d["accepting_requests"], d["closed_reason"])
        return d["accepting_requests"], d["closed_reason"]

    assert view() == (True, "")
    bar.is_playing = False
    assert view() == (False, "paused")
    bar.is_playing, bar.accepting_requests = True, False
    assert view() == (False, "manual")
    bar.auto_manage_requests, bar.auto_manage_max, bar.auto_manage_restart, bar.up_next_count = True, 10, 3, 11
    d = client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
    assert (d["closed_reason"], d["resume_at"], d["up_next_count"]) == ("auto", 3, 11)
    bar.auto_manage_max = 3
    assert view() == (False, "last_call")


def fake_stripe(monkeypatch, host):
    """Stripe's payment-intent check always answers "succeeded"."""
    import httpx

    class FakeStripe:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, **k):
            return httpx.Response(200, json={"status": "succeeded", "id": url.rsplit("/", 1)[-1]})

    monkeypatch.setattr(httpx, "AsyncClient", FakeStripe)
    main._bars[host.jukebar_id].stripe_secret_key = "sk_test_dummy"


def test_stripe_is_exempt_from_the_throttle(client, host, monkeypatch):
    # Master plan A10 "Stripe is exempt": a blocked requester can still pay by card, and a Stripe
    # request never counts toward anyone's pending-song total.
    fake_stripe(monkeypatch, host)
    for sid in ("song1", "song2", "song3"):
        customer_request(client, host, [sid])
    assert customer_request(client, host, ["song4"]).status_code == 429
    r = client.post(f"/api/bar/{host.jukebar_id}/payment-confirmed", params={"s": host.session},
                    json={"payment_intent_id": "pi_test_1", "song_ids": ["song4"], "customer_id": "cust-1",
                          "requester_name": "Guest"}, headers={"X-Test-IP": "10.0.0.50"})
    assert r.status_code == 200, r.text
    # Three pending card requests alone never block their payer.
    for n in (1, 2, 3):
        client.post(f"/api/bar/{host.jukebar_id}/payment-confirmed", params={"s": host.session},
                    json={"payment_intent_id": f"pi_c2_{n}", "song_ids": ["song1"], "customer_id": "cust-2",
                          "requester_name": "Card"}, headers={"X-Test-IP": "10.0.0.60"})
    assert customer_request(client, host, ["song2"], customer_id="cust-2", ip="10.0.0.60").status_code == 200


def test_closed_by_auto_manage_is_a_403_not_the_throttle_429(client, host):
    # Master plan A10: while the watermark has closed requests, a new one gets the plain
    # "not accepting" refusal, not the per-requester 429.
    host.settings.update(auto_manage_requests=True, auto_manage_max=1, auto_manage_restart=0, accepting_requests=False)
    host.sync()
    r = customer_request(client, host, ["song1"])
    assert r.status_code == 403 and "Not accepting" in r.json()["detail"]


def test_stripe_request_cannot_be_cancelled_even_before_the_host_saw_it(client, host, monkeypatch):
    # Master plan §6: Cancel is blocked for a card-paid request in its brief pre-sync "pending" window.
    fake_stripe(monkeypatch, host)
    r = client.post(f"/api/bar/{host.jukebar_id}/payment-confirmed", params={"s": host.session},
                    json={"payment_intent_id": "pi_x", "song_ids": ["song1"], "customer_id": "c", "requester_name": "Card"})
    rid = r.json()["request_id"]
    assert main._bars[host.jukebar_id].requests[rid].status == "pending"
    admin = token(client, host)
    # Master plan §7: it never shows as needing review — the admin/bartender view reads it as approved.
    assert by_id(admin_view(client, host, admin), rid)["status"] == "approved"
    assert client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": admin},
                       json={"request_id": rid}).status_code == 403


def test_spotify_unavailable_reaches_every_page(client, host):
    """Android's 'Spotify songs are being skipped' warning (2026-12-07): admin/bartender read
    /nowplaying, customer reads /display."""
    def push(flag):
        client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                                 "now_playing": None, "is_playing": True,
                                                 "spotify_unavailable": flag})
    np = lambda: client.get(f"/api/bar/{host.jukebar_id}/nowplaying", params={"s": host.session}).json()
    disp = lambda: client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
    assert np()["spotify_unavailable"] is False and disp()["spotify_unavailable"] is False
    push(True)
    assert np()["spotify_unavailable"] is True and disp()["spotify_unavailable"] is True
    push(False)
    assert np()["spotify_unavailable"] is False


def test_player_controls_refused_during_spotify_outage(client, host):
    """Play, Next and Prev are refused while the kiosk shows its Spotify outage screen
    (2026-12-07: Next/Prev used to restart playback and show 'playing' during the outage)."""
    admin = token(client, host)
    client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                             "now_playing": None, "is_playing": False,
                                             "spotify_outage_active": True})
    ctl = lambda a: client.post(f"/api/bar/{host.jukebar_id}/control", params={"s": host.session, "token": admin},
                                json={"action": a}).status_code
    assert [ctl(a) for a in ("play", "next", "prev")] == [409, 409, 409]
    assert ctl("pause") == 200
    client.post("/api/host/nowplaying", json={"jukebar_id": host.jukebar_id, "session": host.session,
                                             "now_playing": None, "is_playing": True,
                                             "spotify_outage_active": False})
    assert ctl("next") == 200


def test_silent_host_stops_new_requests_and_payments_but_honours_a_paid_one(client, host, monkeypatch):
    # 2026-12-10: a host that died without End Session leaves its relay session up to 2 h; after
    # 5 min of silence nothing new (request or card payment) may be taken for it. A payment that
    # already succeeded is still recorded (the guest paid; the host picks it up if it returns).
    import time
    fake_stripe(monkeypatch, host)
    bar = main._bars[host.jukebar_id]
    bar.price_per_song, bar.currency = 1.0, "EUR"
    bar.now_playing = {"id": "song1", "title": "Old song"}
    bar.last_seen = time.time() - main.BAR_TIMEOUT_SECONDS - 5
    d = client.get(f"/api/bar/{host.jukebar_id}/display", params={"s": host.session}).json()
    assert (d["accepting_requests"], d["closed_reason"]) == (False, "offline")
    assert d["now_playing"] is None   # no stale song on the customer page
    r = customer_request(client, host, ["song1"])
    assert r.status_code == 403 and "Not accepting" in r.json()["detail"]
    r = client.post(f"/api/bar/{host.jukebar_id}/create-payment-intent", params={"s": host.session},
                    json={"song_ids": ["song1"]})
    assert r.status_code == 403
    r = client.post(f"/api/bar/{host.jukebar_id}/payment-confirmed", params={"s": host.session},
                    json={"payment_intent_id": "pi_late", "song_ids": ["song1"], "requester_name": "Card"})
    assert r.status_code == 200
    # The admin toggle keeps the operator's real setting; one sync reopens.
    assert admin_view(client, host, token(client, host))["accepting_requests"] is True
    host.sync()
    assert customer_request(client, host, ["song1"]).status_code == 200
