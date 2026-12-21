"""Tip the bar (docs/tips_design.md): Venue only, both modes, separate from song payments.

Card tips are the bar's own Stripe Payment Link (2026-12-21): the guest pays on Stripe's page,
never through the relay. The host reads completed payments from Stripe itself and echoes its tip
list every sync; the relay only relays settings, the link and that list."""
import main
from conftest import token as _token

LINK = "https://buy.stripe.com/test_abc123"


def _settings(client, host, tok, **fields):
    return client.post(f"/api/bar/{host.jukebar_id}/settings?s={host.session}&token={tok}", json=fields)


def _staff(client, host, tok):
    return client.get(f"/api/bar/{host.jukebar_id}/requests?s={host.session}&token={tok}").json()


def test_settings_echo_and_staff_payload(client, host):
    host.start_session()
    tok = _token(client, host)
    assert _settings(client, host, tok, tips_card=True, tips_cash=True, tip_link=LINK).status_code == 200
    bar = main._bars[host.jukebar_id]
    assert not bar.tips_card and {"tips_card", "tip_link"} <= set(bar.desired_settings)
    host.sync()   # host applies desired settings
    host.sync()   # and echoes them: pending clears
    assert bar.tips_card and bar.tips_cash and bar.tip_link == LINK
    assert not {"tips_card", "tips_cash", "tip_link"} & set(bar.desired_settings)
    staff = _staff(client, host, tok)
    assert staff["tips_card"] and staff["tip_link"] == LINK and staff["tips_total"] == 0
    assert staff["tips_keys"] is False   # notifications need the secret key, card tips don't


def test_card_tips_need_a_link_and_personal_refuses(client, host):
    host.start_session()
    tok = _token(client, host)
    r = _settings(client, host, tok, tips_card=True)
    assert r.status_code == 409 and r.json()["detail"] == "tip_link"
    assert _settings(client, host, tok, tip_link="http://buy.stripe.com/x").status_code == 400
    assert _settings(client, host, tok, tip_link="javascript:alert(1)").status_code == 400
    # Link and switch in one call is fine; clearing the link is allowed.
    assert _settings(client, host, tok, tips_card=True, tip_link=LINK).status_code == 200
    assert _settings(client, host, tok, tip_link="").status_code == 200
    assert _settings(client, host, tok, tips_cash=True).status_code == 200
    host.settings["free_only"] = True
    host.sync()
    r = _settings(client, host, tok, tips_cash=True)
    assert r.status_code == 409 and r.json()["detail"] == "free_only"


def test_display_shows_only_the_link(client, host):
    host.settings.update(tips_card=True, tips_cash=True, tip_link=LINK)
    host.start_session(stripe_publishable_key="pk_test_x", stripe_secret_key="sk_test_x")
    t = client.get(f"/api/bar/{host.jukebar_id}/display?s={host.session}").json()["tips"]
    assert t == {"card": True, "cash": False, "link": LINK}   # cash tips retired 2026-12-21
    assert "sk_test_x" not in str(t) and "pk_test_x" not in str(t)


def test_card_off_without_link_and_bad_link_dropped(client, host):
    host.settings.update(tips_card=True, tips_cash=False, tip_link="ftp://nope")
    host.start_session()
    bar = main._bars[host.jukebar_id]
    assert bar.tip_link == "" and main._tips_public(bar) == {"card": False, "cash": False, "link": ""}


def test_host_tip_list_reaches_staff_pages(client, host):
    """Tips the host read from Stripe ride the echo; the relay keeps them (upsert, never delete)."""
    host.settings.update(tips_card=True, tip_link=LINK, music_mode="commercial", tips_watch="on")
    host.start_session()
    host.tips["cs_1"] = {"id": "cs_1", "amount": 400.0, "currency": "huf", "name": "Anna",
                         "message": "Great music!", "at": "2026-12-21T17:00:00Z"}
    host.sync()
    tok = _token(client, host)
    staff = _staff(client, host, tok)
    assert staff["tips_total"] == 400.0 and staff["tips"][0]["name"] == "Anna"
    assert staff["tips"][0]["message"] == "Great music!"
    assert staff["tips_watch"] == "on"
    host.tips.clear()
    host.sync()
    assert _staff(client, host, tok)["tips_total"] == 400.0


def test_old_tip_endpoints_are_gone(client, host):
    host.start_session()
    base = f"/api/bar/{host.jukebar_id}"
    assert client.post(f"{base}/tip-intent?s={host.session}", json={"amount": 5}).status_code in (404, 405)
    assert "new_tips" not in host.sync()
