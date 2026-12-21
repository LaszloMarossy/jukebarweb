# Tip the bar — design (2026-12-17; Payment Link since 2026-12-21)

Decided by the user: 2026-12-11 (tips in both Venue modes, card into the bar's own Stripe + cash,
separate from requests, never in the personal app), 2026-12-17 (kiosk "Tip the bar" QR, cash
note), and **2026-12-21: card tips are the bar's own Stripe Payment Link, everywhere** — including
Local Only, where the guest's phone can't reach the kiosk. Pop-ups read from Stripe every 20 s;
several new tips show in a row with a random animation.

## What guests see
**2026-12-21 (user): cash tips retired — a tip QR code / button or nothing.** "it is
self-explanatory that people can tip the bar". `tips_cash` stays on the wire for older hosts but is
ignored everywhere (guest pages get `cash: false`; no cash switch on any admin or setup page). Lines
below about cash describe the earlier design.

- **Kiosk screen** (iOS, Android), every kiosk mode incl. Local Only: "TIP THE BAR ONLINE" + a QR
  of the bar's Payment Link, and under it "or tip your bartender directly" when cash is on
  (user, 2026-12-21: "or", so it can't read as "pay the bartender only"). Cash only: "TIP THE
  BAR" + "Tip your bartender directly". In Local Only the tip QR is the only code, shown large.
- **Customer pages** (render, iOS WiFi, Android WiFi): a "♥ Tip the bar" button whenever tips are
  on (also while requests are closed or the music is paused). It opens a small sheet: "Tip the bar
  online →" (opens the Payment Link in a new tab) and/or "or tip your bartender directly".
- Guests choose the amount and pay on **Stripe's page** (buy.stripe.com or the bar's custom
  domain) — Stripe's own Apple Pay / Google Pay, receipt, minimums. No amount buttons of ours.
- A tip never buys a song, never moves one up, never touches the request throttle or auto-manage.

## Owner setup
Stripe Dashboard → Payment Links → New → "Customers choose what to pay" (optional suggested,
minimum, maximum). Our guidance names only **two optional text fields, "Name" and "Message"** —
the only ones JukeBar reads. Everything else (after-payment page or redirect, other fields,
receipts) is the owner's own choice; guests tipped from Stripe's page and need not come back
anywhere (user, 2026-12-21). Paste the link in the
wizard (Commercial: its Tips step; Licensed music: the end of the payments step, since
2026-12-21) or Admin → Tips (any admin surface; Return saves it, and the bar's first link turns card
tips on). The **secret key is optional**:
with it the kiosk shows tips (pop-up, Admin list, report); without it the owner sees tips only in
Stripe. No publishable key is needed for tips.

## Rules
- Venue only. A free_only (Personal) bar refuses every tip setting (409 `free_only`).
- Both Venue modes, Commercial included (`stripe_enabled` = song payments stays separate).
- `tips_card` true is refused without a link (409 `tip_link`); a non-https link is 400. Clearing
  the link turns card tips off.
- Not gated by `accepting_requests`, pause, Local Only, or the offline-host close.

## Settings (host-owned, normal desired_settings echo)
`tips_card` (bool), `tips_cash` (bool), `tip_link` (string, `https://…`, ≤ 300 chars). Host-only
`tips_watch` status: `on` / `no_key` / `not_found` (link isn't in the key's account) / `error` /
`off` — the staff pages show a note for the middle three.

## Reading tips (TipWatcher, iOS `TipWatcher.swift`, Android `TipWatcher.kt` + Venue `StripePayments.linkTips`)
Every 20 s while card tips are on and a secret key is set: find the link's `plink_…` once by its
URL (`GET /v1/payment_links`, up to 500), then `GET /v1/checkout/sessions?payment_link=…&status=
complete&created[gte]=<session start>`; each `payment_status=paid` session is recorded once by its
Checkout Session id (`cs_…`): Stripe's amount/currency, the name from the text field labelled
"Name" and the message from the one labelled "Message" — labels lowercased and trimmed, then
matched exactly (both optional; other fields ignored, never
the cardholder's name), and `payment_intent` for the report.
Kiosk ↔ api.stripe.com directly — jukebars.com carries no tip traffic.

## Where tips show up
- Kiosk pop-up: all tips new since the last read, side by side (up to 4, then "+N more"), ~4 s +
  1 s per extra (max 8 s), one random style per batch: confetti burst, rising hearts, falling
  notes, sparkles — ~40 shapes drawn from one clock (cheap).
- Admin (kiosk, WiFi, render): switches, the link field, the watch note, "Card tips this session:
  N, total X" + list (time, name, amount). Bartender pages: the total and list.
- Host → relay: the full tip list rides every sync (relay upserts) for the render staff pages.
- Pop-up cards, Admin lists and staff pages show the message in quotes under the tip.
- Reports: "# Card tips" section (at, name, amount, currency, payment_intent, message), each tip once.
  Cash tips aren't recorded.
- End Session clears tips with everything else (the report keeps them).

## Retired (2026-12-21)
Relay `tip-intent`/`tip-confirmed` + `new_tips`, LAN `/api/tip/create-payment-intent` +
`/api/tip/confirmed`, the guest tip sheet's amount buttons/Other amount/name field, `tip_amounts`,
and "no card tips in Local Only".
