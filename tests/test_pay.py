"""/pay — the HTTPS payment page the bar-WiFi/Hotspot customer pages hand Stripe payments to
(2026-12-09). Render keeps no state for it: everything rides in the URL #fragment."""


def test_pay_page_is_served_uncached_and_unindexed(client):
    r = client.get("/pay")
    assert r.status_code == 200
    assert "js.stripe.com/v3" in r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "noindex" in r.headers["x-robots-tag"]


def test_pay_page_only_returns_to_private_network_pages(client):
    """The return address check is what stops /pay being an open redirect."""
    t = client.get("/pay").text
    assert "function safeReturnUrl" in t
    assert "u.protocol !== 'http:'" in t
    assert "a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168)" in t
