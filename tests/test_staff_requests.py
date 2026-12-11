"""Staff "Add songs" (2026-12-11): the customer page in staff mode sends the admin/bartender
token; the request is free, never reviewed, outside the guest gates, end of Up Next or Play next."""
import main
from conftest import customer_request, token


def staff_request(client, host, tok, song_ids, jump=False, ip="10.0.0.5"):
    return client.post(f"/api/bar/{host.jukebar_id}/request", params={"s": host.session},
                       json={"song_ids": song_ids, "staff_token": tok, "jump": jump,
                             "requester_name": "ignored"}, headers={"X-Test-IP": ip})


def view(client, host, tok):
    return client.get(f"/api/bar/{host.jukebar_id}/requests",
                      params={"s": host.session, "token": tok}).json()["requests"]


def test_bartender_staff_order_is_free_approved_and_named(client, host):
    bt = token(client, host, role="bartender", name="Barbara")
    r = staff_request(client, host, bt, ["song1"])
    assert r.status_code == 200 and r.json()["status"] == "approved"
    rid = r.json()["request_id"]
    req = main._bars[host.jukebar_id].requests[rid]
    assert req.staff and req.price == 0 and req.payment_method == "free"
    assert req.requester_name == "Barbara"
    # Never on the review list, even though the bar needs approval for guests.
    assert next(x for x in view(client, host, bt) if x["id"] == rid)["status"] == "approved"
    host.sync()
    assert host.requests[rid]["status"] == "approved"
    host.sync()
    assert main._bars[host.jukebar_id].requests[rid].status == "approved"


def test_admin_staff_order_play_next(client, host):
    adm = token(client, host)
    rid = staff_request(client, host, adm, ["song2"], jump=True).json()["request_id"]
    assert main._bars[host.jukebar_id].requests[rid].requester_name == "Staff"
    host.sync()
    assert host.requests[rid]["status"] == "approved_jump"


def test_bad_staff_token_is_refused_not_downgraded(client, host):
    r = staff_request(client, host, "not-a-token", ["song1"])
    assert r.status_code == 401
    assert not main._bars[host.jukebar_id].requests


def test_staff_ignores_closed_requests_throttle_and_local_only(client, host):
    bt = token(client, host, role="bartender")
    host.settings["accepting_requests"] = False
    host.sync()
    assert customer_request(client, host, ["song1"]).status_code == 403
    for i in range(4):   # over MAX_PENDING_SONGS_PER_REQUESTER, same address
        assert staff_request(client, host, bt, [f"song{i+1}"]).status_code == 200
    host.kiosk_mode = "localOnly"
    host.register()
    assert customer_request(client, host, ["song1"]).status_code == 404
    assert staff_request(client, host, bt, ["song1"]).status_code == 200


def test_staff_order_unknown_song_400_and_cancel_works(client, host):
    bt = token(client, host, role="bartender")
    assert staff_request(client, host, bt, ["nope"]).status_code == 400
    rid = staff_request(client, host, bt, ["song1"]).json()["request_id"]
    host.sync(); host.sync()
    r = client.post(f"/api/bar/{host.jukebar_id}/deny", params={"s": host.session, "token": bt},
                    json={"request_id": rid})
    assert r.status_code == 200


def test_local_only_page_opens_only_in_staff_mode(client, host):
    host.kiosk_mode = "localOnly"
    host.register()
    assert client.get(f"/bar/{host.jukebar_id}").status_code == 404
    assert client.get(f"/bar/{host.jukebar_id}", params={"staff": "1"}).status_code == 200
