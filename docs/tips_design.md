# Tip the bar — design (2026-12-17)

Decided by the user: 2026-12-11 (tips in both Venue modes, card via jukebars.com into the bar's
own Stripe + cash, separate from requests, never in the personal app) and 2026-12-17 (preset
amounts + "Other amount"; on the kiosk a "Tip the bar" QR plus "or tip at the bar" when cash is on).

## What guests see
- **Customer pages** (render, iOS WiFi, Android WiFi): a "Tip the bar" button, shown whenever
  tips are on — also while requests are closed or the music is paused. It opens a sheet:
  three preset amounts + "Other amount" (never below the currency's Stripe minimum), an optional
  name, **Pay by card** (card tips on) and/or "or tip at the bar — pay your bartender" (cash on).
- **Kiosk screen** (iOS, Android): a small "Tip the bar" QR that opens the customer page's tip
  sheet (`…#tip`), with "or tip at the bar" under it when cash is on. The kiosk never takes a card.
- A tip never buys a song, never moves one up, never touches the request throttle or auto-manage.

## Rules
- Venue only. A free_only (Personal) bar refuses every tip setting and endpoint (409 `free_only`).
- Allowed in **both** Venue modes, including Commercial: tips are not song payments, so
  `stripe_enabled` (song payments, refused in Commercial) stays separate from `tips_card`.
  Card tips need the bar's Stripe keys — the Commercial wizard asks for them in a "Tips" step.
- Card tips need a customer page: not in Local Only (like Stripe); cash still shown on the kiosk.
- Not gated by `accepting_requests`, pause, or the offline-host close (a tip doesn't need the kiosk).

## Settings (host-owned, normal desired_settings echo)
`tips_card` (bool), `tips_cash` (bool), `tip_amounts` ([3 numbers], bar currency; default from the
song price scale: 1/2/5 × the currency's base unit). `tips_card` true is refused (409
`stripe_keys`) without a publishable + secret key. All 13-surface rules from CLAUDE.md apply.

## Money path
Same as song payments (CLAUDE.md "Every Stripe payment is taken on jukebars.com"):
- Internet: relay `POST /api/bar/{id}/tip-intent {amount, name}` → PaymentIntent on the bar's key,
  description "JukeBar <bar> tip from <name>", metadata `kind=tip`; customer pays on the render
  page; `POST /api/bar/{id}/tip-confirmed {payment_intent_id}` verifies `succeeded` with Stripe and
  records it once (idempotent by PI id).
- WiFi/hotspot: host `POST /api/tip/create-payment-intent` + `/api/tip/confirmed`, phone handed to
  `jukebars.com/pay` and back, exactly like a song payment.
- The amount recorded is Stripe's, never the page's.

## Where tips show up
- Relay → host: confirmed tips ride the sync response as `new_tips` (upstream, like `new_requests`);
  the host stores them with the session (one list per platform: iOS `LocalStorage`, Android
  `LocalRequestManager`'s store) and echoes the full list every sync (downstream, upsert).
- Admin (kiosk, WiFi, render): Tips settings (card / cash / three amounts) + "Tips this session:
  N, total X" with a list (time, name, amount). Bartender pages: the same total and list.
- Reports: a tip row per card tip (type `tip`, time, name, amount, PaymentIntent id); cash tips
  aren't recorded (the bar handles them).
- End Session clears tips with everything else (the report keeps them).

## Build order
1. Relay: settings echo + tip endpoints + `new_tips` + `/display` tips block; pytest.
2. iOS + Android: settings, LAN endpoints, tip store + echo, kiosk QR, admin settings/list, reports.
3. Pages: customer tip sheet (3), admin Tips (3), bartender total (2), `/pay` text for tips.
4. Tests (test plan §18 G): card tip in Stripe test mode on each transport, cash note, Personal app
   has none, minimums, Local Only, Commercial with keys.
