"""Settings for a run: devices.json (committed, no secrets) + .env.local (gitignored, the user's).

.env.local keys (all optional; see .env.example):
  ADMIN_PIN        admin PIN the wizard sets. Unset → a fresh random test PIN per run, written to
                   out/<run>/test_pin.txt so a person can sign in to the pages.
  BARTENDER_PIN    bartender PIN for the bartender-page checks.
  TIP_LINK         Stripe test Payment Link (https://buy.stripe.com/test_…).
  STRIPE_SK_TEST   Stripe test secret key (sk_test_…), for tip notifications.
  STRIPE_PK_TEST   Stripe test publishable key, for card-payment requests.
Claude never reads this file; the scripts do, when the user starts them.
"""
import json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))


def devices() -> dict:
    with open(os.path.join(HERE, "devices.json")) as f:
        return json.load(f)


def secrets() -> dict:
    """The user's own values. E2E_NO_SECRETS=1 (set for runs Claude starts) skips the file:
    generated test PINs only, no Stripe values."""
    out, p = {}, os.path.join(HERE, ".env.local")
    if os.environ.get("E2E_NO_SECRETS") == "1":
        return out
    if os.path.exists(p):
        for line in open(p):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def test_pin() -> str:
    return "".join(random.choice("123456789") for _ in range(6))
