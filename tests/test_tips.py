"""Tip the bar (docs/tips_design.md): Venue only, both modes, separate from song payments.

Stripe is faked at the httpx layer: tip-intent creates a PaymentIntent, tip-confirmed reads it."""
import httpx
import pytest

import main
from conftest import token as _token

KEYS = {"stripe_publishable_key": "pk_test_x", "stripe_secret_key": "sk_test_x"}


class FakeStripe:
    """Minimal PaymentIntent store behind httpx.AsyncClient."""
    def __init__(self):
        self.pis = {}

    def handler(self, request: httpx.Request):
        if request.method == "POST" and request.url.path == "/v1/payment_intents":
            form = dict(httpx.QueryParams(request.content.decode()))
            pid = f"pi_{len(self.pis) + 1}"
            self.pis[pid] = {"id": pid, "client_secret": pid + "_secret", "status": "requires_payment_method",
                             "amount": int(form["amount"]), "currency": form["currency"],
                             "metadata": {"kind": form.get("metadata[kind]"), "name": form.get("metadata[name]")}}
            return httpx.Response(200, json=self.pis[pid])
        pid = request.url.path.rsplit("/", 1)[-1]
        if pid in self.pis:
            return httpx.Response(200, json=self.pis[pid])
        return httpx.Response(404, json={"error": {"message": "no such PI"}})


@pytest.fixture
def stripe(monkeypatch):
    fake = FakeStripe()
    real = httpx.AsyncClient

    def client(*a, **kw):
        kw["transport"] = httpx.MockTransport(fake.handler)
        return real(*a, **kw)
    monkeypatch.setattr(httpx, "AsyncClient", client)
    return fake


def _settings(client, host, tok, **fields):
    return client.post(f"/api/bar/{host.jukebar_id}/settings?s={host.session}&token={tok}", json=fields)


def _tips_on(host, **extra):
    host.settings.update(tips_card=True, tips_cash=True, **extra)
    host.start_session(**KEYS)


def test_settings_echo_and_staff_payload(client, host):
    host.start_session(**KEYS)
    tok = _token(client, host)
    assert _settings(client, host, tok, tips_card=True, tips_cash=True, tip_amounts=[2, 3, 10]).status_code == 200
    bar = main._bars[host.jukebar_id]
    assert not bar.tips_card and {"tips_card", "tip_amounts"} <= set(bar.desired_settings)
    host.sync()   # host applies desired settings
    host.sync()   # and echoes them: pending clears
    assert bar.tips_card and bar.tips_cash and bar.tip_amounts == [2.0, 3.0, 10.0]
    assert not {"tips_card", "tips_cash", "tip_amounts"} & set(bar.desired_settings)
    staff = client.get(f"/api/bar/{host.jukebar_id}/requests?s={host.session}&token={tok}").json()
    assert staff["tips_card"] and staff["tip_amounts"] == [2.0, 3.0, 10.0] and staff["tips_total"] == 0


def test_card_tips_need_keys_and_personal_refuses(client, host):
    host.start_session()   # no Stripe keys
    tok = _token(client, host)
    r = _settings(client, host, tok, tips_card=True)
    assert r.status_code == 409 and r.json()["detail"] == "stripe_keys"
    assert _settings(client, host, tok, tips_cash=True).status_code == 200
    assert _settings(client, host, tok, tip_amounts=[1, 2]).status_code == 400
    host.settings["free_only"] = True
    host.sync()
    r = _settings(client, host, tok, tips_cash=True)
    assert r.status_code == 409 and r.json()["detail"] == "free_only"


def test_display_shows_tips_without_secrets(client, host):
    _tips_on(host)
    t = client.get(f"/api/bar/{host.jukebar_id}/display?s={host.session}").json()["tips"]
    assert t == {"card": True, "cash": True, "amounts": [1.0, 2.0, 5.0], "currency": "eur",
                 "min": 0.5, "publishable_key": "pk_test_x"}
    assert "sk_test_x" not in str(t)


def test_local_only_has_no_card_tips(client):
    from conftest import FakeHost
    h = FakeHost(client, kiosk_mode="localOnly")
    h.settings.update(tips_card=True, tips_cash=True)
    h.start_session(**KEYS)
    bar = main._bars[h.jukebar_id]
    pub = main._tips_public(bar)
    assert pub["card"] is False and pub["cash"] is True


def test_card_tip_end_to_end_in_commercial(client, host, stripe):
    """Commercial refuses song payments but takes card tips (separate from stripe_enabled)."""
    _tips_on(host, music_mode="commercial")
    base = f"/api/bar/{host.jukebar_id}"
    r = client.post(f"{base}/tip-intent?s={host.session}", json={"amount": 0.2})
    assert r.status_code == 400   # below EUR minimum
    r = client.post(f"{base}/tip-intent?s={host.session}", json={"amount": 2, "name": "Anna"})
    assert r.status_code == 200 and r.json()["amount"] == 200
    pid = r.json()["payment_intent_id"]
    assert stripe.pis[pid]["metadata"] == {"kind": "tip", "name": "Anna"}
    # Not paid yet → not recorded.
    assert client.post(f"{base}/tip-confirmed?s={host.session}", json={"payment_intent_id": pid}).status_code == 402
    stripe.pis[pid]["status"] = "succeeded"
    r = client.post(f"{base}/tip-confirmed?s={host.session}", json={"payment_intent_id": pid})
    assert r.status_code == 200 and r.json()["tip"]["amount"] == 2.0
    # Idempotent: confirming again doesn't add a second tip.
    client.post(f"{base}/tip-confirmed?s={host.session}", json={"payment_intent_id": pid})
    bar = main._bars[host.jukebar_id]
    assert len(bar.tips) == 1
    # Host adopts it via new_tips, echoes it back, and it stops being re-sent.
    data = host.sync()
    assert [t["id"] for t in data["new_tips"]] == [pid] and pid in host.tips
    assert host.sync()["new_tips"] == []
    tok = _token(client, host)
    staff = client.get(f"{base}/requests?s={host.session}&token={tok}").json()
    assert staff["tips_total"] == 2.0 and staff["tips"][0]["name"] == "Anna"


def test_tips_ignore_closed_requests_but_not_song_payments(client, host, stripe):
    _tips_on(host, accepting_requests=False)
    base = f"/api/bar/{host.jukebar_id}"
    assert client.post(f"{base}/tip-intent?s={host.session}", json={"amount": 5}).status_code == 200


def test_non_tip_payment_intent_is_refused(client, host, stripe):
    _tips_on(host)
    base = f"/api/bar/{host.jukebar_id}"
    stripe.pis["pi_song"] = {"id": "pi_song", "status": "succeeded", "amount": 200, "currency": "eur", "metadata": {}}
    r = client.post(f"{base}/tip-confirmed?s={host.session}", json={"payment_intent_id": "pi_song"})
    assert r.status_code == 400
    assert main._bars[host.jukebar_id].tips == {}
