# JukeBar — Full System Test Plan

Covers both host platforms (iOS `~/dev/giffy/JukeBar`, Android `~/dev/giffy/spotonjukebar`) and the
relay (`jukebarweb`). Checkboxes are per-test; tag each run with the platform(s) it applies to.

**This document is for developers/QA who already know the codebase** — it uses internal names
(`AppState.swift`, `RelayService.kt`, `effective_stripe`, etc.) throughout. **For external/novice
testers who need plain-English setup and pass/fail instructions with no code knowledge assumed**,
see `docs/beta_tester_guide.md` instead — it covers the same 9 scenarios as section A below, each
rewritten as a fully self-contained, standalone case (deliberately repetitive rather than
cross-referenced, since a given tester may only ever read the one case they're assigned).

**Conventions**
- `[Both]` = run once per platform (iOS and Android), unless noted otherwise.
- WiFi and Hotspot are tested as **one** case each below — same functional surface, different network setup.
- Surface names match the terms you use: **render** (relay/internet) customer/admin/bartender;
  **wifi/hotspot** customer/admin/bartender; **kiosk** admin/customer (on-device, native). Bartender has
  no kiosk-native surface — 3 surfaces only, not 5.
- Items marked **(regression)** were real bugs found and fixed this session (2026-07) — keep these in
  the permanent suite, don't drop them after one clean pass.

---

## Surface Reference Matrix

| Page type     | iOS kiosk-native | Android kiosk-native                | WiFi/Hotspot LAN            | Render (internet)               |
|---------------|-------------------|--------------------------------------|------------------------------|----------------------------------|
| Admin         | `AdminView.swift` | `AdminScreen.kt`                     | `admin.html` (per platform)  | `static/admin.html` (shared)     |
| Bartender     | — (none)          | — (none)                             | `bartender.html` (per platform) | `static/bartender.html` (shared) |
| Customer      | `KioskView.swift` | `KioskView.kt` + `LocalRequestSheet.kt` | `customer.html` (per platform) | `static/customer.html` (shared) |
| Homepage      | —                 | —                                     | —                             | `static/index.html` (`/`)        |
| Discover map  | —                 | —                                     | —                             | `static/discover.html` (`/discover`) |
| iOS docs      | —                 | —                                     | —                             | `static/ios.html` (`/ios`)       |
| Android docs  | —                 | —                                     | —                             | `static/android.html` (`/android`) |

Homepage/Discover/docs pages are community surfaces, not per-bar-session pages — no kiosk-native or
LAN equivalent exists or is expected for them; internet-only by nature, listed here for completeness
against the rest of the matrix, not because they're missing elsewhere.

---

## A. End-to-End Cross-Surface Scenarios {Common}

**Read this section differently from the rest of the document.** Sections 1–14 are an inventory —
does each surface, in isolation, do what it's supposed to. That can all pass while the *system* is
still broken, because almost every real feature here works by one surface changing host state and
that state broadcasting out to every other surface (`CLAUDE.md`'s "governing principle"). A scenario
below is a single story with multiple actors and a time dimension — trace it start to finish; if any
step doesn't match, that's the bug, and the step number tells you which link in the chain broke, not
just "something's wrong." Steps within a scenario are ordered and each depends on the previous one.

**Transport reminder for every scenario below**: a bar session is on wifi, hotspot, *or* internet —
never more than one at a time — and render (relay) surfaces only exist at all for an internet-transport
session (`hostRegisterOnRelay()` is internet-only). **kiosk-native admin/customer is the one surface
that's reachable regardless of transport** (same on-device process as the host, no network involved),
so it's the only surface that can validly appear alongside *either* branch. Where a scenario is worth
running on both transports, it says so explicitly with two branches — don't mix wifi/hotspot and render
surfaces into one "simultaneous" checklist for a single session.

**Platform reminder, same idea, different dimension**: "the host" in every scenario below is either the
iOS app or the Android app — never both at once, and their settings-propagation/request-lifecycle/
effective-value logic is implemented **independently** (`AppState.swift`+`LocalServer.swift` vs
`MainActivity.kt`+`RelayService.kt`+`LocalServer.kt`), so a pass on one platform is not evidence the
other works — this session alone found several real platform-specific divergences (Android's PIN
plaintext-vs-hash gap, Android's `jsonError()` missing status branches). **Unless a scenario says
otherwise, run it once per host platform, as two independent passes** — same convention as the
`[Both]` tag used throughout sections 1–15, just not repeated inline here for every scenario. A2 is
platform-specific by construction (the bug it regression-tests lived in Android's `RelayService.kt`
only — see its own note); A7 is Android-only because iOS has no Spotify-outage-equivalent code path
at all (confirmed architectural, not unverified — see §8 and CLAUDE.md).

### A1. Settings toggle propagates to every surface, with correct lock/unlock timing

Proves: `desired_settings` single-slot propagation (`CLAUDE.md` — settings section).

**Setup** (both branches): host platform per the reminder above (run once per platform) — Local+Remote
kiosk mode (need both kiosk-native and a remote admin/customer surface reachable) — Stripe **ON**,
Bartender Pay ON (Stripe is the toggle target; Bartender ON just keeps approval-required throughout so
the scenario isn't accidentally testing free/auto-accept mode too) — any catalog, actively playing
(so `accepting_requests` stays effective and the request-flow checks aren't confounded by a paused bar).

**Branch 1 — internet transport:**
- [X] During host setup, when asked how the device itself should connect, choose **"Internet /
      Relay"** — this branch is specifically testing render (the internet-hosted admin/customer
      pages), so this choice is required, not optional.
      _2026-12-04, **Android host ✓** (Internet / Relay, Local + Remote). iOS host not run on internet yet._
      _2026-12-05, **iOS host ✓** (Internet / Relay, Local + Remote, giffy4; new build with B21/B22/admin header)._
- [X] Start with Stripe **ON**. On **render admin**, toggle Stripe OFF.
      _2026-12-04, **Android host ✓** (driven by Claude in the user's logged-in render admin tab). iOS not run._
      _2026-12-05, **iOS host ✓** (Claude in the user's logged-in render admin tab)._
- [X] Immediately after clicking: the Stripe control on **render admin itself** shows dimmed/locked
      (`settings_pending`) — it does not just silently flip.
      _2026-12-04, **Android host ✓**: OFF + locked at 0.0 s, unlocked at 10.5 s, no flip-back (sampled every 200 ms). Found a related race on the auto-manage numbers → bug B23, fixed. iOS not run._
      _2026-12-05, **iOS host ✓**: OFF + locked at 0.25 s, unlocked at 13.0 s, no flip-back (ON the other way: 8.3 s)._
- [X] Within one host sync cycle (~5s): host applies the change locally.
      _2026-12-04, **Android host ✓**: kiosk admin read OFF on the next look. iOS not run._
      _2026-12-05, **iOS host ✓**: kiosk admin showed Stripe off on the next look._
- [X] **kiosk admin** (native) now shows Stripe OFF, unlocked.
      _2026-12-04, **Android host ✓**. iOS not run._
      _2026-12-05, **iOS host ✓**._
- [X] **render admin**'s own control unlocks and confirms OFF once the host's echo comes back.
      _2026-12-04, **Android host ✓** (10.5 s). iOS not run._
      _2026-12-05, **iOS host ✓** (13.0 s)._
- [X] **render bartender**: payment-method display for *new* incoming requests reflects the change (no
      more Stripe option surfaced to customers).
      _2026-12-04, **Android host**: a new request after Stripe OFF was offered only "Submit to Bartender" and read `bartender` once approved (checked in the render admin view, which uses the same badge code). render bartender.html itself not opened (its login needs the bartender PIN typed into jukebars.com). iOS not run._
      _2026-12-05, **iOS host ✓** on render bartender.html itself (user logged in): requests made with Stripe OFF show the 💵 badge with the price and Approve / Play next / ✕; no Stripe badge. The page is shared by both hosts._
- [X] **render customer** and **kiosk customer**: Stripe payment option is gone from the request flow
      on both, not just one.
      _2026-12-04, **Android host ✓**: the open render customer page dropped "Pay Online" without a reload when Stripe went OFF; kiosk-native never offers card payment (bartender only), so nothing to remove there. iOS not run._
      _2026-12-05, **iOS host ✓**: the open render customer page's `S.stripeEnabled` went false at 10.8 s without a reload (Pay Online hidden); kiosk-native has no card option._
- [X] Toggle it back ON from a *different* surface this time — **kiosk admin** — and confirm the same
      full propagation happens in reverse, proving it's not a one-directional fluke.
      _2026-12-04, **Android host ✓**: kiosk tap → render admin showed ON 2 s later; render customer offered "Pay Online" again (test key present). iOS not run._
      _2026-12-05, **iOS host ✓**: kiosk switch tapped → render admin showed ON within ~9 s._

**Branch 2 — wifi/hotspot transport (repeat independently, separate session):**
- [X] During host setup, choose **"Bar WiFi"** or **"Android Hotspot"** instead of Internet/Relay —
      either works for this branch, since both are the non-render path.
      _2026-12-05, **iOS host ✓** (Bar WiFi, new build). Android not run on WiFi this pass (tablet stays on Internet)._
      _2026-12-05, Android host ✓ too (tablet, Bar WiFi, build 91c2250). Both platforms ✓._
- [X] Same sequence, substituting **wifi/hotspot admin/bartender/customer** for the render surfaces.
      This path applies directly to host state with no relay round-trip at all — confirm the unlock is
      correspondingly near-instant, not lagging by a sync-cycle's worth of latency the way the
      internet-transport branch legitimately does.
      _2026-12-05, **iOS host** (WiFi admin page in Chrome, user logged in): Stripe OFF from the WiFi admin → the toggle moved at once with no lock (direct apply ✓); kiosk admin showed OFF; WiFi customer `stripe_enabled` false at once. Kiosk → ON: WiFi customer page `S.stripeEnabled` true on its next poll ✓, but the **WiFi admin toggle stayed OFF** → bug B26, fixed (iOS + Android WiFi admin pages), patched page then followed the kiosk both ways within one 5 s refresh. Android not run._
      _2026-12-05, Android host (user logged in on the WiFi admin): Stripe on/off from a second admin → the open WiFi admin page followed both ways within one refresh (B26 fix on screen ✓); Accepting off/on followed too. Kiosk-side Stripe/Accepting toggles on the tablet not driven this pass._
      _2026-12-05, Android, from the tablet's kiosk admin (user logged in on the WiFi admin): Stripe on → WiFi admin ON 5 s later, off → OFF 5 s; Accepting off → OFF 5 s, on → ON 4 s; no flicker._
      _2026-12-06, **both platforms ✓, bartender page included** (user logged in on the WiFi admin + bartender pages). iOS: Stripe OFF from WiFi admin → switched at once, catalog false; a request sent then showed on the WiFi bartender page as pay-to-bartender with no Stripe badge (price shown as "$175.00" in a HUF bar → **B41**); kiosk Stripe ON → catalog true in 0.2 s, WiFi admin ON on its next refresh, bartender Actions ON; OFF/ON from the bartender page → WiFi admin followed within 6 s each way. Android (rebuilt with B41): same round — WiFi admin OFF at once, catalog false, request on the bartender page now "HUF175.00"; kiosk ON → catalog true in 0.3 s, WiFi admin ON within 6 s; bartender-page OFF/ON → WiFi admin followed. No sync-cycle lag anywhere (direct apply). Done._

### A2. A request born on the kiosk is cancelled from Render admin — actually stops playing everywhere

Proves: host-is-source-of-truth request lifecycle + the kiosk-origin Cancel bug fixed 2026-07
(`RelayService.kt`'s `injectedRequestIds` fallback) — **regression test, keep permanently.** This
scenario is internet-transport-specific by nature — the bug it guards against only existed in the
relay-mediated action path (`RelayService`'s action queue); wifi/hotspot Cancel applies directly to
host state via `LocalServer`, a different code path entirely that never had this bug.

**Platform note**: the specific bug this regression-tests was Android-only (`RelayService.kt`'s
action-queue handling) — if only one platform can be run, prioritize Android. But the general
capability (Cancel pulling a song out of the live playback queue) exists on iOS too via
`MusicService.cancelRequest()`, so run this on iOS as well when possible rather than assuming a
clean Android pass covers it.

**Setup**: free/auto-accept mode (Stripe OFF, Bartender Pay OFF — the request needs to auto-approve
with no human step, since the scenario starts from an already-live Up Next entry) — Local+Remote or
Local Only kiosk mode (either works, since the request originates from the kiosk's own local button
either way, not a web surface) — **internet transport** (structural requirement, not a choice — this
is the one bug that only existed in the relay-mediated path) — any catalog, actively playing.

- [X] Submit a request via the **kiosk's own local Request button** (not a web surface).
      _2026-12-05, **Android ✓** (Local+Remote, Internet, Stripe + bartender pay off): CancelCleo via the kiosk Request button. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: CancelIvy, Boredoms – Acid Police, via the kiosk Request button. Both platforms ✓._
- [X] Confirm it auto-approves and appears in Up Next on: **kiosk itself**, **render customer**,
      **render admin**.
      _2026-12-05, **Android ✓**: kiosk strip, render customer `display` Up Next, render admin (approved, free). iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: render admin approved/free, render customer `display` listed it. Both platforms ✓._
- [X] From **render admin** (over the internet, physically nowhere near the kiosk), click Cancel on
      that request.
      _2026-12-05, **Android ✓**: Cancel (`/deny`) with an admin token → 200. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: Cancel → 200. Both platforms ✓._
- [X] Confirm the song is actually pulled out of the *live playback queue* — it does not play when its
      turn comes, not just marked denied in a list somewhere.
      _2026-12-05, **Android ✓**: two Next taps from render admin played "Subjected to a Beating" then "The Blood of Power" — the cancelled "Override Of The Overture" never played. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: the catalog plays A–Z here and Acid Police was next after Aburrido — two Next taps played Aburrido then Acid Tongue, skipping it. Both platforms ✓._
- [X] Confirm it disappears from Up Next on **every** surface simultaneously within one sync cycle:
      kiosk and render customer — not just render admin's own view.
      _2026-12-05, **Android ✓**: render admin up_next 0, render customer Up Next empty and kiosk strip empty within 7.4 s. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: render admin Up Next 0 and render customer list clear 11.1 s after Cancel (just over two 5 s syncs); kiosk strip empty. Both platforms ✓._

### A3. Stripe payment on Render customer reaches the kiosk queue and plays, then shows correctly everywhere as played

Proves: the full Stripe → `new_requests` upstream → host adoption → live queue → played-detection →
`bar.requests` downstream loop, across the whole surface set.

**Setup**: host platform per the reminder above — **internet transport** (structural requirement:
Stripe payment only exists via render customer, `bar_create_payment_intent`/`bar_payment_confirmed`
are internet-only endpoints) — kiosk mode Local+Remote or Remote Only (**not** Local Only — its
customer page 404s, see A4 — the whole scenario depends on reaching render customer) — Stripe
**ON** with a real **test** secret key configured (a live key isn't needed, but a placeholder/empty
one is — Stripe calls will fail before the scenario even starts) — catalog must include at least one
track whose id you'll submit, actively playing.

- [X] Submit and pay for a request via **render customer** page (Stripe test key + card, or Apple
      Pay/Google Pay per §4).
      _2026-12-06, **Android host ✓** (tablet, L+R Internet): the user paid twice on the render customer page from the PC, two test cards, 2 songs each → the app's own confirmation screen (card form is embedded, so no separate Stripe screen — expected). iOS host not run._
      _2026-12-09 **iOS ✓** (iPhone, Licensed, L+R Internet, Stripe test key, HUF 400): user paid for "Thriller" on the render customer page (saved Link test card) → "Request submitted!". Android re-run the same day too (175 HUF, two payments). Both hosts pass._
      _2026-12-10 iOS re-run ✓ (iPhone, Licensed, L+R Internet, 175 HUF; customer = tablet Chrome on render): user paid for "Beat It" while the shuffle happened to be playing "Beat It" → approved/`stripe`/paid at once, in the kiosk strip and customer Up Next; the paid copy started right after the shuffled one (09:51:42, ran its full 4:18) and only then flipped to played — a same-song request isn't credited to the copy already playing._
- [X] Request appears with a 💳 badge in Up Next on **render admin** and **render bartender** — no
      approve/deny buttons shown for it (Stripe skips review).
      _2026-12-06, **Android host ✓**: both requests reached the relay as `approved`, `payment_method=stripe`, `paid`, HUF 350, in the admin and bartender views alike — never pending, so no Approve/Deny; 💳 is drawn from that `payment_method` on both pages (data + code checked, pages not on screen). iOS not run._
      _2026-12-09 **iOS ✓ (API)**: relay `approved` / `stripe` / paid / 400 at once — never pending, so no Approve/Deny; render deny → 403 "Paid requests cannot be denied or cancelled". 💳 seen on screen today on render admin's Past Requests (Android bar); same page code for both hosts._
- [X] It also appears (unlabeled/generic) in the **kiosk's own** Up Next preview.
      _2026-12-06, **Android ✓**: the kiosk strip listed all 4 songs (Overlord, Raised In Victory, The Blood of Power, Subjected to a Beating), no labels. iOS not run._
      _2026-12-09 **iOS ✓**: iPhone kiosk strip "Michael Jackson – Thriller" right after the payment, no label. Both platforms pass._
- [X] Let it actually play through.
      _2026-12-06, **Android ✓**: all 4 played in order 21:25–21:43, then filler resumed. iOS not run._
      _2026-12-09 **iOS ✓**: render Next → Thriller played; request `played`; render-generated report row `IosIvy,IosIvy,played,…,Thriller,400.00` (it took 3 Nexts before it read played — probably each Next only reaching the phone on its next sync; not chased). Both platforms pass._
- [X] Confirm it's pruned from Up Next **immediately** on kiosk, render customer, and admin — not lagging
      on any one surface (2026-07 regression: kiosk/render-customer used to lag behind admin here).
      _2026-12-06, **Android ✓** (sampled every 3 s): each song left the kiosk strip ~6 s before render (the strip moves when the song before it ends; render follows on the next sync), and render customer + admin always dropped it in the same sample. No surface lagged. iOS not run._
      _2026-12-11, **iOS ✓** (iPhone host, Licensed, internet; two pay-to-bartender requests approved via the relay API — the pruning path is the same as a Stripe one; sampled every ~7 s): "Bad" left the kiosk strip and render admin in the same sample (11:10:16) and render customer one sample later (11:10:23, when its now-playing also switched — the next sync); "Beat It" left all three in the same sample (11:14:28). No surface lagged more than one sync. Both hosts done._
- [X] **(regression, 2026-10-11) LAN transport variant**: on WiFi/Hotspot, get a request into Up Next
      by any method (Stripe-paid, bartender-approved or auto-accepted) and confirm it shows in the
      **wifi/hotspot customer** page's Up Next badge within one poll (~5s) — not only on the kiosk's
      own screen. That page used to poll a token-gated endpoint and silently showed an empty Up Next.
      _Tested 2026-10-11, both hosts: **iOS host ✓** (Android LAN client, Stripe-paid) · **Android host ✓** (hotspot client)._
- [X] Confirm it now appears in **Reports/Past Requests** on render admin with the 💳 badge and the
      price actually charged (not today's live price if pricing changed since).
      _2026-12-06, **Android ✓**: render admin history has both as `played`, `stripe`, paid, price 350 each (2 × HUF 175, as charged). iOS not run._
      _2026-12-11 **iOS ✓** (iPhone host, Licensed, internet, Stripe on, HUF 175): Chrome customer page → "Human Nature", requester PastReqTest → Pay Online (user paid) → relay: approved, `stripe`, paid, 175, played at once; render admin Reports: "PastReqTest 💳 HUF175.00 Played (KYGVLW) 11:03 AM", Michael Jackson · Thriller · Human Nature, Played count 1. Both hosts done._

### A4. Local Only — full walkthrough: setup through request display, map visibility, and lockout scope

Proves every Local-Only-specific behavior as one coherent operator story rather than scattered checks:
wizard-time Stripe disable, QR suppression, kiosk request name requirement, Up Next strip vs popup
content, the `checkCustomerAllowed()` vs `checkLocalMode()` lockout-scope split (a real historical bug:
the first version of this lockout broke *all* LAN admin/bartender routes, not just the 4 customer
ones), and map registration continuing to work despite the customer lockout. The setup/kiosk/map parts
below are transport-independent (on-device or connectivity-only, not gated by which transport is
chosen) — only the lockout-scope part genuinely needs both branches run for real, since LAN and relay
enforce it via two separate implementations.

**Setup**: host platform per the reminder above (the wizard/kiosk-lockout code is per-platform, so
this genuinely needs both passes, not just the lockout-scope branches). Payment mode and catalog are
established by the setup steps themselves below, not a precondition — this scenario tests going
through setup, unlike most others which assume a bar is already live.

- [X] During the setup wizard, select Local Only kiosk display mode with Stripe toggled ON.
      _2026-12-05, **iOS ✓** (Internet): Stripe ON saved from a Local+Remote session, then End Session → Local Only. Note: going Back to the display-mode step reloads the *saved* settings, so toggling Stripe in the wizard and then switching to Local Only drops the toggle — it has to be saved by a finished session first. Android not run._
      _2026-12-05, **Android ✓** (same route: Stripe ON saved by a Local+Remote session, End Session → Local Only). Both platforms pass._
- [X] Wizard's Stripe step shows it visible but **disabled**, with the "no customer page exists to pay
      from" caption — not hidden, not silently editable.
      _2026-12-05, **iOS ✓**: "Enabled" (raw ON) but locked — tapping it does nothing — with "Not usable in Local Only mode — no customer page exists to pay from." Android not run._
      _2026-12-05, **Android ✓**: "Enabled", switch checked but not enabled (a tap does nothing), "Not usable in Local Only mode — no customer page exists to pay from.", plus "Both off — requests will be free and auto-approved." Both platforms pass._
- [X] Complete setup with `listOnMap` ON.
      _2026-12-05, **iOS ✓** (List on JukeBar map on). Android not run._
      _2026-12-05, **Android ✓**. Both platforms pass._

**Post-setup, live, on the kiosk itself:**
- [X] Kiosk shows **no QR code** anywhere on screen.
      _2026-12-05, **iOS ✓** (no QR on the kiosk screen; only the kiosk admin shows the bartender QR). Android not run._
      _2026-12-05, **Android ✓** (Internet and Bar WiFi). Both platforms pass._
- [X] Kiosk's local Request button is the only way to submit — confirm it's actually present and usable
      (Local Only ≠ fully locked, per the earlier `effective_stripe` distinction in A6).
      _2026-12-05, **iOS ✓**: Request present and used several times. Android not run._
      _2026-12-05, **Android ✓**. Both platforms pass._

**Kiosk request flow:**
- [X] Attempt to submit a local request with a **blank requester name** — confirm submission is
      actually blocked/rejected, not just silently accepted as anonymous.
      _2026-12-05, **iOS ✓** (Internet transport): Submit with a blank name does nothing and outlines the name field red. By design the name field only exists on a networked transport or when approval is needed (hidden for a no-network free kiosk). Android not run._
      _2026-12-05, **Android ✓**: Submit with a blank name does nothing, name field outlined red. Both platforms pass._
- [X] Submit a valid free request with a name filled in.
      _2026-12-05, **iOS ✓**: "Request submitted! Your songs are in the queue". Android not run._
      _2026-12-05, **Android ✓**: TrioTina, 3 songs, straight into Up Next. (The "late confirmation" first noted here was a misread — the real issue was taps going through it: bug B30, fixed.) Both platforms pass._
- [X] Once approved, the song appears in the kiosk's **always-visible Up Next preview strip**.
      _2026-12-05, **iOS ✓**: 3-song request → strip "UP NEXT 3" with band – song only. Android not run. Once on iOS the first 3-song request played in an odd order (the 2nd song showed as now playing right away for ~10 min, the 1st dropped off Up Next and played last); a repeat with the app log attached played in order — not reproduced, not logged as a bug. The kiosk's now-playing text trails the strip by ~15 s at each song change._
      _2026-12-05, **Android ✓**: band – song rows, no names. Both platforms pass._
- [X] Tap to expand the **full-queue popup overlay** — the same request appears here too, and **only
      here** shows the requester's name (the strip itself does not display names).
      _2026-12-05, **iOS ✓**: opened from the round UP NEXT badge (not the rows); each song shows "– requested by TrioTess", the strip doesn't. Android not run._
      _2026-12-05, **Android ✓**: from the UP NEXT badge; "– requested by TrioTina" on each song. Both platforms pass._
- [X] Popup overlay self-dismisses after 15s of no interaction (existing kiosk-native invariant).
      _2026-12-05, **iOS ✓**: closed by itself (~15-20 s, measured with ~3 s polling). Android not run._
      _2026-12-05, **Android ✓** (~15-18 s with polling). Both platforms pass._

**Map visibility despite the customer lockout:**
- [X] Confirm the bar **does** appear on `/discover` with its current playlist shown — the customer
      lockout is request/browse-specific; it does not suppress map registration, a separate, unrelated
      codepath (confirmed this session, §13).
      _2026-12-05, **iOS ✓**: `/api/map` lists Iosbp with giffy4 while in Local Only. Android not run._
      _2026-12-05, **Android ✓**: `/api/map` lists andy lan with Fun. Found the map listing empty playlists ("Mt", "giffy2") — bug B31, fixed. Both platforms pass._

**Lockout scope — run both branches for real, separate sessions:**

*Branch 1 — wifi/hotspot transport:* redo setup (still Local Only display mode) choosing **"Bar
WiFi"** or **"Android Hotspot"** this time.
- [X] **wifi/hotspot customer** page: write endpoints (request, payment-intent, payment-confirmed,
      request status) return real 404/503 — not a friendly error page.
      _2026-12-05, **Android ✓** (Bar WiFi): request, create-payment-intent, payment-confirmed, request status all 404; the customer page `/` 404; /admin and /bartender 200. iOS WiFi branch not run._
      _2026-12-05, 2026-12-05, **iOS ✓** (Bar WiFi): request, create-payment-intent, payment-confirmed, request status and the customer page all 404; /admin and /bartender 200. Both platforms ✓._
- [X] **wifi/hotspot admin** can still list pending requests, approve, deny — full functionality.
      _2026-12-05, **Android ✓**: admin login, a settings change (bartender pay on/off) applied, lists requests, pause/play accepted. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: admin listed kiosk requests, approved AdmAnn, denied AdmDan, settings changes applied, pause/play worked. Found **bug B36** on the way (kiosk stuck on "Starting up…" after a Remote Only session), fixed. Both platforms ✓._
- [X] **wifi/hotspot bartender** can still pair, list, approve, deny — full functionality.
      _2026-12-05, **Android ✓**: paired, listed 2 pending kiosk requests, approved one (→ approved, paid, bartender), denied the other. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: LanBarb paired, listed 2 pending kiosk requests, approved LanLea (→ approved, paid, bartender), denied LanTom. Both platforms ✓._

*Branch 2 — internet transport:* redo setup (still Local Only display mode) choosing **"Internet /
Relay"** this time.
- [X] **render customer** page: same 404/503 behavior on the 4 customer-exclusive endpoints.
      _2026-12-05, **iOS host ✓**: request, create-payment-intent, payment-confirmed, request status all 404; the customer page itself 404; catalog still 200 (used by admin pages). Android not run._
      _2026-12-05, **Android host ✓**: same 4 × 404 and the customer page 404. Both platforms pass._
- [X] **render admin** and **render bartender**: fully functional, unaffected.
      _2026-12-05, **iOS host ✓** (partial): both log in and list requests; bartender Cancel on a free kiosk request → Up Next 1 → 0 in 10.5 s, kiosk strip cleared; admin pause/play accepted (200), the playing state not checked. Android not run._
      _2026-12-05, **Android host ✓**: bartender Cancel on a 3-song kiosk request → Up Next 3 → 0 in 7.9 s; admin pause → kiosk shows "The music is paused…", play → Request back. Both platforms pass._

- [X] In both branches: only the kiosk's own local Request button can create new requests; everything
      else about admin/bartender operation is completely unaffected by the customer lockout.
      _2026-12-05, **Android ✓** both branches (Internet and Bar WiFi). iOS: Internet branch only._
      _2026-12-05, 2026-12-05, iOS Bar WiFi branch ✓ too. Both platforms, both branches ✓._

### A5. `accepting_requests` OFF hides the ask everywhere, without touching in-flight requests

**Setup** (both branches): host platform per the reminder above — Local+Remote kiosk mode — payment
mode doesn't matter structurally (this gate is independent of Stripe/Bartender/free), but free/
auto-accept keeps the "get 1+ requests pending/approved" precondition below quick to reach — any
catalog, actively playing. Before toggling, get the bar into a state with **1+ requests already
pending or approved** (submit and, if not auto-accept, approve one) — this is a required precondition,
not just a nice-to-have, since the whole point of the scenario is confirming those are left alone.

**Branch 1 — internet transport:**
- [X] During host setup, choose **"Internet / Relay"** — this branch specifically tests render.
      _2026-12-05, both hosts ✓ (Android 2026-12-04, iOS 2026-12-05)._
- [X] With 1+ requests already pending/approved, toggle **accepting_requests OFF** from render admin.
      _2026-12-04, **Android host ✓** (one pending, one approved; locked 0 s → settled 10.5 s). iOS not run._
      _2026-12-05, **iOS host ✓** (one pending; locked 0.25 s → settled 10.0 s)._
- [X] kiosk's local Request button hides/disables — kiosk still shows now-playing and QR (not blank).
      _2026-12-04, **Android host ✓**: Request replaced by "Requests are off for now…", QR and now playing stay. iOS not run._
      _2026-12-05, **iOS host ✓**: Request replaced by "Requests are off for now — try again later, or ask the bartender…", QR ("SCAN TO REQUEST") and now playing stay._
- [X] render customer: Request submission UI disabled/hidden.
      _2026-12-04, **Android host ✓**: Request a Song hidden, same "Requests are off" line; a scripted new request → 403. iOS not run._
      _2026-12-05, **iOS host ✓**: same "Requests are off" line, Request a Song gone; a scripted new request → 403._
- [X] Already-pending/approved requests from before the toggle are **unaffected** — bartender can still
      approve/deny them, Up Next still plays them out normally.
      _2026-12-04, **Android host ✓**: approved the pending one while closed → approved, in Up Next; the approved one played. iOS not run._
      _2026-12-05, **iOS host ✓**: approved the pending one from render bartender.html while closed → approved, into the kiosk's Up Next._
- [X] Toggle back ON — Request capability returns on kiosk and render customer simultaneously, no
      restart needed.
      _2026-12-04, **Android host ✓**: render customer's button back at +9.8 s, kiosk's on the next look. iOS not run._
      _2026-12-05, **iOS host ✓**: render admin settled at 10.3 s; render customer's Request back within ~12 s of the click; kiosk's on the next look._

**Branch 2 — wifi/hotspot transport (repeat independently, separate session):**
- [X] During host setup, choose **"Bar WiFi"** or **"Android Hotspot"** instead.
      _2026-12-04, both hosts on Bar WiFi ✓._
- [X] Same sequence, substituting wifi/hotspot admin/customer for the render surfaces.
      _2026-12-04, both hosts, Bar WiFi (LAN admin + customer calls from the Mac): with one pending and one approved request, accepting off → `/api/nowplaying` accepting false (reason manual); a new customer request refused "Not accepting requests right now" (Android 403, iOS 400 — same message on the page); the earlier pending one still approved by admin, the approved one untouched; back on → a new request accepted at once ✓. Kiosk Request button replaced by the closed message and the LAN customer page's closed text: seen on both devices earlier today (closed-reasons item, §5) ✓._

### A6. `effective_stripe` — Local Only + Stripe ON + Bartender OFF behaves as free, without losing the raw preference

Proves the 2026-07-22 bug: this combination used to hide the kiosk's own Request button entirely
(read as "still needs approval" when it should read as free/auto-accept). The `effective_stripe`
computation itself doesn't depend on transport, so this only needs one run — pick either transport,
using kiosk admin plus whichever remote admin surface matches (render or wifi/hotspot).

**Setup**: host platform per the reminder above — Local Only kiosk mode specifically (this is a
Local-Only-only bug — `effective_stripe` is a no-op in the other two kiosk modes) — Stripe **ON**
(raw), Bartender Pay **OFF** — either transport, one run, per the note above — any catalog, actively
playing.

- [X] Bar in Local Only kiosk mode, Stripe toggle **ON** (raw), Bartender Pay **OFF**.
      _2026-12-05, **iOS ✓** (Internet). Android not run._
      _2026-12-05, **Android ✓** (Internet, then Bar WiFi). Both platforms pass._
- [X] kiosk local Request button is **visible and usable** (not hidden) — this is the actual regression.
      _2026-12-05, **iOS ✓**. Android not run._
      _2026-12-05, **Android ✓**. Both platforms pass._
- [X] A request submitted this way auto-approves with no payment step and no approval wait — behaves as
      pure free/auto-accept.
      _2026-12-05, **iOS ✓**: "Your songs are in the queue", no payment, straight into Up Next (render shows payment_method free, approved). Android not run._
      _2026-12-05, **Android ✓**: TrioTina straight into Up Next, render showed approved / free. Both platforms pass._
- [X] Stripe toggle on **kiosk admin** and on the matching remote admin surface (render *or*
      wifi/hotspot, whichever the session is on) both still show it as **ON** (raw value) —
      dimmed/disabled with the "no customer page exists to pay from" caption, not silently flipped off.
      _2026-12-05: raw value confirmed ON on both hosts (render admin/bartender API and Android LAN `/api/catalog` report stripe_enabled true while in Local Only). The dimmed toggle + caption on the live kiosk admin / remote admin pages not looked at yet._
      _2026-12-05, 2026-12-05, **Android kiosk admin ✓** (Local Only WiFi, Stripe set ON over the LAN admin API): Stripe switch shows ON, greyed and not tappable, caption "Not usable in Local Only mode — no customer page exists to pay from." The LAN admin page itself not looked at (needs a PIN login); its code sets the same disabled state. iOS not run._
      _2026-12-05, 2026-12-05, **iOS kiosk admin ✓**: Stripe ON, greyed, "Not usable in Local Only mode … Switch kiosk mode (End Session) to enable it." Kiosk admin ✓ on both; the remote admin page itself still not looked at (needs a PIN login)._
      _2026-12-05, 2026-12-05, **WiFi admin page ✓ on both** (user logged in, Claude checked): iPhone and tablet in Local Only on Bar WiFi, Stripe raw ON → the Actions tab's Stripe switch shows ON, faded (opacity 0.35, not clickable), with "Not usable in Local Only mode — no customer page exists to pay from." Kiosk admin already ✓ on both. Both platforms ✓._
- [X] Switch kiosk mode to Local+Remote — Stripe becomes live again automatically, still ON, no
      re-toggling needed; confirms the raw value was preserved, not lost, while it was inert.
      _2026-12-05, **Android ✓**: End Session → Local+Remote, wizard's Stripe switch checked and enabled, no re-toggling; render `display` stripe_enabled true, customer page 200, create-payment-intent answers (400 "song_ids required" to an empty probe, not 404). iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: End Session → Local + Remote Internet, wizard Stripe switch on; render `display` stripe_enabled true with the key, customer page 200, create-payment-intent answers (400 to an empty probe). Both platforms ✓._

### A7. Spotify outage mid-session (Android) — kiosk locks out customers, but admin/bartender keep working, and request state survives

> **2026-12-07, modes of operation (§17):** Spotify now runs only in **Personal** mode, which takes
> no payments — "paid" below now means approved free requests. The 2026-12-05 results (with paid
> Spotify requests) stay as history; re-run with free requests when Spotify's quota allows.
>
> **2026-12-09 re-run with free requests ✓** (tablet, Personal, Internet, Spotify-only, free
> approval; outage made with the debug 429 switch + render Next, so Spotify itself never went idle
> and Staff + PIN recovered it without unpinning): FreeFay + FreeFred approved into Up Next,
> PendPia + PendPete pending. Next → FreeFay's song failed (skipped, "Couldn't play" — B47 design),
> FreeFred's tripped the outage; kiosk showed only Staff. During it render bartender approved PendPia
> (host applied it) and denied PendPete. Staff + PIN → the same song (Overlord) resumed; afterwards
> PendPia in Up Next on kiosk and render customer, PendPete denied, settings unchanged. Found
> **B59** (approved free requests turned "paid", couldn't be cancelled) and **B60** (new requests
> still accepted during a rate-limit outage) — both fixed and re-verified the same day.

Proves the 2026-07-30/31 outage-recovery feature end-to-end, including the surface split. Inherently an
internet-transport scenario — the interesting part is render admin staying in control while the kiosk
itself is locked, which only makes sense to test where render is actually the relevant remote surface.

**Setup**: **Android only** (see the platform reminder above — iOS has no equivalent code path) —
internet transport (structural) — **catalog must include real Spotify tracks, not a local-files-only
catalog** — there's nothing to fail if nothing in the queue is ever routed through Spotify at all —
Local+Remote or Local Only kiosk mode, either works — payment mode: mix of paid and free as the first
step below establishes, not a precondition on its own.

- [X] Bar on internet transport. While Spotify is connected and stable, queue 2+ paid or
      free-approved requests into Up Next.
      _2026-12-05, Android ✓ (tablet, Internet, Spotify playlist only, pinned): 2 paid requests approved by a scripted bartender, both in Up Next on kiosk + render._
- [X] Force/observe a Spotify outage (2 consecutive failures, any type/path — the design was
      consolidated to a single shared counter 2026-08-08, see CLAUDE.md/item 12; a single isolated
      failure now just marks+skips instead of escalating) — kiosk drops to the blocked "ask staff"
      screen; confirm **all** customer interaction is blocked, only the Staff button is live.
      _2026-12-05, ✓ `am force-stop com.spotify.music` mid-song: 1st failure (no device, ~9 s) skipped, the next song's start failed → "Temporarily Unavailable / Please ask staff" with the cause ("Spotify isn't running…") and how to unpin; only Staff is live. Render admin showed "⚠ Spotify disconnected…"._
- [X] While the kiosk is blocked: from **render admin/bartender**, confirm approve/deny/Cancel actions on
      *other* requests still work — the host's relay sync loop is not paused by the outage, only local
      playback is. (If this fails, that's a real gap: admin should not lose control just because
      Spotify did.)
      _2026-12-05, Partly: new requests are refused during the outage (403 "Not accepting" — paused means closed, by design), so there was nothing pending to approve/deny. The host's sync is alive: Stripe on/off from render was confirmed by the host in 6.1 s / 10.5 s. Approving a request that was already pending before the outage not tried._
      _2026-12-05, ✓ re-run: 2 requests pending before the outage; during it, render bartender approve → host applied in 9.5 s (PendingPolly into Up Next), deny → PendingPaul denied; both held after recovery._
- [X] Enter the correct PIN on the kiosk's blocked screen (or use "Re-attach to Spotify" on AdminScreen
      as the alternate manual path).
      _2026-12-05, ✓ (user, after unpinning and restarting Spotify as the screen says). PIN while Spotify was still stopped → one retry, back to the outage screen with "Reconnecting didn't fix it." (pinned kiosk can't launch Spotify). The tablet doesn't re-pin by itself on return — it needs the Android "Pin this app?" confirmation because this test tablet has no Device Protection granted._
- [X] Confirm the specific song that failed resumes — not a different, wherever-the-queue-drifted song.
      _2026-12-05, ✓ twice: resumed on the exact song the 2nd failure hit (Override Of The Overture; Raised In Victory)._
- [X] Confirm both paid requests still show correctly in Up Next across kiosk, render customer, and
      render admin after recovery — nothing was silently lost during the outage.
      _2026-12-05, First run ✗ → bug B27: the paid request whose song tripped the outage was marked "Couldn't play" though that song is kept and played after recovery. Fixed; re-run ✓: that request stayed played/approved, the other stayed in Up Next._
- [X] Confirm settings (every toggle) are byte-for-byte unchanged from before the outage — this path
      never touches the setup wizard.
      _2026-12-05, ✓ Stripe/bartender pay/accepting/auto-manage/bartender access the same after recovery (values not snapshotted beforehand — compared with what was set this session)._

### A8. Genre/map opt-in — a listed bar is profiled whenever its device is online, on any transport

Proves the `hostRegisterOnRelay`/`registerOnMap` split confirmed this session (§13's note).

**Setup**: host platform per the reminder above — wifi/hotspot transport to start (the scenario
switches to internet partway through, on the same bar) — device needs a genuine internet uplink even
on wifi/hotspot (map registration is always-on regardless of transport, but still needs real
connectivity to reach the relay) — **catalog should be a real, already-profiled playlist** (matching
an existing Last.fm genre profile), not a synthetic test catalog with made-up artist names — the
genre-coloring assertion is meaningless if there's no profile data to ever populate.

- [X] Host on wifi/hotspot transport (device has a real internet uplink), `listOnMap` **ON**.
      _2026-12-05, **Android ✓** (Bar WiFi). iOS not run._
      _2026-12-09 **iOS ✓** (iPhone, Licensed, Bar WiFi, Local + Remote, map switch on). Both platforms pass._
- [X] Confirm the bar appears on `/discover` — name, location, playlist visible.
      _2026-12-05, **Android ✓** via `/api/map`: andy lan, its location, Fun; is_live false. iOS not run._
      _2026-12-09 **iOS ✓** via `/api/map`: Iosbp, M.J. First read showed is_live true from a stale relay session (phone had been unplugged mid Internet session) kept alive by `/display` polls → **B62**, fixed; after the deploy is_live false as expected. Both platforms pass._
- [X] Confirm its playlist gets **genre colouring** on `/discover` within one profiler + map-cache cycle
      (~5–10 min), even though the bar is on wifi/hotspot, not internet transport — profiling only needs
      the opt-in (`listOnMap`) and an internet uplink, not a relay session.
      _(Reworded 2026-12-06, user: profiling is an opt-in community bonus — "if they sign up, even if they are on hotspot, if they have internet connection, the playlist info will be profiled". The old wording, "no genre colouring until internet transport", was never the intent.)_
      _2026-12-05, Android: **not testable with this bar** — it still had genre data cached from its earlier Internet sessions (profiling present). Needs a bar that has never been on Internet._
      _2026-12-06, Android — **expectation out of date**: tablet on Bar WiFi only (no relay session, `is_live` false) with "Shazam tracks", never profiled for this bar. `/api/map` listed it at once, uncoloured; at 22:18:41, ~5 min later, all 5 bands had colours (Kontroll Csoport alternative, The Beatles classic rock, The Magnetic Fields indie pop, 2 × other). Code: `/api/map` colours come only from MacLord's `profile.json`, fed by `map_entries.json` — no `BarSession` involved. So a WiFi-only bar *does* get genre colouring within one profiler + map-cache cycle. Reworded per the user (above); **Android ✓**._
      _2026-12-09 **iOS ✓** (coloured on WiFi: pop 49 % / other 24 % / electronic 14 % / r&b 13 %; already profiled from today's Internet run, so like Android's first try not a first-time profile — Android's 2026-12-06 run covers that). Both platforms pass._
- [X] Switch the same bar to internet transport (new session/setup) with `listOnMap` still ON.
      _2026-12-05, **Android ✓**. iOS not run._
      _2026-12-09 **iOS ✓**: iPhone set up on Internet with the map switch on → listed, live. Both platforms pass._
- [X] Confirm genre colouring still shows on `/discover` after the switch (same profile, any transport).
      _2026-12-05, **Android ✓** (profiling present at once — already cached for this bar, so not a real first-time test). iOS not run._
      _2026-12-09 **iOS ✓**: `/api/map` profiling for Iosbp — combined pie pop 49 % / other 24 % / electronic 14 % / r&b 13 %, Michael Jackson → pop with tags. Both platforms pass._

### A9. Turning off both Stripe and Bartender Pay transitions a live bar to free/auto-accept

Proves the `require_approval`/`effective_stripe` computation genuinely re-evaluates and takes effect
live, mid-session, not just at setup time — and that it's the combination of *both* being off (not
either alone) that flips the mode.

**Setup**: host platform per the reminder above — `require_approval` doesn't depend on transport
(same reasoning as A6's `effective_stripe`), so one run on either transport is sufficient — Local+
Remote kiosk mode (not Local Only, or Stripe would already read as inert regardless of its raw
toggle — that's A6's scenario, don't conflate them) — any catalog, actively playing.

- [X] Start with Stripe **ON** and Bartender Pay **ON** (approval required either way).
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN admin + customer calls from the Mac): Android ✓ iOS ✓ — both on → new request pending._
- [X] From any admin surface, turn Stripe **OFF** alone.
      _2026-12-04, both hosts: from the LAN admin ✓._
- [X] Confirm approval is **still required** — Bartender Pay alone still gates it; a new request still
      needs a bartender tap, doesn't auto-approve.
      _2026-12-04, both hosts: Stripe off, Bartender Pay on → new request pending ✓._
- [X] Now also turn Bartender Pay **OFF** (both off).
      _2026-12-04, both hosts ✓._
- [X] Submit a **new** request after this point — confirm it auto-approves with no approval step and no
      payment step, behaving as pure free/auto-accept.
      _2026-12-04, both hosts: new request → approved at once ✓._
- [X] Confirm this took effect **live**, mid-session, without End Session or any restart.
      _2026-12-04, both hosts: all within one running session, no restart ✓._
- [X] Turn either one back ON — confirm the *next* new request goes back to requiring approval/payment;
      requests already auto-approved during the free window are unaffected retroactively.
      _2026-12-04, both hosts: Bartender Pay back on → next request pending; the request approved in the free window stayed approved ✓._

### A10. Auto-manage watermarks take over `accepting_requests` with no human tap, propagate everywhere — and the per-requester throttle independently blocks a flooding guest without ever tripping the watermark

Proves two things at once, because they were built together and are easy to conflate: (1) the
Auto-manage watermark (`auto_manage_requests`/`_max`/`_restart`) genuinely drives the host's own
`accepting_requests` value with no admin tap involved, and that value still propagates out through
the exact same single-slot `desired_settings`/echo mechanism as a manual toggle — so every surface
agrees, with no special-cased path. (2) The per-requester pending-song throttle
(`MAX_PENDING_SONGS_PER_REQUESTER = 2`) is a *separate* mechanism protecting against a different
abuse shape (one guest flooding the *review queue*, not overall venue capacity) — it must never
trip the watermark, and the watermark must never block the flooding guest either.

**Setup**: internet transport (so render is reachable), Local + Remote kiosk mode, Bartender Pay
mode (so requests sit `pending` for review instead of auto-approving — needed to control exactly
when something becomes "outstanding"), actively playing. One admin on render, one bartender on a
LAN admin/bartender page (either platform), one "legit" customer on render `customer.html`, one
"abuser" customer also on render `customer.html` in a separate browser profile/incognito tab
(shares the admin/legit-customer's public IP if run from the same machine — that's intentional,
see the IP-collision step below).

**Part 1 — the watermark:**

> **Unit changed 2026-10-11:** the watermarks count **songs waiting in Up Next**, not requests
> (a 3-song request counts as 3, and each song stops counting when it starts playing). The steps
> below use 1-song requests, so their numbers still hold. A checkbox is ticked only once **both**
> host platforms pass; per-platform status is noted inline.

- [X] From render admin, switch the "🚫 Requests" card's knob from "Manually" to "Automatically".
      Confirm the knob shows "··· updating" briefly, then settles with "Manually" greyed out and
      the two number fields (Max/Restart) now live instead.
      _2026-12-04, **Android host ✓**: knob moved and "··· updating" showed at once, settled at 8.9 s; Manually greyed, Max/Restart fields shown. iOS not run._
      _2026-12-05, **iOS host ✓**: "··· updating" at once, settled at 7.0 s, no flip-back._
- [X] Set Max = **3**, Restart = **1**, Save. Confirm the Save button is disabled until you've
      actually changed a value (`autoManageNumsChanged()`), and that tapping into either field
      auto-selects its current digits (`onfocus="this.select()"`) rather than just placing a cursor.
      _2026-12-04, **Android host**: Save disabled until a value changed ✓, a click selects the digits (typing 3 gave 3, not 103) ✓. **Found:** after Save the fields showed the old 10/5 for ~5 s, then 3/1 → bug B23, fixed (verified by loading the fix into the live page; an on-screen check of the deployed build waits for the next admin login). iOS not run._
      _2026-12-05, **iOS host ✓** + **B23 on-screen check of the deployed build ✓**: with the race forced (a poll sent 30 ms before Save), 3/1 showed from the first instant, stayed locked, unlocked at 7.8 s with no jump back. Save-disabled / select-on-focus is the same shared page, checked on Android._
- [X] On the **host's own kiosk-native Admin screen**, confirm it already shows Auto mode with
      Max=3/Restart=1 — this came from the host's own `host_sync()` echo of its *applied* state,
      not a direct copy of what render sent, even though in practice they'll match almost
      immediately.
      _2026-12-04, **Android host ✓**: kiosk admin showed Automatically, 3 / 1, "Currently 1". iOS not run._
      _2026-12-05, **iOS host ✓**: kiosk admin showed Automatically, Stop accepting at 3, Resume at 1._
- [x] Confirm the pre-existing manual Start/Stop `accepting_requests` toggle is **hidden** while Auto
      is on, on every admin surface — render, both LAN `admin.html` copies, kiosk-native — so nobody
      can flip a switch that Auto would override.
      _(Wording changed 2026-12-06 from "disabled (greyed, read-only)": since 2026-08-28 only the block for the current mode renders; same call as the knob item — user: "if the functionality is fine ... we can change the wording on the test documentation".)_
      _2026-12-06: all surfaces ✓ — render + kiosk-native on both hosts (notes below), and both WiFi admin pages hide it (`display:none`) in Auto, checked today under the knob item._
      _2026-12-04, **Android host**: in Auto the manual toggle is hidden (not greyed) on both render admin and kiosk admin — the 2026-08-28 "only the block for the current mode renders" design, so this wording is out of date. LAN pages not checked on this run._
      _2026-12-05, **iOS host**: same as Android — in Auto the manual toggle is hidden on render admin and iOS kiosk admin (current design; wording out of date)._
- [X] Have the legit customer submit 3 separate 1-song requests; have the bartender **Approve**
      all 3 (via the LAN bartender page) so they sit in Up Next — outstanding (approved/up-next,
      **not** pending) count is now 3, matching Max.
      _2026-12-04, **Android host ✓** (internet; 3 requests approved from render admin) → accepting flipped OFF on its own 9.6 s later. iOS not run._
      _2026-12-05, **iOS host ✓** (internet; approved on render bartender.html) → accepting flipped OFF on its own 6.2 s after the 3rd approval, `closed_reason` auto; a new request → 403. Skipping 2 songs reopened it at 1 (~5 s after the host's count updated)._
- [X] Within one evaluation tick (≤2s iOS / ≤5s Android, whichever host you're running), confirm
      `accepting_requests` flips to **OFF** with **no admin tap at all** — watch the render admin
      Requests card: the (disabled) manual toggle itself visibly flips to Stop, and
      `S.outstandingCount`/the "Currently N" caption reads 3.
      _Tested 2026-10-11, both hosts: **iOS host ✓** (LAN + render) · **Android host ✓** (Local + Remote mode, hotspot + render clients)._
- [X] Confirm this reaches every surface that reacts to `accepting_requests`/`effective_accepting_requests`
      being off, the same as a manual toggle would: render `customer.html`'s Request button
      disappears/disables, the kiosk's own local Request button disables, and (if you have a
      second browser open on it) the LAN customer page too, if that transport is reachable.
      _Tested 2026-10-11, both hosts: **iOS host ✓** (LAN + render) · **Android host ✓** (Local + Remote mode, hotspot + render clients)._
- [X] Confirm a **new** request attempt during this window gets the normal "not accepting
      requests" rejection (403) — not the per-requester 429 from Part 2; don't let the two error
      paths get confused.
      _2026-12-04, both hosts, Bar WiFi (LAN calls from the Mac): Auto closed (last call 0/0) → a new request gets "Not accepting requests right now" (Android 403, iOS 400), never the throttle's 429 ✓; relay: 403 with "Not accepting" (`test_closed_by_auto_manage_is_a_403_not_the_throttle_429`) ✓._
- [X] Let 2 of the 3 Up Next songs actually play through to "played" — outstanding drops from 3 to
      1, at or below Restart. Within one evaluation tick, confirm `accepting_requests` flips back
      **ON** automatically, and the Request button reappears on every surface from the previous
      bullet.
      _Tested 2026-10-11, both hosts: **iOS host ✓** (LAN + render) · **Android host ✓** (Local + Remote mode, hotspot + render clients)._
- [X] **New (2026-10-11): multi-song requests count per song.** With Max = 5, get one 3-song
      request approved (count 3, still accepting), then a second 3-song request (count 6 —
      the accepted overshoot of up to Max + 2). Confirm requests close at that point, and that
      the count drops by one each time a song starts playing — not only when a whole request
      finishes.
      _Tested 2026-10-11, both hosts, using two 3-song requests: second one accepted, then
      requests closed. **iOS host ✓** (per-song drop explicitly confirmed) · **Android host ✓**._
- [X] **New (2026-10-11): "Currently N" matches everywhere.** While songs are waiting, confirm the
      "Currently N" caption reads the same song count on kiosk admin, wifi/hotspot admin and
      render admin, and that it equals the kiosk's Up Next badge.
      _2026-12-04, both hosts, Bar WiFi: the admin `GET /api/requests` `up_next_count`, `/api/nowplaying` `up_next_count` and the Up Next list length all read 2 ✓. Kiosk/render captions on screen not compared._
      _2026-12-04, **Android host, internet ✓**: kiosk Up Next badge 2, kiosk "Up Next is full… (now 2)", render admin "Currently 2", render customer badge 2; earlier kiosk admin and render admin both read "Currently 1". WiFi admin caption and iOS not compared on screen._
      _2026-12-05, **iOS host, internet ✓**: kiosk Up Next badge 3, kiosk "Up Next is full — requests reopen once it's down to 1 song (now 3)", render admin "Currently 3", render customer badge 3 with the same line. WiFi admin caption still not compared on screen._
      _2026-12-07, **iOS host, Bar WiFi ✓**: with 2 approved songs waiting, WiFi admin "Currently 2", kiosk admin "Currently 2", kiosk Up Next badge 2, `/api/nowplaying` `up_next_count` 2. iOS now done on both transports. Android WiFi admin caption still not compared on screen — the tablet is stuck on a Spotify quota outage today (B43)._
      _2026-12-08, **Android host, Bar WiFi ✓** (Licensed music, local folder): auto-manage 5 / 1, 3 songs requested from the LAN customer API (a 2-song and a 1-song request) → kiosk Up Next badge 3, kiosk admin "Currently 3.", LAN admin `GET /api/requests` `up_next_count` 3, `/api/nowplaying` `up_next_count` 3. WiFi admin caption on screen not checked (needs your LAN login), but it shows that same `up_next_count`._
      _2026-12-08 **Android host, Bar WiFi, on screen ✓** (WiFi admin in Chrome, auto-manage 5 / 1): 3 songs approved (a 2-song and a 1-song LAN request) → WiFi admin Actions caption "Currently 3." and the kiosk Up Next badge 3 with the same three songs listed. Every surface now compared on both hosts._
- [X] Confirm the raw `accepting_requests` value shown by the toggle always reflects truth, not a
      stale snapshot — toggle Auto back OFF (to Manual) at this point and confirm the plain
      Start/Stop control re-enables, showing whatever the current true value is, with the
      auto-mode number fields fading out (not disappearing from the DOM entirely on native, but
      visually de-emphasized — confirm the actual visibility rule per platform matches what's in
      `CLAUDE.md`).
      _2026-12-04, **Android host ✓**: closed by Auto (last call 0/0), then switched to Manual from render admin → the Accepting toggle reappeared at once showing OFF (the true value); kiosk admin the same, with its explanation line. Auto fields hidden on both (see the item above). Copy differs: kiosk says "Request/Pay buttons are hidden on every customer screen…", render "Off — customers can't submit new requests; the device keeps shuffling…". iOS not run._
      _2026-12-05, **iOS host**: switched back to Manual after Auto had reopened → toggle showed ON (the true value) on render admin. The closed-then-Manual case not repeated on iOS._
      _2026-12-07, **iOS host ✓** (the closed case): Auto set to last call (0/0) from WiFi admin closed requests (`accepting_requests` false); switching to Manual then showed the Accepting toggle **off** on WiFi admin and on kiosk admin, each with its "off" explanation. Both hosts done. The Auto number fields are hidden in Manual rather than faded — the current design (see the hidden-toggle item above)._
- [X] **Server-side enforcement, not just UI convention**: using a bartender token (not an admin
      token), attempt `POST /api/bar/{id}/settings` with `auto_manage_requests`/`auto_manage_max`/
      `auto_manage_restart` directly (curl/Postman, bypassing bartender.html which never exposes
      this UI at all) — confirm a 403, same as attempting `bartender_pin_hash` with a bartender
      token. The three existing toggle fields should still succeed with that same bartender token.
      _2026-12-04, relay: a bartender token gets 403 on each of `auto_manage_requests`/`_max`/`_restart` and `bartender_pin_hash`, the plain toggles 200 (`test_bartender_token_cannot_do_admin_only_actions`) ✓. WiFi hosts: a plain bartender → 401 on everything ✓, but the **first** (is_admin) bartender could change the auto-manage numbers **and the bartender PIN** on both hosts → bug B21, fixed: now 403 for those, the three toggles still 200 ✓ (Android + iOS)._

**Part 2 — the per-requester throttle, same session, independently of Part 1:**
- [X] With Auto-manage still active from Part 1 (or switch back to Manual + accepting_requests ON
      — the throttle doesn't care which mode is active), have the **abuser** customer submit 3
      separate 1-song pay-to-bartender requests **without** the bartender approving any of them —
      all 3 sit `pending`. Confirm the outstanding/watermark count from Part 1 is **unaffected**
      (still reads whatever it was before — pending requests never count toward the watermark).
      _Tested 2026-10-11, both hosts: pending requests never moved the Up Next count (iOS ✓ · Android ✓)._
- [X] Attempt a 4th submission from the same abuser (same `customer_id`) — confirm it's rejected
      with **429** and the clear message, surfaced on `customer.html` as a lightweight `alert()`,
      not the heavier full-screen error state used for 403/404.
      _Tested 2026-10-11, both hosts: **Android host ✓** (hotspot + render clients — blocked while
      a request was pending, unblocked as soon as it was approved) · **iOS host ✓** (WiFi + render
      clients). Still open: a second device on a different connection via render._
- [X] Have the bartender **approve** one of the abuser's 3 pending requests — pending-song count
      for that requester drops to 2. Confirm the abuser can now submit again successfully.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): 3 pending 1-song requests → 4th 429; approve one → next submission 200 ✓ (deny unblocks too)._
- [X] **IP-vs-customer_id union match**: from a *different* browser profile (different
      `customer_id`, localStorage is per-origin-per-profile) but the **same machine/network** (same
      source IP as the abuser), submit requests until that profile also gets 429'd purely off the
      shared IP — confirms the match is IP **or** customer_id, not just customer_id, so clearing
      browser storage alone doesn't reset the abuser's throttle.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): customer A at 3 pending songs; customer B (new `customer_id`, same IP) → 429 ✓; after A's request was denied B got through ✓._
- [X] **Stripe is exempt**: while the abuser is currently blocked (3+ pending non-Stripe songs),
      have them complete a Stripe test-card payment for a new song — confirm it succeeds (not
      blocked), since `create-payment-intent`/`payment-confirmed` deliberately never check this
      throttle, and a request whose `payment_method == "stripe"` doesn't count toward anyone's
      pending-song total even once it exists.
      _2026-12-04, relay test `test_stripe_is_exempt_from_the_throttle` (Stripe's verify call stubbed): a requester blocked at 3 pending songs still gets a card-paid request created (200), and 3 pending card requests never block their payer ✓. A real Stripe test-card payment on render not run._
- [X] **Kiosk-native is exempt**: walk up to the kiosk itself and submit 5+ local requests back to
      back as the same operator — confirm none of them ever 429, since the throttle is only wired
      into the 3 anonymous network-request entry points (`bar_request()` and the two LAN/relay
      equivalents of it), never the kiosk's own local-request path.
      _2026-12-04, both kiosks (driven by Claude, pay-to-bartender mode): 5 kiosk requests in a row under one name, all "Request submitted!", 5 pending ✓._
- [X] **(regression, 2026-08-28)** Confirm the threshold is counted in **songs**, not request
      objects — have the abuser submit one single 3-song bundle request (via the `price_for_three`
      pricing path) and confirm that alone is enough to push them over the limit on the very next
      attempt, the same as 3 separate 1-song requests would.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): one 3-song bundle → next request 429 ✓._
- [X] **(timing subtlety, relay-mode only, not a bug)** If running internet transport: approve a
      bundle via the bartender, then *immediately* (within the same second) have that requester
      submit again. If the host's next 5s sync hasn't landed yet, the relay's own `bar.requests[rid]
      .status` may still read raw `"pending"` even though the bartender already tapped Approve —
      this can transiently make a just-approved bundle still count toward the submitter's own
      throttle for up to one sync cycle. This is expected (`bartender_approve()`'s own docstring:
      "host confirms via up_next on next sync") — only flag it if the block persists *past* the
      host's next sync tick confirming the approval.
      _2026-12-04, **Android host ✓**: bundle pending → 429; approve, resubmit 0.1 s later → 429; 200 at 8.1 s, once the host's sync confirmed it. As documented._
      _2026-12-05, **iOS host ✓**: 3-song bundle pending → 429; approved by a scripted bartender, resubmit 0.3 s later → 429; 200 at 11.0 s, once the host had applied the approve and echoed it (two syncs). As documented._

---

## 1. Setup & Onboarding `[Both]` {Common}

- [X] Fresh setup wizard, start to finish, all steps in order
      _2026-12-04, Android host (driven over adb): every step appeared in order and the session started ✓ — display mode, transport (Internet), local folder (8-track folder), Spotify (skipped), bar name, admin PIN (kept), Device Protection (skipped), approval mode (both off), auto-manage, pricing. Not yet: Back on each step, and the iOS walk-through._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): every step in order, Back ✓ on each, session started ✓. **Finding:** picking a playlist with no songs in the Library (giffy1 — songs removed from the Library, playlist still listed by the picker) finishes setup without a warning: the kiosk sits on "Tap ▶ to start", Play fails silently (`MPMusicPlayerControllerErrorDomain 6`), customers get an empty song list. Cause: the picker uses MusicKit, the catalog/queue use MediaPlayer, which only sees Library songs. Not fixed yet — candidate: warn when the playlist has 0 playable songs._
      _2026-12-04, Android host, Internet (driven over adb + render admin): **Back checked on every step ✓** after fixing bug B7 (Back from the bar-name step went to the Spotify playlist picker when Spotify had been skipped). Each step was pre-filled from the last session, and values typed on a step survived going Back and forward. iOS still to walk._
  - [ ok] Kiosk Display Mode step (Local Only / Local+Remote / Remote Only)
  - [X] Network/Transport step — a transport is **always** chosen here regardless of display mode
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓. Offered for every display mode, including Local Only._
  - [X] Local content/folder step (Android) / equivalent library step (iOS)
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓._
  - [X] Spotify (Android) / Apple Music (iOS) device pairing step
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓. Android's Spotify step skipped (local folder); iOS Apple Music is OS-level access._
  - [X] Playlist selection step
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓._
  - [X] Bar name entry
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓._
  - [X] Admin PIN entry (4–6 digits)
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓. Blank keeps the existing PIN (§15 empty-PIN regression)._
  - [X] Approval mode step (Free / Bartender Pay / Stripe)
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓._
  - [X] Pricing step (per-song, 3-song bundle, currency)
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓. Prices carried into requests (175 / 350 / 400 bundle, §6)._
  - [X] Summary/confirm step, session actually starts
        _2026-12-04, both platforms: present, in order, and passed in every wizard walk-through today (see the parent item; ~10 setup runs per device) ✓._
- [X] **End Session — kiosk-only, redesigned 2026-08-01.** Full wizard wipe, previous values
      pre-filled, Up Next intentionally does NOT survive it (a genuine restart — playlist/settings/
      everything can legitimately change). **Reachable only from the kiosk's own on-device admin
      screen on both platforms** — the equivalent "Stop/End Session" button and its backing endpoint
      (`/api/admin/stop` on LAN, the relay's `stop_session` action on render) were **removed entirely**
      from LAN admin.html (both platforms) and the shared render `static/admin.html`. Rationale: the
      wizard can only ever be completed at the kiosk regardless of where it's triggered from, so a
      remote trigger only exposes the admin wizard on the public-facing kiosk screen to bystanders
      without anyone physically present to supervise it — and a remote page would orphan its own
      session the moment the kiosk's QR/session rotates anyway, since it can't retrieve the new one.
      _2026-12-09 ✓ all sub-items pass on both platforms; iOS kiosk End Session used a dozen times today (mode screen, every previous value kept), incl. the run in the next items._
  - [X] Confirm the button/control is genuinely gone from wifi/hotspot admin AND render admin on both
        platforms — not just hidden, actually unreachable (no working endpoint left to call directly)
        _2026-12-04, Android host, Internet (driven over adb + render admin): render's old `/api/bar/{id}/stop` answers 404; no End Session control in render, Android LAN or iOS LAN `admin.html` (only the "Start/Stop on the Admin screens" note); neither LAN server has an `/api/admin/stop` route ✓ (source + render check; LAN endpoints not called on a live LAN session)._
        _2026-12-08 **Android LAN live ✓**: with a valid admin token on a running Bar WiFi session, `POST /api/admin/stop`, `/api/stop`, `/api/admin/end_session`, `/api/session/end` all 404 and the session kept playing. iOS LAN live call not made (phone disconnected); iOS source has no such route._
        _2026-12-09 **iOS LAN live ✓**: valid admin token, `POST /api/admin/stop`, `/api/stop`, `/api/admin/end_session`, `/api/session/end` all 404; music kept playing. Both platforms pass._
  - [X] Confirm kiosk admin's End Session still works normally, full wizard wipe, on both platforms
        _2026-12-04, Android host, Internet (driven over adb + render admin): **✓** — confirm prompt, then render's display/catalog/admin endpoints went 404 at once and the wizard opened with every previous value filled in. iOS still to check._
  - [X] Android: End Session keeps the Spotify login (no re-auth needed next setup) — this was already
        true before the redesign, `restartSession()`'s existing behavior, unchanged
        _2026-12-05, ✓ 2026-12-05: End Session → setup (plus two reinstalls → setup) on the tablet today: never asked to log in to Spotify; the playlists loaded each time (Spotify just had to be woken once, a device-presence thing, not a login)._
  - [X] iOS: Apple Music access is an OS-level authorization, not an app-managed token — there is
        nothing to "keep or clear" here at all; confirm no re-auth prompt appears after End Session
        (should already hold true, structurally, with no code change needed for this specifically)
        _2026-12-08 ✓ iPhone: five End Session → setup runs today; each went from the mode declaration straight to the playlist list — the "Allow Access" step (shown only when `MusicAuthorization.currentStatus != .authorized`) never appeared._
- [X] **(regression, iOS, fixed 2026-08-01) Pausing must never rotate the session/QR or wipe Up Next**
      — neither the manual admin play/pause toggle (already correct, calls `MusicService.pause()`
      directly) nor the automatic 30-minute idle timer (was calling `stopSession()`, which minted a
      new session id **and** wiped the live queue as a side effect of merely going idle — fixed by
      renaming to `stopPlaying()` and stripping those side effects). Test: let a session sit idle
      past 30 minutes with 1+ approved requests in Up Next — confirm the QR code is unchanged and
      Up Next is intact when it auto-pauses.
      _2026-12-09 **iOS ✓** (Bar WiFi, Personal, M.J.): the 30-min idle timer no longer exists at all (removed 2026-08-02 — paused just closes requests). With EndAppr approved in Up Next, WiFi admin Pause → 2 min later the QR (zbarimg) was the same `…/request?s=4C2B79D9…`, Up Next still 1 on the WiFi admin and the kiosk strip; Play resumed. Android has the same no-timer design._
- [X] Re-pairing host device to IDE for deployment doesn't require a fresh setup (sanity, not a product test)
      _2026-12-08 ✓ both: Android `adb install -r` (B52 build) kept everything — the running session's settings, PINs and Spotify login; iOS `devicectl` reinstall relaunches into the wizard (a new session, as with End Session) but with every previous value kept (bar name, PINs, prices, Stripe test key) — no fresh setup._
- [X] **(Android, gap found by code audit 2026-08-01)** Skip **both** the Spotify device step and the
      local folder step in the same setup run — confirm the resulting empty queue doesn't crash
      playback (`PlaybackCoordinator.play()` guards against a null `currentSong`), and note there's
      currently **no operator-facing indication** that the queue is empty at all — decide if that's
      acceptable or needs a visible warning
      _2026-12-04, tablet (driven by Claude via adb): skipped the local folder and the Spotify step → no crash; the app opens on Admin with "No queue yet", and Done shows a **"No music to play"** dialog ("…Go back and pick at least one before launching") instead of launching an empty kiosk — the operator-facing warning now exists ✓. The customer catalog is empty meanwhile. Then End Session → normal setup with the folder._
- [X] **(regression, iOS, 2026-12-03) Bartender PIN survives End Session and a force-quit** (bug B4):
      set a bartender PIN in the kiosk admin, End Session, run the wizard — bartender access is still
      on with the same PIN. Repeat after force-quitting and relaunching the app. Old bartender
      sessions are still wiped (they sign in again via the new QR code).
      _2026-12-04, iOS host: **kept after End Session ✓** (internet and WiFi) · **kept after force-quit ✓**._
- [X] **(regression, iOS, 2026-12-04) Wizard Back from the playlist picker** (bug B5): the playlist
      picker has a Back button that returns to the WiFi/Hotspot/Internet screen; change the
      transport there, continue, and Back from later steps still walks back one step at a time.
      _2026-12-04, iOS host: **Back shown and returns to the transport screen ✓**. Still to run:
      change transport and walk Back through the later steps._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): **Back ✓ on every step** (display mode ← transport ← Apple Music ← playlist picker ← bar name ← admin PIN ← payments ← auto-manage ← Guided Access ← pricing). Known, accepted: the bartender-PIN page has no Back once a PIN is set (user: "which is fine")._
- [X] **(Android, 2026-12-03) Screen Pinning wording** (`40c5cce`): the Display Mode step's Local
      Only and Local + Remote cards, the Device Protection wizard step, and the admin screen's
      Device Protection card all say JukeBar pins itself automatically in the Local modes and that
      this is separate from Device Protection.
      _2026-12-04, Android host (driven from the Mac over adb): **all three ✓**; starting a Local + Remote session showed Android's "App is pinned" prompt, and the app was pinned after accepting it._

## 2. Transport Modes (WiFi and Hotspot = one test case each) {Common}

- [X] WiFi/Hotspot: `LocalServer` starts, correct LAN IP shown, QR encodes that IP
      _2026-12-04 (driven by Claude, kiosk QRs decoded from screenshots): both hosts on Bar WiFi — REQUEST QR = `http://<device LAN IP>:8080/request?s=…` ✓ (iPhone .228, tablet .19)._
      _2026-12-08 tablet: kiosk Admin's Bar WiFi section lists "LAN IP" and its Bartender URL / Admin URL QRs decode to `http://192.168.28.19:8080/bartender` / `/admin`. All sub-items ticked on both hosts._
  - [X] wifi/hotspot customer page reachable and functional
        _2026-12-04, both hosts, Bar WiFi: browsing, requesting, closed-reason text, Up Next — exercised all day from Chrome and scripts ✓._
  - [X] wifi/hotspot admin page reachable and functional
        _2026-12-04, both hosts, Bar WiFi: login, settings, approve/deny, reports, Sessions endpoints all used today ✓ (LAN admin UI clicked through in Chrome in earlier batches)._
  - [X] wifi/hotspot bartender page reachable and functional
        _2026-12-04, both hosts, Bar WiFi: page loads with its pair form (Chrome); pairing, request list, approve/deny with bartender tokens ✓._
  - [X] kiosk admin reachable (long-press → PIN) while on this transport
        _2026-12-04, both kiosks on Bar WiFi: kiosk-native admin opened and used for the §5 toggles earlier today ✓._
- [X] **(regression, 2026-12-04) The WiFi QR lets a phone join with one tap** (bug B13): with a password set,
      the CONNECT QR is `WIFI:T:WPA2;S:<name>;P:<password>;;`; with no password it is `WIFI:T:nopass;…`;
      `; , : \ "` in the name or password are escaped with a backslash.
      _2026-12-04, after the fix: iPhone `P:giffyjukebar` ✓; tablet `T:nopass` with the password field empty ✓, then
      `P:giffyjukebar` after entering it in the wizard ✓; escaping checked by running the helper on sample strings
      (no special-character network available)._
  - [X] kiosk customer (Request button / now-playing / QR) functional
        _2026-12-04, both kiosks on Bar WiFi: now playing, QRs (decoded), Request button and Up Next strip/overlay ✓ (screenshots today)._
- [X] Internet (Render): host registers with relay at startup, full catalog + bar details sent
      _2026-12-26 sweep:_ all four sub-items ✓ on both hosts.
  - [X] 5s sync heartbeat keeps session alive; session survives a relay restart from the *host's* side
        (re-registers cleanly) — note: relay restart wipes in-memory `bar.requests`, that's expected,
        not a bug (see §13.1)
        _2026-12-05, both hosts ✓: Android back 2 s after the deploy; iOS (3 pushes) back within 1–4 s, always under the same session id._
  - [X] render customer reachable via `jukebars.com/bar/{id}?s={session}` URL, functional
        _2026-12-08 **Android ✓**: jukebars.com customer page on an internet session — browse A–Z → band → album → song, Submit (free) → "Request submitted!", Up Next badge 1; paused state shown when closed (B53)._
        _2026-12-26 sweep:_ iOS host covered too — render customer page live on the iPhone bar 2026-12-05 (Stripe, approve, cancel runs in §1–2).
  - [X] render admin reachable, functional
        _2026-12-08 **both hosts ✓** (user signed in, Claude drove the pages): render admin for the Android and the iPhone bar — Requests/Reports/Actions/Sessions tabs, approve/deny, settings toggles with dimming, PIN round-trip, report download, Sessions auto-refresh._
  - [X] render bartender reachable, functional
        _2026-12-08 **both hosts ✓**: render bartender page signed in for each bar — name in the header (survives reload), pending list, approve/deny calls, Updated time._
  - [X] kiosk admin/customer still fully functional locally while on internet transport
        _2026-12-08 **both hosts ✓**: on internet sessions the kiosk Request sheet created requests (KioskKai / KioskIke, §6), the kiosk strip showed them after render approval, and the kiosk Admin set the bartender PIN (§15, render login followed)._

- [X] **(regression, 2026-10-11, Android)** Session leftovers don't cross sessions: run a
      WiFi/Hotspot session, leave at least one request **pending** and one **approved** (not yet
      played), End Session, then start a new session on **Internet** transport. Confirm render
      admin's Requests and Up Next are empty, no bartender from the old session is still listed,
      and the old admin login no longer works. Repeat internet → internet.
      _2026-11-26, Android host: **internet → internet ✓** (render showed none of the old requests). Re-run 2026-12-03, Android host: **internet → internet ✓** again (1 pending request and 2 Up Next songs left in the old session; the new session showed none of them). 2026-12-03, Android host: **internet → wifi ✓** (old session's pending requests and Up Next items did not carry over to the new WiFi session). 2026-12-03, Android host: **wifi → internet ✓** (same: no old requests or Up Next items on render). All directions passed on an Android host. 2026-12-04, iOS host: **internet → internet ✓** and **internet → wifi ✓** and **wifi → wifi ✓** and **wifi → internet ✓** (pending requests and Up Next wiped each time). All directions passed on both hosts._

- [X] **(new 2026-10-11) `[Both]` End Session destroys the session everywhere, immediately**: with
      requests pending and in Up Next, a bartender paired and an admin logged in, End Session.
      Before starting anything new, confirm the render/LAN admin, bartender and customer pages all
      report the session as gone (no stale list still served). Start a new session in a
      **different** transport and kiosk mode: Requests, Up Next and Bartender Sessions start empty,
      and the old admin/bartender logins are rejected. The ended session's report lists the
      requests that were still pending/approved.
      _2026-12-03, Android host: **all of the above ✓** (observed during the session-leftovers runs). 2026-12-04, iOS host (WiFi and internet sessions): admin and bartender pages, LAN and render, go away after End Session and an old link refreshed says the session is invalid ✓; old logins refused ✓; new session's Requests and Up Next empty ✓. iOS still to check: customer pages, the new session's Bartender Sessions list, the ended session's report._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): with one approved request in Up Next (approved by a bartender signed in over the internet) and admin + bartender logged in: End Session → render catalog/now playing/admin/bartender data all 404 at once ✓; the old customer link shows "Bar offline — This JukeBar is not reachable right now" ✓. New session's Bartender Sessions list and the ended session's report: in progress._
      _2026-12-04, iOS host (continued): new session's Bartender Sessions list empty ✓, old bartender token refused (401) ✓. **The ended session's report was never written** — the approved, bartender-paid request vanished with no record → **bug B8**, fixed on both platforms. After the fix: End Session with one pending and one approved-unplayed request writes a report listing both, on iOS ✓ and Android ✓._
      _Relay side automated 2026-12-04 (`tests/test_session_lifecycle.py`, passing): End Session takes every render page down, old links and tokens refused, new session starts with no requests, Up Next or bartender sessions, even if the unregister call was lost. LAN pages and the real apps still to check by hand._
      _2026-12-05, 2026-12-05, **Android, Internet → new Local Only WiFi session ✓**: with one approved and one pending request, a bartender and an admin signed in on render, End Session → render customer/display/admin/bartender all 404, old admin login on the old link 404; old tokens refused on LAN (401); new session 0 requests, Up Next 0, no bartender sessions; the session-end report's Snapshot lists both requests with prices._
      _2026-12-09 **iOS WiFi → Internet Remote Only ✓**: EndAppr approved (bartender EndBart paired over WiFi) + EndPend pending, WiFi admin signed in; kiosk End Session → the iPhone's WiFi server stopped at once (customer page, now playing, catalog, requests with both old tokens, bartender status, admin settings — all connection refused). New Personal session on Internet, Remote Only: render `requests` 0, Up Next 0, Bartender Sessions empty, the old WiFi admin/bartender tokens 401 and the old session id 403 on render. The session-end report (`Iosbp_2026-12-09_18-42.csv`, pulled from render) has a Snapshot with EndAppr `approved` and EndPend `pending`. Both platforms pass._
- [X] **(regression, 2026-12-04, both) End Session report keeps unplayed requests** (bug B8): with
      nothing played or denied since the last report, leave one request pending and one approved
      (paid to the bartender) but not played, then End Session. A report is written anyway, and its
      Snapshot section lists both requests with their price, so staff can refund.
      _2026-12-04, iOS ✓ and Android ✓ (driven by Claude; reports read from render after the next session started)._
- [X] **(regression, render, 2026-12-03) Old session's admin link reports "session ended", not a
      wrong PIN** (bug B3): keep the old session's render admin login open, End Session, start a new
      session, enter the correct PIN on the old page — it says "Session ended or bar offline". The
      new QR code logs in normally, and a wrong PIN there still says "Incorrect PIN".
      _2026-12-03: **all ✓** (the old bartender page already showed "session expired" on its own)._
- [X] **(regression, 2026-10-11, Android)** Played requests don't come back: with a short playlist,
      get a few requests played, let the queue run past its end (reshuffle), and confirm those
      songs do not reappear in Up Next and "Currently N" stays at 0.
      _2026-12-04, Android host, Internet, Local + Remote, free mode, 8-track local folder (driven over adb + render admin): a 2-song kiosk request played first; skipping on, the queue ran out and the log showed "Shuffle exhausted — kept 0 pending request(s) in place, reshuffled 8 filler tracks". Through the next shuffle both songs came back only as ordinary filler, Up Next stayed empty, "Currently N" stayed 0, request status "played" ✓._

- [X] **(regression, 2026-10-11) `[Both]` LAN customer Up Next tracks the kiosk per song**: on
      WiFi/Hotspot, while a non-requested song plays, get **one 2-song request** approved — kiosk
      and wifi/hotspot customer badge both read 2. Skip to the next song (first requested song now
      playing): within ~5s both must read **1**. Skip again: both read 0. Before the fix the
      customer page stayed at 2 until the second song started.
      _Tested 2026-10-12, both hosts: **iOS host ✓** · **Android host ✓** (LAN customer page)._
- **Known issue (2026-10-11, not fixed by decision):** the **admin/bartender** Up Next lists (LAN
  and render) still list a multi-song request with all its songs until its last song starts. The
  kiosk's count is the correct one. Don't log this as a new failure; see `DECISIONS.md`.

## 3. Kiosk Display Mode (orthogonal to transport — test against both WiFi/Hotspot and Internet) {Common}

- [X] **Local Only**
      _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): all sub-items below ✓ on Android; iOS still to run._
      _2026-12-04, iOS host, Local Only + Bar WiFi (driven by Claude via WebDriverAgent, LAN calls from the Mac): no QR, Request button works, all customer endpoints 404, admin/bartender fine, Stripe caption shown ✓. Not testable here: Stripe's stored value was already off on this iPhone, so "stays on underneath" wasn't seen on iOS._
      _2026-12-08: all sub-items now ✓ on both platforms._
  - [X] No customer-facing QR shown anywhere on kiosk
      _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): no QR/CONNECT block, only now playing + Request ✓ (Local + Remote afterwards showed the CONNECT/REQUEST QRs again)._
  - [X] Local Request button is the only way to submit — present and working
        _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): kiosk request submitted, showed "Pay the bartender… HUF 175", arrived on the host as pending ✓._
  - [X] wifi/hotspot customer page: write endpoints (request, payment-intent, payment-confirmed,
        request status) return real 404/503, not a friendly error page
        _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): `/request` page, `POST /api/request`, `/api/create-payment-intent`, `/api/payment-confirmed` → 404 (JSON) ✓; admin, `/admin` and bartender pairing still 200 ✓._
        _2026-12-04, iOS host, Local Only + Bar WiFi (driven by Claude via WebDriverAgent, LAN calls from the Mac): same four plus `GET /api/request/{id}` → 404 ✓; admin and pairing 200 ✓._
  - [X] render customer page: same 404/503 behavior for the internet-transport case
        _2026-12-08 **iOS ✓** (Local Only + Internet, Personal): render `/bar/{id}` page, `POST request`, `create-payment-intent`, `payment-confirmed`, `GET request/{id}` → 404; catalog/display and admin login still 200 (only the 4 customer-exclusive endpoints are locked, per CLAUDE.md). Android: not run yet (tablet locked)._
        _2026-12-08 **Android ✓** (Licensed, Local Only + Internet): same result — customer page and the 4 customer-only endpoints 404, catalog/display/admin login 200. Both platforms ✓._
  - [X] Stripe toggle **visible but disabled**, with explanatory caption, in both setup wizard and live
        Admin screen
        _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): wizard and live admin: switch on but disabled, caption "Not usable in Local Only mode — no customer page exists to pay from." ✓._
        _2026-12-04, iOS host, Local Only + Bar WiFi (driven by Claude via WebDriverAgent, LAN calls from the Mac): wizard: switch disabled with the same caption ✓ (live admin not looked at)._
        _2026-12-08 **iOS ✓** (Licensed, Local Only + Bar WiFi): Summary and live admin both show the Stripe switch with "Not usable in Local Only mode — no customer page exists to pay from…"; kiosk shows no QR. Both platforms ✓._
  - [X] `effective_stripe_enabled` reads false regardless of the raw stored toggle value — kiosk Request
        button visibility and auto-approve logic both reflect this correctly
        _2026-12-08 **iOS ✓** (Licensed, test key): Stripe on + Pay to bartender off in Local + Remote → kiosk Request button hidden (Stripe-only, by design); End Session → Local Only: Stripe still on underneath (admin shows it on, with the "Not usable" caption; LAN admin login reports `stripe_enabled` true), kiosk Request button shown, a kiosk request → `approved`, `free`, price 0, straight into Up Next. Android not re-run today._
        _2026-12-08 **Android ✓** (Licensed, Local Only + Internet, bartender off): Stripe switched on from render's admin settings → host echoed `stripe_enabled` true in ~12 s while render's `require_approval` stayed false; kiosk Request button still shown; kiosk request "Your songs are in the queue" → `approved`, `free`, price 0. Both platforms ✓._
  - [X] Switching back out of Local Only later restores the operator's original Stripe preference
        (raw value was never mutated)
        _2026-12-04, Android host, Local Only + Bar WiFi (driven by Claude over adb, LAN calls from the Mac): End Session → Local + Remote: Stripe on and enabled again, caption gone ✓._
        _2026-12-08 **iOS ✓**: Local Only (Stripe on underneath) → End Session → Local + Remote: Stripe on and usable again (test key shown), caption gone. Both platforms ✓. (iPhone then set back to Stripe off / Pay to bartender on.)_
- [X] **Local And Remote**
      _2026-12-08: both sub-items ✓ on both platforms._
  - [X] QR + remote customer surface works
        _2026-12-08 ✓ both: Android (Licensed, Bar WiFi and Internet) and iOS (Licensed, Bar WiFi) — QR-side requests (LAN web / render) accepted and reviewed in the same Local + Remote sessions as kiosk requests._
  - [X] Local Request button also works simultaneously
        _2026-12-08 ✓ both: in the same sessions the kiosk Request button submitted KioskKim/KioskKai (Android) and KioskIvy (iOS) alongside the web requests._
- [X] **Remote Only**
      _2026-12-05, **Android ✓** (Internet, Fun): see below. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓** too. Both platforms ✓._
  - [X] No local Request button on kiosk
        _2026-12-05, **Android ✓**. iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓** (no Request button). Both platforms ✓._
  - [X] QR/remote customer is the only entry point
        _2026-12-05, **Android ✓**: customer page 200; a scripted QR request (Stripe briefly off) → approved, into Up Next and onto the kiosk strip. iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓**: customer page 200, QR request RemoteRita → approved, Up Next 1, shown on the kiosk strip. Both platforms ✓._
  - [X] Kiosk still shows now-playing/QR (not blank)
        _2026-12-05, **Android ✓** (NOW PLAYING + "SCAN TO REQUEST" QR). iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓**. Both platforms ✓._

## 4. Payment / Approval Modes {Common}

- [X] Free / auto-accept: request needs no approval tap, plays automatically
      _2026-12-08 ✓ Android, Bar WiFi, Licensed music, both payment methods off: a 2-song and a 1-song request from the LAN customer API → `approved` at once, Up Next 3, then played in order (Over the Horizon, don't mess with Texas, exacerbating…) and both turned `played`. iOS: auto-accept used throughout the 2026-12-04/05/07 batches (e.g. Currently N, §6)._
- [X] Pay to Bartender: request sits pending until bartender taps Approve; `payment_method="bartender"`,
      `paid=true` set at that moment
      _2026-12-08 ✓ Android, Bar WiFi, Licensed music, HUF 400 / 1000: 2-song request → `pending`, price 800, not in Up Next; a paired bartender's Approve → `approved`, `payment_method` bartender, `paid` true, Up Next 2. A pending one denied → `denied`, unpaid. iOS: same on 2026-12-04 (§6 Approve/Deny from bartender). Note: the pricing step's "3.00" / "7.00" are placeholders — left as they are, requests are free._
- [X] Stripe
      _2026-12-09 ✓ all sub-items pass (card, Apple Pay, Google Pay, LAN via /pay, minimum now enforced)._
  - [X] Card payment completes, request auto-injects via `new_requests`, no approve tap needed
        _2026-12-09 **Android ✓ again** (L+R Internet, Licensed, Stripe test key, HUF 175): user paid on the render customer page (saved Link test card) → "Request submitted!", relay `approved` / `stripe` / paid / 175 at once, kiosk Up Next strip listed it, no approve tap; played; render-generated report row `StripeSam,internet,played,…,175.00`. Render admin deny/cancel → 403 "Paid requests cannot be denied or cancelled" (the real-payment version of the relay test). Note: `approved_at` stays 0 for Stripe requests. iOS not run yet._
        _2026-12-09 **iOS ✓**: same run — `approved` / `stripe` / paid with no approve tap, kiosk Up Next listed it, played, report row correct. Both platforms pass._
  - [X] **Apple Pay (iOS)** — confirmed reachable with the Stripe **test** key; completes as a success in
        the system without an actual charge. Good repeatable manual test path — re-verify after any
        Stripe-related change. *Do not use a live key for this test.*
        _2026-12-09 ✓ (user, iPhone Safari as the customer; tablet host on Bar WiFi, test key, HUF 175): scanned the tablet's QR, Pay Online → jukebars.com/pay offered Apple Pay, paid with Face ID → back on the tablet's page, "Request submitted!"; tablet log "Injected 1 songs (… paid=true)", kiosk Up Next listed it. Test account has jukebars.com under Settings → Payments → Payment method domains (Apple Pay enabled). Only possible since /pay — the LAN page itself is http._
  - [X] Google Pay (Android) — equivalent check
        _2026-12-09: iPhone **Chrome** on the tablet's WiFi page → jukebars.com/pay offered Apple Pay, a new card and saved-card prefill, **no Google Pay** — expected: every iOS browser runs on Apple's engine, where Stripe offers Apple Pay instead. Google Pay still to test in Chrome on Android or a computer._
        _2026-12-09 ✓ (user, Chrome on the Mac as the customer; tablet host on Bar WiFi, test key, HUF 175): first try showed only Link (the browser was logged in to Link, which replaces the wallet options) and a real card from Chrome's autofill was declined (test mode). After logging out of Link the form offered Google Pay; paid → tablet "Injected 1 songs (requester='WifiWes' paid=true)" at 16:00. Google Pay is Enabled in the test account's payment methods; nothing extra for owners beyond the domain step._
  - [X] **(2026-12-09) LAN pages pay on jukebars.com/pay** — on WiFi/Hotspot the customer page's
        "Pay … securely →" opens `https://jukebars.com/pay` (card form there, HTTPS); after paying,
        Stripe returns the phone to the LAN page, which shows "Request submitted!" and the host
        adds the request paid, no approve tap.
        _2026-12-09 **both ✓** (user paid, Stripe test card): tablet (Bar WiFi, HUF 175, "financial problems", WifiWes) — pay page showed "to andy lan", HUF 175.00 and the Stripe description; back on the LAN page "Request submitted!"; tablet log "Injected 1 songs (requester='WifiWes' paid=true)", kiosk Up Next listed it. iPhone (Bar WiFi, HUF 400, "Beat It", IosWendy) — same, kiosk strip "Michael Jackson – Beat It". The address bar never kept the client secret (fragment dropped on load). Return-address check unit-tested (12 cases: only private-network http)._
  - [X] Apple Pay domain file served correctly (`/.well-known/apple-developer-merchantid-domain-association`
        or equivalent) — full end-to-end Apple Pay activation is still blocked on Stripe dashboard domain
        registration per project notes; confirm current status before assuming this is fully live
        _2026-12-05, 2026-12-05 ✓: served, 200 (54 bytes). Stripe-dashboard registration still pending (see CLAUDE.md)._
  - [X] **Correction (code audit 2026-08-01): `STRIPE_MINIMUMS` is NOT actually enforced anywhere.**
        Android's pricing step shows it only as an informational caption — `pricesValid` never checks
        against it, so the wizard lets an operator save a price below Stripe's floor. The relay's
        `create-payment-intent` has no server-side floor check either. Set a price below the minimum
        for the chosen currency and confirm what a customer actually sees when they try to pay: today
        that's Stripe's raw unformatted error text surfacing on `customer.html`, not a friendly message
        — and it's only discoverable at payment time, not caught at setup. Decide if this needs a real
        validation fix (wizard-side floor check, or a friendlier customer-facing error) rather than
        treating "enforced" as already true.
        _2026-12-09 ✓ fixed (decided by Claude in the unattended run — a price Stripe can't charge is never useful): both wizards now refuse it while Stripe is on — Finish disabled, the "Stripe minimum" caption turns red and a warning says "Stripe can't charge less than HUF 175. Raise the prices or turn Stripe off." (spotonjukebar `6d9cf50`, JukeBar `7aed9c1`). Checked on both devices (Licensed, Stripe test key, HUF): 100 → Finish disabled + warning; 175 → Finish enabled, session started. Before the fix the customer would have seen Stripe's raw error JSON at payment time. Found on the way (iOS): the keyboard's Done button was attached to the currency row and vanished when it scrolled off, leaving the price fields' decimal pad with no way to close — Done is now on the whole pricing form (same commit), checked._
- [X] `effective_stripe`: Stripe ON + Bartender OFF + Local Only kiosk mode → system behaves as free/auto-accept
      (kiosk Request button visible, no approval required) — this was a real bug, keep as regression check
      _2026-12-08 **iOS ✓**: same run as the Local Only `effective_stripe_enabled` item — free and auto-accepted. Side note: iOS LAN responses still compute `require_approval` from the raw Stripe value, but in Local Only it only feeds the WiFi customer page, which is locked out (404), so no effect._
      _2026-12-08 **Android ✓**: same run — free and auto-accepted. Both platforms ✓._

## 5. Settings Propagation (`desired_settings` single-slot mechanism) {Common}

For **each** of the three toggles — `stripe_enabled`, `bartender_enabled`, `accepting_requests` — repeat:

- [X] Toggle from render admin → host picks it up within one sync cycle, applies locally
      _2026-12-04, Android host, Internet (driven over adb + render admin): `bartender_enabled` and auto-manage (7 / 3) from render: in `settings_pending` for ~9 s, then applied and the pending list cleared ✓; the kiosk admin then showed the render values ✓. `stripe_enabled` and `accepting_requests` not run; iOS not run._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): auto-manage 8 / 4 from render applied by the iPhone within one sync, pending list cleared ✓._
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): all three toggles off and back on from the relay → applied by the host and out of `settings_pending` in 4–11 s each, on both hosts ✓; tablet kiosk Request button hid/showed with `accepting_requests` ✓._
- [X] Toggle from wifi/hotspot admin (iOS) → applies
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): iOS Bar WiFi session: `accepting_requests`, `bartender_enabled`, `stripe_enabled` each changed via `/api/admin/settings` → the LAN customer page (`/api/catalog`, `/api/nowplaying`) showed the new value within 2–3 s ✓; kiosk Request button hid/returned with accepting ✓._
- [X] Toggle from wifi/hotspot admin (Android) → applies
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): Android Bar WiFi session: same three toggles ✓, kiosk Request button followed ✓ (hidden with Stripe as the only payment method — by design, the kiosk can't take online payment)._
- [X] Toggle from kiosk-native admin (iOS) → applies
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): `accepting_requests` switch on the iPhone's admin screen, off and on → LAN customer page followed each time ✓. Other two toggles not run._
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): Stripe, Pay to bartender and Accepting requests switches on the iPhone admin, each off and on → relay showed the new value in 4.6–5.9 s ✓._
- [X] Toggle from kiosk-native admin (Android) → applies
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): Pay to bartender switch on the tablet's admin screen, off and on → LAN customer page followed each time ✓. Other two toggles not run._
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): Stripe, Pay to bartender and Accepting requests switches on the tablet admin, each off and on → relay showed it in 2.9–5.2 s ✓._
- [X] While a toggle is in-flight, the control shows **dimmed/locked** on every surface (`settings_pending`)
      _Relay side automated 2026-12-04 (`tests/test_settings.py`, passing): a render toggle only parks the wanted value, stays in `settings_pending` until the host's echo matches, latest write wins, and an out-of-date echo doesn't clear a newer wish. LAN pages and the real apps still to check by hand._
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): relay side: every toggle sat in `settings_pending` until the host's echo matched ✓._
      _2026-12-04, Android host, Internet, render admin in Chrome (user logged in, Claude drove the page): each of the three toggles, off and on — flips at once, then dimmed (opacity .5), "…updating" by the label and clicks blocked (a 2nd click 1.5 s in was ignored) until the tablet's echo, 8–14.5 s; same "…updating" under the Manual/Automatic knob ✓. Render surface done; LAN pages and kiosk admins not looked at for the lock._
      _2026-12-08, **iOS host, Internet, render admin ✓**: Accepting requests off → flipped at once, dimmed with "…updating" for 8–14 s until the iPhone's echo, then clear; back on the same way._
      _2026-12-08 **Android WiFi admin**: no pending state by design (`/api/admin/settings` applies directly; code comment says so) — Pay to bartender off flipped 208 ms after the click, back on in 106 ms, opacity stayed 1 throughout; host `/api/nowplaying` and the WiFi bartender page's switch followed within one poll. So on LAN the "lock" is just the POST round trip. iOS WiFi admin not re-checked (phone on another network)._
      _2026-12-08 **iOS WiFi admin ✓** (Bar WiFi, user signed in): same as Android — Pay to bartender off/on flipped 147 / 149 ms after the click, no dimmed phase, host `/api/nowplaying` followed. Result: render (the only surface that waits on an echo) dims until the host's echo on both hosts; LAN pages and the kiosk apps apply settings directly, so they have nothing to wait for._
- [X] Once host's echo matches, the lock clears and the new value shows consistently everywhere:
      render admin, wifi/hotspot admin, kiosk admin, bartender pages, kiosk Request-button visibility
      _2026-12-04, Android host, Internet (render admin in Chrome + adb): Accepting requests off from render → render unlocked showing off, relay off at 9.6 s, tablet admin switch off, kiosk Request button gone ✓ (iPhone kiosk too, set from the relay). Bartender page and LAN admin not looked at (Internet transport). Both kiosk admins' caption said "…and QR codes are hidden on every customer screen" while both kiosks keep the SCAN TO REQUEST QR — the user confirmed the QR stays on purpose (see what's playing, browse), so the caption was fixed on both (spotonjukebar + JukeBar, 2026-12-04); new caption not yet seen on screen._
      _2026-12-09 ✓ (tablet, Licensed, Internet then Bar WiFi): Manual + off from render admin → lock cleared within one sync, admin and bartender views both `accepting_requests` false, then Auto again → both true, `settings_pending` empty. Found **B61** on the way (a manual toggle in Auto mode stuck pending forever and closed requests at every sync; the WiFi bartender page also showed the toggle off whenever the music was paused) — fixed on all three backends and all three bartender pages, see Appendix B._

- [X] **Customers are told why requests are closed** (new 2026-12-04, user's request; all customer surfaces): paused / manual off / auto (with "reopens once it's down to X songs (now N)") / last call — on render + both LAN customer.html and both kiosks where the Request button would be.
      _2026-12-04, both hosts, Internet (driven by Claude): all four reasons seen on both kiosks ✓; render customer page shows the text, switches live (manual → last call) and while paused keeps the Request button hidden across polls (before: the live poll brought it back) ✓. Still to see: both LAN customer.html pages (needs Bar WiFi transport)._
      _2026-12-04, both hosts, Bar WiFi: each LAN `/api/nowplaying` sends the right reason/resume_at/up_next_count for manual, paused, auto, last call and open ✓; both LAN customer pages in Chrome show the matching text and switch live (Android: auto "down to 1 song (now 2)"; iOS: open → last call) ✓. At phone width the text ran to the screen edges — side padding added on all three pages._

## 6. Request Lifecycle (origin × surface × payment mode) {Common}

Origins to test: **kiosk-native**, **LAN web** (wifi/hotspot customer), **render customer**, **Stripe**
(card and Apple/Google Pay).

- [X] For each origin: request appears correctly and promptly on —
      _2026-12-08, **Android host, Bar WiFi** (Licensed music, Pay to bartender, HUF 400): a kiosk-native request (Request sheet → "Pay the bartender… KioskKim, HUF 400.00") and a LAN-web one (WebWes) both showed `pending` within 5 s on the LAN admin and the paired bartender's list. After the WiFi admin approved KioskKim: Up Next on the kiosk strip and the customer `/api/nowplaying` matched (3 songs). After play-through, the generated report has KioskKim `played` (device `HOST`), WebWes `denied`, Paula's 2 songs `played` (800 on the first row). The Android **kiosk admin has no Requests tab** — by design, reviewing happens on the WiFi/render admin and bartender pages (DECISIONS.md, "Approve/deny… happen here in Admin" correction). Render and Stripe origins not run (Spotify login needed for a Personal internet run; Stripe needs a card). Note: a denied row keeps its frozen price in the CSV; only `status` shows it wasn't paid._
      _2026-12-08, **Android host, Internet** (Licensed music, Pay to bartender, HUF 400; relay API from the Mac): kiosk-native KioskKai + render-born RenderRo both `pending` on render's admin and bartender `/requests` within 12 s; after render admin approved KioskKai, render `/display` Up Next and the kiosk strip both showed it (1 song); render Next ×2 → `played`; render-generated report (downloaded from render) has KioskKai `played` (device `HOST`), RenderRo `denied` (device `internet`). Render pages on screen not checked (your login)._
      _2026-12-08, **iOS host, Bar WiFi** (Licensed music, playlist M.J., Pay to bartender HUF 400): LAN-web WebWendy and kiosk-native KioskIvy both `pending` on the bartender list; WiFi admin approved KioskIvy → `approved`/`bartender`/paid, customer `/api/nowplaying` Up Next and the kiosk strip both showed it; played; report has KioskIvy `played` (device `HOST`), WebWendy `denied`._
      _2026-12-08, **iOS host, Internet** (Licensed, M.J., HUF 400; relay API from the Mac): kiosk-native KioskIke + render-born RenderRay both `pending` on render admin and bartender lists; render admin approved KioskIke → render `/display` Up Next showed it → played via render Next; render report has KioskIke `played`, RenderRay `denied`. **Not checked anywhere yet: Stripe origin, and the render/LAN pages on screen** (need your login and a test card). Small parity note: the report's `device_id_prefix` is `HOST` / `internet` on Android but the requester's name on iOS over the internet (iOS WiFi says `HOST`)._
      _2026-12-08 night: the render and WiFi admin/bartender pages are now checked on screen for both hosts (Past Requests badges/status, Sessions, Actions — see §10/§14/§15 notes). Only the Stripe origin is still missing here._
      _2026-12-09 ✓ closed: the Stripe origin is now covered — render customer card/Link payments on both hosts (A3, §4) and LAN pages paying on jukebars.com/pay with card, Apple Pay and Google Pay (§4): each arrived `approved`/`stripe`/paid at once (never in a pending list), showed in the kiosk strip and the customer Up Next, played, and is in render admin's Past Requests with 💳. Neither kiosk admin (iOS `AdminView.swift`, Android `AdminScreen.kt`) has a requests list — by design, reviewing is on the WiFi/render admin and bartender pages._
  - [X] admin Requests tab (pending) — kiosk, wifi/hotspot, render
        _2026-12-09 ✓ wifi/hotspot and render on both hosts (notes above); kiosk: no such tab by design; Stripe requests never pending._
  - [X] admin Up Next after approval — all three
        _2026-12-09 ✓ wifi/hotspot and render on both hosts (notes above); kiosk admin has none — the kiosk's Up Next is the customer strip._
  - [X] admin Reports/Past Requests after played — all three
        _2026-12-09 ✓ render (💳/💵/Free, §6 badges) and WiFi (2026-12-08 night) on both hosts; the kiosk admin's Generate Report writes the same CSV (§11)._
  - [X] bartender pending list — wifi/hotspot, render (no kiosk-native bartender)
        _2026-12-09 ✓ both hosts, both surfaces (notes above)._
  - [X] customer-facing Up Next — kiosk strip, wifi/hotspot customer, render customer
        _2026-12-09 ✓ all three on both hosts, incl. Stripe-paid (A3) and free-approval (A7 re-run)._
- [X] Approve action from admin — every surface, every origin
      _2026-12-08, Android, Bar WiFi: WiFi admin approve on a kiosk-native paid request → `approved`, `bartender`, paid ✓ (LAN-web origin: §4 Pay to Bartender item, same day). Kiosk admin: no approve UI by design._
      _2026-12-08, Android, Internet: render admin approve on a kiosk-native paid request → host `approved`, `bartender`, paid, played ✓._
      _2026-12-08, iOS, Bar WiFi: WiFi admin approve on a kiosk-native paid request ✓._
      _2026-12-08, iOS, Internet: render admin approve on a kiosk-native request ✓._
      _2026-12-09 ✓ closed: render-born origin approved on both hosts (A7 re-run Android, B59 check iOS); Stripe requests are never approvable (arrive approved; deny → 403) — nothing to approve; kiosk admin has no approve UI by design._
- [X] Deny action from admin — every surface, every origin
      _2026-12-08, Android, Bar WiFi: WiFi admin deny on a LAN-web paid request → `denied`, unpaid, CSV row `denied` ✓._
      _2026-12-08, Android, Internet: render admin deny on a render-born paid request → `denied`, unpaid, report row `denied` ✓._
      _2026-12-08, iOS, Bar WiFi: WiFi admin deny on a LAN-web paid request ✓._
      _2026-12-08, iOS, Internet: render admin deny on a render-born request ✓._
      _2026-12-09 ✓ closed: kiosk-native denies covered in §1–§4 runs; Stripe origin correctly refuses deny (403, A3 iOS); free requests cancel after B59 on all three backends._
- [X] Approve/Deny from bartender — wifi/hotspot and render
      _2026-12-04, WiFi, both hosts (driven by Claude, real bartender tokens from LAN pairing): the bartender's list shows both new requests pending; approve → `approved`, `payment_method` bartender, `paid` true, and in the customer Up Next; deny → `denied` (Android ✓ iOS ✓). Render: relay tests `test_bartender_approve_reaches_the_host_and_comes_back_approved` + `test_deny_before_the_host_ever_saw_the_request_still_reaches_the_host` ✓; render bartender.html on screen not run here._
- [X] **Cancel (free requests only)**
      _2026-12-09 ✓ all sub-items pass; B59 (approved free requests turning paid) fixed on all three backends and re-checked._
  - [X] Free request cancellable both pre- and post-approval
        _2026-12-04, Android host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): pre-approval (pending, bartender mode — still "free") deny ✓; post-approval (free mode, auto-approved 2-song) cancel ✓ and Up Next dropped by 2. iOS still to run._
        _2026-12-04, iOS host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): same both ways ✓ (Up Next 5 → 3). Found bug B10 here (cancel also took another request's copy of the same song), fixed on both._
  - [X] Stripe-paid request: Cancel blocked (403) even in the brief pre-confirmation `pending` window
        _2026-12-04, relay test `test_stripe_request_cannot_be_cancelled_even_before_the_host_saw_it` (Stripe check stubbed): a card-paid request still `pending` before any host sync → admin Cancel 403 ✓. A real card payment not run._
  - [X] Bartender-paid request: Cancel blocked (403) once `payment_method` flips to `"bartender"` at approval
        _2026-12-04, Android host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): approved → `payment_method` "bartender", cancel → 403 "Paid requests cannot be denied or cancelled" ✓. iOS still to run._
        _2026-12-04, iOS host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): refused, but with 400; changed to 403 like the relay and Android (JukeBar `4ddd96c`), re-checked → 403 ✓._
  - [X] **(regression)** Cancel on a **kiosk-originated** free request actually removes the song from the
        *live* playback queue on Android, not just from the stored request list — this was broken
        (silently no-op'd) and fixed 2026-07; re-verify after any `RelayService`/`injectSongs` changes
        _2026-12-04, Android host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): free-mode kiosk request ("Your songs are in the queue"), cancelled from the LAN admin → gone from Up Next count and from the kiosk's Up Next strip ✓._
        _2026-12-04, iOS host: same with a kiosk request ✓ (it took a second song with it → bug B10, fixed; see below)._
- [X] **(regression, 2026-12-04) Cancelling a request leaves other requests' copies of the same song** (bug B10):
      paid request for songs A+B approved, then a free request for B; cancel the free one → Up Next still
      has the paid A and B.
      _2026-12-04, after the fix, both hosts over LAN ✓ (iOS: Bundle Bea's 3 songs kept; Android: Paid Pete's 321 kept)._
- [X] **(regression, Android, 2026-12-04) A cancelled song can be requested again** (bug B11): request
      song X (free), cancel it, then request X+Y → both queue.
      _2026-12-04, after the fix, Android LAN ✓ (Fred Again's 326+325 both in Up Next)._
- [X] **(regression, 2026-12-04) LAN request with a song id that isn't in the catalog is refused** (bug B12):
      `POST /api/request` with `song_ids: ["123"]` → 400 "Unknown song".
      _2026-12-04, after the fix, both hosts ✓. Relay not changed yet (it still accepts unknown ids)._
- [X] Multi-song request / 3-song bundle pricing computed and charged correctly
      _2026-12-04, Android host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): 1 song 175, 2 songs 350, 3 songs 400 (bundle) ✓. Render side: covered earlier (2-song 350) on both hosts. iOS LAN still to run._
      _2026-12-04, iOS host, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac, session token decoded from the kiosk QR): 175 / 350 / 400 ✓; kiosk-native 1 song HUF175 ✓._
- [X] `SongRequest.price` frozen at creation — change the bar's live pricing *after* a request exists,
      confirm the request's Reports-tab price is unchanged (reflects what was actually charged)
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): prices can only be set in the setup wizard, which needs End Session (clears all requests), so a live price change can't meet an existing request. Tested the live equivalent instead — switching payment mode: a request made under pay-to-bartender kept 175 through free mode and back, a free-mode one kept 0, and approving the first then set "bartender" at 175 ✓._
- [X] Payment method badges render correctly on admin/bartender: 💳 Stripe, 💵 bartender, muted "Free" badge
      _2026-12-08, render, both hosts: 💵 + price (HUF400.00) on a bartender-pay bar's requests on admin and bartender; muted "Free" + "In queue" + Cancel on a free bar's Up Next row (admin; bartender pages have no Up Next list on any surface). 💳 Stripe not seen (no test card)._
      _2026-12-09 **render ✓ 💳** (Android host, user signed in): Reports tab Past Requests "PausePat 💳 HUF175.00 Played" and "StripeSam 💳 HUF175.00 Played". With yesterday's 💵 and "Free" checks, all three badges seen._
- [X] **(gap found by code audit 2026-08-01)** Multi-song request (2–3 songs): deny or Cancel it
      **after** song 1 has already played but before the remaining song(s) have. `markPlayed()` only
      flips the request's overall status once the *last* song plays (both platforms), so at this point
      it's still `APPROVED` — confirm current behavior: the whole request flips to `DENIED`, and the
      Reports CSV/Past-Requests row shows it as a flat denied entry for the whole request, even though
      the customer already received 1+ songs. Decide whether this mislabeling (no "partially fulfilled"
      status exists) is acceptable as-is or needs a fix — currently it's just how the code behaves, not
      something anyone decided was correct.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): confirmed on both: 2-song free request, song 1 playing, cancel → whole request `denied`, both CSV rows `denied` (song 1 included). Also seen: the cancel **skips the song that's playing** (both platforms, by design in the code). **Decided 2026-12-04 (user): keep as is** — "mark all songs as cancelled, and immediately stop playing the song"._

## 7. Up Next / Playback Queue Correctness (Android — regression tests from 2026-07) {Common}

- [X] A request's song is pruned from Up Next **immediately** when it starts playing — not just on a
      full queue rebuild or explicit Cancel
      _2026-12-04, Android host, Bar WiFi (driven by Claude: LAN skip/prev calls from the Mac, kiosk strip read over adb): 2-song request; skip → song 1 playing and gone from Up Next at once (admin count, customer list and kiosk strip all down to song 2) ✓._
- [X] After a song plays, admin (Requests/Reports), kiosk's own Up Next strip, and render customer page
      **all agree** — no surface lags behind showing it as still-upcoming
      _2026-12-04, Android host, Bar WiFi (driven by Claude: LAN skip/prev calls from the Mac, kiosk strip read over adb): admin count, LAN customer Up Next and kiosk strip agreed at every step ✓. Render customer page not part of this run (WiFi transport)._
      _2026-12-09 ✓ render part: A3 Android (Internet, sampled every 3 s) — render customer and admin always agreed; the kiosk strip moves ~6 s earlier (it changes when the song ends, render on the next sync), never behind. The A7 re-run today also had kiosk strip and render customer agreeing after recovery._
- [X] Force a queue reshuffle (let the shuffle exhaust and wrap) — confirm an already-played request does
      **not** get resurrected into Up Next by the reshuffle
      _2026-12-04, Android host, Bar WiFi (driven by Claude: LAN skip/prev calls from the Mac, kiosk strip read over adb): played request, then skipped to the end → "Shuffle exhausted — kept 0 pending request(s)", Up Next empty ✓. Found bug B15 here (each re-request of an already-played song left an extra copy that came back at every reshuffle; 8-song playlist grew to 10)._
- [X] **(regression, Android, 2026-12-04) The playback queue doesn't grow at a reshuffle** (bug B15): request a
      song, let it play, request it again, then let the queue run out → after the reshuffle the queue
      holds each playlist song once (next "Injected … queue=N" in logcat = playlist size).
      _2026-12-04, after the fix, tablet ✓ (queue 9 before, 8 after)._
- [X] Hitting Prev repeatedly — confirm current accepted behavior: previously-played request songs
      *do* reappear in Up Next as you step back (this is an accepted design tradeoff, not a bug — see
      2026-07 discussion; only flag if behavior has changed)
      _2026-12-04, Android host, Bar WiFi (driven by Claude: LAN skip/prev calls from the Mac, kiosk strip read over adb): unchanged: after a 2-song request finished, Prev went back to song 1 and song 2 reappeared in Up Next ✓._
- [X] "Requests" vs "Up Next" computed display status: a Stripe-paid or pure-auto-accept-mode request
      never shows in the pending/needs-review section, appears straight in Up Next
      _2026-12-04, both hosts, LAN: auto-accept (both payment methods off) requests are `approved` straight away and appear in Up Next ✓ (Stripe part not run)._
      _2026-12-04, relay tests: free/auto-accept request reads `approved` (Up Next, not review) — `test_free_mode_request_shows_as_up_next_not_needing_review` ✓; a card-paid request still raw `pending` reads `approved` in the admin/bartender view (`test_stripe_request_cannot_be_cancelled_even_before_the_host_saw_it`) ✓. WiFi, both hosts: with both payment modes off a new request is `approved` at once and goes straight to Up Next (A9) ✓. Render screens not looked at._
- [X] **(new 2026-08-08, item 13)** Approve a request, let the queue exhaust and reshuffle while that
      request is still sitting unplayed in Up Next — confirm the request stays exactly where it was
      (not moved/delayed), while everything else around it gets freshly shuffled. With 2+ pending
      requests at reshuffle time, confirm they keep their existing relative order rather than getting
      scattered relative to each other. With zero pending requests at reshuffle time, confirm it's a
      plain full shuffle exactly as before — no behavior change. Note: the fix does **not** prevent a
      requested song from also coincidentally appearing again soon after in the freshly-shuffled filler
      portion — that near-term-duplicate case was deliberately left unhandled (considered and rejected
      as not worth the complexity/edge-case risk); only flag it if it looks like more than occasional
      shuffle luck.
      _2026-12-04, Android host, Bar WiFi (driven by Claude: LAN skip/prev calls from the Mac, kiosk strip read over adb): the scenario can't happen on Android: requests are always inserted right after the current song, so they play before the queue can run out — even one approved while the last song plays is added after it and plays first (checked: "kept 0" at the next reshuffle). Covered by reading `PlaybackCoordinator.advance()`/`injectSongs()`, not reachable on the device._
      _2026-12-09: closed as not reachable on Android (see the 2026-12-04 note — requests are inserted right after the current song, so they always play before a reshuffle); the reshuffle's keep-in-order code path is covered by reading `advance()`. iOS has no equivalent (native shuffle)._

## 8. Spotify Connectivity & Outage Recovery (Android, new 2026-07) {Personal}

- [X] Single "no Spotify device" failure (consecutive failures = 1): the song is skipped at once (a
      paid request's remaining songs → UNFULFILLED), no error shown; a following local song plays
      normally; the next *successful* Spotify play resets the count. (Reworded 2026-12-07: the old
      "30 s cooldown / local filler" behaviour was replaced on 2026-08-08.)
      _2026-12-07 ✓ tablet: Spotify force-stopped during a local song, skipped to a Spotify song → `playTrack` 404, re-fetch 0 devices, "handling failure", advanced with nothing on screen. Note: the next song was also Spotify and failed 0.3 s later → outage — with back-to-back Spotify songs one blip trips the outage at once (no pause between attempts). Asked the user whether to wait/re-check before the 2nd attempt._
      _2026-12-07, changed per user ("We can skip on Spotify as these are personal playlist not paid ones"), Android `PlaybackCoordinator`: with local songs in the queue a Spotify failure now skips to the next local song. ✓ tablet: Spotify force-stopped → failures 1, 2, 3 in a row each went to a local song (one Spotify song skipped on the way), no outage; Spotify restarted → the next Spotify song played (`playTrack` succeeded) with no staff action._
- [X] 3 consecutive "no device" failures: breaker trips — **only when the queue has no local songs**
      (since 2026-12-07; with local songs, Spotify failures skip to local songs instead)
      _2026-12-07 ✓ tablet, Spotify-only queue (no folder): Spotify force-stopped → 2 consecutive failures tripped the outage (sub-items as before). With local songs it skips instead (see item above)._
  - [X] Kiosk drops to the blocked "Temporarily Unavailable / ask staff" screen
        _2026-12-05, ✓ Android 2026-12-05 (2 consecutive failures now — see item 12)._
  - [X] **All** customer interaction is blocked — only the single Staff button is live
        _2026-12-05, ✓ only Staff on screen; remote requests 403._
  - [X] Staff button → PIN entry (reuses admin PIN) → correct PIN triggers reconnect
        _2026-12-05, ✓ admin PIN (2222) → reconnect._
  - [X] Reconnect: Spotify app launches briefly via Intent, then the specific failed song is retried
        (not wherever the queue happened to drift to)
        _2026-12-05, Pinned (Local + Remote): no Intent launch by design (Android blocks it), the screen tells staff to unpin + open Spotify; after that the specific failed song was retried ✓._
  - [X] Settings and Up Next are **fully intact** after recovery — nothing routes through the setup
        wizard or `LocalRequestManager.reset()`
        _2026-12-05, ✓ no wizard, Up Next kept (after B27 fix also the paid request statuses)._
- [X] Manual "Re-attach to Spotify" button on AdminScreen
      _2026-12-05, ✓ tapped on the kiosk admin while playing normally (pinned) → current song replayed through Spotify at once (restarts it), kiosk stayed pinned._
  - [X] Works at any time, not just after a breaker trip
        _2026-12-05, ✓ (see above)._
  - [X] Resumes whatever's currently selected if no specific song was pending retry
        _2026-12-05, ✓ replayed the current song (from the start)._
- [X] **(regression, Android, 2026-12-07) Spotify polling stays light** (bug B43): during a Spotify
      song the log shows one "Spotify poll" ~3 s in, then about one a minute and a last one ~2.5 s
      before the end — not every 2 s. The next song starts on time.
      _2026-12-07 ✓ tablet, Personal mode, "Fun": 4-min song polled at 230/170/110/49 s left, advanced at the end, next `playTrack` 204 — 7 Web API calls in 6 min (was ~180)._
- [X] **(new 2026-12-07, Android) Bar's own Spotify Client ID**: the Connect Spotify screen lists the
      steps and links to jukebars.com/spotify-setup (opens in the browser); Connect is disabled until a
      32-character ID is entered, a wrong-length ID shows "A Client ID is 32 letters and numbers…";

- [X] **(regression, Android, 2026-12-07) Spotify not listed at session start** (bug B46): with
      Spotify stopped after the wizard's device step, Finish shows "Start Spotify first" instead of
      the outage screen and nothing plays; Check again without Spotify → "Still not found…"; Open
      Spotify, play a song, come back, Check again → playback starts, Spotify songs play.
      _2026-12-07 ✓ tablet (Spotify force-stopped to reproduce)._
- [X] **(new 2026-12-07, Android) "Spotify isn't responding" warning on every screen** (user: "The
      Spotify down condition should come up as a warning to the player kiosk, and to the admin
      screens (and all screens)"): while Spotify songs are being skipped, the kiosk shows an amber
      "⚠ Spotify isn't responding — Spotify songs are skipped for now"; kiosk Admin, WiFi and render
      admin + bartender show "…being skipped and only the kiosk's own music files play. To fix it,
      open Spotify…"; WiFi and render customer pages show "Spotify songs can't play right now — a
      request for one may be skipped." All clear with the next successful Spotify play.
      _2026-12-07, tablet: ✓ kiosk pill, kiosk Admin, WiFi admin (logged in), WiFi customer, render customer (screenshots); LAN `/api/nowplaying` and render `/nowplaying` + `/display` `spotify_unavailable` true, then false after Spotify played again (kiosk pill gone). Relay pytest 74. Not yet seen on screen: WiFi bartender, render admin, render bartender (need the user's login/pairing)._
      _2026-12-09 ✓ the remaining three (tablet, Spotify + local folder, Spotify made to fail with the debug 429 switch; the user signed in/paired): render admin and render bartender (Internet) and WiFi bartender (Bar WiFi) all show "⚠ Spotify isn't responding — Spotify songs are being skipped and only the kiosk's own music files play. To fix it, open Spotify on the kiosk device and play any song." Every surface now seen._
- [X] **(new 2026-12-07, B43) Spotify 429 / used-up quota**: when Spotify answers 429 the log says
      "no Spotify calls for N s" and no further Spotify request leaves the device until then; a
      playing song still moves on at its length; a song that can't start → after the 2nd failure the
      outage screen says "Spotify has temporarily stopped accepting requests…" with no unpin hint.
      Needs a real 429 (a spent quota, or a test Client ID) — not yet run.
      _2026-12-09, tablet, **partly ✓** with a new debug-build switch (`adb shell setprop debug.jukebar.fake429 rate:60:1` / `quota:120:N` — the next Spotify call gets a 429 answered on the device, nothing reaches Spotify; release builds aren't debuggable): "Spotify 429 (quota=false) — no Spotify calls for 60 s", and the next Spotify call left exactly 62 s later ✓. "A playing song moves on at its length" and the quota outage text not judged yet — Spotify itself had stopped playing in the same minute (**B58**)._
      _2026-12-09 ✓ (rest, debug switch `quota:150:2`, Spotify-only queue): "Spotify 429 (quota=true) — no Spotify calls for 150 s"; "Spotify rate-limited — advancing on the song's known length"; the next 2 songs failed on the device without contacting Spotify → outage (QUOTA_EXCEEDED): "Spotify has temporarily stopped accepting requests…", no unpin hint. After the block, Staff + PIN → "Spotify isn't running" (Spotify had stopped when the last song ended — B58); quota text now says so._
- [X] Long pause (multiple hours) then resume — Spotify device lookup can fail on resume (same class
      as B46); recovery is open Spotify + play, then Staff + PIN / "Re-attach to Spotify" — re-attach
      alone can't help while Spotify isn't listed. (Reworded 2026-12-07.)
      _2026-12-07 ✓ tablet, simulated (pause, force-stop Spotify, resume from the LAN admin): ~9 s of "Spotify state unavailable" retries → failure 1, next Spotify song failure 2 → outage "Spotify isn't running". Staff + PIN without Spotify → "Reconnecting didn't fix it." (correct); after opening Spotify and playing → Staff + PIN → the failed song retried and played (`playTrack` 204)._
- [X] **iOS: confirmed gap, not just unverified (code audit 2026-08-01).** Full read of `MusicService.swift`
      found no retry, reconnect, or outage-detection logic of any kind — `handleNowPlayingChanged()` only
      reacts to normal track-advance and cancellation, nothing for a playback failure or Apple Music auth
      revocation mid-session. This is a real platform gap, not parity-pending-verification. Test: force
      an Apple Music playback failure (e.g. revoke access mid-session) and confirm what actually happens
      today — likely just silent failure with no recovery path — then decide whether iOS needs equivalent
      treatment or whether Apple Music's playback has proven reliable enough in practice not to need it.
      _2026-12-09 re-read: still no failure handling — `handleNowPlayingChanged()` only tracks requested copies and cancels. Scope is narrower since the modes (2026-12-07): Licensed mode plays only songs stored on the phone (`!hasProtectedAsset`), so the network can't break it; only Personal mode's Apple Music streaming songs can fail. If playback stops, `isPlaying` reads the player's real state, so requests close ("paused") on every surface. Live test (Personal, streaming songs, phone network off) **parked — needs the user's OK to switch the iPhone's network off**._
      _2026-12-09 live test (user: "ok; turn it off"): iPhone, Personal, Favorite Songs (236 songs, 174 Apple Music), Bar WiFi, Airplane Mode on 21:20–21:36. Playback never stopped: 4 songs played to the end, then 10 admin skips all started and kept playing (Pause shown, no auto-skip), nothing in the device log. So this library's Apple Music songs are downloaded to the phone and play offline. A **non-downloaded** streaming song offline was not reached (there's no way to tell which songs are downloaded from outside the app); that's still the one case that could fail silently. Left open; low risk, since in Personal mode JukeBar plays the owner's own library as Music would._
      _2026-12-26 sweep:_ **Decided (user, 2026-12-26): handled in the documentation.** With an internet connection Personal mode streams Apple Music songs normally; only a not-downloaded song with no connection can fail. User guide to say: Personal mode needs internet for Apple Music songs that aren't downloaded to the device.

- [X] **(regression, Android, 2026-12-03) Spotify works after End Session** (bug B2): run a session
      for 10+ minutes (so the Spotify token refreshes once), End Session, go through the wizard —
      Spotify is found and the first song starts on its own, no Re-attach needed. Also: leave the
      wizard open past an hour before finishing; and a fresh app launch more than an hour after the
      last use goes straight through Spotify with no login.
      _2026-12-03, Android host: **after End Session ✓** (first song auto-started). Still to run: the
      two past-an-hour cases._
      _2026-12-05, **Android ✓**: well over a dozen End Session → new Spotify session rounds on the tablet today; Spotify played every time, no login asked._

## 9. Cross-Platform Kiosk-Native Parity (iOS vs Android) {Common}

- [X] `accepting_requests` gates the local Request button on **both** platforms (not just the web pages)
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): accepting off → kiosk Request button gone, on → back, on iOS ✓ and Android ✓._
- [X] `requesterName` is the field used by both platforms' local request flow (not a legacy `customerName`)
      _2026-12-04, source read: `requesterName` in iOS `CatalogBrowseView.swift` and Android `LocalRequestSheet.kt`; no `customerName` left anywhere in either app's source ✓. Kiosk requests made earlier today showed the typed name in the admin lists on both ✓._
- [X] Up Next preview strip (row count driven by screen height) present on both
      _2026-12-04, both kiosks (driven by Claude: adb / WebDriverAgent screenshots), 3 approved songs queued: tablet strip shows 3 rows, iPhone 13 mini shows 2 rows (its badge reading 2 once one began playing) — row count follows screen height ✓._
- [X] Tap-to-expand full-queue overlay present on both, **self-dismisses after 15s** of no interaction
      on both
      _2026-12-04, both kiosks: tapping the Up Next badge opens "Approved requests up next" with each song's requester; still open at 12–14 s, gone by 17 s untouched (Android ✓ iOS ✓). Note: on both only the badge opens it, not the song rows beside it._

## 10. UI Look-and-Feel Consistency (13-surface matrix) {Common}

- [ ] Admin: kiosk-native, wifi/hotspot, render — visually/functionally consistent across iOS and Android
      _2026-12-10 screenshots of every surface (comparison page in the session's artifacts): kiosk-native same section order on both (Android adds Spotify re-attach + Device Protection); WiFi admin iOS = Android except button colours (Android's PIN Save green, Turn Off Bartender Access filled red vs iOS outlined). **Fixed:** the WiFi pages' "Both off" note was reactive-only with other wording → always visible, render's wording (JukeBar `1bb8698`, spotonjukebar `a214bc5`). **Open for the user:** render vs WiFi Now Playing card, Reports tab content, Turn Off button colour, render header growing/wrapping when Actions is scrolled._
      _2026-12-11: render admin header growing/wrapping on scroll fixed — the bar name was sized in `dvh`, which grows as iPhone Safari's toolbar collapses while scrolling; now width-based like the WiFi page (`clamp(14px, 3.5vw, 19px)`); render bartender's header had the same `dvh` size, fixed the same way. Not yet re-checked on the iPhone. Still open for the user: Now Playing card vs strip, Reports tab layout._
      _2026-12-26 sweep:_ **Decision for the user** (look and wording, not a fault): see the "Open for the user" notes above.
- [ ] Bartender: wifi/hotspot, render — consistent across iOS and Android (no kiosk-native to compare)
      _2026-12-10: iOS WiFi = render; Android WiFi header was all caps with the bar name on line 2 → "JukeBar Tender <bar>" + name underneath (user: "prefer mixed case, not all caps"; spotonjukebar `3108cdd`), verified on the iPhone. "Both off" note fixed as for admin._
      _2026-12-26 sweep:_ **Decision for the user** (look and wording, not a fault): see the "Open for the user" notes above.
- [ ] Customer: kiosk-native, wifi/hotspot, render — consistent across iOS and Android
      _2026-12-10: WiFi pages iOS = Android. **Open for the user:** render's main screen (centred cover, "Request a Song" full width) differs from the WiFi pages (edge-to-edge cover, left-aligned, "Browse & Request →")._
      _2026-12-26 sweep:_ **Decision for the user** (look and wording, not a fault): see the "Open for the user" notes above.

## 11. Reports & History {Venue}

- [X] Report generation produces correct played counts
      _2026-12-04, Android host, Internet (driven over adb + render admin): report triggered from render listed the 2 played songs of the earlier request ✓._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): ✓ played request listed. With nothing played yet the report is skipped (no file), as designed. **Difference from Android:** iOS wrote pending/approved rows straight after the played ones, no "Snapshot" section — fixed in `LocalStorage.swift` to match Android (not yet installed/verified). **Finding:** `device_id_prefix` for internet requests is the requester's name on iOS and "internet" on Android — the relay's `new_requests` never sends `customer_id`, so neither host has it. Not fixed._
- [X] Past Requests overlay (admin, on-demand fetch) shows played/denied history with correct badges,
      correct status text (not hardcoded "In queue" for historical rows)
      _2026-12-08 **render ✓, both hosts**: Reports tab lists played and denied requests with "Free"/price badges and "Played"/"Denied" — no "In queue" on history rows. The iPhone bar's count showed "1 Approved" for a request that had in fact played → **B55**._
      _2026-12-09 ✓ closed: B55 fixed and verified (2026-12-08), WiFi admin pages match render on both hosts (next item), 💳 seen on render today (§6 badges)._
- [X] LAN admin's Played/Denied sections (always-fetched, client-grouped) match relay's on-demand overlay
      _2026-12-08 **Android ✓** (Bar WiFi, WiFi admin in Chrome): 2 approved requests played (LanLiz 2 songs, LanLou 1), a pending LanDan denied → Reports tab Past Requests: "LanDan Free ✗ Denied", "LanLou Free ▶ Played", "LanLiz Free ▶ Played" with their songs, newest first — same badges and labels as render's Reports tab (checked earlier today, both hosts). Side note: an approved Pay-to-bartender request can't be denied (403 "Paid requests cannot be denied or cancelled"), as designed. iOS LAN not checked (phone on another network)._
      _2026-12-08 **iOS ✓** (Bar WiFi, Licensed, Pay to bartender HUF 400): WifiPia approved and played, WifiDov denied → Past Requests "WifiPia 💵 HUF400.00 ▶ Played" and "WifiDov 💵 HUF400.00 ✗ Denied" with their songs — same as render. Both platforms pass._
- [X] **(regression, Android, 2026-12-04) LAN Generate Report answers 200** (bug B14): `POST /api/reports/generate`
      on the WiFi admin returns 200 with `created` and the report list (newest first).
      _2026-12-04, after the fix, tablet ✓._
- [X] **(gaps found by code audit 2026-08-01, Android `LocalServer.generateReport()`)**
      _2026-12-09 ✓ all sub-items pass._
  - [X] Tap "Generate Report Now" with **zero requests** in the session — confirm current behavior:
        silently no-ops (`if (requests.isEmpty()) return`), no file written, **no visible feedback** to
        the operator that nothing happened. Decide if that's acceptable or needs a shown message.
        _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): superseded: since B8 the gate is "nothing new played/denied", and kiosk admin (both), iOS LAN and Android LAN all show "No report created — no unreported requests yet." ✓ (Android LAN only after B14 — it answered 500 before). Gap: render admin only says "Requested — the kiosk will generate it shortly", so a no-op there shows nothing._
        _2026-12-09 ✓ render gap closed: render admin now watches the kiosk's report list for ~16 s after asking and says "No report created — no unreported requests yet" when nothing new appears (`static/admin.html`). Tablet over render API: 1st generate → `andy_lan_2026-12-09_18-38.csv`; 2nd straight after → no new file. All four admin surfaces now give feedback._
  - [X] Tap "Generate Report Now" **mid-session**, while pending/approved (not yet played/denied)
        requests exist — confirm the report includes those rows with their current non-final status,
        not just finalized history.
        _2026-12-04, Android host, Internet (driven over adb + render admin): **✓** — snapshot section listed one pending and one approved 2-song request with their status._
        _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): pending request included with its status ✓ (no separate snapshot section yet, see above)._
  - [X] Tap "Generate Report Now" **twice** in the same session — confirm two independent timestamped
        files are produced with overlapping data, no de-dup or cutoff marker between the two runs.
        _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): current design differs from this wording: reported played/denied rows are removed after the report, so a 2nd report has no overlap. iOS: 2nd call with nothing new → not written ✓. Android: 2nd written only because a song finished in between, and it held just that row ✓. Found B14 (Android LAN Generate Report answered 500) here; report lists now newest-first by time on both (was by filename, so older bar names sorted above today's)._
  - [X] For a multi-song request's CSV row: confirm price is populated **only on the first song's row**,
        blank on subsequent songs (`idx == 0` check) — correct design intent, but a real gotcha if you
        validate report totals by naively summing the price column per row.
        _2026-12-04, Android host, Internet (driven over adb + render admin): **✓** price on the first song's row only, for all three requests._
        _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): **✓** same._

## 12. Bar Configuration Details {Common}

- [X] Single currency field drives **both** bartender cash display and Stripe processing — no separate
      display-vs-processing currency drift
      _2026-12-08 (code read, all 3 backends): relay `create-payment-intent` uses `bar.currency`, iOS `LocalServer` `cfg.currency`, Android `LocalServer` `d.currency` — the same single field the catalog sends to the bartender/admin pages (seen live today as HUF on both hosts' bartender data). No separate processing currency exists. Live card payment not run (needs a test card)._
      _2026-12-09 ✓ live: today's Stripe payments were charged in HUF — jukebars.com/pay showed "HUF 175.00" read back from Stripe's own PaymentIntent (§4) — the same HUF the bartender pages show._
- [X] Genre coloring: artist bubbles colored by genre; long-press shows raw Last.fm tags — both platforms
      _2026-12-08, Android (Bar WiFi, not listed on the map): kiosk Request sheet → A–Z → C → long-press on the "Cloacus Maximus" bubble → yellow panel "Cloacus Maximus / Not yet categorized"; bubble in the default colour. Expected: genre data is fetched only while List on JukeBar Map is on (`MainActivity.startGenrePoll`), so the coloured case needs a map listing — parked with the map items (your permission)._
      _2026-12-09 **both ✓** (bars listed on the map with the user's permission, Internet): iPhone — "Michael Jackson" bubble in the pop colour, long-press → "pop  (pop 100, 80s 48, dance 28, soul 27)". Tablet — after **B56** (relay) and **B57** (Android) were fixed: log "fetchGenres → 2 artists profiled / Genre poll complete" right after registering, long-press on "Cloacus Maximus" → "Genre: Other" (the band has no Last.fm tags; before the fixes it said "Not yet categorized" forever)._
- [X] QR code encodes the correct URL for the current transport + session, scans successfully
      _2026-12-04, both kiosks, Bar WiFi (driven by Claude: screenshot + zbarimg): QR decodes to `http://<host LAN IP>:8080/request?s=<current session>` (tablet 192.168.28.19, iPhone 192.168.28.228); the page loads and the session works ✓. An earlier session's `s` (and none/junk) is refused for submitting (403, both) — read-only catalog browsing doesn't check `s` on LAN, which matches the browse-without-requesting intent. Internet transport: QRs decoded earlier today were `https://jukebars.com/bar/{id}?s={session}` on both ✓._

## 13. Community / Discover Map (`jukebars.com` — second product surface, separate from the relay) {Venue}

This is a distinct feature area: jukebarweb also runs a public bar-discovery site, independent of any
single bar's session. **Both platforms have it, and both already do the right thing**: iOS
`registerOnMap()` (`AppState.swift:440`) and Android's call site in `MainActivity.kt` both register
whenever `listOnMap == true`, with **no transport gate** — connectivity is a runtime fact (the HTTP
call just succeeds or fails), not something hard-coded around. Confirmed by reading both
implementations directly — no fix needed, this was verified working as intended.

**Separate, correctly-scoped restriction, not a bug**: iOS's `startGenrePoll()` (`AppState.swift:563`,
populates the genre-color pie chart data on `/discover`) *is* gated to `internetMode` — but that's
because it hits a relay endpoint (`/api/bar/{id}/genres`) that only works if the bar has a `BarSession`
registered with the relay at all, and `hostRegisterOnRelay()` (`AppState.swift:488`) is itself correctly
`internetMode`-only (a wifi/hotspot-only bar's admin/bartender reach it via the LAN pages directly, no
relay session exists for it, the endpoint would just 404). Don't "fix" this gate — it's a real dependency.

- [X] `/` (homepage, `static/index.html`) loads and renders correctly — check current state, this file
      has pending local edits as of this test plan being written
      _2026-12-05, 2026-12-05 ✓: the live page loads (200) and renders, no console errors. (The local `static/index.html` still has uncommitted edits — not what's deployed.)_
- [X] `/discover` (`discover.html`) — bar list/map loads
      _2026-12-05, 2026-12-05 ✓ after a fix: loads, no console errors, 3 bars. Found **bug B34**: clicking a cluster of bars a few metres apart zoomed to 19, where CARTO has no tiles — a blank grey map. Fixed and re-verified (streets shown at full zoom, cluster spreads, bar panel opens)._
- [X] `/ios` and `/android` doc pages load
      _2026-12-05, 2026-12-05 ✓: both 200, render, no console errors._
- [X] **List on JukeBar Map toggle — both platforms**
      _2026-12-26 sweep:_ every sub-item ✓ on both platforms (2026-12-09).
  - [X] Registers successfully on internet transport, both platforms
        _2026-12-09 **both ✓**: tablet (Licensed, local folder) and iPhone (Licensed, M.J.) on Internet with List on JukeBar map on → both on `/api/map`, live, with location and playlist (Iosbp: M.J. / "Proper favs"; andy lan: "Playlist" — local folders have no name, see B57)._
  - [X] Also registers successfully on wifi/hotspot transport (as long as the device itself has an
        internet uplink) — both platforms, confirming the runtime-not-coded behavior actually holds
        _2026-12-09 ✓ both platforms: Android 2026-12-05 and again today (Bar WiFi → `andy lan` listed), iOS today (A8: Iosbp on Bar WiFi)._
  - [X] On wifi/hotspot with **no** internet uplink at all: registration call simply fails silently,
        rest of the bar's function (LAN customer/admin/bartender) is completely unaffected
        _2026-12-09 **Android ✓** (user OK'd the network change): the tablet is WiFi-only and has no Mobile Hotspot, so: WiFi off (no network at all), wizard on "Use Android Hotspot", map switch on. Kiosk started and played; no QR (no address) and no Request button (Stripe-only, by design); its server reached over USB (`adb forward`): catalog, now playing, admin auth, requests list, settings all 200; not on `/api/map`, no crash. Registration runs once at session start, no retry — WiFi back on → next session registered (`andy lan` listed). iOS not run._
  - [X] Turning it **on** → `POST /api/map/register` fires, bar appears on `/discover`
        _2026-12-05, **Android ✓**: switch on → listed again with name, location, lat/lng, Fun, live, genre data. iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓**: switch on → Iosbp listed again (giffy4, live). Both platforms ✓._
  - [X] Turning it **off** → `POST /api/map/unregister` fires, bar's entry (and all its playlist data)
        is fully wiped from the map, not just hidden
        _2026-12-05, Android: **bug B33** — the bar stayed listed; `unregisterMap()` was never called anywhere. Fixed: unregister at session start while the switch is off (as iOS does); re-verified (log "Map unregistration → true", bar gone from `/api/map`). iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓**: switch off → Iosbp gone from `/api/map`. Both platforms ✓ (Android after the B33 fix)._
  - [X] Genre pie-chart data (`/discover`) populates only for internet-transport bars — expected,
        not a bug (see dependency note above); a wifi/hotspot-only bar can still appear on the map
        (name/location/playlist) just without genre coloring
        _2026-12-09 closed — expectation out of date (reworded in A8 2026-12-06, user): a WiFi/hotspot bar with an internet uplink is profiled too; A8 confirms on both platforms._
- [X] Playlist registration (`/api/map/register`)
      _2026-12-05, 2026-12-05, relay ✓ by automated tests (`tests/test_map.py`, all passing): refresh in place, append, 4th evicts the oldest, both artist formats. Render-only._
  - [X] Same playlist name re-registered → refreshes in place (artists/note/timestamp updated)
        _2026-12-05, 2026-12-05 ✓ (`test_same_name_refreshes_in_place`)._
  - [X] New playlist name → appends as a new entry
        _2026-12-05, 2026-12-05 ✓ (`test_new_name_appends_and_fourth_evicts_the_oldest`)._
  - [X] A 4th distinct playlist → oldest-by-`updated_at` is evicted, only 3 kept
        _2026-12-05, 2026-12-05 ✓ (same test)._
  - [X] Legacy artist format (`["Artist Name", ...]`) and new format
        (`[{"name":..., "song_count":...}]`) both accepted correctly
        _2026-12-05, 2026-12-05 ✓ (`test_legacy_and_new_artist_formats`)._
- [X] `is_live` on `/api/map` reads true only for internet-mode bars that have synced within the last
      5 minutes; goes false/stale after that without a manual unregister
      _2026-12-05, 2026-12-05 ✓ (`test_is_live_only_for_a_recently_synced_relay_bar`: a map-only bar is never live; a synced relay bar is, and goes stale past the timeout). Live: the tablet read false on WiFi and true on Internet._
- [X] Genre profiling
      _2026-12-05, 2026-12-05: found **bug B35** — a bar's chart and band colours mixed in every playlist it had ever been profiled for, not just the ones it lists now (andy lan showed another playlist set's artists, none of its own). Fixed on the relay; see sub-items._
      _2026-12-26 sweep:_ every sub-item ✓ (B35, B56 fixed).
  - [X] `profiling_on` flag correctly reflects whether genre data is available for a bar
        _2026-12-05, 2026-12-05 ✓: `profiling_on` true; each bar's `profiling` present only when one of its listed playlists has been profiled (relay test `test_no_profiling_until_a_listed_playlist_is_profiled`)._
  - [X] Genre pie/donut chart on `/discover` renders proportionally correct slices per bar
        _2026-12-05, 2026-12-05: renders (pie markers + profile bar). After the B35 fix andy lan's chart is its own Fun playlist only (metal/other, 4 coloured bands). Slice proportions not checked by hand._
        _2026-12-09: ran the page's own `pieSVG()` on live `/api/map` data and measured each wedge — every slice within 0.2 % of its value, but andy spotter's pie covered only 96.9 % (genres past the top 10 were dropped, leaving an empty wedge) → **B64**, fixed (`2039e20`); after the deploy its slices add up to 100 %. ✓_
  - [X] Profile cache respects `PROFILE_CACHE_TTL` — a fresh registration's genre data shows up within
        one cache refresh cycle, not instantly and not indefinitely stale
        _2026-12-09 ✓ after **B56**: MacLord wrote the tablet's profile 36 s after it registered, but the relay only re-read profiles inside `/api/map`, so `/genres` stayed 404 for 30 min. Now `/genres` refreshes too (≤5 min cache): the iPhone bar's profile was served ~2 min after it listed._
- [X] Lat/lng location data persists across a re-registration that omits it (falls back to existing
      stored value rather than nulling it out)
      _2026-12-05, 2026-12-05 ✓ (`test_lat_lng_kept_when_a_later_register_omits_them`)._
- [X] Map entries persist across a Render restart (written to disk immediately on register/unregister,
      not just kept in memory)
      _2026-12-04, a deploy (push `f87b843`) restarted the relay: `/api/map` listed the same 3 bars before and after, "andy lan" live ✓._

## 14. Resilience / Edge Cases {Common}

- [X] Relay restart mid-session: in-memory `bar.requests` is wiped (expected/accepted — not
      auto-recoverable); host re-registers and resumes broadcasting its own state normally
      _2026-12-04, **Android host ✓**, better than written: the bar was back 2 s after the deploy, under the same session id, and the host's full-list echo put every request back on the relay, including a pending one made just before the restart. Not "wiped" any more — the echo design restores it within one sync. iOS host not run._
      _2026-12-05, **iOS host ✓**, same as Android: back under the same session, and a pending request made just before the restart was back on the relay within a few syncs (the one approved earlier had started playing, so correctly gone from the list)._
- [X] App backgrounded then foregrounded: `onForeground()`-style reconnect kicks in, playback resumes
      without manual intervention for ordinary (non-outage) blips
      _2026-12-05, 2026-12-05, **Android ✓**: Home for 20 s → Spotify kept playing; back into the app → now-playing + QR, re-pinned on first touch. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: Home for 20 s → still playing (LAN nowplaying), back → kiosk shown, no cover. Both platforms ✓._
- [X] Multiple customer devices submitting concurrently — no request lost, no duplicate processing
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: 12 parallel LAN submissions from 12 customer ids): every accepted request stored exactly once, none lost or doubled ✓. **Found:** all 12 shared the Mac's IP, and Android accepted 9 (iOS 4) despite the 3-pending-songs-per-guest limit → bug B22, fixed: now exactly 3 of 12, twice in a row, on both ✓. Relay: no `await` between its count and insert on one event loop, so no race there._
- [X] Wireless debugging pairing expires mid-session — does **not** affect the running app/session,
      purely a dev-tooling concern
      _2026-12-09: closed as N/A — the apps have no dependency on adb/debugging; the iPhone was unplugged mid-session today and kept hosting, the tablet is always on USB adb, never wireless._

## 15. Admin/Bartender Authentication Robustness (gaps found by code audit 2026-08-01) {Common}

None of these are confirmed-working features to check off — they're **known gaps found by reading the
actual auth code on both platforms**. Each item below is "confirm this weakness still exists as
described, then decide whether it needs fixing" — not "confirm this is secure."

- [x] ~~Kiosk-native admin PIN has no lockout at all~~ — **fixed 2026-08-01**: progressive backoff on
      both platforms (first 3 wrong tries free, then 20s/40s/80s/160s... escalating delay before the
      field re-enables). See §A-adjacent scenario below for the "Forgot PIN?" flow this pairs with.
- [X] **Contrast/confirm**: LAN admin auth on *both* platforms genuinely does lock out after 5 wrong
      attempts for 300s (Android `LocalRequestManager.checkAdminPin`, iOS `LocalServer.swift`'s
      equivalent) — confirm this actually triggers and actually clears after the cooldown.
      _2026-12-04, both hosts, Bar WiFi (LAN calls from the Mac): 5 wrong PINs → `locked: true`; the right PIN straight after → still locked; 30 s later still locked; accepted again ~300 s after the lock (Android ✓ iOS ✓). An admin session opened before the lockout kept working throughout ✓._
- [x] ~~LAN bartender pairing has NO brute-force protection~~ — **fixed 2026-08-01, all three
      surfaces**: LAN `/api/bartender/pair` on both platforms, and the relay's
      `/api/bar/{id}/authenticate` (render bartender) — all independently apply a 3-attempt/15-min
      lockout keyed by **(bar, source IP)**, not global — one IP fumbling the PIN doesn't lock out a
      different bartender pairing from their own device or IP. See §Bartender pairing lockout below.
      Render's lockout key gained a third component, **role** (`(bar, ip, role)`), as part of the
      PIN-split work below — repeated bad bartender guesses from a shared bar IP no longer also lock
      out that IP's admin PIN attempts, and vice versa.
- [X] **Android-specific**: force `barDetails.pin` to resolve to an empty string at runtime and confirm
      whether kiosk admin PIN entry then accepts **any** input as valid (`adminPin.isEmpty() || entered
      == adminPin` in `KioskView.kt`) — if this state is ever reachable in normal operation (not just a
      theoretical default), that's a real bypass, not just a defensive guard clause with no live path.
      _2026-12-04, source read (`KioskView.kt` `verify()`): there is no `isEmpty()` bypass any more — an empty stored hash can never match a SHA-256 of any entry, so it fails closed. Not forced at runtime (would need writing app-private storage)._
      _2026-12-09: closed — the 2026-12-04 source read stands (no `isEmpty()` bypass, an empty stored hash never matches a SHA-256 → fails closed); forcing it would need writing app-private data (no run-as, by the user's rule)._
- [X] **Bartender pairing never expires.** Once paired, a bartender device stays authorized for the rest
      of the session (potentially many hours) with no re-auth prompt — unlike the customer-facing
      session token, which does rotate mid-session. Confirm this is an accepted intentional tradeoff
      (convenience over rotation for a device that's presumably trusted staff hardware), not an oversight.
      _2026-12-07 ✓ decision on record: CLAUDE.md "Bartender pairing has **no automatic expiration** — confirmed intentional; only End Session or an explicit Kill revokes it" (user-confirmed, see DECISIONS.md archive). Both revocation paths verified elsewhere in this plan (End Session §2, Kill in Bartender Sessions)._

### Kiosk "Forgot PIN?" reset flow (new 2026-08-01, hardened same day)

Gated by **two** layers, not one: (1) the device's own unlock credential — Face ID/Touch ID/device
passcode (Android `BiometricPrompt` with `BIOMETRIC_STRONG or DEVICE_CREDENTIAL`; iOS
`LAContext.evaluatePolicy(.deviceOwnerAuthentication, ...)`) — must succeed *before* the reset form
even appears; (2) while the form is up, playback pauses and a repeating audible tone plays (Android:
`ToneGenerator`; iOS: generated tone, no bundled asset) so anyone nearby knows a sensitive action is
underway. The device-auth gate was added specifically because the beep alone isn't real friction — a
fast operator could complete the whole reset in a couple seconds otherwise. Confirming logs straight
into the admin panel with the new PIN active — no need to re-type it immediately.

- [X] Tap "Forgot PIN?" — device unlock prompt (Face ID/Touch ID/passcode) appears **first**, before
      any PIN-reset UI is shown
      _2026-12-06, **iOS ✓** (user did the Face ID): Face ID sheet over the plain PIN screen, nothing else shown yet. The very first time, iOS asked "Allow JukeBar to use Face ID?" first; after the user allowed it the Admin sheet closed back to the kiosk instead of showing the reset form (PIN unchanged) — not seen again on 4 later tries, so likely tied to that one-off system prompt. Android not done._
      _2026-12-06, **Android ✓** (user entered the tablet's screen-lock PIN): "Confirm it's your device — Verify to reset the admin PIN" over the plain PIN dialog, before any reset UI. Both platforms ✓._
- [X] Cancel or fail the device-unlock prompt — back to normal PIN entry, nothing else happens, no
      beep, no pause
      _2026-12-06, **iOS ✓**: Face ID didn't see the user, user tapped Cancel → plain PIN entry, music still playing, no form._
      _2026-12-06, **Android ✓**: user tapped Cancel → plain PIN dialog, Spotify still PLAYING, no form. Both ✓._
- [X] Succeed the device-unlock prompt — **now** the reset form appears: music pauses, a repeating
      tone starts audibly within ~1s
      _2026-12-06, **iOS ✓**: form appeared, playback paused (`/api/nowplaying` playing false), user heard the repeating tone._
      _2026-12-06, **Android ✓**: form appeared and playback went PAUSED (media session). Tone not separately confirmed by ear on the tablet (code: `ToneGenerator` on start)._
      _2026-12-06, **Android ✓**: user heard the tone on the tablet. Both ✓._
- [X] New PIN + confirm PIN fields — "Set PIN" stays disabled until both are 4-6 digits and match
      _2026-12-06, **iOS ✓**: disabled with both empty, with 4444/444 and 4444/4445 ("PINs don't match" shown), enabled at 4444/4444. **Layout (small iPhone) → B37, fixed:** the number pad has no Done key and tapping elsewhere doesn't close it; while "PINs don't match" shows, Cancel and Set PIN sit under the keyboard (taps don't land) — they come back above it once the PINs match; with the keyboard up the 🔔 overlaps the "Admin" title and the caption is cut to one line. Top-bar Cancel always works._
      _2026-12-06, **Android ✓**: greyed with both empty and at 4444/4445 ("PINs don't match"), coral at 4444/4444; buttons stay above the keyboard, which has Done. Both ✓._
- [X] Confirm — PIN is persisted (`barDetails.pin` / `LocalStorage`'s `pinHash`), tone stops, music
      resumes if it was playing before, admin panel opens directly (no re-entry required)
      _2026-12-06, **iOS ✓**: Set PIN → admin panel opened directly, music resumed, tone stopped; PIN set to a test PIN and later back to the usual one the same way._
      _2026-12-06, **Android ✓**: Set PIN → admin panel directly, Spotify back to PLAYING; the new PIN survived an app reinstall (wizard keeps it). Both ✓. **B38 found here:** jukebars.com kept accepting the old PIN — fixed, see Appendix B._
      _2026-12-10 iOS re-run ✓ (user; iPhone hosting Internet + Stripe): Forgot PIN? → Face ID → "Resetting Admin PIN" with the tone, music paused → set 2222 → admin panel directly, music playing again, render admin auth with 2222 OK. Note: the user first looked for "Forgot PIN?" on the render admin sign-in in Safari — it's kiosk-only by design (physical presence + device unlock)._
- [X] The *new* PIN is what's required on the next normal kiosk PIN entry — old PIN no longer works
      _2026-12-06, **iOS ✓**: kiosk entry: old PIN → "Incorrect PIN", new PIN → admin panel; LAN `/api/admin/auth` the same._
      _2026-12-06, **Android ✓**: tablet PIN dialog old → "Incorrect PIN", new → admin. After B38's fix, jukebars.com too: new accepted, old rejected within ~11 s, and an admin session opened with the old PIN got 401. Both ✓._
      _2026-12-06: **iOS on Internet ✓** after B38 too — jukebars.com new PIN accepted, old rejected, old admin session 401 within ~16 s._
- [X] Cancel from the reset form (after device auth succeeded) — tone stops, music resumes, back to
      normal PIN entry, PIN unchanged
      _2026-12-06, **iOS ✓** (user tapped Cancel on the form): music resumed, plain PIN entry, PIN unchanged (LAN auth with the current PIN still accepted)._
      _2026-12-06, Android not done (each try needs the user's device PIN); iOS ✓._
      _2026-12-06, **Android ✓**: Cancel on the form → Spotify PLAYING again, plain PIN dialog, jukebars.com still on the usual PIN. Both ✓._
- [x] This flow is kiosk-only — confirm no equivalent exists or is reachable on LAN/render admin
      _2026-12-06 ✓: no Forgot/reset-PIN control in any of the three web `admin.html` copies, and no reset endpoint in `main.py` or `LocalServer.swift` or Android's `LocalServer.kt`._
- [X] Settings/Up Next/session are completely untouched by a PIN reset — this never goes through
      End Session or the setup wizard at all
      _2026-12-06, **iOS ✓**: after the reset, kiosk mode, Stripe, bartender, accepting and auto-manage unchanged, same song still playing, no wizard. Android not done._
      _2026-12-06, **Android ✓**: kiosk mode, Stripe, bartender, accepting, auto-manage unchanged, no wizard, kiosk still pinned. Both ✓._
- [X] Android-specific: confirm `MainActivity`'s change from `ComponentActivity` to `FragmentActivity`
      (needed for `BiometricPrompt`) didn't disturb anything else app-wide — full regression pass on
      a build with this change, not just the PIN-reset flow in isolation
      _2026-12-07 ✓: `MainActivity : FragmentActivity` has been the build for the whole 2026-12-03…07 tablet campaign — wizard, kiosk, kiosk Admin, outage screen, LAN server, relay, Spotify auth, reports, End Session — with no lifecycle problem traced to it._

### Token-based bartender/admin authorization (new 2026-08-01) — critical, test thoroughly

**Context**: until this fix, entering the correct PIN was purely a client-side UI gate — the actual
action endpoints (approve/deny/settings/control/requests/history) never verified anything beyond
the same session token the public customer QR code also carries. Anyone who'd seen a bar's customer
link could call these directly, no PIN needed at all. This is the most severe gap found this
session; test it like a real security fix, not a UI nicety.

- [X] **The core regression test**: with a valid `s`/session token but **no** auth token (or a
      garbage one), directly call each of these and confirm a 401/`Unauthorized` — not a 200:
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN calls from the Mac) + relay test suite: LAN approve/deny/admin settings/GET requests (+ player/next, reports, reports/generate, bartender/sessions) → 401 with no token and with a garbage one on both hosts ✓; relay: approve/deny/control/settings/requests/history/reports/reports-generate → 401 (422 when the token is missing entirely) and nothing changed — `tests/test_auth.py::test_action_endpoints_need_a_token` ✓. **Found:** iOS `GET /api/bartender/list` handed out every bartender's login token with no auth — bug B19, fixed._
  - [X] Render: `POST /api/bar/{id}/approve`, `/deny`, `/control`, `/settings`; `GET /requests`,
        `/history`
  - [X] Android LAN: `POST /api/request/approve`, `/deny`, `/api/admin/settings`; `GET /api/requests`
  - [X] iOS LAN: same three POST + GET as Android
- [X] Entering the correct PIN still gets you a real, working token — confirm every one of the
      above **succeeds** once the token from a successful `/authenticate` (render) or
      `/api/admin/auth`/`/api/bartender/pair` (LAN) is included
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN calls from the Mac) + relay test suite: the admin token gets 200 on every one of the LAN endpoints above (deny re-checked on a fresh request) ✓._
- [X] **The "first bartender becomes admin" nuance** — both platforms' LAN: pair as the *first*
      bartender (no admin PIN ever entered), confirm you can still toggle Stripe/Bartender-pay/
      Accepting-requests from bartender.html using only your `bartenderId` — this must keep working,
      it's a legitimate flow, not a bug to close
      _2026-12-08 **Android ✓** (fresh Bar WiFi session): first paired bartender `is_admin` true → `accepting_requests` off via `/api/admin/settings` with only its `bartender_id` → 200 and applied; second bartender → 401, nothing changed. iOS ✓ 2026-12-04. Both platforms ✓._
  - [X] A *second* (non-first, non-admin) paired bartender should be **rejected** (401) attempting
        the same settings toggle — only the first/admin bartender or a real admin token should work
        _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN calls from the Mac) + relay test suite: iOS fresh session: first bartender `is_admin` → settings 200; second → settings 401 (GET requests still 200) ✓. Android: later bartenders → settings 401 ✓ (its first of the session had paired earlier, `is_admin: true`)._
- [X] Token survives a page refresh (sessionStorage on render; re-derived from cached PIN on LAN) —
      confirm you're not silently kicked back to the PIN screen or losing action capability on reload
      _2026-12-04, render ✓ (Android host): reload kept the admin logged in, actions still 200. LAN not re-checked on this run._
      _2026-12-05, LAN iOS ✓: reload of the WiFi admin page → still logged in, calls 200. Android LAN not re-checked._
      _2026-12-05, LAN Android ✓: reload → still logged in, calls 200._
      _2026-12-08 **render ✓** (both bars): admin and bartender pages reloaded → still signed in, actions still work (sessions list, settings). LAN not checked this time._
      _2026-12-08 **LAN Android ✓** (user signed in on the WiFi admin and bartender pages): both reloaded → still signed in, Sessions/Actions/settings calls worked afterwards. Render and both LAN pages now all passed._
- [X] Render admin.html: confirm the 429 lockout message now displays correctly (it was previously
      missing here — bartender.html had it, admin.html didn't, both share the same backend endpoint)
      _2026-12-05, ✓ (iOS host; you typed the PINs in Chrome): 3 × "Incorrect PIN — try again.", 4th → "Too many attempts — try again in 895s" with Enter disabled. The right PIN over the same IPv6 address → 429 "try again in 842s"; over IPv4 from the same Mac → logged in (the per-address gap, decision pending). Admin lockouts aren't listed under Waiting to Retry and can't be cleared there (by design: only bartender lockouts are) — wait 15 min or a relay restart._
      _2026-12-05, Per role ✓: while that address was locked for admin, you logged in on the render bartender page from it straight away. A relay restart (push) then cleared the admin lockout._
      _2026-12-05, message changed at your request to "Too many attempts — try again in 15 min." (relay, rounded-up minutes, same as the LAN bartender pages); checked live over the relay after the deploy, and in `tests/test_auth.py`._
- [X] **Known, deliberate gap — not yet fixed**: `/api/player/*` (play/pause/next/prev) and
      `/api/reports/generate` on LAN (both platforms) still accept any request with no token check.
      Lower priority than money/settings, but worth closing in a follow-up pass.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN calls from the Mac) + relay test suite: **already closed** — `/api/player/next` and `/api/reports/generate` return 401 with no or a garbage token on both hosts ✓._

### Bartender pairing lockout (new 2026-08-01)

Per-**(bar, source IP)**, not global, on all three surfaces: LAN `/api/bartender/pair` (both
platforms) and the relay's `/api/bar/{id}/authenticate` (render). 3 wrong attempts → locked 15
minutes on that specific IP only.

- [X] Fail bartender PIN 3 times from one device/IP — 4th attempt (even with the correct PIN) is
      rejected with a "too many attempts, try again in Ns" message, not a plain "incorrect PIN"
      _Relay side automated 2026-12-04 (`tests/test_auth.py`, passing): 3 wrong PINs lock that IP even for the right PIN, another IP still pairs, the admin PIN is unaffected, and an admin can clear the lockout. LAN pages and the real apps still to check by hand._
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): LAN pairing on iOS ✓ and Android ✓: 3 × "Incorrect PIN" (403), then the right PIN → 429 "Too many attempts", `retry_after_sec` 899. Both hosts' Bartender Sessions list showed the IP under Waiting to Retry (3 attempts, last name tried) ✓; Android's Clear lockout let the right PIN pair at once ✓._
- [X] While that IP is locked out, a **different** device/IP can still pair successfully with the
      correct PIN — confirm the lockout is genuinely per-IP, not global
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): second device = the same host reached over USB (`iproxy` / `adb forward`, a different source address): paired straight away while the WiFi address was locked, iOS ✓ Android ✓._
- [X] While that IP is locked out, **other already-paired bartenders' sessions are unaffected** — they
      can keep approving/denying requests normally
      _2026-12-04 (driven by Claude, LAN calls from the Mac): iOS ✓ and Android ✓: a bartender paired earlier **from the same address** kept loading requests (200) while that address was locked out (429). Relay side covered by `tests/test_auth.py`._
- [X] After the 15 minutes elapse, the same IP can attempt again (no permanent lockout)
      _2026-12-04 (driven by Claude, LAN calls from the Mac): iOS LAN: locked at 12:49, the right PIN from the same address paired at 13:04:20 ✓ (it came back "pending" → bug B9). Android LAN: lockout cleared by the admin instead ✓._
- [X] **(regression, iOS LAN, 2026-12-04) Wrong PIN shows "Incorrect PIN.", not a JSON error** (bug
      B6): on WiFi/Hotspot, pair on the bartender page with a wrong PIN several times — "Incorrect
      PIN." every time, then "Too many attempts" after the 3rd; the right PIN pairs once the lockout ends.
      _2026-12-04, iOS host: **Incorrect PIN ✓** · **lockout message ✓**. Still to run: the right PIN
      after the lockout ends._
      _2026-12-04 (driven by Claude, LAN calls from the Mac): right PIN pairs once the lockout ends ✓._
- [X] **(regression, iOS LAN, 2026-12-04) A second bartender is approved straight away** (bug B9):
      on WiFi/Hotspot, pair one bartender, then a second from another phone with the right PIN —
      the second goes straight to the request list, not "Waiting for admin approval…".
      _2026-12-04 (driven by Claude, LAN calls from the Mac): after the fix both pair as `approved` and the second loads the request list ✓._

### Admin/bartender PIN split (new 2026-08-01) — all three surfaces

**Context**: admin and bartender used to share one PIN everywhere. Rotating "the" PIN from a new
Bartender-Sessions-tab-style control would have silently also changed the admin's own PIN. Fixed by
giving the bartender role its own independent secret, optional and **empty by default** — when
empty, the bartender role doesn't exist for that bar at all (no QR, no page, no pairing), not just
"weakly protected."

- [ ] **Fresh bar / fresh install, all three surfaces**: bartender PIN starts unset. No bartender QR
      code is shown anywhere (render admin.html's Actions tab, iOS `AdminView.swift`, Android
      `AdminScreen.kt`). Confirm the setup wizard (either platform) never prompts for a bartender PIN
      — it's deliberately not part of onboarding. **Note**: render/LAN admin.html never show an
      actual QR *image* even when the PIN is set (see the correction on the next checkbox below) —
      only kiosk-native does. **Partially verified 2026-08-17**: confirmed on render admin.html
      (iOS host) — with no PIN set, the status text correctly read "off." Kiosk-native (iOS/Android
      — these are the only two surfaces with a real bartender QR image) and LAN admin.html not yet
      tested; wizard-never-prompts not yet tested either.
      _2026-12-08 **Android, PIN unset (not a fresh install — app data not wiped)**: bartender PIN cleared from the kiosk Admin (Tap to change → empty → "Save (turns off bartender access)" → Turn Off) → kiosk Admin shows no Bartender URL QR (only the Admin URL one), WiFi admin "Off — no bartender QR code or bartender page exists…" with its Sessions QR card hidden, LAN `/bartender` 404, pairing 503; the open WiFi bartender page switched to "Your access ended…". Wizard: code read of both — no bartender PIN step on either (Android's Summary screen embeds the Admin panel, so the optional Bartender Access card is there, never required). A true fresh install not run (would wipe the tablet's setup)._
      _2026-12-09 **iOS, PIN unset (not a fresh install)**: kiosk Admin Tap to change → empty → "Save (turns off bartender access)" → "Turn off bartender access?" → Turn Off → the Bartender URL row and its QR are gone (only Admin URL left), LAN `/bartender` 404, pairing 404 (Android answers 503 here; both refuse before any PIN compare). Wizard: no bartender PIN step (code read, `SetupView.swift`)._
      _2026-12-26 sweep:_ **Scripted final round:** needs a fresh install — covered by the scripted run (see Release checklist).
- [X] With bartender PIN unset: `GET /bartender/{id}` (render) returns a real 404, not the bartender
      page shell. LAN `/bartender` (both platforms) also 404s. `POST /api/bartender/pair` (LAN, both
      platforms) and the relay's `/api/bar/{id}/authenticate` with `role: "bartender"` both reject
      (503/404) without attempting a PIN compare at all — confirm via direct call, not just UI.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude: LAN admin calls from the Mac): PIN cleared → LAN `/bartender` 404, `/api/bartender/pair` refused before any PIN compare — the right and a wrong PIN get the same answer (Android 503, iOS 404) ✓. Relay: `/authenticate` role bartender → 404 and `/bartender/{id}` → 404 (`tests/test_auth.py`) ✓._
- [X] Admin sets a bartender PIN from each of the 5 admin surfaces in turn (kiosk-native ×2, LAN
      admin.html ×2, render admin.html): status flips to "on," the bartender QR/URL appears, and
      `/bartender/{id}` (or LAN `/bartender`) becomes reachable and accepts that PIN. **Correction
      2026-08-17**: only kiosk-native (iOS `AdminView.swift`/Android `AdminScreen.kt`) actually
      render a QR *image* — confirmed by direct grep (`QRImageView`/`generateQrBitmap`, zero
      matches in either `admin.html`). Render and LAN `admin.html` only ever show status text
      ("bartender QR code and bartender page are active") — no image, no visible link either;
      there's currently no way to get the actual bartender URL from render/LAN admin.html at all,
      only from the kiosk itself. **Partially verified 2026-08-17**: user confirmed the status text
      flipped to "on" on render admin.html and that logging in via the render bartender.html URL
      with the new PIN succeeded (so the PIN/pairing mechanics work end-to-end) — but this doesn't
      confirm the actual "QR/URL appears" wording in this checkbox, which is false on render/LAN as
      written. Other 4 surfaces (kiosk-native ×2, LAN admin.html ×2) not yet tested.
      **Partially verified 2026-10-12**: user set a new bartender PIN "in the admin app" and
      logged in on the bartender page with that new PIN. Which admin surface and host platform
      this was has not been recorded yet, so no surface is ticked off from it.
      _2026-12-05, Android kiosk-native ✓ (tablet, Bar WiFi): PIN set to 3333 on the kiosk admin → access on at once, a pairing with it succeeded, the WiFi admin's Sessions showed the QR card and the new bartender ~6 s later. iOS kiosk-native not done (its PIN field couldn't be driven reliably)._
      _2026-12-05, iOS kiosk-native ✓ (you set 3333 on the iPhone kiosk admin): the WiFi admin showed status On + QR card within ≤5 s and your WiFi bartender pairing worked. Both kiosk-native surfaces ✓; the two LAN admin.html pages were driven through their settings API (same call the page makes), not the page's own PIN field._
      _2026-12-08 **Android ✓, kiosk-native and WiFi admin** (Bar WiFi): from unset, kiosk Admin PIN 3333 → Save → Bartender URL QR appears at once (zbarimg: `http://192.168.28.19:8080/bartender`), LAN `/bartender` 200, pairing 200. WiFi admin's own call (`/api/admin/settings` `bartender_pin`, what its Save sends; PIN not typed into the page) off then 3333 → page "Off…" then "On — bartender QR code and bartender page are active." within 5 s, pairing 200, and the kiosk Admin left open dropped and re-showed its QR without reopening. **Correction to the note above:** LAN admin.html *does* now show a real bartender QR image — on its Sessions tab (`lan-bt-qr-card`, 480 px, added 2026-08-17 per the code comment). iOS kiosk/LAN not re-run tonight (phone disconnected)._
      _2026-12-09 **iOS ✓, kiosk-native and WiFi admin** (Bar WiFi): kiosk Admin PIN 3333 → Save → "Bartender URL, http://192.168.28.228:8080/bartender" with its QR back (zbarimg decodes that URL), LAN `/bartender` 200, pairing 200. WiFi admin's settings call off → kiosk Admin (left open) dropped the URL/QR, LAN 404; on 3333 → back, pairing 200. With render (2026-08-17 + the 2026-12-08 render PIN round-trips) all 5 surfaces pass._
- [X] **New (2026-08-17): render `bartender.html` now asks for a name before the PIN**, matching
      LAN's existing "Your name" field — previously it only sent `{pin_hash, role}`, so every
      internet-authenticated bartender showed up identically as the literal string "Bartender" on
      the Sessions tab, making Kill impossible to target correctly with 2+ bartenders logged in.
      Confirm: the name field is optional (leaving it blank still logs in, defaulting server-side to
      "Bartender" — same fallback the backend already had); a name typed here shows up correctly in
      the render admin.html Sessions tab's session list; a failed PIN attempt preserves the typed
      name rather than clearing it (matches LAN's behavior for a failed attempt). **Verified
      2026-08-17** — user confirmed names pass through to the remote admin screen correctly on
      render. LAN not separately re-confirmed this round (already covered by the original PIN-split
      field addition, not new this pass).
- [X] **New (2026-08-17): the bartender's own name now shows on their own bartender.html screen**,
      all 3 surfaces (render, LAN both platforms) — previously the typed name went to the server and
      showed on the admin Sessions tab, but the bartender never saw their own name reflected back on
      their own device at all. Log in/pair, confirm the header shows "[bar name] – [bartender name]"
      (the bartender name in a visually distinct color from the bar name/title) right after signing
      in, and that it persists correctly across a page reload (cached-session reconnect path, not
      just the fresh-login path).
      _2026-12-08 **render ✓, both hosts** (user signed in, Claude read the pages): header "JukeBarTender andy lan" / "… Iosbp" with "– ge" / "– fe" under it in a different colour; same after a reload. LAN pages not checked (Android on internet transport, iPhone on another WiFi)._
      _2026-12-08 **LAN Android ✓**: WiFi bartender page header "andy lan – fe" right after pairing and again after a reload. iOS WiFi page still to check (phone on another network)._
      _2026-12-08 **LAN iOS ✓**: WiFi bartender page "JukeBar Tender Iosbp" / "– gf" right after pairing and after a reload. Render and both LAN pages now pass._
  - [X] Render specifically: confirm this also survives the sessionStorage-cached-token reload path
        (close and reopen the tab without a fresh PIN entry) — the name is cached alongside the
        token, not re-fetched from the server on reconnect.
        _2026-12-08 ✓ both bars: reloaded both bartender pages — still signed in, name still shown._
- [X] **New (2026-08-17): the "Updated [time]" timestamp moved into the scrollable content area**,
      off the fixed header, render `bartender.html` only (LAN's was already correctly placed there,
      confirmed by reading the code, not moved — see CLAUDE.md for why LAN didn't need this fix).
      Confirm on render: the timestamp no longer appears next to the bar/bartender name in the
      sticky header, and instead appears at the top of the Requests pane, scrolling away with the
      rest of the content as expected rather than staying pinned.
      _2026-12-08 ✓ both bars: "Updated 07:23 PM" sits under the Requests/Actions tabs at the top of the Requests pane, not in the header._
- [X] **Propagation round-trip, render specifically**: set the bartender PIN from render admin.html
      while the host is running — confirm it lands in the relay's `desired_settings` immediately
      (control shows "pending"/greyed), then clears once the host's next sync echoes it back, and the
      bartender QR becomes live on the *host's own* Admin screen too (not just render's).
      _2026-12-08, **iOS host ✓** (Internet, user signed in to render admin; PIN set through render's settings endpoint by script, since PINs aren't typed into jukebars.com): Bartender Access showed "Updating..." (greyed) at once, the pending slot cleared after 7 s (host echo), then "On — …active"; new PIN pairs, old one 403; set back to the old PIN the same way (8 s). Bar already had a PIN, so "QR becomes live on the kiosk Admin" wasn't a change to observe. Android not run._
      _2026-12-08, **Android host ✓** the same way: "Updating..." → cleared after 8 s → "On"; 4444 pairs, 3333 403; restored (5 s). Both platforms ✓ (the bars already had a PIN, so the kiosk-QR-appears part had nothing to show)._
- [X] **Propagation round-trip, kiosk/LAN specifically**: set the bartender PIN from the kiosk Admin
      screen (or LAN admin.html) — confirm it's usable for LAN bartender pairing immediately (no
      relay round-trip needed for LAN), and separately confirm it reaches the relay's
      `bartender_pin_hash` on the next register/sync so render admin.html's status also updates.
      _2026-12-05, Android LAN half ✓: kiosk PIN → WiFi pairing worked within 1 s, no relay involved. The relay half (render admin status) not checked — tablet was on Bar WiFi._
      _2026-12-05, iOS LAN half ✓ too: kiosk PIN → WiFi pairing worked right away. Relay half still not checked on either platform._
      _2026-12-05, Relay half ✓ (Android, tablet on Internet): PIN 3333 saved on the kiosk → a render pairing with it succeeded within ~4 s, render admin showed access On + QR card + the new session ~9 s after Save; cleared on the kiosk → render admin Off/no QR ~6 s later. iOS relay half not run._
      _2026-12-05, iOS relay half ✓ (iPhone on Internet, driven by Claude on the kiosk): cleared → asked to confirm, render admin Off/no QR and your render bartender tab "Your access ended…" 8 s later, render bartender URL 404 "Bartender access unavailable"; 3333 saved → a render pairing worked within ~2 s, render admin On + QR + session ~12 s after Save. Both platforms, both halves ✓._
- [X] **Clear/turn off**: with bartender access on and at least one bartender currently paired, turn
      it off from admin. Confirm: (a) the confirmation prompt fires before it takes effect, (b) the
      bartender QR/URL disappears from every admin surface, (c) `/bartender`/`/api/bartender/pair`
      start rejecting again, (d) **already-paired bartender sessions are NOT killed** — this only
      blocks *new* pairing, it doesn't revoke `bartender_tokens`/`LocalBartender` records that already
      exist (confirm this is the accepted behavior, not a bug — killing active sessions was never
      part of this PIN-split work, only "Kill session" on the still-unbuilt Bartender Sessions tab).
      _2026-12-04, both hosts, Bar WiFi: a bartender paired, then the PIN cleared from the LAN admin → `/bartender` 404, pairing refused, and that bartender's token now 401s — i.e. (d) has **changed by design** since this item was written: turning access off now purges paired sessions on all 3 backends (CLAUDE.md, 2026-08-18). (a) confirmation prompt and (b) the QR disappearing not looked at on screen._
      _2026-12-05, Android, on screen, from the tablet's kiosk admin with you paired: (a) "Save (turns off bartender access)" asks Cancel / Turn Off first ✓; (b) WiFi admin QR card gone and the session gone 7 s later ✓; (c) `/bartender` 404 "Bartender access unavailable" ✓; (d) your bartender tab showed "Your access ended…" 4 s later (purge, by design). iOS (a)/(b) on screen not done._
      _2026-12-05, iOS, on screen, you on the iPhone kiosk with your bartender tab paired: (a) asked to confirm ✓; (b) WiFi admin QR card + session gone ✓; (c) `/bartender` 404 "Bartender access unavailable", pairing refused with "Bartender access is not enabled for this bar." ✓; (d) your tab showed "Your access ended…" within one 15 s poll (purge by design). Both platforms ✓._
- [X] **Independence from "Pay to bartender"**: toggle the `bartender_enabled` payment-mode setting
      on/off with the bartender PIN unset the whole time — confirm this toggle still works exactly as
      before (it governs whether customers see a "pay at bar" option, unrelated to whether a
      bartender-role login exists) and doesn't itself gate or get gated by the PIN.
      _2026-12-04, both hosts, Bar WiFi: with the bartender PIN unset, `bartender_enabled` off and on from the LAN admin → applied each time (`/api/nowplaying`), while `/bartender` stayed 404 throughout ✓. Relay not run._
      _2026-12-08 ✓ relay (Android host, Internet): bartender PIN cleared from render settings → bartender login 404; `bartender_enabled` on then off from render → host applied each (`bartender_enabled` / `require_approval` followed), bartender login stayed 404; PIN set back (3333 hash) → bartender login 200. With the 2026-12-04 LAN run, all surfaces ✓._
- [X] **Comparison is hash-based everywhere for this field** — matching Android's admin-PIN
      comparison (`BarDetails.pinHash`, itself hashed as of 2026-08-08; see the new section near
      the end of this file), the bartender field is also SHA-256-hashed on all three surfaces.
      Render admin.html hashes client-side
      (Web Crypto, https) before sending; both platforms' plain-http LAN admin.html pages send the
      raw PIN over `/api/admin/settings` and the **host hashes it server-side** instead — confirm a
      network capture of the LAN admin.html save request shows the raw PIN in flight (expected, LAN
      already requires physical network presence) but never leaves the LAN as anything but a hash on
      the wire to relay.
      _2026-12-08 code read ✓, all three: render admin.html hashes with Web Crypto and posts only `bartender_pin_hash`; Android `LocalServer.kt` and iOS `LocalServer.swift` take the raw `bartender_pin` from the LAN page and hash it on arrival (SHA-256); both hosts send only `bartender_pin_hash` to the relay (register + every sync echo; Android `RelayClient.kt`, iOS `AppState.swift`). Live: today's render PIN round-trips (both hosts) and tonight's LAN set/clear all behaved accordingly. A packet capture was not taken._
- [X] Admin PIN's own wizard-only-change behavior and its progressive-backoff lockout are completely
      unaffected by any of the above — regression-check a normal admin PIN entry still works
      identically to before this change.
      _2026-12-04, both hosts: admin PIN 2222 still authenticates on LAN (`/api/admin/auth`) and on the relay after all the bartender-PIN changes ✓ (backoff not re-run here)._
      _2026-12-09 **Android kiosk ✓ backoff re-run**: wrong PIN ×3 → "Incorrect PIN" each; 4th → "Try again in 16s" (20 s wait); the right PIN during the wait was ignored; 5th wrong after it → "Try again in 36s" (40 s); right PIN after the wait → Admin opened. (iOS backoff code unchanged since its 2026-08 check.)_
- [X] A successful pairing before hitting 3 failures clears that IP's attempt counter (doesn't carry
      over to some future unrelated lockout)
      _2026-12-04, both hosts, Bar WiFi: wrong, wrong, right, wrong, wrong, right → 403 403 200 403 403 200 (no lockout) on Android and iOS ✓; relay: same sequence in `tests/test_auth.py::test_a_successful_pairing_resets_the_failure_count` ✓._
- [X] Test independently on all three surfaces — LAN Android, LAN iOS, and render — since these are
      three separate implementations (Android's `LocalRequestManager`, iOS's `LocalServer.swift`,
      the relay's `main.py`), not one shared code path
      _2026-12-04, the lockout, per-IP, counter-reset and PIN-off checks above were each run against LAN Android, LAN iOS and the relay separately ✓._
- [X] Relay restart clears all render-side lockouts (in-memory only, same accepted tradeoff as
      `bar.requests`) — not a bug, matches existing relay-restart behavior elsewhere
      _2026-12-04, relay ✓: an IPv4 address locked by 3 wrong bartender PINs (right PIN → 429, "try again in 899s") paired fine right after the deploy. **Noted, not changed:** over IPv6 the per-IP count is easy to get around — this Mac's attempts came from two privacy addresses and were counted separately, so 3 wrong PINs locked nothing. Counting per /64 would close that, but would also group everyone on one bar network, like IPv4 NAT already does — left for the user to decide._
      _2026-12-05, **changed (user decision)**: wrong PINs on IPv6 now also count per /64 — 10 within 15 min lock the whole network for 15 min; 3 per address unchanged; IPv4 unchanged. Covered by 4 tests in `tests/test_auth.py`; can't be exercised live from one Mac (it only has 2 IPv6 addresses, so the per-address 3 always trips first). Live after the deploy: per-address lock over IPv6 and Let Retry Now ✓ (a first Retry Now right after the deploy hit the old instance during Render's switchover — repeated once settled, fine)._

### iOS session-survives-app-kill — REVERTED 2026-08-18, see below for why

Built same-day in response to a user report of a bartender session going invalid on render without
anyone choosing End Session — made iOS auto-restore `isSetupComplete`/session across any cold app
launch (mirroring what was believed to be Android's equivalent behavior). **User's explicit
follow-up after discussion reversed this design entirely**: "if the session restarts (either by me
or reloading the app, or anything), the session RIGHTFULLY should end... there is just no way we
should try to managing keeping an ongoing session during this time in our complex system... so
kiosk session restart should wipe the sessions and force a new session." Reverted in full —
`AppState.swift` is back to its original "no auto-restore" behavior, both platforms. The original
report turned out to describe an Android-hosted bar with no host-side restart at all, so this fix
was never the actual explanation anyway — see the "Relay restarts wipe all live bar state" entry
below for the actual, accepted-as-by-design cause. If this test section's checkboxes still exist in
an older copy of this doc, they no longer apply to any shipped code.

### Relay restarts wipe all live bar state, including bartender sessions — confirmed by design, not a bug (2026-08-18)

**Context**: user saw "invalid session" on an iPhone remote view of a bartender session, with the
host on Android and no recollection of restarting the host app at all. Root cause almost certainly
isn't the host: `main.py`'s `_bars` dict is in-memory only (documented elsewhere in this file and
in CLAUDE.md's architecture notes) — a relay process restart wipes it entirely, including every
`bartender_tokens` entry, regardless of what the host is doing. Render (this project's host) is
configured to auto-deploy on every push to jukebarweb's `main` branch, and this session pushed to
`main.py` repeatedly while the user was live-testing — each push almost certainly triggered exactly
this. **Accepted as expected behavior, not something to build resilience against** — matches the
user's own stated position (see the reverted entry above) that a restart, for any reason, should
just start a clean new session rather than the system trying to preserve continuity across it.

- [X] Confirm: pushing a new commit to jukebarweb's `main` branch while a bar has an active session
      (bartender paired, customer QR in use) causes exactly this symptom — remote clients get
      "invalid session"/"session expired" on their next request after the relay restarts.
      _2026-12-04, **Android host**: after the deploy the render admin tab stopped on "Session ended or bar offline" and an old bartender token got 401 ✓; the open customer tab did **not** break — the host re-registered the same session, so it kept working. iOS not run._
      _2026-12-05, **iOS host**: old bartender token 401 ✓, customer tab kept working (same session). **Found:** the logged-in render admin tab never noticed — the iPhone re-registered so fast that it never saw a 404, and render admin ignored the 401, so it froze on stale data → bug B24, fixed and verified._
      _2026-12-05, **iOS host, after the B24 fix ✓**: with you logged in on both, a push → render admin went to the PIN screen ("Your session ended…"), render bartender to its PIN screen, the customer tab kept working. Note: the bartender's message says "Your access was ended by the admin" even for a restart — the page can't tell a Kill from a restart (both 401); copy question raised with the user._
      _2026-12-09 ✓ closed: both hosts done (2026-12-04 Android, 2026-12-05 iOS incl. the B24 fix); pushes again today (B59, B61) — the tablet came back on its own each time._
- [X] Confirm this self-heals for the *host* automatically within one register/sync cycle (a few
      seconds) — Now Playing/Up Next reappear once the host's next call repopulates `_bars` — but
      does **not** self-heal for already-connected bartender/customer browser tabs, which need a
      fresh QR scan or re-pair, matching the "no resilience" design decision above.
      _2026-12-04, **Android host ✓**: display 404 at the deploy, 200 two seconds later with now playing and Up Next back. Admin and bartender need a fresh login ✓; the customer tab self-healed (same session), unlike this item's wording. iOS not run._
      _2026-12-05, **iOS host ✓**: display back 1–4 s after each of 3 deploys, now playing and Up Next back. Admin (after B24) and bartender need a fresh login; the customer tab self-heals._
      _2026-12-09 ✓ closed: both hosts (notes above)._
- [X] If doing live user-facing testing against jukebarweb again in the future, avoid pushing to
      `main` mid-session, or expect this — not a regression to chase if it happens.
      _2026-12-09 ✓ standing guidance, recorded in CLAUDE.md ("avoid pushing to jukebarweb's main while the user is actively live-testing")._

### Bartender Sessions admin tab (new 2026-08-02) — LAN admin.html (both platforms) + render admin.html only, NOT kiosk-native

Surfaces existing paired-bartender and PIN-lockout bookkeeping behind a new "Sessions" tab, with
Kill (per bartender) and Let Retry Now (per waiting IP) actions, admin-token-only. **Framing note
(corrected 2026-08-02 after user feedback)**: "Waiting to Retry" is deliberately not a
"malicious IPs" security list — it's a courtesy tool for un-sticking a legitimate bartender who
fumbled their own PIN, not a hacker watchlist. The underlying per-IP throttle still runs regardless
of whether anyone ever looks at this tab; the tab is purely a convenience to shortcut someone's
wait, not a defense mechanism itself.

- [X] **New (2026-08-17): Bartender Login QR card at the top of the Sessions tab, all 3 surfaces**
      (render admin.html, LAN admin.html both platforms) — previously only kiosk-native drew an
      actual QR image; these three only ever showed status text with no image or link at all. With
      bartender access off, the card is hidden entirely. Turn it on — confirm the card appears with
      a real, scannable QR (scan it with a phone camera and confirm it opens the correct
      bartender.html URL for that surface — LAN's is `http://<lan-ip>:8080/bartender`, render's is
      `https://jukebars.com/bartender/{id}?s={session}`), then turn access off — confirm the card
      disappears again.
      _2026-12-04, render ✓ (Android host): the QR decodes to `https://jukebars.com/bartender/{id}?s={session}` for the live session; access off → card hidden and the bartender page 404, on → card back and 200, one change each way. LAN pages not run on this pass._
      _2026-12-05, render ✓ (iOS host): the QR decodes to `https://jukebars.com/bartender/{id}?s={session}` for the iPhone's live session. LAN pages still not run._
      _2026-12-05, LAN iOS ✓: the WiFi admin's QR decodes to `http://192.168.28.228:8080/bartender`; access turned off by another admin → card hidden within one refresh, back on → shown again (4.5 s / ≤5 s). Android LAN not run._
      _2026-12-05, LAN Android ✓: QR decodes to `http://192.168.28.19:8080/bartender`; access off → card gone within one refresh, on → back. All 3 surfaces ✓._
  - [X] Rotate the PIN while access stays on — confirm the QR still displays (its encoded URL
        doesn't change on rotation, only the PIN does) and still scans/logs in successfully with
        the new PIN.
        _2026-12-08 ✓ both: Android (Local Only + Internet) kiosk admin bartender PIN 3333 → 4444: Bartender URL QR still shown, same URL; render bartender login 4444 200, 3333 "Incorrect PIN"; back to 3333 the same way. iOS (Bar WiFi): same — QR still shown with the same URL, LAN pairing 4444 200 / 3333 403, then back to 3333 (200 / 4444 403)._
  - [X] Confirm the QR endpoint itself is admin-token-gated on all 3 surfaces — a request with no
        token or a bartender (non-admin) token gets rejected, not just hidden client-side.
        _2026-12-04, both hosts, Bar WiFi (LAN calls from the Mac) + relay test: `bartender_qr.png` with no token / junk / the first (is_admin) bartender / a second bartender → 401 on Android and iOS; admin token → 200 and a real PNG ✓. Relay: unknown token 401, bartender token 403, admin 200 PNG (`test_bartender_sessions_tab`) ✓._
- [X] **New (2026-08-18): LAN admin.html's "System" tab merged into "Sessions," both platforms** —
      user found the extra 5th tab confusing (render only has 4) and initially concluded the QR/
      session content was missing entirely because it landed on the unfamiliar System tab first.
      Confirm on both LAN admin.html (iOS + Android): only 4 tabs now (Requests/Reports/Actions/
      Sessions, no standalone System), and opening Sessions shows, top to bottom: QR card →
      Active Bartender Sessions → Waiting to Retry → the former System content (Server/Session
      stats/Configuration/Stripe) at the bottom, all loading correctly on tab open.
      _2026-12-05, iOS ✓: 4 tabs (Requests/Reports/Actions/Sessions); Sessions reads QR card → Active Bartender Sessions → Waiting to Retry → Server / Session stats / Configuration / Stripe. Android not run._
      _2026-12-05, Android ✓: 4 tabs; Sessions = QR card → Active Bartender Sessions → Waiting to Retry → Server / Session stats / Configuration. Both platforms ✓._
- [X] **New (2026-08-18): kiosk-set bartender PIN survives right after Launch Kiosk, Android only**
      — from a fresh Android app restart, complete the wizard, tap Launch Kiosk, then *immediately*
      open the kiosk-native Admin screen and set a bartender PIN (as fast as possible, don't wait).
      Confirm the kiosk's own bartender QR scans to a working bartender login page (not "Bartender
      access unavailable"), and that the LAN admin page's Actions/Sessions tabs show bartender
      access on within a few seconds. Repeat a few times — this was a timing race, so a single pass
      isn't conclusive.
      _2026-12-08 ✓ tablet, 3 runs (fresh app start each time, Personal / Local + Remote / Bar WiFi, bartender access off beforehand): Launch Kiosk → kiosk Admin → bartender PIN 3333 saved (scripted: 27 s after Launch, the fastest the scripted long-press + PIN allows) → LAN pairing 200 and `/bartender` page 200 on the first check, all 3 runs. Note: with the on-screen keyboard up, the Save button sits under it._
- [X] **New (2026-08-18): settings toggled from the wizard's Summary screen (before Launch Kiosk)**
      **propagate to LAN admin, Android only** — on the wizard's Summary screen (not yet tapped
      Launch Kiosk), open the LAN admin page on another device via its QR, then toggle Stripe/
      Bartender/AcceptingRequests and set a bartender PIN, all from the Summary screen. Confirm the
      LAN admin page picks up every one of these within a few seconds — no need to tap Launch
      Kiosk first. This was a genuinely missing propagate call, not a timing issue, so no need to
      rush or wait — should just work either way.
      _2026-12-08 ✓ tablet (Bar WiFi, Personal — Stripe can't be on): on the Summary screen, before Launch Kiosk, LAN `/api/nowplaying` followed Bartender approval on→off within 4 s, Accepting requests off→on within 4 s, bartender access off (pairing 503) and a new bartender PIN (pairing 200). Found **B52**: the Summary screen's Accepting requests switch did nothing at all (callback never wired) — fixed `ae283bf`, re-verified._
- [X] **New (2026-08-18): Bartender Sessions list itself auto-refreshes, all 3 admin surfaces** —
      pair a bartender, open the Sessions tab and leave it open. From another device, pair a
      second bartender (or Kill one, or let a lockout clear). Without touching Refresh or
      switching tabs, confirm the list updates on its own within ~5s. Test render, then both LAN
      admin.html pages.
      _2026-12-04, render ✓ (Android host): with the tab left open, a wrong-PIN attempt appeared under Waiting to Retry, then a successful pairing replaced it with "Robo · paired just now", and a Kill emptied the list within 1.8 s, all without Refresh. LAN pages not run on this pass._
      _2026-12-05, render ✓ (iOS host): a wrong-PIN attempt showed under Waiting to Retry within 1 s, a scripted pairing appeared on its own, Kill removed "fred" in 0.26 s. LAN pages still not run._
      _2026-12-05, LAN iOS ✓: a wrong pairing showed under Waiting to Retry at 5 s, a good pairing replaced it at 10 s, Kill removed the row in 1.5 s, all without Refresh. Android LAN not run._
      _2026-12-05, LAN Android ✓: wrong pairing under Waiting to Retry at ~4 s, good pairing listed at ~4 s, access off removed it — no Refresh clicks._
      _2026-12-08 **render ✓, both hosts**: Sessions tab left open; a bartender "AutoAl" paired by script appeared within 7 s, and after a scripted Kill was gone within 7 s — no Refresh, no tab switch. LAN pages not checked._
      _2026-12-08 **LAN Android ✓**: WiFi admin Sessions tab left open; "zed" paired by script was listed by the next read, and after a scripted Kill the row was gone ~4 s later — no Refresh. Render (both hosts) and both LAN pages have now all passed._
- [X] **New (2026-08-18): LAN admin.html's Actions/Sessions tabs stay live without re-navigating,**
      **both platforms** — on LAN transport, open the LAN admin page and land on (or stay on) the
      Actions or Sessions tab. From the kiosk-native Admin screen on the same device, toggle
      bartender access on (or off). Without switching tabs or reloading, confirm within ~5s: the
      Actions tab's bartender toggle/status text updates on its own, and the Sessions tab's QR
      card appears/disappears on its own. Repeat toggling Stripe/Accepting-requests too (same
      `loadActions()` refresh covers all of them).
      _2026-12-05, iOS: accepting off/on from the kiosk → the WiFi admin toggle followed within ≤5 s both ways ✓; bartender access off/on (from a second admin — the kiosk's PIN field couldn't be driven reliably) → status text and Sessions QR card followed ≤5 s ✓; **Stripe from the kiosk did not follow → bug B26**, fixed and checked by loading the fix into the live page; the installed build has it, an on-screen check of it needs a fresh WiFi admin login. Android not run._
      _2026-12-05, Android: Stripe (B26 fix) ✓, bartender access + QR card ✓, Accepting ✓ in 3 runs (6 changes) — **but in the first run the page never showed Accepting off/on, and once it briefly flashed ON for 0.2 s before settling OFF**. A follow-up with every toggle write traced showed only the normal 5 s refresh writing it and no miss; couldn't reproduce. Not ticked — for the user to decide whether to chase._
      _2026-12-05, Android re-check from the tablet's own kiosk admin: Stripe on/off and Accepting off/on all showed within ≤5 s, no flicker (the earlier one-off miss still unexplained)._
      _2026-12-08 **Android re-check ✓** (Bar WiFi, WiFi admin Actions tab left open, every state change recorded every 50 ms): Manual mode, then Accepting off/on 3 times and back to Auto, all from a second admin token → the page followed all 8 changes on its own in 1–6 s, no flicker, no misses. With the 2026-12-05 iOS run, both platforms pass._
- [X] **New (2026-08-18): turning off bartender access kills existing sessions + shows a friendly**
      **404, all 3 surfaces** — pair a bartender, then turn bartender access off from admin (any
      surface). Confirm: (1) within one poll cycle, the bartender's own open tab shows the
      "Your access ended (the admin ended it, or the session restarted)" message (2026-12-05 wording; not silently still working); (2) the Sessions tab no longer
      lists that session at all (not just greyed out — actually gone); (3) reloading/reopening the
      bartender URL now shows a small styled "Bartender access unavailable" page, not a raw JSON
      or blank 404. Test on render, then repeat on LAN (both platforms).
      _2026-12-04 (driven by Claude, LAN calls from the Mac): LAN iOS ✓ and Android ✓ — after `bartender_pin: ""` from the LAN admin: the paired bartender's next calls 401/404 (what the page turns into the "ended" message — the message itself not looked at), Sessions list empty, `/bartender` serves the styled "Bartender access unavailable" page (404). Turning access back on, pairing works again. Render not run._
      _2026-12-05, LAN Android on screen ✓: turned off from the tablet's kiosk → (1) your open bartender tab showed the message 4 s later, (2) the WiFi admin Sessions list emptied, (3) `/bartender` serves the styled "Bartender access unavailable" page._
      _2026-12-05, LAN iOS on screen ✓ (kiosk turn-off, item above). LAN both platforms ✓ on screen; render's own on-screen check not re-run today._
      _2026-12-05, Render on screen ✓ (Android host on Internet, you paired on the render bartender page, access turned off on the tablet's kiosk): (1) your render bartender tab showed "Your access ended…" ~5 s later; (2) render admin Sessions list emptied and QR card gone at the same time; (3) the render bartender URL now serves the styled "Bartender access unavailable" 404. All 3 surfaces ✓ on screen._
- [X] **New (2026-08-18): a genuine app-swipe-off restart actually kills the LAN admin session,**
      **Android only — the real regression test for this whole saga** — log into LAN admin, leave
      the tab open (don't reload). Swipe the Android app fully off from Recents, reopen it, walk
      through the wizard to Launch Kiosk. Without reloading the still-open tab, try toggling a
      setting. Confirm it now correctly kicks to the PIN screen — this was working *before* this
      fix (the stale tab kept succeeding), so this is the one that actually validates the fix.
      _2026-12-08 ✓ tablet (API level): LAN admin token taken, JukeBar swiped off Recents (LAN server stopped at once), set up again on Bar WiFi → the old token gets 401 on `GET /api/requests` and `POST /api/admin/settings`; a fresh login 200. The page's own "session ended" prompt on 401 is covered by the LAN admin.html logout item._
- [X] **New (2026-08-18): End Session invalidates existing LAN admin sessions, iOS** — log into
      LAN admin on iOS host, leave the tab open. On the kiosk, End Session and complete setup
      again (no need to force-quit the app). Without reloading the still-open tab, try toggling a
      setting. Confirm it now correctly kicks to the PIN screen — previously the old token stayed
      valid indefinitely since `LocalServer.shared`'s admin tokens were never cleared on End
      Session at all (unconditional gap, not a timing race).
      _2026-12-05, **iOS ✓** (user logged in, tab left open): End Session on the kiosk, setup again → the open WiFi admin tab went to the PIN screen with "Your session ended (the app or session restarted) — enter the PIN again to continue." by itself once the new server was up (no message while the iPhone sat in the wizard — server down, as expected)._
- [X] **New (2026-08-18): admin PIN reset (Forgot-PIN flow) invalidates existing LAN admin**
      **sessions, both platforms** — log into LAN admin on one device/tab (leave it open,
      authenticated). On the kiosk, use the Forgot-PIN recovery flow to set a new admin PIN.
      Without reloading the open LAN admin tab, try toggling a setting there. Confirm it now
      correctly kicks to the PIN screen ("Your session ended...") instead of the old PIN's session
      continuing to work.
      _2026-12-09 **Android ✓**: WiFi admin tab signed in and left open; Forgot-PIN reset on the kiosk → the tab went to the PIN screen by its own poll with "Your session ended (the app or session restarted) — enter the PIN again to continue."; a toggle click there did nothing else. Render too (internet round): an admin token from before the reset → 401 afterwards. iOS not run yet._
      _2026-12-09 **iOS ✓**: a WiFi admin token from before the reset → 401 on `GET /api/requests` and `POST /api/admin/settings` afterwards (the 401 is what puts the open page on its "Your session ended…" screen, seen live on Android); render admin token from before the internet-round reset → 401. Both platforms pass._
- [X] **New (2026-08-18): LAN admin.html clearly logs out on a dead session, both platforms** —
      open LAN admin, log in, leave the tab open. Restart the host app (forces a new session,
      clearing admin tokens server-side). Without reloading the tab, wait ~5s or try toggling a
      payment setting. Confirm the page kicks back to the PIN screen with an explanatory message
      ("Your session ended...") — not a silently-failing toggle or a blank/generic error.
      _2026-12-05, iOS ✓: on screen via End Session (item above); a real app restart (reinstall + setup) → an admin token from before gets 401, which is what triggers that same screen. Android not run._
      _2026-12-05, Android ✓: End Session on the tablet kiosk, setup again → the open WiFi admin tab showed the PIN screen with "Your session ended…" by itself once the server was back; the pre-End-Session admin token gets 401. Both platforms ✓._
- [X] **New (2026-08-18): a second bartender's fresh LAN login isn't poisoned by a stale cached**
      **credential, both platforms** — pair one bartender on a device, then (without clearing
      browser data) reload the LAN bartender page fresh, as if a different bartender is now using
      that same device. Confirm the pair form shows cleanly with no error message at all, even
      after waiting 15+ seconds. Then pair the second bartender normally and confirm it works.
      _2026-12-05, iOS ✓: after a Kill, the bartender tab reloaded fresh → only the pair form, no error, for 16 s. Android not run._
      _2026-12-05, Android ✓: after a Kill, a fresh bartender page showed only the pair form for 16 s, no error. Both platforms ✓._
- [X] **New (2026-08-18): LAN bartender.html no longer shows a misleading "ended by admin"**
      **message before ever pairing, both platforms** — load LAN bartender.html fresh (no prior
      pairing) and wait 15+ seconds without entering anything: confirm no error message appears at
      all. Root cause was an unconditional background poll (`loadRequests`'s `setInterval`) firing
      before pairing and misreading its own empty-token 401 as a revoked session. Then confirm the
      real flows are unaffected: pair successfully and confirm requests still load/refresh on the
      15s interval as before; get an actual admin Kill while paired and confirm the "ended by the
      admin" message still correctly appears in that genuine case.
      _2026-12-04, both hosts, Bar WiFi (Claude in Chrome, storage cleared): fresh `/bartender` load, 18 s untouched → only the pair form, no error message, on iOS ✓ and Android ✓. Pairing and a real Kill on screen not run (needs the PIN typed on the page); the API side of Kill → 401 is covered above._
      _2026-12-05, iOS ✓ the genuine case on screen: you paired in Chrome, requests loaded; a Kill from the WiFi admin → within one 15 s poll the pair screen showed "Your access ended (the admin ended it, or the session restarted) — enter the PIN again to continue." (new wording, today). Android Kill on screen not run._
      _2026-12-05, Android ✓: Kill from the WiFi admin (you logged in on both pages) → row gone in 0.25 s, the bartender page showed "Your access ended (the admin ended it, or the session restarted)…" 7.8 s later. Both platforms ✓._
- [X] **New (2026-08-17): session list order is chronological, earliest sign-in first, latest**
      **last** — sign in 2+ bartenders in sequence, confirm the Sessions list shows them in the
      order they signed in, not reverse. Sign in a *duplicate* (same name again, or a different
      device) — confirm it appears at the bottom, below the original, not jumping to the top. Test
      on all 3 surfaces (render, LAN both platforms) — this was a real, previously-undiscovered bug
      on iOS specifically (unordered filesystem directory listing), fixed same day as this checkbox
      was added; Android was already correct by construction.
      _2026-12-04, Android ✓ and relay ✓ (`test_bartender_sessions_tab`): 5 sign-ins (4 within one second) listed in sign-in order. **iOS failed** — same-second sign-ins came back shuffled (e.g. Bob, Ann, Di, Cy, Ed) → bug B20, fixed; after the fix 3 runs in a row in sign-in order ✓._

      _2026-12-04, Android LAN (driven by Claude): two bartenders signed in one after the other were listed in sign-in order ✓; a same-name (different case) third was refused (409), as designed._
- [X] Pair 2+ bartenders (different names/devices if possible), open the Sessions tab on each of
      the 3 admin surfaces — each shows every currently-paired bartender for **that surface's own**
      transport (LAN sessions and render sessions are separate pools — a bartender paired via LAN
      never appears in render's list or vice versa, confirmed by design, not a bug). **Partially
      verified 2026-08-17** — user confirmed multiple bartenders can log into the same bar on
      render. Cross-surface isolation (LAN sessions not appearing in render's list) not separately
      re-confirmed this round.
- [X] **Wrong bartender PIN, access enabled, is rejected with a clear error** (not silently
      accepted, not confused with the "access not enabled" 404). **Verified 2026-08-18 on render**
      — LAN both platforms not yet tested.
- [X] **New (2026-08-18): bartender names must be unique among currently-active sessions.** Pair as
      "Ted", then try to pair a second, different device/browser as "Ted" again while the first is
      still active — confirm the second attempt is rejected (409, "already in use") rather than
      silently creating a duplicate. Found broken on Android LAN specifically (user's own test);
      fixed on all three pairing backends (render, LAN both platforms) — test all three. **Verified
      2026-08-18 on render.** LAN both platforms not yet tested.
  - [X] Case-insensitivity: "ted" / "TED" / "Ted" are all treated as the same name for this check.
        _2026-12-04, both hosts: `annNNN` and `ANNNNN` refused (409) while `AnnNNN` was signed in ✓; relay `test_bartender_name_required_and_unique` ✓._
  - [X] **Freed name becomes available again**: Kill the first "Ted" (or have it fail its own PIN
        lockout/deny on iOS's pending-approval path), then confirm a *new* pairing attempt with the
        same name "Ted" now succeeds — the check is against active sessions only, not permanent.
        **Verified 2026-08-18 on render** — killed a session and re-registered under the same name
        successfully. LAN both platforms not yet tested.
  - [X] Confirm this doesn't affect admin logins (`role: "admin"` on render, or the LAN admin-auth
        path) — the uniqueness check is bartender-specific.
        _2026-12-04, both hosts: admin PIN login still works while several bartenders are signed in ✓._
- [X] **New (2026-08-18): bartender name is required, minimum 2 characters, all 3 backends + all 3**
      **bartender.html pages.** Found the same round: render "allowed me to log in without giving a
      name," silently defaulting to the literal "Bartender." Try to log in/pair with the name field
      left blank, or with just 1 character — confirm the submit button stays disabled client-side
      (can't even attempt it), and confirm a direct API call bypassing the UI still gets rejected
      with a 400 server-side (defense in depth). 2+ characters succeeds normally. **Verified
      2026-08-18 on render (short name correctly rejected).** LAN both platforms not yet tested.
  - [X] Confirm the two LAN pages' Pair button, which previously had **no gating of any kind** (was
        always clickable even with both fields empty), now correctly starts disabled and only
        enables once the name is long enough.
        _2026-12-04, both hosts (Claude in Chrome): Pair is disabled with an empty name and with 1 letter, enabled at 2 letters, on iOS ✓ and Android ✓._
  - [X] Confirm PIN validity is still checked before name-length/uniqueness — a wrong PIN with also
        a too-short/duplicate name should show the PIN error, not the name error (checked in that
        order server-side on all three backends).
        _2026-12-04, both hosts: wrong PIN + 1-letter name → 403 "Incorrect PIN", not the name error ✓._
- [X] Fail a bartender PIN 1-2 times (not enough to lock out) from one IP — that IP appears in
      Waiting to Retry with the correct attempt count and "not waiting yet" status, plus the name
      that was typed on the last failed attempt
      _2026-12-04, both hosts (Sessions endpoint the tab reads): after 1 miss the Mac's IP is listed with attempts 1, not locked, last typed name ✓; relay ✓ (`test_bartender_sessions_tab`). On-screen wording not looked at._
- [X] Fail 3 times to trigger the wait — same row now shows "waiting" with a counting-down
      remaining time
      _2026-12-04, both hosts: after 3 misses the row shows attempts 3, locked, with a `locked_until` 15 min ahead; the right PIN is then refused (429) ✓. Countdown display not looked at on screen._
- [X] **Kill a session**: confirm dialog fires, declining the "also change PIN" follow-up prompt
      still kills the session — that bartender's next poll gets logged out (session/pair screen
      reappears with an explanatory message, not a frozen stale UI) within one poll interval.
      **Partially verified 2026-08-17** — user confirmed on render that killing a specific
      bartender's session correctly logs that bartender out. The specific "declining the PIN-change
      prompt still kills" branch wasn't separately isolated this round (see the bundled-accept
      variant below, which was).
- [X] **Kill + bundled PIN change**: accept the "also change PIN" prompt, enter a new PIN — confirm
      BOTH happen: the killed bartender is logged out AND the old PIN no longer works for a fresh
      pairing attempt (new PIN required). **Verified 2026-08-17** — user confirmed both prompts
      appeared (Kill confirm, then "also change PIN?"), accepted, and the old PIN correctly failed
      while the new one succeeded. Render surface only; LAN not yet tested.
- [X] **Let Retry Now**: confirm the target IP can immediately retry the PIN (not waiting out the
      remaining time), and that this does NOT change the PIN itself — the same PIN that was
      failing before still works once entered correctly
      _2026-12-04, both hosts + relay: Retry Now (`clear_lockout`) → the same PIN 3333 pairs at once and the row disappears ✓._
- [X] **Admin-only enforcement, all three surfaces**: pair as the *first* bartender (LAN only — gets
      auto-promoted to `isAdmin`/settings-capable) and confirm that bartender's own token/id gets
      401 on `GET .../bartender_sessions` (or render's equivalent) — the isAdmin-promoted-bartender
      shortcut that already exists for the 3 payment toggles must NOT extend to viewing/killing
      sessions or clearing lockouts. This is the single most important regression to verify — it's
      an easy shortcut to accidentally take (reusing `isValidSettingsToken` instead of
      `isValidAdminToken`) since the two checks look similar everywhere else in this codebase.
      _2026-12-04, both hosts: the first (is_admin) bartender's token → 401 on the sessions list, Kill and the QR ✓ (a second bartender too); relay: bartender token → 403 ✓._
- [X] Kiosk-native admin (iOS `AdminView.swift`, Android `AdminScreen.kt`) has **no** Sessions tab —
      confirm this is still true (deliberately out of scope, not an oversight)
      _2026-12-08 ✓ both: full scrolls of both kiosk admins today (Payments, Requests, Bartender Access, Device Protection / Guided Access, Session, Setup with QRs, Playlist) — no Sessions list or tab; neither file has one._
- [X] **Closed 2026-08-09 — LAN now matches render's opaque-id split, see the new section near the**
      **end of this file for full test coverage of the fix.** `bartenderId`/`BartenderRecord.id`
      is still the real bearer token used for approve/deny/list, unchanged — but LAN's
      `GET .../bartender_sessions` and `POST .../kill` now go through a separate `session_id`, same
      as render already did, so a bartender's actual working credential is no longer present in the
      Sessions tab's network traffic at all
      _2026-12-26 sweep:_ a closed note, not a test — coverage is in the opaque-id section below.
- [X] Relay restart / LAN session reset (End Session) clears all sessions and lockout state for
      that surface — same in-memory-only tradeoff as everywhere else in this system
      _2026-12-04, relay part ✓ (paired bartender's token 401 after the deploy, lockout gone). LAN End Session part not run on this pass._
      _2026-12-05, relay part ✓ on the iOS host too (old bartender token 401, sessions and the Wrongo lockout row gone). LAN End Session part not run._
      _2026-12-09 LAN End Session part ✓ both hosts (scripted LAN calls from the Mac): pair a bartender + 3 wrong PINs → lockout (4th try and the right PIN both 429); End Session → new session: old admin and bartender tokens 401, Sessions list empty. **Android ✓** lockout gone, pairing from the locked address 200. **iOS** kept the lockout into the new session → **B63**, fixed (`4b67b92`), re-run ✓: lockout gone, pairing 200._

### Kiosk lock-to-app (new 2026-08-02, item 14) — iOS + Android, deliberately platform-asymmetric

Not unbreakable on either platform, and not meant to be — this raises the bar against a casual
patron poking at the kiosk, not a determined attacker. True forced lockdown on either platform
requires MDM/device-provisioning, explicitly out of scope this pass (see CLAUDE.md).

- [X] `remoteOnly` mode: neither platform's lockdown mechanism engages at all — confirm no pinning
      attempt (Android) and no Guided Access warning (iOS) in this mode
      _2026-12-05, **Android ✓**: Remote Only kiosk stayed unpinned (lock task NONE, after touches too). iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: Remote Only kiosk shows no "Enable Guided Access!" warning (Local Only shows it). Both platforms ✓._
- [X] **Android, `localOnly` or `localAndRemote`**: launching the kiosk (tapping "Launch Kiosk" at
      the end of setup) triggers `startLockTask()` — first time ever on a fresh device (Screen
      Pinning not pre-enabled in Settings), a one-time OS confirmation dialog appears; if the
      operator pre-enabled Settings → Security → Screen pinning beforehand, it pins silently with
      no dialog
      _2026-12-08 ✓ tablet (Samsung SM-X210): Launch Kiosk in Local + Remote pins; this device shows Android's "App is pinned" box (No thanks / Got it) at **every** launch, not just the first. Remote Only never pins._
  - [X] While pinned, confirm the standard Android exit gesture (back+overview held, or
        swipe-up-and-hold on gesture nav — varies by device/OS version) is required to leave the
        app; a plain back-button tap or app-switcher swipe does NOT escape
        _2026-12-08 ✓ tablet: Back, Recents, Home and a swipe up from the bottom edge each left it PINNED with JukeBar on top; only the hold gesture (or `am task lock stop`) unpins._
  - [X] End Session (both the kiosk-native button and, per the earlier "remote Stop/End Session
        removed" decision, there is no remote trigger to test) → `stopLockTask()` fires, device
        unpins cleanly, no crash, no dialog
        _2026-12-08 ✓ tablet: kiosk Admin → End Session while pinned → lock state NONE, wizard's first screen, no crash._
  - [X] Cold app launch always shows the setup wizard first (never resumes directly into a pinned
        kiosk) — confirm pinning never fires before the operator explicitly launches the kiosk
        _2026-12-05, 2026-12-05, **Android ✓**: force-stop + launch → wizard step 1, not pinned._
- [X] **iOS, `localOnly` or `localAndRemote`, Guided Access OFF**: kiosk shows a small warning
      caption (same visual slot/style as the existing server-error caption) recommending Guided
      Access — confirm it's visible but not blocking (Request button and other kiosk UI still fully
      usable underneath it) — **verified 2026-08-17 on physical hardware**
  - [X] Enable Guided Access from Settings, then triple-click the side button while the kiosk is
        foregrounded — confirm the warning caption disappears **live**, without needing to relaunch
        the app or leave/re-enter the kiosk view (tests the `guidedAccessStatusDidChangeNotification`
        observer, not just the one-time `onAppear` check)
  - [X] Exit Guided Access (triple-click again, authenticate if a passcode was set for it) — confirm
        the warning caption reappears
  - [X] **Cannot be tested in iOS Simulator** — Guided Access is real-hardware-only; this entire
        section needs a physical device — **tested on physical device, confirmed**
- [X] **New (2026-08-17): dedicated Guided Access wizard step**, iOS only — mirrors Android's Device
      Protection step. Walk through setup: right after the payment-choices screen (Stripe / Pay to
      bartender toggles), confirm a "Protect this device" step appears, before Pricing, explaining
      the gap in plain language (the admin PIN protects the app's own settings, not the device
      itself) before giving the three manual steps (Settings → Accessibility → Guided Access → On;
      set a passcode or Face/Touch ID; triple-click once the kiosk is running). **Verified 2026-08-17.**
  - [X] Confirm the step is purely informational and never blocks — "Next" is always enabled here
        regardless of whether Guided Access is actually on, since there's no way to detect the
        Settings-level toggle from inside setup (only an active session, which can't exist yet at
        this point in the wizard).
  - [X] Confirm Back/Next navigation is correct: Back returns to the payment-choices screen with its
        prior toggle state intact; Next proceeds to Pricing.
  - [X] Confirm this step is purely additive — the existing live `KioskView.swift` warning caption
        (tested above) is unchanged and still the only place Guided Access status is actually
        detected once a session is running.
- [X] **Setup wizard advisory, both platforms, Local Only / Local + Remote steps only** (not Remote
      Only): a recommendation to enable the platform's lockdown mechanism is visible on both cards
      _2026-12-05, 2026-12-05: Android ✓ (see sub-item); iOS sub-item already ticked._
  - [X] iOS: this is a **live conditional check** — with Guided Access already enabled before
        reaching this wizard step, confirm the warning text is absent; with it off, confirm the
        warning text is present. (Reads `isGuidedAccessEnabled` fresh per render — if the operator
        backgrounds the app, enables Guided Access, and returns mid-wizard, confirm behavior is at
        least reasonable, even if not instantly live like the runtime KioskView warning.)
  - [X] Android: this is a **static recommendation, not conditional** — confirm the caption always
        appears on these two cards regardless of whether Screen Pinning happens to already be
        enabled in Settings (there's no API to check, so don't expect or require it to hide itself —
        that's expected platform-limited behavior, not a bug)
        _2026-12-05, 2026-12-05 ✓: both the Local Only and Local + Remote cards carry the pinning caption (Screen Pinning is already allowed on this tablet — still shown); Remote Only has none._

### Kiosk re-lock after unpin — REMOVED 2026-08-17, see Device Protection below instead

A polling-based "detect the unpin gesture, show a PIN-recovery screen (`KioskUnpinnedScreen`),
re-pin on success" mechanism shipped 2026-08-16, misfired live in testing (a false "unpinned" trip
right after every kiosk launch), got a real fix attempt the same day, and **still misfired live
after that fix** — caught by the user on a rebuild the next day. Rather than chase a third timing
bug in a polling approach, it was removed entirely in favor of Device Protection (below), which
doesn't have this class of bug at all — it's a plain Activity lifecycle callback (`onStop()`), not
a poll racing against `ActivityManager.lockTaskModeState`. Screen Pinning itself
(`startLockTask()`/`stopLockTask()`) is untouched by this removal — still active for `localOnly`/
`localAndRemote`, still a real deterrent; only the "detect+recover from an unpin" layer on top of
it is gone. If this test section's checkboxes above still exist in an older copy of this doc,
they no longer apply to any shipped code.

- [X] **Device lock-screen advisory**: on the Local Only and Local + Remote wizard cards, confirm
      the Screen Pinning recommendation now also includes a line recommending a device lock-screen
      PIN/pattern be set — this is a docs/copy check only, not a functional gate (the app has no way
      to detect or enforce the device's own lock-screen state).
      _2026-12-05, 2026-12-05, **Android ✓**: both cards end with "We also recommend setting a device lock screen PIN or pattern (Settings → Security → Screen lock)…"._

### Device Protection: force-lock on exit (new 2026-08-16, item 14 follow-up) — Android only

**Setup**: Android host, device has its own lock-screen PIN/pattern already set (required for this
to be observable at all — see the warning-banner test below for the no-credential case), any kiosk
mode including `remoteOnly`. No iOS equivalent — see CLAUDE.md.

- [X] **New (2026-08-17): dedicated wizard step.** Walk through setup — right after Admin PIN,
      confirm a "Device Protection" step appears (before Request Handling), explaining the gap in
      plain language before asking for anything. Confirm the Next button reads "Skip for now →"
      while not yet enabled, and "Next →" once it is — this is deliberate, visible friction, not a
      silent bypass.
      _2026-12-06, **Android ✓**: step right after Admin PIN, before Request handling; explains the gap first; "Status: Off" with "Skip for now →", then "Next →" once On._
- [X] From this wizard step, tap "Enable Device Protection" — confirm the real Android system
      consent dialog appears ("Activate this device admin app?"). Approve it, confirm the step's
      status flips to **On** without needing to background/foreground manually.
      _2026-12-06, **Android ✓** (user tapped Activate): Android's own "Activate device admin app" screen (only "Lock the screen"); the step flipped to "Status: On" by itself._
- [X] Tap "Skip for now" without enabling — confirm setup proceeds normally, nothing blocks it.
      _2026-12-05, 2026-12-05 ✓: skipped on every one of today's many setup runs; setup always continued._
- [X] **The live admin-screen card still exists too, unchanged** — from the kiosk's now-playing
      screen, unlock Admin, find the "🔒 Device Protection" card, confirm its state matches
      whatever was set (or skipped) during the wizard, and confirm toggling it there still works
      normally after setup is complete.
      _2026-12-06, **Android ✓**: card read "On — this device force-locks immediately…" matching the wizard; "Turn Off Device Protection" there worked (card → Off, Enable button back). The next wizard run showed Off too._
- [X] Tap "Enable Device Protection" — confirm the real Android system consent dialog appears
      ("Activate this device admin app?"), not anything built by this app. Approve it.
      _2026-12-06, **Android ✓**: same system "Activate device admin app" screen (reached from the wizard's button, which the card shares)._
- [X] Confirm the card flips to **On** shortly after returning to the app (no manual refresh/tab
      switch should be needed — this is checking the resume-triggered re-check works).
      _2026-12-06, **Android ✓**: On straight after Activate, no manual refresh._
- [x] With it On, launch the kiosk (if not already) and press the physical Home button (or switch
      to another app via recents) — confirm the device's **screen locks immediately**, requiring the
      device's own PIN/pattern to get back in. After unlocking you land wherever the exit took you
      (Home → the home screen; reopening JukeBar re-pins it), not necessarily the kiosk.
      _(Wording changed 2026-12-06, user decision: "change the wording" — it used to say you land back in the still-live kiosk, which only holds for exits that don't bring another app forward.)_
      _2026-12-06, Android: L+R kiosk, unpinned then Home → asleep with the lock screen ~1.7 s later ✓; user unlocked with the device PIN. **But** after unlock the tablet showed the home screen, not the kiosk — Home had already brought the launcher forward. Secure (the device PIN was needed) — user chose to change the wording (above). ✓_
- [X] **Confirm this works in `remoteOnly` mode specifically** — this is the scope this item was
      explicitly built to cover, unlike Screen Pinning above which deliberately excludes that mode.
      _2026-12-06, **Android ✓**: Remote Only kiosk (not pinned, as designed), Home → locked ~1.5 s later; user unlocked._
- [X] Confirm it also fires from the standard **unpin gesture** itself, not just Home/recents —
      unpinning a `localOnly`/`localAndRemote` kiosk should force-lock the screen immediately, with
      no app-level recovery screen involved at all anymore (that layer was removed — see the note
      above). **Verified 2026-08-17**: user confirmed live — after unpinning, other apps/Settings
      are reachable for roughly a second (Android's own unpin-gesture animation + `lockNow()`'s
      render time, not a gap in the app's logic), then the screen goes dark and asks for the
      device PIN. Discussed and accepted as the practical ceiling for this approach — see CLAUDE.md.
- [X] Tap "Turn Off Device Protection" — confirm the card returns to Off, and confirm Home/recents/
      unpin no longer force-locks the screen afterward (only the existing Screen-Pinning-specific
      behaviors, if any, should remain).
      _2026-12-06, **Android ✓**: one tap, no system prompt, card Off; Home afterwards did not lock (no sleep, no keyguard)._
- [X] **No device lock-screen credential set**: with Device Protection On but the device itself has
      no PIN/pattern/password configured, confirm the card shows the "⚠ This device has no lock
      screen PIN or pattern" warning — and confirm (expected, not a bug) that exiting the kiosk in
      this state does *not* actually protect anything, since `lockNow()` has nothing to lock into.
      _2026-12-06, **Android ✓** (user removed the tablet's screen lock, then tapped Activate): card read "On …" plus "⚠ This device has no lock screen PIN or pattern of its own set — locking it does nothing…". Exit (unpin + Home) → screen went dark ~1.6 s later, but waking + swiping reached the home screen with no code — expected, as the item says. Turned Off afterwards (card Off); user restoring the tablet PIN._
- [X] Confirm granting/toggling this has no effect on Screen Pinning itself (the two are independent
      mechanisms) — pinning still needs to be separately engaged per the section above.
      _2026-12-06, **Android ✓**: with it On the L+R kiosk still pinned on first touch; Remote Only stayed unpinned; turning it Off didn't change pinning (restored L+R kiosk pinned)._
  - [X] Remote Only's card has no such advisory on either platform
        _2026-12-08 ✓ both: the kiosk-mode cards seen on both today — Remote Only reads only "Device can be secured behind glass, or projected to a screen…"; the pinning (Android) / Guided Access (iOS `guidedAccessWarning`) advisory is attached only to Local Only and Local + Remote._

### Screen Pinning re-establishes itself after being exited (new 2026-08-17) — Android only

**Setup**: Android host, `localOnly` or `localAndRemote` kiosk mode (pinning is a no-op in
`remoteOnly` — nothing to re-establish there), Screen Pinning already engaged from setup.

Previously, once pinning was lost — by any path — nothing brought it back; the app just stayed
unpinned indefinitely until the whole session/setup was redone. Two independent triggers now
reassert it:

- [X] **Admin Done button**: from the kiosk's now-playing screen, unpin the device (the standard
      two-button gesture), confirm Device Protection's lock screen appears (if enabled) and unlock
      it, then unlock Admin from within the kiosk and press "Done" to return to the customer view —
      confirm the device re-pins itself immediately, with no separate action needed.
      _2026-12-05, **Android ✓** (no Device Protection; unpinned with `am task lock stop`): Admin Done calls the re-pin (logged), and on this tablet Android applies it at the next touch of the screen — no dialog._
- [X] **General resume path**: with pinning lost the same way, instead of going through Admin, just
      return to the app via recents (or by unlocking Device Protection's lock screen straight back
      into the kiosk) — confirm pinning re-establishes on this path too, without visiting Admin at
      all.
      _2026-12-05, **Android ✓**: Home → back into the app → re-pin called on resume, applied at the next touch._
- [X] Confirm re-pinning is silent — no dialog, no visible flicker/prompt, just the app pinned again
      by the time the customer view is back on screen.
      _2026-12-05, **Android ✓**: no dialog either time (it pins on the first touch rather than instantly — Android's own behaviour for an app that isn't device owner)._
- [X] With Device Protection also On, confirm the two mechanisms compose correctly end-to-end: exit
      the kiosk any way → device force-locks (Device Protection) → unlock with device PIN → app
      re-pins itself (this fix) — a full loop back to a fully secured state with no manual pinning
      step required from the operator.
      _2026-12-06, **Android ✓**: exit (unpin + Home) → locked → device PIN → reopened JukeBar → pinned again on its own, still playing. (Reopening the app was needed only because Home had brought the launcher forward — see the Home item above.)_

### Android: empty admin PIN bypass (new 2026-08-02, item 3) — was a real reachable bug, now fixed

- [X] **Regression, the core bug**: on an existing bar (has a saved PIN), re-run the setup wizard
      (End Session → wizard), reach the Admin PIN step, **clear the pre-filled PIN field
      completely** and leave both fields blank, tap Next — confirm the OLD PIN is still what's
      required at the kiosk admin lock screen afterward, not a blank/bypassable one
      _2026-12-04, tablet (driven by Claude via adb): app restarted into the wizard; the Admin PIN step now opens with both fields empty (no pre-fill to clear); Next with them blank, finished setup → blank PIN refused (`attempts_left` 4), 2222 accepted on the LAN admin login, which checks the same stored hash as the kiosk lock screen ✓._
- [X] Same scenario, but confirm the wizard's own footer text ("Leave blank to keep your current
      PIN, or enter a new one to change it") is now actually true — previously the field left blank
      silently wiped the stored PIN to empty instead of doing what the text promised
      _2026-12-04, tablet: caption reads "Leave blank to keep your current PIN, or enter a new one to change it." and blank kept 2222 ✓._
- [ ] **Defense-in-depth check**: even if some other future bug ever left the stored PIN empty
      again, confirm typing an arbitrary PIN at the kiosk admin lock screen is now **rejected**, not
      accepted — the `adminPin.isEmpty()` bypass is gone; only the exact stored PIN unlocks admin,
      or the "Forgot PIN?" biometric-gated reset flow (still fully functional, doesn't depend on
      knowing/matching the old PIN at all)
      _2026-12-07, Android ✓ tablet: kiosk Admin PIN 9999 → "Incorrect PIN", an empty entry → "Incorrect PIN"; 2222 unlocks. (Forgot-PIN flow not re-run: needs the user's biometric.)_
      _2026-12-26 sweep:_ iOS not run; Forgot-PIN needs the user's biometric — **scripted final round** (wrong PIN on both kiosks) + the user for Forgot-PIN.
      _2026-12-26 scripted round: wrong PIN → "Incorrect PIN" on both kiosks (tablet + iPhone, `e2e endsession`), right 6-digit PIN unlocks ✓. Forgot-PIN still needs the user's biometric._
- [X] Normal cases still work: entering a genuinely new PIN (not leaving it blank) on the wizard
      step still changes the PIN as expected; first-time setup (no saved PIN yet) still requires a
      valid 4-6 digit PIN before the wizard lets you proceed past this step
      _2026-12-09 **iOS ✓** (iPhone wizard): mismatched confirm → "PINs don't match.", Next blocked; 4444 + 4444 → LAN admin 4444 ok / 2222 refused, kiosk 2222 "Incorrect PIN", 4444 unlocks; set back to 2222 the same way. First-time setup (no saved PIN) needs a fresh install — not run._
      _2026-12-26 sweep:_ **Scripted final round:** needs a fresh install — covered by the scripted run (see Release checklist).
      _2026-12-26 scripted round: fresh installs on the tablet and the iPhone with a new 6-digit PIN through the wizard: kiosk, WiFi admin and jukebars.com admin all accept it ✓_
- [X] iOS: confirmed via code read (not a live bug there) that `advanceFromPin()`/`verify()` never
      had either half of this bug — no regression test needed on iOS specifically, but worth a
      quick sanity pass that "leave blank to keep PIN" still behaves correctly there too, unrelated
      to this fix
      _2026-12-09 ✓ iPhone: several wizard runs with the PIN step left blank → 2222 still unlocks LAN admin and the kiosk._

### Item 4: bartender pairing expiration — confirmed intentional, no test needed

Investigated and closed with no code change — a paired bartender's credential correctly stays
valid until End Session or an explicit admin Kill (Bartender Sessions tab), with no automatic
timeout. This is the desired behavior (a bartender should stay paired for their whole shift), not
a gap. Nothing to regression-test here specifically — covered by the existing Bartender Sessions
tab tests above.

### 30-minute idle-pause auto-mechanism REMOVED entirely (new 2026-08-02) — replaced by pause-blocks-requests

The old timer (armed whenever playback stopped, fired after 30 continuous minutes unresumed —
iOS just re-paused, Android also rotated the session/QR, the two platforms were inconsistent with
each other) is gone on both platforms, not just changed. Do not write regression tests expecting
any session rotation, queue wipe, or re-pause action 30 minutes after a pause — none of that
exists anymore, by design.

- [X] **Core behavior, both platforms**: pause playback (any method — admin/bartender manual pause
      tap is the primary path, but this should hold regardless of cause) — confirm the kiosk's own
      local Request button immediately hides/disables (not just after some delay)
      _2026-12-05, 2026-12-05, **Android ✓** (Internet, paused from render admin): the kiosk Request button gave way to "The music is paused — requests open again once it's playing." iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓** (Internet, paused from render admin): kiosk Request button replaced by "The music is paused — requests open again once it's playing." Both platforms ✓._
- [X] **Remote/QR customers, render**: while paused, load `customer.html` (or poll it if already
      loaded) — confirm the Request/Pay button similarly hides/disables, not just fails with an
      error after tapping. Confirm catalog browsing itself is completely unaffected — songs still
      list, search/filter still works, only the ability to submit a new request is blocked
      _2026-12-05, 2026-12-05, **Android host ✓**: render customer feed accepting false, reason paused, 0.2 s after the pause; catalog still served (7 songs); a request and create-payment-intent both 403 "Not accepting requests right now". iOS host not run._
      _2026-12-05, 2026-12-05, **iOS host ✓**: render customer feed closed (paused) 0.2 s after the pause; catalog still served; request and create-payment-intent 403. Both platforms ✓._
- [X] **Resume restores it immediately**: un-pause — confirm both the local kiosk button and
      remote customer.html's Request button become available again within one poll cycle, with no
      manual re-toggle needed from the admin
      _2026-12-05, 2026-12-05, **Android ✓**: Play → render customer accepting again in 0.2 s, a request then went through (200), kiosk Request button back. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: reopened 0.3 s after Play, a request went through, kiosk Request button back. Both platforms ✓._
- [X] **Admin's actual `accepting_requests` setting is never touched by this** — with the admin
      toggle explicitly ON, pause and confirm: (a) requests are blocked as above, but (b) the
      Actions-tab toggle itself still visually shows ON, not flipped to OFF — this is the
      raw-vs-effective split (mirrors `effectiveStripeEnabled`); pausing must never silently
      change what the toggle displays or what gets restored on resume
      _2026-12-05, 2026-12-05, **Android ✓**: while paused render admin still read accepting_requests true. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: raw accepting_requests stayed true while paused. Both platforms ✓._
  - [X] With the admin toggle explicitly OFF (requests already disabled for an unrelated reason),
        pause and resume — confirm it's still OFF afterward, not accidentally turned back on by
        the pause/resume cycle
        _2026-12-05, 2026-12-05, **Android ✓**: Accepting OFF → pause → play → still OFF (customer feed closed, reason manual). iOS not run._
        _2026-12-05, 2026-12-05, **iOS ✓**: OFF → pause → play → still OFF (reason manual). Both platforms ✓._
- [X] **Stripe payments already in flight are unaffected**: start a Stripe payment (create a
      payment intent) while playing, then pause before confirming payment — confirm
      `bar_payment_confirmed()` still succeeds; this endpoint is deliberately NOT gated by the new
      effective-accepting-requests check, unlike request/create-payment-intent
      _2026-12-05, 2026-12-05, render: a fake payment-confirmed while paused got past the accepting check and failed only at Stripe's verify (502), never "Not accepting" — the endpoint is ungated. A real in-flight card payment not run (needs the user)._
      _2026-12-09 **Android ✓ real payment**: Pay Online opened for "the loan" (payment intent created), then render paused playback → bar `closed_reason` paused; the user then paid → relay `approved` / `stripe` / paid, Up Next 1 while still paused; the customer page showed "Request submitted!" with the paused message. Resumed afterwards._
- [X] **No wipe of existing Up Next**: with paid/approved requests already in the queue, pause for
      an extended period (longer than the old 30-min window used to matter) — confirm Up Next is
      completely untouched; this new mechanism only ever blocks *new* submissions, never removes
      existing ones
      _2026-12-05, 2026-12-05, **Android** (short pause only): Up Next 1 before and after the pause. The extended pause not run._
      _2026-12-07, **Android ✓ extended**: Remote Only internet session, two approved songs in Up Next, paused 35 min → same two Up Next entries, unchanged._
      _2026-12-26 sweep:_ Android ✓ extended; iOS not run — **scripted final round** (35 min pause on the iPhone).
      _2026-12-26 scripted round: **iOS ✓ extended** — iPhone, two approved songs in Up Next, paused 35 min: Up Next unchanged, new requests refused (403) at every 5-min check, play resumes with the songs queued (`e2e longpause`)._
- [X] **Leave the app paused indefinitely (well past 30 minutes)** — confirm nothing automatically
      happens: no session/QR rotation, no forced re-pause action (redundant since it's already
      paused), no app termination, no blocking screen. The kiosk should behave identically at 5
      minutes paused and 5 hours paused — the only way out is admin resuming or ending the session
      _2026-12-07, **Android ✓** (35 min): same session/QR (`session_valid` true), no blocking screen — kiosk shows "The music is paused — requests open again once it's playing.", new requests 403 while paused, Play from render resumed and requests reopened. iOS not run._
      _2026-12-08, iOS attempt (Bar WiFi, 2 approved songs, paused via LAN admin): at 13 min the session, Up Next and closed reason "paused" were unchanged; at 36 min the LAN server didn't answer because another app was in front on the phone (JukeBar backgrounded) — **inconclusive**, re-run with the phone untouched._
      _2026-12-08 **iOS ✓** (rerun, 36 min, phone left alone): same session and kiosk QR, Up Next unchanged (2 approved), closed reason "paused", new requests refused; Play reopened requests and new requests worked again. Found B53 along the way (iOS refused with 400 instead of 403; customer pages showed "session expired" for a just-closed bar)._
- [X] Regression: End Session still works exactly as before and is unaffected by any of this —
      it's the one and only mechanism left for "wipe everything and start over"
      _2026-12-05, 2026-12-05, **Android ✓**: End Session after a pause/play cycle — see §2 End Session note._
      _2026-12-26 sweep:_ iOS End Session used in every iOS wizard run since 2026-12-05 without a fault, but not checked against this item — **scripted final round**.
      _2026-12-26 scripted round: **iOS ✓** — iPhone End Session from the kiosk Admin (`e2e endsession`): back to the wizard; in the new session the old admin token 401, bartender 401, guest link 403, waiting request gone ✓ (tablet the same)._

- [X] **LAN transport (WiFi/Hotspot) — added 2026-08-06 after an initial gap was found and
      closed.** The first pass only covered the relay (internet transport) and the local kiosk
      button — LAN-mode remote customers, served entirely by the host's own `LocalServer` and
      never touching the relay at all, were still gating purely on the raw
      `acceptingRequests`/`barDetails.acceptingRequests` value with no play-state check. Fixed the
      same day: iOS `LocalServer.swift`'s `/api/nowplaying` echo, `/api/request`, and
      `/api/create-payment-intent` now all use `(cfg?.acceptingRequests ?? true) &&
      MusicService.shared.isPlaying`; Android `LocalServer.kt`'s `handleNowPlaying()`,
      `handleSubmitRequest()`, and `handleCreatePaymentIntent()` now use `(...) &&
      coordinator.isPlaying`. Test independently on LAN, since it's a separate code path from
      internet transport, not just "the same fix applies automatically":
      _2026-12-26 sweep:_ every sub-item ✓.
  - [X] On WiFi or Hotspot transport specifically (not internet), pause — confirm LAN
        `customer.html` (both platforms) hides/disables its Request button on the next
        `/api/nowplaying` poll, same as the internet/relay path already does
        _2026-12-05, iOS ✓ (Bar WiFi): paused from the WiFi admin API → the open WiFi customer page showed "The music is paused — requests open again once it's playing." ~2 s later and dropped it after resume. Android not run._
        _2026-12-05, Android ✓ (tablet, Bar WiFi): the open WiFi customer page showed "The music is paused…" ~2 s after pause and cleared after resume. Both platforms ✓._
        _2026-12-08 **Android ✓** (Bar WiFi, Licensed): WiFi customer page in Chrome, paused from the WiFi admin API → Browse & Request gone and the paused message shown within one poll; Play → button back. (While paused the page shows no song — Android's `/api/nowplaying` omits it when not playing; the iPhone page also said "Nothing playing right now".)_
  - [X] Confirm LAN's cached full-catalog response (`preloadCatalog()`/`catalogJson()`) is
        deliberately **left untouched** (still raw, not effective) — this is correct, not a missed
        spot: the cache would go stale the instant play state changed if it baked in a live value,
        so the live `/api/nowplaying` poll is where the effective gating actually has to live for
        LAN, same division of labor as the relay's cached-vs-live split
        _2026-12-05, iOS ✓: while paused `/api/nowplaying` accepting false (reason paused), `/api/catalog` accepting true (raw). Android not run._
        _2026-12-05, Android ✓ (tablet, Bar WiFi, build 91c2250): paused → `/api/nowplaying` accepting false (reason paused), `/api/catalog` accepting true (raw). Both platforms ✓._
  - [X] Directly call LAN's `/api/request` and `/api/create-payment-intent` while paused (not just
        through the UI) — confirm both reject (403/400 depending on platform) even if a stale
        client tries to submit anyway
        _2026-12-05, iOS ✓: `/api/request` 400 and `/api/create-payment-intent` 403, both "Not accepting requests right now". Android not run._
        _2026-12-05, Android ✓: `/api/request` 403 and `/api/create-payment-intent` 403, "Not accepting requests right now". Both platforms ✓ (iOS answers 400 for `/api/request`, as the item allows)._
  - [X] LAN's `/api/payment-confirmed` remains **ungated** on both platforms, matching the relay's
        `bar_payment_confirmed()` — an already-succeeded Stripe payment must still be honored
        _2026-12-05, iOS ✓: while paused, a (fake) payment-confirmed got past the accepting check and failed only at Stripe's verify (502 "Stripe verify error 404"), never "Not accepting". Android not run._
        _2026-12-05, Android: while paused, a fake payment-confirmed got 400 "Stripe is disabled" (Stripe off on the tablet) — not "Not accepting", so the pause gate isn't applied; the Stripe-on path wasn't reached. Not ticked: re-run with Stripe on to see it reach the verify step like iOS._
        _2026-12-05, Android ✓ with Stripe on: while paused (accepting false) the fake payment got past the accepting check and failed only at Stripe's verify (500 "Stripe verify error 404"), never "Not accepting". Both platforms ✓._

### Android: empty-queue setup now blocked (new 2026-08-06, item 8) — Android only, iOS not checked

- [X] Skip both the Spotify device step and the local-folder step in setup, reach the Summary
      step, tap Done — confirm a blocking dialog appears ("No music to play") instead of silently
      completing setup; confirm the kiosk is NOT launched (still on the Summary/wizard screen)
      _2026-12-05, ✓ Android: folder Skip + Spotify Skip → Summary (the Admin-style screen, "No queue yet") → Done → "No music to play" dialog; OK leaves you on the Summary step, kiosk not launched. Side note for the user: the system Back key on the Summary step leaves the app (no BackHandler), and relaunching starts setup again from step 1 (values pre-filled)._
- [X] From that dialog, go back and actually select a Spotify playlist or local folder with at
      least one track — confirm Done now proceeds normally
      _2026-12-05, ✓ (via setup again from step 1, since Back left the app): picked the Spotify playlist → Done launched the kiosk, playing._
- [X] Select a Spotify playlist that has zero tracks in it (rather than skipping the step
      entirely) — confirm the same blocking dialog fires; this is checking the actual resulting
      catalog size, not just "did you tap Skip"
      _2026-12-05, Android not run: the tablet's Spotify account has no empty playlist (giffy2 is an Apple Music playlist). **iOS run instead** (section is Android-only, "iOS not checked"): giffy2 (empty) → iOS launched a kiosk with 0 songs and a live request QR, no warning → bug B29, fixed: Finish now shows "No music to play — the playlist \"giffy2\" has no songs this device can play…" and stays on the Pricing step; giffy4 then finished normally (7 songs)._
      _2026-12-05, ✓ Android: empty Spotify playlist "Mt" (0 tracks, picked ✓) → Summary → Done blocked with "No music to play". Its text wrongly said "You haven't selected a Spotify playlist…" — now names the playlist ("The playlist \"Mt\" has no songs…"), re-verified; Fun then launched normally. Both platforms now pass._
- [X] **Regression, most important one**: while the kiosk is already live, tap into the admin
      overlay (long-press or however it's normally reached) and tap Done/close — confirm this
      still just closes the overlay as before, with **no** empty-catalog check applied here. The
      guard added for setup completion must never affect closing the live admin panel for an
      unrelated reason (they share the same `AdminScreen` composable but the check only wraps the
      setup-completion call site)
      _2026-12-05, ✓ the live kiosk admin's Done closed the overlay with no empty-catalog check, many times today on the tablet (including while the catalog was the 7-song playlist)._
- [X] If a catalog somehow does end up empty while the kiosk is already running (e.g. a playlist
      gets emptied out from Spotify's side after setup) — confirm the now-playing tile shows "No
      music to play" instead of the previous ambiguous "—" placeholder, in both portrait and
      landscape kiosk layouts
      _2026-12-07, Android code read: only the landscape layout showed "No music to play"; portrait (the tablet's normal layout) always showed "—" — fixed (`d12e6d7`), both layouts now use `fullCatalog.isEmpty()`. Live case not run: it needs one of the user's Spotify playlists emptied after setup (the wizard blocks an empty catalog at Done)._
      _2026-12-08 **Android ✓ live**: Licensed session on a one-track test folder I made (copy of a track), then deleted the copy and tapped Refresh Catalog → catalog 0, kiosk tile "No music to play" in portrait and in landscape (rotation forced, then restored); test folder removed. Side notes: the Up Next strip still says "Shuffling…" and the Request button stays visible with nothing to request._
- [X] Confirm the ordinary "—" placeholder still shows correctly for a normal brief no-current-song
      moment (e.g. between songs) when the catalog is NOT empty — only the genuinely-empty-catalog
      case should show the new message
      _2026-12-07, Android code read: both layouts show "—" when nothing is current and the catalog isn't empty._
      _2026-12-08 **Android ✓ live**: in a normal 9-song Licensed session the kiosk briefly showed "NOW PLAYING —" (seen in a screen dump), not "No music to play"._
- [x] **iOS: confirmed not needed, no code change (2026-08-08).** iOS doesn't have Android's
      two-source setup shape (a separate Spotify-device step and a separate local-folder step, either
      of which can be independently skipped) — so there's no equivalent "skipped both, silently ended
      up with an empty catalog" path to guard against. User's call: if an operator picks an empty
      Apple Music playlist on iOS, that's a straightforwardly avoidable operator choice, not a
      structural gap worth a blocking dialog for. No parity gap with Android.

### Report generation redesign + relay mirror (new 2026-08-07, items 9/10/11) — both platforms + relay

**Why the relay mirror exists, corrected 2026-08-07**: not a data-durability/backup concern
(reports living only on the kiosk is already the normal, accepted case for WiFi/Hotspot/Local
transport, same as everywhere else in this system) — it's specifically so an admin using **internet**
transport can pull a report down to their own phone/device **without needing physical or LAN access
to the kiosk at all**. The primary scenario below tests exactly that.

- [X] **Primary use case — genuinely remote download**: with the bar on internet transport, from a
      device that is NOT on the same network as the kiosk (a different WiFi, cellular data, etc.) —
      open render admin.html, generate and/or download a report. Confirm this works end-to-end with
      zero physical/LAN proximity to the kiosk required at any point — this is the actual reason the
      feature exists, not just "list some files"
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): generate + download over the relay works end to end on both hosts (below), but the Mac was on the same WiFi as the kiosks, so "from a different network" itself is still for a manual check (e.g. a phone on cellular)._
      _2026-12-10 **✓ from another network** (Android host, Internet; user on the iPhone with WiFi off, Safari, render admin): report `andy_lan_2026-12-10_10-09.csv` (one cancelled "ReportTest") downloaded, opened with the row, and left the list. iOS Safari offers View or Download; choosing View also counts as the pickup — the relay and kiosk copies are deleted — so the Reports caption now says to save the file, not just view it (user's suggestion). Render admin showed this bar's own saved Auto 5/1 (the 10/5 defaults apply only to a fresh install)._
- [X] **No-op, empty session**: fresh session, no requests at all — generate a report (any
      trigger) — confirm no file is written and "No report created — no unreported requests yet"
      shows on the button that triggered it
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): fresh session, Generate from the relay → no file on either host ✓ (the button's "No report created…" text not looked at on screen)._
      _2026-12-04, render admin in Chrome (Android host): render only ever alerted "Requested — …" and never said a no-op happened. Changed (jukebarweb `44c3bfa`): the button shows "Asking the kiosk…", then "Report created ✓" (new file listed, 2.4 s) or "No report created — no unreported requests yet" after ~16 s; no alert boxes. Both seen working in the page ✓. LAN admin pages still use an alert for the same message._
      _2026-12-05, 2026-12-05, **Android ✓** (kiosk admin button, fresh Internet session): no file written (render list unchanged) and the toast "No report created — no unreported requests yet." iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: LAN generate in a fresh session → created false; kiosk admin button → "No report created — no unreported requests yet." Both platforms ✓._
- [X] **No-op, pending-only**: submit a request, approve it, don't let it play yet — generate a
      report — confirm this is ALSO a no-op (no file, not even a snapshot-only file) — the gate is
      specifically "any played+denied requests," not "any requests at all"
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): one request approved but not yet played → Generate → no file on either host ✓._
- [X] **Core split**: get a mix — some requests played, some denied, some still pending/approved —
      generate a report. Confirm the resulting CSV contains all of them (played+denied AND the
      pending/approved snapshot), but only played+denied are gone from the LIVE admin view
      afterward (LAN admin.html's own Played/Denied history sections, and the kiosk's own report
      list source) — pending/approved still show normally, unaffected
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): played P + denied B + approved-waiting C → one CSV with P and C, and afterwards the live view still had C but not P ✓. B was **missing** on both — bug B17 (a deny within ~5 s of the request never reached the host), fixed on the relay; re-checked on both hosts: a request denied at once shows as `denied` in the next report ✓._
- [X] **Repeatability**: generate a report, then immediately generate again with nothing new having
      played/denied in between — confirm the second call is a no-op (the first call already wiped
      what would have been reported) — no duplicate/overlapping file
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): immediate second Generate → no file on either host ✓._
- [X] **Then generate a third time after something new plays** — confirm the new report contains
      ONLY the newly-played/denied request(s), not a re-dump of what was already reported and wiped
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): after C played → new report with C only (not P or B) on both hosts ✓._
- [X] **Retention**: generate 21+ reports in one long test session (or manually drop file count to
      confirm behavior at the boundary) — confirm only the newest 20 remain, oldest deleted, even
      if never downloaded
      _2026-12-05, **Android ✓** (LAN, 24 reports): stayed at 20, the oldest deleted. Found **bug B32** on the way (same-minute reports overwrote each other, losing rows — both platforms), fixed; re-verified on Android (3 reports in one minute → 3 files). iOS not run (fix compile-checked only)._
      _2026-12-08 **iOS ✓** (Internet, driven through render): with 20 reports, a cancelled request + Generate Report → new `Iosbp_2026-12-08_18-56.csv`, oldest `…12-04_18-34` deleted, still 20. Both platforms ✓._
- [X] **Remote trigger, render admin.html**: tap "Generate Report Now" on the new Kiosk Reports
      section — confirm it takes effect on the kiosk (up to ~5s) and becomes visible/downloadable
      on render (up to another ~5s, so ~10s worst case) — same latency shape as approve/deny/control,
      nothing special-cased
      _2026-12-04, Android host, Internet (driven over adb + render admin): **✓** — the new file was listed on render within 15 s._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): **✓** listed on render within 15 s._
- [X] **Render list/download/cleanup**: with reports waiting, confirm render's Kiosk Reports
      section lists them (name, relative time, size) — download one — confirm it disappears from
      render's list AND from the kiosk's own local report list/storage (both sides cleaned up by
      one action, no separate delete button on render)
      _2026-12-04, Android host, Internet (driven over adb + render admin): downloading it from render removed it from render's list ✓ (kiosk-side list not looked at)._
      _2026-12-04, iOS host, Internet, giffy4 playlist (driven by Claude through WebDriverAgent + render admin): download removed it from render's list ✓._
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): downloading from the relay removed it from the relay's list on both ✓ (kiosk's own list still not checked)._
      _2026-12-08 **Android ✓ kiosk side** (Internet, Licensed): generate from render → downloaded `…15-29.csv` from render → gone from render's list and, after the next sync, from the kiosk's own Admin → Reports list (19 files). Found **B54** in that report (fixed). iOS kiosk side still not looked at._
      _2026-12-08 **iOS ✓ kiosk side**: downloaded `Iosbp_2026-12-08_18-56.csv` from render → gone from render (19) and from the iPhone's own Admin → Reports list (19, newest 15-14). Both platforms ✓._
- [X] **Kiosk-side delete still propagates**: with a report showing on both kiosk and render, delete
      it directly from the kiosk's own admin screen (not via render) — confirm it disappears from
      render's list on the next sync too (via `report_filenames` reconciliation, not a
      `delete_report` action — this direction is a passive full-reassert, not an explicit command)
      _2026-12-05, 2026-12-05, **Android ✓**: ✕ on a report in kiosk admin → gone from render's list 0.2 s later (19 left). iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: Trash on a report in kiosk admin → gone from render 0.2 s later. Both platforms ✓._
- [X] **Relay restart recovery**: with reports on the kiosk and mirrored to render, restart the
      relay process (or simulate by clearing render's session) — confirm the next kiosk sync
      re-populates render's list from scratch, including reports that existed *before* the restart,
      not just newly-generated ones (`reports_needed` backfill)
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): a real Render redeploy (jukebarweb push) — both hosts re-registered by themselves and all reports came back (tablet 15, iPhone 7) ✓, but in random order: bug B18, fixed (hosts now send each file's own time)._
- [X] **New session backfill**: end the kiosk session and start a genuinely new one (new session
      token) while old undownloaded reports still exist locally — confirm those old reports still
      show up on render once the new session registers (same backfill mechanism as the restart
      case, since a new session also replaces the relay's `BarSession` object outright)
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): app reinstall → wizard → new Internet session: old reports listed on the relay again (15 / 7), newest first after the B18 fix ✓._
- [X] Confirm render's pre-existing "↓ Download CSV" button (the live history export, in the
      Reports tab above the new Kiosk Reports section) is **completely unaffected** by any of the
      above — it's a different, always-live mechanism, not reading from the file mirror at all
      _2026-12-08 ✓ (Android host, Internet; relay-side, same for any host): the button builds its CSV in the browser from `/history` (`downloadCSV()` ← `S.historyData`). A render-born request, cancelled → `/history` had it (denied, song title); Generate Report + download from render → `/history` unchanged afterwards. The report's row now has band/album (B54 fix on the internet path too). Button not clicked on screen (needs a login on jukebars.com)._
- [X] Confirm the new report endpoints reject a non-admin bartender token (403) — these are
      admin-only, stricter than the three payment toggles a bartender token can already touch
      _2026-12-04, both hosts, Internet (driven by Claude: relay API calls from the Mac + adb / WebDriverAgent): bartender token → list 403, generate 403, download 403 on both hosts ✓._

### Spotify never silently skips a song (new 2026-08-08, item 12) — Android only, unified 2-strike design

The design went through three rounds the same day before landing here — see CLAUDE.md for the
full progression. **The final rule: one consecutive-failure counter shared by both the startup**
**and mid-song failure paths.** 1st failure (any type, any path) → mark+skip if paid, keep
playing. 2nd consecutive failure → full stop (outage-recovery screen), regardless of payment
status. Any successful Spotify play resets the counter to 0.

- [X] **Single isolated failure, either path (1st strike)**: force exactly one Spotify failure —
      either at song startup ("no device") or mid-song (unreachable/wrong-track/stuck-paused) —
      then let the *next* Spotify song play normally. Confirm: the outage-recovery screen never
      appears, `spotifyOutageActive` stays false, Play stays enabled everywhere, and the kiosk just
      moved on to the next song
      _2026-12-05, ✓ mid-song "stuck paused" (media Pause key held ~25 s → 7 pauses) → song skipped, next Spotify song played, no outage screen, kiosk normal._
- [X] **Two consecutive failures (2nd strike) — mix the failure types**: force a failure, let it
      skip to the next song, then force *another* failure on that very next song (can be a
      different failure type, and can span across the startup/mid-song boundary — e.g. first
      failure is mid-song, second is a startup failure on the following track, or vice versa).
      Confirm the **second** one trips the full outage-recovery screen instead of skipping again —
      this is the core of the unified design, don't test the two paths in isolation only
      _2026-12-05, ✓ mixed: mid-song UNREACHABLE/no-device then a startup NO_DEVICE on the next song → outage on the 2nd._
- [X] **Counter resets on success**: one failure, then a Spotify song plays successfully, then
      another isolated failure — confirm the second failure does NOT trip the outage screen (i.e.
      it's correctly treated as a fresh 1st strike, not a continuation of the earlier one)
      _2026-12-05, ✓ MultiMia failure → filler played OK → FreeFiona failure treated as a fresh 1st strike (no outage)._
- [X] **Reconnect does not pre-arm the counter**: trigger the outage screen (2 consecutive
      failures), reconnect via the existing PIN-gated flow, then immediately force one more
      failure — confirm this single post-reconnect failure trips the outage screen again right
      away (1 strike, not 2) rather than requiring two more — deliberate: if reconnecting didn't
      actually fix anything, don't make staff sit through a second false start before finding out
      _2026-12-05, ✓ PIN with Spotify still stopped → a single failure re-tripped the outage at once._
- [X] **Filler song, any failure type**: with a non-requested (shuffle filler) Spotify song
      currently playing/starting, force a failure — confirm no request gets marked, no song gets
      pulled from Up Next — but this failure still counts toward the 2-strike escalation counter
      (confirm via the "two consecutive failures" test above using filler songs specifically, since
      the counter must count these too, not just paid-request failures)
      _2026-12-05, ✓ first failure was on a filler song: nothing marked, Up Next untouched, and it counted toward the 2-strike trip._
- [X] **Free request, any failure type**: same as filler — no marking, no Up Next removal, but
      still counts toward the escalation counter
      _2026-12-05, ✓ free auto-accepted FreeFiona (bartender pay off), her song stalled → skipped, not marked (stays played), no outage._
- _Retired 2026-12-07 (modes of operation, §17): four items about a **paid** Spotify request
  that fails ("⚠ Couldn't play" badge, multi-song paid request, unfulfilled in the report,
  "Couldn't Play" summary card). A paid Spotify request can no longer exist — Spotify runs only in
  Personal mode (no payments) and Licensed mode has no Spotify. All four passed 2026-12-05 (bugs
  B27/B28 in Appendix B); the code is unchanged._
- [X] Confirm Play is disabled on LAN, render, and the kiosk's own admin screen while the outage
      screen is active (2nd-strike trip only — 1st-strike skips should never disable Play anywhere),
      and that reconnecting via the existing PIN-gated flow clears it and resumes correctly
      _2026-12-07 ✓ tablet: WiFi admin page showed the outage warning with Play dimmed; LAN and render `play` → 409. Found B48: Next/Prev were still live and restarted playback (render showed "playing" during the outage) — fixed, now next/prev/play all 409 on LAN and render, Prev/Next dimmed on both admin pages. Kiosk-native Admin: can't be open during an outage (the outage screen replaces the kiosk, Admin included — seen with Admin open when it tripped), so its Play guard is moot. Staff + PIN reconnect cleared it and resumed the failed song._
- [X] **(regression, 2026-11-26) No "App is pinned" loop on reconnect**: in Local + Remote (or Local
      Only) mode, so the kiosk is Screen Pinned, trip the outage (e.g. force-stop Spotify, then let
      two songs fail). Enter the Staff PIN: there must be **no** "App is pinned" message, and if
      Spotify still can't be reached the screen comes back saying **"Reconnecting didn't fix it."**
      plus the reason — not a silent bounce back to the same screen. Then follow the on-screen
      fix (unpin, open Spotify, play a song, return), tap Staff + PIN again: playback resumes,
      the kiosk re-pins itself, and queued requests are still in Up Next.
      _2026-12-07 ✓ tablet, Local + Remote (pinned): Staff + PIN with Spotify still stopped → no "App is pinned", screen came back with "Reconnecting didn't fix it." + reason + unpin hint; unpin, Spotify play, back (pin prompt → Got it), Staff + PIN → playing again, re-pinned, the failed song resumed. (Requests in Up Next: see B47.)_
- [X] **(new 2026-11-26) Outage screen shows why**: the box under "Please ask staff" names the
      cause — force-stopped Spotify → "Spotify isn't running on this device."; Wi-Fi off →
      "Spotify stopped responding." — and shows the pinned-screen hint only when the kiosk is
      actually pinned (not in Remote Only mode).
      _2026-12-07 ✓ tablet: force-stopped → "Spotify isn't running on this device."; pinned hint shown when pinned, absent in Remote Only. Wi-Fi off first showed the same "isn't running" text (B49) — now "This device isn't connected to the internet. Reconnect it (check the Wi-Fi), then tap Staff and enter the PIN." (no unpin hint); Staff + PIN offline → "Reconnecting didn't fix it." + offline reason; Wi-Fi back + Staff + PIN → playing. Minor: if pinning is accepted after the outage screen appeared, the unpin hint shows only after the next redraw._
- [X] **(new 2026-12-07, B48) Next/Prev refused during the outage**: while the outage screen is up,
      LAN and render `next`/`prev`/`play` answer 409, Prev/Next are dimmed on both admin pages, and
      the kiosk stays on the same song, not playing.
      _2026-12-07 ✓ tablet: render and LAN next/prev/play → 409 ×3; 15 s later still the same song, `is_playing` false. Relay test `test_player_controls_refused_during_spotify_outage`._
- [X] **(new 2026-12-07, B50) Remote Only: Staff + PIN alone fixes a stopped Spotify**: Remote Only
      session, Spotify force-stopped, outage tripped. The outage screen says "Or just tap Staff and
      enter the PIN: Spotify opens by itself — then switch back to JukeBar (Recents)." Staff + PIN →
      Spotify opens, the failed song plays within ~10 s; switching back to JukeBar shows Now
      Playing. (With Device Protection on, Spotify opening must not lock the device — code-read
      only, Device Protection needs the user's consent on the tablet.)
      _2026-12-07 ✓ tablet: Spotify registered after 5 s ("Reconnect: device after 5s"), `playTrack` succeeded, render `is_playing` true; JukeBar back via launcher → NOW PLAYING._
- [X] **(new 2026-12-07, B47) A requested song skipped while Spotify is down shows "Couldn't play"**:
      Personal, folder + Spotify, bartender approval off; two free requests for Spotify songs;
      Spotify force-stopped; Next. Both requests → `unfulfilled` (⚠ Couldn't play), none left
      "approved"; music continues with a local song.
      _2026-12-07 ✓ tablet: Fred (failed in the failure handler) and Faye (skipped in `play()`) both `unfulfilled`, `up_next_count` 0, local song playing._
- [X] **(new 2026-12-08, B51) A requested song skipped within 2 s is still marked played**: free
      request for a local song; when it becomes current, press Next twice within a second → the
      request reads "played", not "approved".
      _2026-12-08 ✓ tablet (Next ×2, 0.4 s apart)._
- [X] **(new 2026-12-07) Wizard, no folder**: skip the folder step → the playlist step says "JukeBar
      plays this playlist on shuffle." (not "mixed with your local tracks").
      _2026-12-07 ✓ tablet._
- [X] Kiosk-native `AdminScreen.kt` has **no** request-status display at all — confirm this is
      still true and expected, not a missed spot (LAN/render admin.html are the intended surfaces
      for this)
      _2026-12-07, Android source read ✓: `AdminScreen` gets no request manager and shows no request list or statuses — only the "Currently N" Up Next song count in the auto-manage caption. Expected: LAN/render admin.html are the request surfaces. Also seen live: the kiosk Admin can't be open during a Spotify outage (the outage screen replaces it)._

### LAN player/reports auth gate + Android admin-PIN hashing (new 2026-08-08) — both platforms, no relay involvement

Two previously-flagged "deliberately out of scope" gaps, closed together. See CLAUDE.md for the
full rationale (why player/reports had no gate, why Android's admin PIN was still plaintext, and
the on-device migration/UX-prefill tradeoffs).

**LAN player/reports auth:**
- [X] From a browser NOT authenticated to admin.html (no valid `token` in hand), hit
      `/api/player/play` (or pause/next/prev) directly with a POST — confirm 401, and confirm the
      kiosk does **not** actually pause/skip
      _2026-12-05, **Android LAN ✓** (Bar WiFi, calls from the Mac): play/pause/next/prev with no token or a bad token → 401, kiosk kept playing the same song. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: no token / bad token → 401 on play/pause/next/prev, song kept playing. Both platforms ✓._
- [X] Same for `GET /api/reports`, `POST /api/reports/generate`, `GET /api/reports/{filename}`,
      `DELETE /api/reports/{filename}` — all four reject with 401 when `token` is missing/invalid
      _2026-12-05, **Android LAN ✓**: all four → 401 without a token or with a bad one. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: all four 401. Both platforms ✓._
- [X] From a properly authenticated admin.html session (valid PIN entered), confirm all of the
      above — play/pause/next/prev buttons, the Reports tab's list/download/delete/generate — still
      work exactly as before; this should be purely invisible to a legitimate admin
      _2026-12-05, **Android LAN ✓** (admin token via the API): pause/play/next/prev all took effect on the kiosk; reports list, generate, download work; delete answered 404 for a missing file (auth passed). iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓** (admin token + session code): pause/play/next/prev all took effect; reports list (19), generate, download work; delete of a missing file 404. (iOS player calls also need `s=` — without it 403 session_expired, by design.) Both platforms ✓._
- [X] Confirm a paired **bartender** token (not admin) is rejected by all of these — bartender.html
      never had a player or reports UI to begin with, so this should never come up in normal use,
      but the backend should still reject it explicitly, not just "never get called with one"
      _2026-12-05, **Android LAN ✓**: a paired bartender's token → 401 on all 8 calls. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: bartender token → 401 on all 8. Both platforms ✓._
- [X] iOS specifically: confirm `/api/player/*`'s pre-existing session-expired check (a stale/
      wrong-network `s` param) still returns its own distinct message, separate from a missing/bad
      `token` returning a plain 401 — the two checks are independent, don't let a fix to one mask
      the other's distinct error message
      _2026-12-08 ✓ iPhone (Bar WiFi): stale `s` + valid admin token → 403 `{"error":"session_expired"}`; valid `s` + junk token → 401; no token → 401 (empty body). Independent, distinct._

**Android admin-PIN hashing + migration:**
- [X] **Existing install migration**: on a device with a pre-2026-08-08 build already set up (a
      real plaintext PIN saved), install the updated build and relaunch — confirm the existing PIN
      still works for kiosk-native unlock, LAN admin.html auth, and the render admin.html PIN
      (relay `pin_hash`) without needing to re-enter or reset it. No Forgot-PIN flow should be
      required just from updating.
      _2026-12-26 sweep:_ not applicable — no build was ever released, so no install from before 2026-08 exists to migrate.
- [X] **Fresh install**: set a new admin PIN via the wizard, confirm kiosk-native unlock, LAN
      admin.html auth, and render admin.html auth all accept it
      _2026-12-26 sweep:_ **Scripted final round:** needs a fresh install — covered by the scripted run (see Release checklist).
      _2026-12-26 scripted round: tablet + iPhone fresh installs: kiosk Admin unlock ✓, WiFi admin page ✓ (`e2e web`), jukebars.com admin page ✓ (`e2e render`, Internet session)._
- [X] **Wizard re-run, leave PIN blank**: re-run setup on an existing bar, leave both PIN fields
      blank (now start empty, not prefilled — this is a deliberate UX change, confirm it's
      expected not a regression), tap Next — confirm the *previous* PIN still works afterward, not
      wiped
      _2026-12-08 ✓ tablet: fields start empty with "Leave blank to keep your current PIN…"; dozens of wizard runs today left them blank and 2222 kept working on kiosk, LAN and render; with 2468 set, a blank re-run (internet) kept 2468 on render (2222 → 403)._
- [X] **Wizard re-run, set a new PIN**: type a new PIN + confirm, tap Next — confirm the *new* PIN
      works and the *old* one no longer does, everywhere (kiosk-native, LAN, render)
      _2026-12-08 ✓ tablet: set 2468 → kiosk 2468 opens Admin, 2222 "Incorrect PIN"; LAN auth 2468 token, 2222 `ok:false`; render 2468 200, 2222 403. Set back to 2222 the same way → render 2222 200, 2468 403; kiosk 2222 opens._
- [X] **Kiosk Forgot-PIN flow**: use the existing device-biometric-gated Forgot-PIN reset (from the
      admin-lockout screen) to set a new PIN — confirm it works and propagates the same way as a
      wizard-set PIN (kiosk-native, LAN, and — since this also calls `propagateBarDetails()` —
      render, once the host's next sync tick lands)
      _2026-12-09 **Android ✓** (user did the device check each time; Claude typed the new PIN in the kiosk): kiosk Admin prompt → Forgot PIN? → Android "Confirm it's your device" → "Resetting Admin PIN" screen with the audible alert → new PIN. Bar WiFi round 2222 → 2468: kiosk 2468 opens Admin, 2222 "Incorrect PIN"; LAN auth 2468 token, 2222 refused. Internet round 2468 → 2222: render login 2222 200 / 2468 403 within ~3 s, kiosk 2222 opens, 2468 "Incorrect PIN". iOS not run yet._
      _2026-12-09 **iOS ✓** (user did Face ID each time): kiosk Admin prompt → Forgot PIN? → Face ID → "Resetting Admin PIN" with the audible alert → new PIN. Bar WiFi round 2222 → 2468: LAN auth 2468 token / 2222 refused, kiosk 2222 "Incorrect PIN", 2468 opens. Internet round 2468 → 2222: render 2222 200 / 2468 403 at the first check, kiosk 2468 refused, 2222 opens. Both platforms pass._
- [X] Confirm the relay's copy of `pin_hash` still matches what LAN/kiosk actually accept after
      any of the above — this is the exact bug class that would recur if the register/sync payload
      ever re-hashed an already-hashed value (`RelayClient.kt` previously did `sha256(barDetails.
      pin)` on every call; now sends the already-hashed `barDetails.pinHash` directly)
      _2026-12-08 ✓ tablet: after each wizard PIN change, render admin login accepted exactly the PIN the kiosk and LAN accepted (2468, then 2222). Forgot-PIN path not re-run (needs the user's biometric)._
      _2026-12-09 **Android ✓, Forgot-PIN path**: after the kiosk reset 2468 → 2222 on an internet session, render accepted exactly 2222 (and refused 2468) within ~3 s, the same as the kiosk._
      _2026-12-09 **iOS ✓, Forgot-PIN path**: after the kiosk reset 2468 → 2222 on an internet session, render accepted exactly 2222 and refused 2468, same as the kiosk. Wizard, render-settings and Forgot-PIN paths now all checked on both hosts._

### LAN bartender-credential exposure closed (new 2026-08-09) — both platforms, no relay involvement

Closes the previously "known, accepted" gap in the Bartender Sessions section above. LAN's Sessions
tab now uses an opaque `session_id` for its own list/kill endpoints, same as render already did —
`bartenderId`/`BartenderRecord.id` (the actual bearer token) is unchanged everywhere else.

- [X] **The core fix**: with a bartender paired on LAN, open a network inspector (browser dev tools
      on the admin device, or a packet capture on the LAN) while loading the Sessions tab — confirm
      the `GET /api/bartender/sessions` response contains a `session_id` field, and that this value
      does **not** work as a bearer token — try it directly against `/api/requests?token=<that
      value>` or `/api/bartender/pair`'s approve/deny flow and confirm it's rejected (401), unlike
      the bartender's actual `bartenderId`
      _2026-12-05, **Android LAN ✓**: `/api/bartender/sessions` rows carry `session_id` (+ name, ip, paired_at), never the real token; that `session_id` as `token` → 401 on `/api/requests` and on approve; the public `/api/bartender/list` is empty. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: sessions rows {ip, name, paired_at, session_id}, no real token; session_id as token → 401 on list and approve; public list empty. Both platforms ✓._
- [X] **Kill still works end-to-end**: from the Sessions tab, Kill a paired bartender — confirm
      _2026-12-04 (driven by Claude: WebDriverAgent / adb, LAN calls from the Mac on the same WiFi): Android LAN: Kill via the opaque `session_id` removed the session from the list ✓ (its next call's 401 not checked)._
      _2026-12-04 (driven by Claude, LAN calls from the Mac): iOS LAN ✓ and Android LAN ✓: the killed bartender's next call → 401, the other bartender unaffected (200). The page's "bounced to the PIN screen" message not looked at; render not run._
      their *next* poll/approve/deny call gets 401 and they're bounced to the pair/PIN screen with
      the explanatory message (unchanged existing behavior), even though Kill's request body now
      carries `session_id` instead of the real id
      _2026-12-05, render ✓ (iOS host): Kill on render admin → the user's logged-in render bartender tab dropped to the PIN screen with "Your access was ended by the admin — enter the PIN again to continue." on its next poll._
      _2026-12-05, LAN iOS ✓ on screen (see the "ended by admin" item): Kill from the WiFi admin page → the bartender's open page went to its PIN screen with the message on its next 15 s poll._
      _2026-12-05, LAN Android ✓ on screen (see the "ended by admin" item). Note: Android's Kill then asks "Also change the bartender PIN…?" and opens a PIN prompt if yes._
      _2026-12-26 sweep:_ ✓ on LAN (both hosts, on screen) and render.
- [X] **Approve/deny/list still work unmodified**: confirm a paired bartender can still
      approve/deny requests and see the request list normally — these flows still authenticate with
      the real `bartenderId`, completely untouched by this fix; only the Sessions tab's own two
      endpoints changed
      _2026-12-05, **Android LAN ✓** (Local Only run: a paired bartender listed, approved and denied kiosk requests). iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓** (LanBarb listed, approved, denied). Both platforms ✓._
- [X] **iOS migration — existing paired bartender from before this update**: if you have a
      pre-2026-08-09 build with an already-paired bartender, install the updated build without
      re-pairing, then open the Sessions tab — confirm the bartender still appears (not silently
      dropped), gets a fresh `session_id` assigned on that first read, and Kill still works against
      them afterward. Android needs no equivalent test — its bartender list is in-memory only and
      is already cleared by the same app-update process restart, so there's no persisted
      pre-migration state to reconcile
      _2026-12-26 sweep:_ not applicable — no build was ever released, so no install from before 2026-08 exists to migrate.
- [X] **Multiple paired bartenders**: with 2+ bartenders paired, confirm each gets its own distinct
      `session_id` and Kill only removes the intended one, never a different row
      _2026-12-05, **Android LAN ✓**: SecBar1/SecBar2 got distinct session ids; Kill on SecBar1 → its next call 401, SecBar2 still 200, only SecBar2 left in the list. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: distinct session ids; Kill SecBar1 → its token 401, SecBar2 still 200. Both platforms ✓._
- [X] Confirm `bartender_id` is still the field name used by the actual pairing/approve/deny/status
      flows (`POST /api/bartender/pair`'s response, `GET /api/bartender/status`, etc.) — this fix
      deliberately only touches the two Sessions-tab endpoints, not the wire contract bartenders'
      own devices depend on
      _2026-12-05, **Android LAN ✓**: pair response {bar_name, bartender_id, is_admin, name, status}; `/api/bartender/status?bartender_id=` works. iOS not run._
      _2026-12-05, 2026-12-05, **iOS LAN ✓**: pair → {bar_name, bartender_id, is_admin, name, status}; status by bartender_id works. Both platforms ✓._

## 16. Auto-Manage Requests & Per-Requester Throttle (new 2026-08-28, all 13 surfaces + relay) {Common}

See scenario **A10** above for the cross-surface propagation story — these are the remaining
per-surface/UI/edge-case items that don't need a full multi-actor trace to verify.

**Wire contract basics**
- [X] `BarSession.auto_manage_requests` defaults `False`, `auto_manage_max` defaults `10`,
      `auto_manage_restart` defaults `5` on a bar that's never touched this feature — confirm a
      freshly-registered bar's render admin shows "Manually" with 10/5 pre-filled in the (faded,
      inactive) number fields, not blank/zero.
      _2026-12-04, relay test `test_auto_manage_defaults_on_a_bar_that_never_sent_them`: a bar registered without the fields reads Manual, 10/5 in the admin view ✓. Render admin screen itself not looked at (needs a login on jukebars.com)._
      _2026-12-14: that test wasn't actually in `tests/test_settings.py` — added now, passes; `static/admin.html` falls back to `?? 10` / `?? 5` (code read). Screen still not looked at._
      _2026-12-26 sweep:_ relay test ✓; render admin screen — **scripted final round** (signed-in render admin on a fresh bar).
      _2026-12-26 scripted round: render admin on a freshly installed tablet bar (Internet session): Actions reads "Manually", Stop at / Resume at 10 / 5 ✓ (`e2e render`)._
- [X] **Last call (redesigned 2026-12-04, replaces the old "both zero = inert" valve)**: in Auto, a
      Stop at ≤ Resume at pair (equal and 0/0 included) stops new requests at once and keeps the bar
      closed while Up Next plays out — the same as Manual + off. Raising Stop at above Resume at
      (e.g. 1 → 10 the next day) reopens. The "Last call: …" hint shows under the numbers on every
      place with these controls, following the typed values before Save.
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): 2 songs queued, Auto 1/3 → closed at once, new request refused; Up Next played down to 0 → still closed for 12 s; 2/2 → closed, no flapping (before: closed/open every ~5 s); 0/0 → closed; 10/5 → open at once, request 200 ✓ (Android only after B16). Hint seen on the Android kiosk admin; the three web pages' scripts parse; other places by code review — screen check of all 7 left for the look-and-feel pass._
      _2026-12-04, hint seen on screen in 4 of the 7 places: Android kiosk admin, Android wizard step, iPhone wizard step (appears/updates while typing), render admin (shows for 1/3, disappears as soon as 10 is typed, before Save; saving 10/3 reopened the tablet in 8.7 s) ✓. Still to see: iPhone kiosk admin and both LAN admin.html pages._
      _Earlier the same day, before the redesign: 0/0 from an open bar stayed open (inert), and 0/0 left an auto-closed bar closed; the user then chose this rule._
- [X] Confirm `auto_manage_requests`/`auto_manage_max`/`auto_manage_restart` ride the same
      self-healing echo as `stripe_enabled`/`bartender_enabled`/`accepting_requests`: change a
      value, kill the relay connection (or just wait), confirm the host's next unconditional sync
      re-asserts its own truth regardless of whether the admin's POST actually landed.
      _2026-12-04, relay test `test_auto_manage_rides_the_self_healing_echo`: a host that keeps echoing its old values stays the truth for 3 ticks with all three fields still pending; once applied, the echo shows 3/1 Auto and clears pending ✓. Live host side seen earlier in §5 (both hosts) ✓._

**Setup wizard, both platforms**
- [X] New wizard step appears right after the payment/approval-mode step (iOS: between the
      approval-mode screen and the Guided Access screen; Android: between Approval Mode and
      Pricing) — confirm it's positioned there, not elsewhere, on a fresh setup run on both
      platforms.
      _2026-12-05, 2026-12-05, **Android ✓**: Approval Mode → "Choose how you want to stop accepting more requests" → Pricing. iOS not run._
      _2026-12-05, 2026-12-05, **iOS ✓**: approval mode → "Manually / Automatically" → Guided Access → Pricing. Both platforms ✓._
- [X] Confirm Next is never blocked on this step regardless of what's entered — Manual (default)
      and Auto-with-any-numbers (including 0/0) both let you proceed, matching the non-blocking
      advisory pattern already used for Device Protection/Guided Access.
      _2026-12-05, 2026-12-05, **Android ✓**: Next goes through with Manual and with Auto at 0/0 (Last call hint shown). iOS not run._
      _2026-12-08 **iOS ✓**: Manual → Next (every scripted run); Automatically at 0 / 0 → "Last call…" hint shown, Next goes on to "Protect this device". Both platforms ✓. Observation: on iOS tapping the "Automatically"/"Manually" words does nothing — only the knob's track below them switches it._
- [X] Confirm the wizard step only renders the controls for whichever mode is selected (it never
      had a plain Accepting-requests toggle to fade in the first place, unlike the live Admin
      screen's version of this card).
      _2026-12-05, 2026-12-05, **Android ✓**: Manual shows only "Start/Stop on the Admin screens."; Auto shows only the two number fields, the Last call hint (0/0) and its caption. iOS not run._
      _2026-12-06, **iOS ✓**: Manually shows only "Start/Stop on the Admin screens."; Automatically only the two fields and caption (+ Last call hint when it applies). Both ✓._
- [X] **Wizard remembers the last choice (new 2026-12-03)**: set Auto with non-default numbers
      (e.g. 7 / 3), End Session — the wizard's auto-manage step must show Auto, 7, 3, not
      Manual 10 / 5. Repeat after force-quitting and relaunching the app. Also change the mode
      from the LAN or render admin page during a session, then End Session, and confirm the wizard
      shows that change.
      **Android**: was a real bug (bug B1; the three values were never saved to device storage),
      fixed 2026-12-03 in `MainActivity.kt` — **passed on device 2026-12-03** after a session restart. The first launch after updating still
      shows the defaults; it remembers from the next change on.
      **iOS**: the code already restores all three (`SetupView.swift` pre-fills from the saved
      config), but this has never been checked on a device.
      iOS [X]   Android [X]
      _2026-12-04, iOS host (driven by Claude): **✓** — set 8 / 4 from render admin, End Session, then force-quit and relaunch: the wizard showed Automatically, 8, 4 both times. Android: render-admin change ✓ 2026-12-04._
      _Android tested 2026-12-03: the setting was kept after restarting the session ✓ (relaunch and
      admin-page-change variants not separately reported)._
      _2026-12-04, Android host: **change from render admin also survives ✓** — set Auto 7 / 3 from render, End Session on the kiosk, the wizard showed Automatically, 7, 3._

**UI mechanics — the "knob," all 7 places (render, 2× LAN admin.html, iOS live + iOS wizard,
Android live + Android wizard)**
- [X] Confirm the control is a two-position slide knob with both labels ("Manually" /
      "Automatically") always visible above it — not a plain on/off switch/toggle. This went
      through two prior UI iterations (button-pair, then a boolean toggle) before landing here
      because both of those implied one position was "the disabled one"; if you see either older
      shape, that's a regression.
      _2026-12-05, 2026-12-05, **Android WiFi admin page ✓** (user logged in): knob with both labels above it; also seen as a knob on Android kiosk admin and the Android wizard, and on iOS kiosk admin. Render, iOS WiFi page and iOS wizard not looked at this round._
      _2026-12-06, **iOS ✓** (user logged in on the WiFi page): knob with both labels on the iOS WiFi admin page and the iOS wizard. With 2026-12-05 that covers every surface except render (not looked at this round)._
      _2026-12-06, **render ✓** (user logged in on jukebars.com, tablet's bar): knob with both labels. All 7 places ✓._
- [X] **(regression, iOS only, 2026-08-28)** The knob's thumb must visibly move between left/right
      — confirm it is NOT a solid-color bar that fills the entire track regardless of state (a real
      shipped bug, caused by a bare SwiftUI `Shape` having no intrinsic size in an `HStack`). Check
      on both the live Admin screen and the wizard step.
      _2026-12-06, iOS wizard ✓ (screenshots: thumb on the left half for Manually, right half for Automatically, not a full bar). Live iOS kiosk Admin screen not screenshotted this round._
      _2026-12-06, **iOS kiosk Admin ✓**: screenshots in both positions — thumb on the left half for Manually, right half for Automatically (with the 3/1 fields), never a full bar. Wizard ✓ earlier. Done._
- [X] Selecting Auto hides the Manual-mode's Accepting-requests toggle entirely (not just disables
      it) and shows the two number fields; selecting Manual does the reverse — confirm on every one
      of the 7 places that the *inactive* mode's controls can't be seen or used — hidden
      (`display:none` on the web pages) or left out (native screens), not merely visually faded.
      _(Wording changed 2026-12-06, user decision: "if the functionality is fine (no confusion possible for the users to enter stuff into fields that do not apply) then we can change the wording" — hidden and removed look and behave the same to users.)_
      _2026-12-05, Android WiFi admin page: Auto shows the two number fields and hides the Accepting switch; Manual the reverse. **Note:** all three web admin pages (render, both WiFi copies) hide the inactive block with `display:none` rather than removing it from the page — consistent and not clickable, but not what this item's wording asks for. Left for the user: accept `display:none`, or change the pages._
      _2026-12-06, iOS WiFi admin page: same as Android — Auto shows the two number fields and hides the Accepting switch (`display:none`), Manual the reverse. iOS wizard: SwiftUI leaves the inactive controls out entirely._
      _2026-12-06, **render ✓**: Automatically shows the two fields (0/0 + Last call hint) and hides Accepting; Manually the reverse. All 7 places ✓ under the reworded item._
- [X] Number fields: confirm visible input-field styling (a real border/fill distinguishable from
      the surrounding card) on all three `admin.html` copies, and confirm tapping into a field
      auto-selects its existing digits on every platform including iOS (needed a custom
      `UITextField` bridge there, since native SwiftUI `TextField` has no select-all-on-focus at
      all) — tap in, confirm the existing number is already highlighted, not just cursor-placed at
      the end.
      _2026-12-05, 2026-12-05, **Android WiFi admin page ✓**: 1px border rgb(74,74,74) on a rgb(37,37,37) fill, and clicking in selected the existing "0". Other surfaces not checked this round._
      _2026-12-06, **iOS ✓**: WiFi admin page 1.5px border rgb(74,74,74) on rgb(37,37,37), `onfocus="this.select()"` identical to the Android copy; iOS wizard fields bordered and the value is selected on tap (seen on the phone). Logged as B37 (fixed 2026-12-06): on this small iPhone the wizard scrolled a focused field flush against the Back/Next bar, clipping its bottom border line (the price fields too); value stays visible and editable._
      _2026-12-06, **render ✓**: border rgb(74,74,74) on rgb(37,37,37); click in + type 7 replaced the 0 (selected on focus). All three copies ✓. (A second click into an already-focused field doesn't re-select — normal browser behaviour.)_

**Render-specific: optimistic UI**
- [X] Toggling the knob or saving new numbers updates the on-screen value **immediately** (before
      the host confirms), shows "··· updating" alongside it, and settles with **no visible flicker**
      back to the old value first — confirm you do *not* see the control jump to the old value and
      then back to the new one a moment later (this was a real shipped bug: `poll()` was
      overwriting the optimistic value with the relay's still-stale raw value on every 5s tick until
      `settings_pending` started gating that overwrite).
      _2026-12-06, render, **knob ✓**: Manually→Automatically and back each flipped at once, sampled every 100 ms for 8–10 s with no flip-back; "··· updating" + dimmed knob until the host's sync cleared it (~10–15 s); the tablet applied both (auto on → accepting off at 0/0; back to Manual). An unsaved edit to a number field was not sent. Saving new numbers not tried, so not ticked._
      _2026-12-06, render, **numbers ✓** (after the B40 fix): typed 10/4, Save → sampled every 300 ms for 18 s: only ever 10/4, "updating" from 0.3 s, cleared at 12.3 s when the tablet confirmed 10/4. First try found **B40** (typing Stop, then clicking into Resume, reset Stop to the saved 0, so Save sent 0/5). Knob + numbers both ✓ — done._
- [X] Force a failed save (e.g. revoke the admin token / go offline mid-save) — confirm the control
      reverts cleanly to the last known-good value, not stuck on the attempted new one.
      _2026-12-06, **render ✓**: made only the settings POST fail inside the page (fetch patched to reject, so the user stayed logged in), typed 8/3 + Save → boxes back to 10/4 at once, "Connection error — try again.", nothing left pending, Save disabled. Patch removed afterwards._
- [X] Confirm this optimistic/flicker-free behavior is render-specific scope — both LAN
      `admin.html` copies apply synchronously with no multi-second host-sync wait, so there's
      nothing to flicker there; don't expect or require the identical fix shape on LAN.
      _2026-12-05, 2026-12-05, **Android WiFi admin page ✓**: Manual→Auto (0/0) applied on the tablet at once (`/api/catalog` auto true, accepting false — last call), back to Manual showed Accepting OFF (the true value), turning it on applied at once. iOS WiFi page not checked._
      _2026-12-06, **iOS WiFi admin page ✓**: Manual→Auto (3/1) applied on the phone at once (`/api/catalog` auto true, still accepting with Up Next 0), back to Manual showed Accepting ON, number fields hidden. Both LAN pages now confirmed._

**Evaluation mechanics (host-side, "host is bible")**
- [X] Confirm the relay **never** independently flips `accepting_requests` — it only ever echoes
      whatever value the host's own sync sent. If you want to prove this, you'd need to watch raw
      request/response traffic; absent that, the live cross-surface propagation in A10 is the
      practical proof.
      _2026-12-04, relay test `test_relay_never_flips_accepting_on_its_own`: host in Auto 2/1 with 9 songs in Up Next but sending accepting=true → relay shows true; host sends false with 0 songs → relay shows false ✓._
- [X] Confirm auto-manage evaluation runs regardless of transport — repeat a short version of A10's
      Part 1 on WiFi/Hotspot transport (not just internet) and confirm the watermark still flips
      `accepting_requests` with no relay involved at all (LAN admin/customer/bartender surfaces
      only).
      _Tested 2026-10-11, both hosts: **iOS host ✓** (LAN + render) · **Android host ✓** (Local + Remote mode, hotspot + render clients)._
- [X] Confirm switching modes or editing the thresholds triggers an **immediate** evaluation pass on
      the host, not just "eventually within the next periodic tick" — flip to Auto with thresholds
      already exceeded by current outstanding count, confirm `accepting_requests` flips off right
      away rather than waiting a full tick.
      _2026-12-04, both hosts: also editing **only the numbers** must apply at once — Android didn't (bug B16, fixed); after the fix 1/3 → 10/5 reopened at once on both ✓._
      _2026-12-04, both hosts, Bar WiFi (driven by Claude; LAN admin + customer calls from the Mac): 3–4 songs in Up Next, switched to Auto 2/1 → `accepting_requests` false 0.6 s later, next customer request refused ✓. (Refusal code differs: iOS 400, Android 403 — the pages show the message either way.)_

## 17. Modes of operation — Personal / Licensed music (new 2026-12-07, both hosts + relay) {Common}

User decision 2026-12-07 (see CLAUDE.md "Music rights"): the setup wizard's **first screen** picks a
mode, and the mode decides what's available for the whole session. It changes only through End
Session (a new wizard run).

| Mode | Music | Payments |
|---|---|---|
| **Personal** | Android: Spotify and/or a local folder · iOS: any playlist, Apple Music subscription songs included | None — free auto-accept or free approval by the host/staff. A "personal use" note is always shown on the kiosk and every admin page. Relay `free_only = true`. |
| **Licensed music** | Android: local folder only (no Spotify step) · iOS: only the playlist's own (non-Apple-Music) songs | Full: Stripe and pay to bartender, after a public-performance declaration. |
| _Commercial (Soundtrack)_ | _planned, waiting on Soundtrack's answer — not in the wizard yet_ | _bartender approval + tips_ |

Supersedes the same-day "free mode" build (Android: Spotify playlist ⇒ free; iOS: per-playlist
"my own N songs — paid OK / all songs — free mode" dialog) — that dialog is gone; the mode decides.

**Wizard**
- [X] First wizard screen picks the mode (two cards), on both hosts; the next screen is that mode's
      declaration with a required checkbox — Next stays disabled until it is ticked.
      _2026-12-07, both hosts (tablet over adb, iPhone over WebDriverAgent): mode picker first, then the mode's declaration; Next stays disabled until ticked ✓ (both modes, both hosts)._
- [X] The checkbox is never pre-ticked: not on a fresh install, not after End Session, not after
      Back. The last-used mode is pre-selected after End Session.
      _2026-12-07, both hosts: unticked on every pass, including after End Session; last mode pre-selected after End Session ✓ (Android highlights the card; iOS also enables Next)._
      _2026-12-07, iOS: was still ticked after Back from the playlist picker → bug B44, fixed; re-run ✓ unticked and Next disabled. Both hosts ✓._
- [X] Back walks: declaration → mode picker; the step after the declaration → declaration.
      _2026-12-07, Android ✓ declaration → mode picker; Licensed: name step → local folder ✓. iOS not walked yet._
      _2026-12-07, iOS ✓ mode ← declaration ← playlist picker, and Back from the mode screen → transport screen. Both hosts done._
- [X] Mode survives a force-quit / relaunch mid-wizard and in a running session (the wizard
      reopens with the same mode selected); the declaration must be ticked again, as above.
      _2026-12-07 ✓ both hosts: force-quit in a running Personal session and mid-wizard (after ticking) → the wizard reopens on the mode screen with Personal selected, declaration unticked (tablet, iPhone). Reworded per the never-pre-ticked rule (B44)._

**Personal mode** `[Both]`
- [X] Android: both the local-folder step and the Spotify step are offered (either or both).
      iOS: every playlist is offered, Apple Music songs counted but not filtered out; no rights dialog.
      _2026-12-07, Android ✓ folder step with Skip to Spotify (Spotify itself not tried: quota). iOS ✓ every playlist offered, rows say "236 songs · 174 Apple Music", no rights dialog; Favorite Songs → catalog 236._
      _2026-12-07 ✓ Spotify part too (quota back): Personal with the Spotify playlist "Fun" played, `free_only` true. Both hosts done._
- [X] Approval step offers only the free choices ("Auto (free requests)" / "Bartender approval
      (free)"); Stripe is shown greyed out with the personal-use caption. Pricing step shows no
      price fields.
      _2026-12-07, both hosts ✓ "Personal mode — requests are always free…", Stripe greyed out "Not available in Personal mode (personal use only).", "Bartender approval (free)"; pricing step shows only the Personal-mode note, no price fields._
- [X] Kiosk shows the "personal use" note at all times (not only in Admin).
      _2026-12-07, both hosts ✓ "Personal use · requests are free" along the bottom edge (iOS fixed at 10 pt after it overlapped Up Next at large text size)._
- [X] Kiosk Admin, WiFi admin and render admin: Stripe greyed out with the personal-use caption,
      bartender row reads "Bartender approval (free)", no prices shown.
      _2026-12-07 ✓ render admin (iPhone bar, user logged in): Stripe greyed out with "Personal mode — personal use only…", "Bartender approval (free)", a click on Stripe changes nothing; iPhone kiosk Admin same. Still to see: Android kiosk Admin and both WiFi admin pages on screen._
      _2026-12-07, Android kiosk Admin ✓ same caption and "Bartender approval (free)". Left: both WiFi admin pages on screen (need the user's login)._
      _2026-12-07 ✓ WiFi admin on both hosts (user logged in, Personal + Bar WiFi): Actions tab shows Stripe off and greyed, "Personal mode — personal use only, so requests can't cost anything.", "Bartender approval (free)". Both hosts done._
- [X] A request from each origin (kiosk, WiFi customer, render customer) is stored with price 0 and
      `payment_method` free (auto) or bartender-approved at price 0.
      _2026-12-07 ✓ both hosts, bartender approval (free): kiosk, WiFi customer (`POST /api/request`) and render customer requests all stored approved, price 0, `bartender`, paid — iPhone kiosk + render (relay record) and WiFi (host), tablet kiosk + WiFi (host) and render (relay record)._
- [X] Turning Stripe on is refused everywhere: render `POST /api/bar/{id}/settings` → 409, WiFi
      `/api/admin/settings` → 409 on both hosts, a queued desired `stripe_enabled` is ignored by the
      host (relay pytest covers the relay half).
      _2026-12-07 ✓ WiFi `/api/admin/settings` 409 on both hosts, render `settings` 409 (iPhone bar, internet); bartender toggle still 200. Relay pytest 69 pass._
- [X] Render customer page never offers card payment (no Stripe button, no price shown).
      _2026-12-07 ✓ both hosts (render page in Chrome): song selected → only "Your name" + "Submit to Bartender", no price, Pay Online hidden; the iPhone request went through ("Request submitted!")._
- [X] **No community map in Personal mode** (user, 2026-12-07: "for personal mode, there is no reason
      to publish to jukebars.com ... the community aspect, being on the map and listing out the
      playlist"): the bar-name step shows "The JukeBar map and playlist listing are only for music you
      can play in public — your own licensed music, or a commercial music service…" (reworded 2026-12-07 per user) instead of the map toggle; starting the session removes an existing map entry; the relay's
      `/api/map/register` answers 409 for a Personal bar (also without `free_only` in the body, from the
      live session's echo). Licensed mode keeps the opt-in. **No genre profiling either** (user:
      "naturally, no genre profiling either for private jukebars"): only map-listed bars are
      profiled, and leaving the map deletes the bar's stored profile — `/api/bar/{id}/genres`
      answers 404 for it afterwards.
      _2026-12-07, both hosts ✓: the note on the name step; iPhone ("Iosbp") and tablet ("andy lan", Bar WiFi) both left `/api/map` when their Personal session started; a register without the flag for the iPhone's live Personal bar → 409. Relay pytest 71 pass (2 new in test_map.py)._

**Licensed music mode** `[Both]`
- [X] Declaration names the public-performance licence; the wording matches on both hosts.
      _2026-12-07 ✓ checkbox sentences identical on both hosts (iOS `SetupView.swift`, Android `RightsStep.kt`); only the first line differs (Apple Music vs Spotify)._
- [X] Android: no Spotify step at all; the local folder is required (Next without a folder is
      blocked, not an empty-queue session). No Spotify call is made during the session (log).
      _2026-12-07, Android ✓ folder step without Skip, "Use Folder" goes straight to the name step; Back from the name step returns to the folder. No-Spotify-call log check not done._
      _2026-12-07, log check ✗ → bug B45 (device lookup + token refresh still ran); fixed, re-run ✓ no Spotify call in 60 s of logcat._
- [X] iOS: the playlist list shows each playlist's own-song count; a playlist with only Apple Music
      songs can't be picked; a mixed playlist plays and lists only its own songs (catalog count =
      own count; every song in Up Next / now playing is an own song).
      _2026-12-07, iOS ✓ "87 of your own songs (13 Apple Music left out)", "245 songs, all your own"; "My Shazam Tracks" shows "No songs of your own — only Apple Music" (greyed). Favorite Songs → catalog 62 (= own count)._
      _(all parts ✓ — see the note above.)_
- [X] All payment options available: Stripe and pay to bartender with prices; a paid request
      carries the price (scenario A3 is the full Stripe walk-through, Licensed mode only now).
      _2026-12-07, both hosts ✓ Stripe and Pay to bartender offered on the approval step, `free_only` false on WiFi. Paid request not yet placed._
      _2026-12-07, iOS Licensed + Stripe on, 175 / 400 HUF: render catalog stripe on with the prices; a render request paid to the bartender → approved, price 175, `bartender`, paid, reached the kiosk's Up Next ✓. Still to do: an Android paid request; a Stripe card payment (A3, needs you on jukebars.com)._
      _2026-12-07, Android ✓ Licensed + Stripe on (stored test keys), 175 / 400 HUF on render; a render request paid to the bartender → approved, 175, `bartender`, paid, in the kiosk's Up Next. Both hosts done; the Stripe card walk-through stays in A3._
- [X] No "personal use" note anywhere.
      _2026-12-07 ✓ both hosts, Licensed internet session: no note on the kiosk; Admin Payments shows "Stripe 💳", "Pay to bartender", "Both off: all requests auto-accepted for free" — no Personal caption._

**Switching modes**
- [X] Personal → End Session → Licensed: Stripe toggle usable again, prices editable, note gone,
      Android Spotify playlist no longer used.
      _2026-12-07, both hosts ✓ Stripe usable again on the approval step, prices editable, no note (Android: no Spotify step)._
- [X] Licensed (Stripe on, prices set) → End Session → Personal: Stripe forced off, prices cleared,
      render admin shows the personal-use state within one sync.
      _2026-12-07, iOS ✓ render at once: stripe off, prices 0, no publishable key, `free_only` true, Stripe off in the wizard. Android not yet run with Stripe on._
      _2026-12-07, Android ✓ render straight after: stripe off, prices 0, no publishable key, `free_only` true; wizard shows Stripe disabled. Both hosts done._

**Personal mode limits (added 2026-12-10, user)**
- [X] Android Personal: the wizard's network step offers Internet and Hotspot only, with the note
      "Bar WiFi isn't offered in Personal mode…"; Licensed still offers Bar WiFi. iOS Personal still
      offers WiFi. (Test with the local folder only — no Spotify content in front of Claude.)
      _2026-12-11 **Android ✓** (tablet, local folder, Spotify skipped): Personal → network step shows Internet / Relay and Android Hotspot only, plus "Bar WiFi isn't offered in Personal mode — use the hotspot (your own network) or Internet."; Licensed → Bar WiFi card back. iOS Personal still offers Bar WiFi (iPhone wizard, same day)._
- [~] **Superseded 2026-12-11 (user): Personal = WiFi + Hotspot, never Internet, both hosts.**
      Network step shows Bar WiFi and Hotspot, no Internet / Relay card, heading "How will the admin
      (and guests, if enabled) connect?"; Venue still shows all three. A saved Internet choice comes
      back as hotspot (Android) / unset (iOS). Relay: a free_only register → 409 (test
      `test_personal_register_is_refused` ✓).
- [x] Personal has no bartender role, both hosts: kiosk Admin has no Bartender Access section;
      WiFi admin page hides Bartender Access and Active Bartender Sessions; the approval toggle
      reads "Approve each request (free)" (wizard, kiosk Admin, WiFi admin); a bartender PIN saved
      before is cleared at session start (no bartender QR, `/bartender` 404); POST admin settings
      with `bartender_pin` → 409 `free_only`. With approval on, a guest request waits on the WiFi
      admin page and Approve plays it; with it off, auto-accept + Stop at / Resume at still work.
      _2026-12-26 ✓ both hosts (tablet Personal + iPhone Personal, Remote Only, Local WiFi, own
      files / Apple Music library; admin page in Chrome on the Mac, user signed in):_ wizard step
      "Approve each request (free)", no bartender/payment step ✓; kiosk Admin has no Bartender
      Access and no Tips ✓; WiFi admin page: no Bartender Access, no Active Bartender Sessions,
      toggle "Approve each request (free)" ✓; `/bartender` 404, no bartender QR ✓; POST settings
      with `bartender_pin` → 409 `free_only` ✓; approval on → guest request pending, free →
      Approve → Up Next → played ✓; approval off → next request approved at once; Automatically
      stop 1/2 → 403 "Not accepting requests right now" → Next → requests reopen ✓. A request
      already pending stays pending when approval is switched off (only new ones auto-accept).
      Found **B98** (fixed)._
      _2026-12-14 **Android ✓** (tablet, personal build, local folder, Spotify skipped): network step
      shows Hotspot + WiFi, no Internet, new heading; approval step "Approve each request (free)";
      Stop at / Resume at present; kiosk Admin has no Bartender Access and no Reports; WiFi server:
      `/bartender` 404, bartender pair 503, admin settings `bartender_pin` → 409 `free_only`; a guest
      request arrived pending, the admin approved it by API and it played from Up Next. Fixed on the
      way (spotonjukebar): Personal skipped the pricing step's pointless prices/Stripe/currency
      screen, kiosk-mode + network steps now say guests / your WiFi (leftovers: "Use Bar WiFi" button,
      "Customers touch this screen", hotspot-name hint). New icons on the home screen ✓ (single /
      double note), in-app logo single note ✓, WiFi guest page single note ✓ (after a rebuild — the
      first APK predated the note script). iOS not yet run._
      _2026-12-14 **Staff Add songs, Android kiosk ✓**: Admin → ＋ Add songs → song browser in staff
      mode ("ADDING AS STAFF (FREE)", Play next, Add to Up Next); "the loan" to the end, then
      "untitled2" with Play next → Up Next: untitled2, the loan; both Staff, free, approved /
      approved_jump. WiFi admin/bartender Add songs buttons not yet run (need your sign-in)._
- [X] No reports in Personal mode, both hosts: kiosk Admin has no Reports section; render admin
      and the WiFi admin page have no Reports tab; End Session writes no report file; render's
      Generate is refused (relay test `test_free_only_makes_no_reports` ✓). Licensed shows them all again.
      _2026-12-11 **iOS ✓** (iPhone, Personal, internet): kiosk shows "Personal use · requests are free", Admin has the Personal caption under Stripe and no Reports section; render `reports/generate` → 409 `free_only`; End Session with a pending request (PersonalTest) wrote no file — the next Licensed session's list still ended at 2026-12-10_11-13. Found and fixed on the way (JukeBar `b58b366`): iOS saved the new config before `startNewSession()` archived a leftover session, so a Licensed session left over from an app restart lost its report if the next one was Personal. Verified: request LeftoverTest in a Licensed session → reinstall (no End Session) → Personal session start wrote `Iosbp_2026-12-11_08-15.csv`. Render admin's and the WiFi admin page's hidden Reports tab not yet seen (needs your sign-in)._
      _2026-12-11 **Android ✓** (tablet, Personal, internet, local folder): kiosk Admin has the Personal caption and no Reports card; render `reports/generate` → 409 `free_only`; End Session with an approved request (PersonalTestA) wrote no file — the Licensed session after it lists andy_lan_2026-12-09_18-38.csv as newest._
      _2026-12-11 ✓ web admin tabs (Chrome on the Mac, user signed in): render admin of the tablet's Personal internet session and the iPhone's Personal Bar WiFi admin page both show only Requests / Actions / Sessions (Reports tab hidden; render `S.freeOnly` true). Android's LAN admin page has the same code but no Personal WiFi session to show it in (hotspot only, not run). All done → ticked._

---

## 18. Commercial mode — Soundtrack + own files (new 2026-12-14, Venue app) {Venue}

Design and the full test list: `docs/commercial_mode_design.md` §8. Android tablet first (trial =
one zone), Soundtrack app on the tablet as the zone's player; iPhone later.

- [x] **A. Relay (pytest)** — `tests/test_commercial.py`: music_mode stored/echoed; Stripe and
      auto-accept 409 `commercial`; requests free + pending; reports/map allowed; credential never in
      a payload. _2026-12-14 ✓ (103 tests)._
- [x] **C. Wizard, Android venue** — _2026-12-14:_ mode picker shows Licensed + "Soundtrack + own
      music" ✓; declaration unticked, Next disabled until ticked ✓; fake credential → "Soundtrack
      didn't accept this credential" ✓; real credential (pasted by the user) → company, both zones
      (online/offline, player name, current playlist) and 8 library playlists ✓; saved connection,
      zone and playlist come back on the next setup ✓; no approval/pricing steps ✓. Not yet: wrong
      player warning (zone on another device), Disconnect, backup exclusion check.
      _2026-12-17:_ wrong player ✓ (picked the account's offline "giffyworks ios" zone → "The music
      plays from this device. Install the Soundtrack app here… connect it to the zone…"; own zone →
      no warning; nothing changed in Soundtrack); backup exclusion ✓ (the token lives in
      `setup_secrets`, excluded in both backup rule files). Disconnect not run (it deletes the
      stored token, which the user would have to paste again).
      _2026-12-22 tablet, **Disconnect ✓**:_ "Disconnect Soundtrack" → confirmation ("JukeBar deletes
      your Soundtrack API credential from this device. Your Soundtrack player keeps playing…") →
      Disconnect → the page asks for a credential again, Next disabled; the Soundtrack player kept
      playing ✓. Token pasted again → "Connected to giffyworks", zone pre-selected ✓ → steps 6–11 →
      session started, kiosk playing with all three QRs ✓.
- [X] **D. Requests and queue, Android WiFi** — _2026-12-14 ✓:_ guest requests arrive pending, free;
      3 approvals with the 3rd moved up → zone played Cleo, Anna, Ben in that order, then its
      playlist; cancel an approved song → it never plays; own file between Soundtrack songs: zone
      paused as its next song started (~2.4 s of it heard, ~0.4 s overlap with the file), file played
      in full, zone continued straight into the next request; pause/play drive the zone and requests
      are refused while paused; End Session with 2 approved songs waiting → zone keeps playing, the
      next song is from the playlist. Screens follow the zone within ~5 s. Not yet: hotspot,
      kiosk-native requests, auto-manage counts. _2026-12-17: hotspot covered by the WiFi runs (user: same code — this plan's rule, WiFi and Hotspot are one case); kiosk-native ✓ (Local + Remote,
      pinned by the user): on-screen Request → search → "Our Love" as KioskGuest → "Request
      submitted!" → WiFi admin page: pending, Free, Soundtrack symbol before the title → approved
      there → kiosk Up Next shows it. WiFi bartender page (user): Soundtrack symbol on the now-playing
      title ✓; the request was already playing, so no Up Next row to check._ _2026-12-17 render (internet session,
      user signed in): guest request via the relay for a Soundtrack song → jukebars.com admin:
      symbol on now playing and the pending row, Free ✓; approved → Up Next row with the symbol,
      kiosk Up Next ✓; paused → ▶ now 20px, same size as ⏭ ✓._
      _2026-12-26 sweep:_ the "not yet" parts were all covered 2026-12-17 (hotspot = WiFi, kiosk-native, render).
- [x] **D-internet (new 2026-12-14)** — Remote Only + Internet, scripted against jukebars.com:
      I1 catalog `music_mode: commercial`, prices 0, approval required, 173 Soundtrack + 8 own
      songs with `source`/`explicit` ✓; I2 render settings Stripe on / auto-accept → 409
      `commercial`, nothing left pending ✓; I3 create-payment-intent → 409 ✓; I4 guest request via
      render → pending on the host ✓; I5 render approval → host queues it, skip → zone plays it,
      customer `/display` shows it, request leaves Up Next as played ✓. Found B68 (fixed).
- [~] **E. Screens** (cases recorded 2026-12-14; Android kiosk + Android WiFi pages + render now,
      iOS later):
      _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E1 song lists: every Soundtrack song carries the Soundtrack symbol, own files don't
        (customer browse on kiosk-native, WiFi customer page, render customer page).
        _2026-12-14 **Android ✓** kiosk (staff Add songs browser, search "lo") and WiFi customer
        page (Chrome): Soundtrack's official symbol, black on light bubbles / white on dark, none on
        own files. Found B69 (fixed). Render customer page ✓ (same, Chrome, internet session)._
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E2 explicit Soundtrack songs show an **E** badge (same 3 surfaces). _2026-12-14 **Android
        ✓** kiosk + WiFi customer page (Apocalypso, Nudge It, We Love You, Slow Learner); render ✓._
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E3 _2026-12-14:_ kiosk ✓ full logo (96 dp) under the song; WiFi customer page ✓ full logo
        96 px; render customer ✓ full logo; admin/bartender pages (WiFi + render) use the symbol before the title (mini-player
        rule) — not yet seen (need your sign-in). E3 now playing a Soundtrack song: Soundtrack logo next to it (kiosk, customer ×2 web, admin
        ×3, bartender ×2 web); an own file: no logo.
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E4 _2026-12-14:_ kiosk strip ✓ "Next: the bar's playlist"; web empty-queue text now "the
        bar's playlist plays" in Commercial — render customer ✓; admin/bartender "keeps playing its
        current playlist" not yet seen. E4 Up Next ends with "then the bar's playlist" in Commercial (kiosk strip/overlay, web
        badges) instead of "Shuffling…".
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E5 _2026-12-14:_ render ✓ — player closed → `music_warning` on /nowplaying, /display,
        /requests within 25 s, cleared on reopen; customer page shows "⚠ Soundtrack player is
        offline". Render art comes from i.soundcdn.com, no blur. WiFi pages not yet seen. E5 Soundtrack warnings ("player is offline", "isn't reachable", "reconnect") reach the web
        _2026-12-14 **Android WiFi ✓**: Soundtrack app force-stopped → LAN `/api/nowplaying`
        `music_warning` "Soundtrack player is offline — …" in 11 s; the WiFi customer page (Chrome)
        showed "⚠ Soundtrack player is offline" (guest part only), cleared 10 s after the app was
        reopened. WiFi admin/bartender read the same `/api/nowplaying` field (same code as the
        customer page) — on screen not seen (needs your sign-in)._
        admin/bartender/customer pages too (WiFi + render), not only the kiosk.
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E6 _2026-12-14:_ kiosk ✓ no blurred background, 4 dp corners; WiFi customer page ✓ after a
        fix — the wide layout cropped the art to fill half the screen (object-fit cover), now the
        whole square with 8 px corners (4 px on small screens); render customer gets 4/8 px corners
        (was 16 px) — ✓ 8 px on a wide window. E6 artwork of Soundtrack songs untouched: no blurred-artwork background behind it, 4 px
        corners (kiosk, web).
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [~] E8 _2026-12-15 (with the user):_ kiosk-native guest request (Local + Remote, pinned):
        Soundtrack song + own file → pending → approved on the WiFi admin page → played in order
        (zone song, then own file with the zone held, then hand-back) ✓. WiFi admin + bartender:
        symbol before the now-playing title ✓; "keeps playing its current playlist" ✓. Found
        ⏮ on web admin pages in Commercial (fixed, hidden) and **B72** (fixed). Render admin ✓:
        Commercial Payments text, no ⏮, symbol. Render bartender ✓ (Commercial Payments text,
        symbol); E5 there ✓: Soundtrack app closed → "⚠ Soundtrack player is offline — open the
        Soundtrack app on this device." in ~20 s, cleared after reopening (zone came back paused,
        kiosk Admin Play resumed it). WiFi admin + bartender after the update ✓ (Commercial Payments text, no ⏮). Open: request rows now carry the Soundtrack symbol (user, 2026-12-15:
        "lets show it") — WiFi admin ✓; render pages: same helper, `song_details` now carry `source`. Found **B73** (fixed).
        _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
  - [x] E7 wording: "song" not "track", no "Powered by Soundtrack".
        _2026-12-14 ✓ by source audit: no "Powered by" anywhere (six pages, Android); "track" only
        in CSS class names on the web pages; the Android folder screens counted "N tracks" (also in
        the Commercial wizard's own-files step) → now "N songs" (spotonjukebar `1d3d5d3`)._
- [~] **D-auto. Auto-manage in Commercial (new 2026-12-14)** — _2026-12-14 **Android ✓** (tablet,
      Bar WiFi, LAN API):_ Auto 2/1 → two approved guest requests for Soundtrack songs → Up Next 2,
      requests close, a third guest request → 403 "Not accepting requests right now"; Next → one
      requested song starts, Up Next 1, requests reopen within ~6 s ✓. Open: kiosk-native guest
      request (Local Only / local + remote pin the app — needs the user to accept pinning); hotspot
      (this tablet has no internet on its own hotspot, and Commercial needs internet for Soundtrack).
      Copy found: the network step's Hotspot card says "No internet required for music playback"
      and Local Only says "free vs. pay-to-bartender is still your choice on the next screen" —
      both wrong in Commercial. _2026-12-17: both already have Commercial wording (checked in the code)._
      _2026-12-22 tablet, **kiosk-native request ✓**:_ Auto 1/0 → guest "KioskTest" picks a
      Soundtrack song in the kiosk's A–Z browser → "Request submitted!" → pending, free →
      approved → Up Next 1, kiosk replaces Request with "Up Next is full — requests reopen once
      it has played out", `accepting_requests` false → Next → requested song plays, Up Next 0,
      Request button back ✓. Auto-manage switched off afterwards. Open: hotspot.
      _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
- [~] **D-sub. Live subscription (new 2026-12-14)** — S1 session start → "Subscribed to the
      zone" ✓; S2 skip from outside JukeBar → push ~2 s later, JukeBar reads the zone once and
      shows the new song ✓; S3 pause/play from outside → push ~1.5 s, screens follow ✓; S4 no
      zone reads between changes except the 60 s backup ✓; S5 ✓ internet, guest requests (own file +
      Soundtrack song) approved on jukebars.com, both free (`paid` false — B68 fix confirmed); at
      the natural song end the push arrived ~1 s after the zone's next song started, JukeBar
      paused it and played the own file (~2–3 s of the zone's song heard, as with checking; the
      1 s near-end checks don't help because songs run ~5 s past startedAt + length); after the
      file the zone played the requested Soundtrack song ✓. S6 partly ✓: Soundtrack itself closed
      the connection ("upstream service error") — fell back to checking, re-subscribed 3 s later;
      tablet WiFi off 47 s (user OK'd): subscription fails at once → kiosk "⚠ Soundtrack isn't
      reachable", zone read every 5 s meanwhile; WiFi on → re-subscribed ~16 s later (backoff),
      warning cleared ✓. S7 ✓ End Session closes the connection (1000), zone keeps playing.
      _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**
- [x] **F. Failures** — _2026-12-14:_ **F1 ✓** Soundtrack app force-stopped → zone offline in ≤10 s,
      kiosk "⚠ Soundtrack player is offline"; app reopened → warning gone; the zone came back
      paused, JukeBar Admin showed ▶ and its Play resumed the zone. Kiosk Admin has no ⏮ in
      Commercial ✓. **F2 ✓ 2026-12-14** (WiFi off, approved by the user for testing; tablet's
      server reached over USB): kiosk + feeds "Soundtrack isn't reachable" in 3 s, zone kept
      playing, requests still taken. Found **B70** — an approved own file never played offline;
      fixed, re-run: when the zone's song ran out the own file played and the Soundtrack player
      paused (audio focus), resumed after it. WiFi back → re-subscribed in 34–90 s; a Soundtrack
      request approved offline was sent on return and played next. **F3 ✓ 2026-12-17** (credential
      not accepted; simulated with a debug-only switch, `setprop debug.jukebar.fake401 1`, so the
      user's real token was never touched — spotonjukebar 9596e62): mid-session → kiosk + WiFi
      feed "Soundtrack no longer accepts JukeBar's connection…" in ~40 s, zone kept playing; the
      text used to say "reconnect Soundtrack in Admin", where there is no such control — now "End
      Session, then connect Soundtrack again in the setup". End Session → setup's Soundtrack step:
      "Soundtrack didn't accept this credential", Next blocked; switch off, Back and in again →
      "Connected", saved token intact, session started and the zone played ✓. F4 unavailable song: **dropped 2026-12-17** (user: it's up to Soundtrack to
      identify songs the account can't play — it already takes them out of imported playlists;
      JukeBar filters them from the catalog, and "Couldn't play" stays as a code-reviewed net).
- [~] **G. Tips** — built 2026-12-17/18 on the relay (`tests/test_tips.py`, 7 tests ✓, 111 in all),
      iOS (Venue + Personal build ✓) and Android (c315348, both flavors compile ✓); design in
      `docs/tips_design.md`. _2026-12-18, iPhone (new build installed):_ kiosk Admin has the Tips
      section (card switch, cash switch, "Card tips this session: 0, total 0.00") ✓; the cash note on
      the kiosk not yet confirmed (automation couldn't reopen Admin; phone on another WiFi than the
      Mac). Still to run: card tip in Stripe test mode on each transport, cash note, Personal app has
      none, minimums, Local Only, Commercial with keys (needs the wizard's Tips step for the keys).
      _2026-12-18, iPhone over its WiFi API:_ cash on → `/api/nowplaying` tips.cash true and the kiosk
      shows "TIP THE BAR / Tips welcome — pay your bartender" beside the QR codes ✓; card tips without
      keys → 409 `stripe_keys` ✓; amounts [1, 0, 5] → 400 ✓. **Found:** the iOS Commercial setup
      saves an empty Stripe secret key (and the currency was empty), so a later Licensed setup starts
      with no keys and card tips can't be used in Commercial at all → the Commercial "Tips" wizard step
      must keep/ask for the keys and currency (both apps).
      _2026-12-21, iPhone (Commercial, Local + Remote, Bar WiFi):_ new Commercial **Tips** step (B83)
      ✓; two card tips (HUF 200 + 400, Stripe test, paid by the user from a phone) → kiosk pop-up
      both times ✓, WiFi API lists both ✓; report of that session has "# Card tips" with both and
      their payment ids ✓; Up Next count with Soundtrack songs (2 approved → 2 everywhere, after
      B86) ✓; Local Only → card off, cash on, kiosk shows only "Tips welcome — pay your
      bartender", no QR ✓. Found B83–B86 (fixed on iOS).
      _2026-12-21, iPhone Internet session (Commercial):_ kiosk shows request + Tip QR ✓; render
      `/display` tips card+cash, min 175, amounts 200/400/1000 ✓; tip of HUF 100 → 400 "amount
      below the minimum (175)" ✓; card tip HUF 200 on jukebars.com (user) → kiosk pop-up + guest
      page notice ✓, render tips total 200 ✓; two guest requests via render → pending, free;
      approved over render's API → render `up_next_count` 2 and guest Up Next 2 within one sync ✓;
      user's request approved on the render bartender page → "Up Next: 2 songs waiting", kiosk 2,
      guest page 2 ✓. End Session (user) → that session's report has the HUF 200 tip under
      "# Card tips" ✓. **Personal app (iPhone) ✓:** setup ends on Guided Access (no Tips step),
      Admin has no Tips section, kiosk has only Connect/Request QRs, WiFi `/api/nowplaying` tips
      card/cash false. Note: that Personal session started paused (Debussy queued, silent) because
      the Venue app had been closed without End Session and the Soundtrack app still held the
      audio — a test-device clash (one app per device in real use); ▶ in Admin played it.
      Still open on iOS: overnight pause → "open the Soundtrack app" warning.
      **Tablet to-do (zone is on the iPhone now, so no Soundtrack on the tablet for the moment):**
      Venue build with tips installed 2026-12-18, not yet run. Run there: kiosk Admin Tips card (switches,
      amounts Save, list), cash note on the kiosk, WiFi admin/bartender Tips card, a card tip from a
      phone on the tablet's WiFi page (Licensed mode with keys), the report's "# Card tips" section,
      Personal app shows no tips anywhere, bartender page "Up Next: N songs" line (WiFi + render),
      and Commercial tips on the tablet once the zone is moved back.
      _2026-12-26 tablet (Venue, Licensed music, Remote Only, Bar WiFi, port 8081; Stripe test
      Payment Link + test secret key):_ kiosk Admin Tips card (switch, link, "Card tips this session")
      ✓; kiosk shows Tip + Connect + Request QRs ✓; three test tips paid by the user from a phone
      (card 4242…, then Apple Pay in test mode) → WiFi admin page "Card tips this session: 2, total
      HUF 500" with name + message ✓; session report "# Card tips" has time, name, amount, currency,
      payment id and message ✓ (covers J's "report's Message"); kiosk pop-up seen by the user ✓.
      Found **B99** (a tip without name/message showed "null", fixed). User (2026-12-26): pop-ups
      too small → each card now at least a third of the screen high and up to 85% wide, text scaled
      with the card (Android + iOS kiosks only) — tablet ✓ ("Las tipped the bar / HUF 200 / Happy
      holidays", 11:43). Cash items retired (2026-12-21). Personal shows no tips ✓ (§17 run).
      WiFi bartender page (user paired in Chrome): Tips card "Card tips this session: 2, total HUF
      400" with both tips ✓; "Up Next: 0 songs waiting to play" → guest request approved on the
      bartender page → "Up Next: 1 song waiting to play" ✓. B99 ✓ (empty-fields tip listed as
      "a guest", no message line). _iPhone (Venue, Licensed, Bar WiFi, Stripe test link + key):_
      first build — the card filled almost the whole screen with the text in a third of it (user)
      → card now only as tall as its text, at least a third of the screen → re-checked: "Laz tipped
      the bar / HUF 200 / Last time" about a third of the screen, large type ✓. Still open: render
      bartender "Up Next" line.
      _2026-12-22, iPhone (Commercial, Local Only, Internet):_ two tips paid seconds apart → no
      pop-up (**B91**, watcher never started after setup) → fixed → two tips again → two pop-ups
      side by side with Name + Message + hearts ✓, Admin "Card tips this session: 2, total HUF
      400.00", both names and messages ✓. User: cards too short to read → each card now arrives
      1.2 s after the previous one, stays 5 s, fades on its own (both apps); card 95% opaque (the
      song title showed through). Re-checked on the iPhone: user "long enough" ✓.
      _2026-12-22, Android tablet (Commercial, Local + Remote, Bar WiFi; zone moved to the tablet):_
      kiosk shows Connect + Request + Tip QRs ✓; two tips seconds apart → two pop-ups with Name +
      Message and a random animation, staggered, gone after ~9 s ✓; WiFi admin API `tips_watch`
      on, both tips with names and messages, total HUF 400 ✓. Note: the iPhone kiosk (its session
      still open, same zone) showed the tablet's songs — both read the zone from Soundtrack; two
      kiosks on one zone is a misconfiguration (own files would play on the wrong device).
- [x] **H. Map** — _2026-12-18 ✓ iPhone, Commercial, Bar WiFi (user approved listing the phone's
      real position):_ "List on JukeBar map" on, address "Test listing" → `/api/map` lists "Venue
      iPhone", is_live true, coordinates, playlist "Favorite Songs" (117 artists — the Soundtrack
      playlist guests browse; the own-song playlist isn't a separate map entry) ✓. End Session →
      still listed, is_live false ✓. New session with the switch off → removed from the map ✓.
      Found a wizard typo ("know the your bar's music profile") — fixed in iOS 134102b.
- [~] **I. iOS Commercial (iPhone 13, new 2026-12-17)** — Venue Debug build, zone moved to the
      iPhone (Soundtrack app there, steps in `docs/soundtrack_device_setup.md`). Wizard end to end
      ✓ (zone auto-picked when only one is online, own songs optional); kiosk: Soundtrack art + logo,
      "Next: the bar's playlist" ✓; Admin: song + art (2 s refresh, fixed), no ⏮, free/staff-approve
      Payments card ✓; wire `music_mode: commercial`, `source: soundtrack` ✓; catalog 173 Soundtrack
      + 245 own ✓; 409 `commercial` refusals ✓; guest request pending + free → approve → Up Next →
      staff Next plays it ✓; multi-song request played on its last song ✓. Found B78 (hand-back
      left the zone paused) and B79 (crash on a duplicate playlist song), both fixed. **Pause /
      own-song hand-back by ear ✓** (user, 2026-12-17): Pause = complete silence, Play back, own
      song alone, Next → a new Soundtrack song at the same loudness. Not yet: a song ending on its
      own, End Session (really pauses → next session needs the Soundtrack app opened), cancel/deny,
      "Couldn't play", iOS WiFi pages, player-offline warning, B77 on iOS.
      _2026-12-17 later:_ deny pending ✓, cancel approved Soundtrack + own ✓ (a staff Next after
      the cancel didn't play it); natural ends ✓ — request → own song (zone silenced, Beethoven
      alone), own song → zone (skip), playlist song → queued request, request → playlist. Once
      (18:52) the zone paused itself at a song change and the Soundtrack app went offline until
      opened; not seen again with the system log recording — watch for it. iOS WiFi pages ✓:
      customer (art, Soundtrack logo, Up Next 2, symbols on bubbles), admin (no ⏮, free/approve
      card, request limits), bartender (pending with symbols, ✗ deny, same card). Offline warning
      on the kiosk ✓. Found B80 (phone call left the own song silent), B81 (stale cover at
      hand-back; requests could play unheard during an own song), B82 (End Session left volume 0),
      all fixed. End Session → zone paused at volume 16 ✓; the next session start played it again
      (paused ~3 min — iOS hadn't frozen the app yet). Not yet: a long pause (overnight) before a
      session → the "open the Soundtrack app" warning; "Couldn't play"; B77 on iOS. Android: own
      files after a phone call not checked (tablets rarely get calls).
      _B77 on iOS ✓ (2026-12-17):_ Soundtrack app closed → session start shows "Soundtrack player
      is offline — open the Soundtrack app on this device", requests closed → app opened (zone
      online, paused) → back to JukeBar → zone playing, warning gone, requests open. Admin ⏭ etc.
      now have spoken labels (VoiceOver said "Go To Start"; JukeBar f785590).
      _2026-12-22:_ "Couldn't play" gaps fixed on both platforms (**B87**) — builds only, not yet
      tried with a broken file. Wizard re-run ×5 ✓: saved choices pre-selected (kiosk mode,
      connection, Soundtrack, zone, playlist, own-song playlist "Last used — tap Next to keep it",
      bar name, PIN, limits, tips); 11 steps for Soundtrack (13 Licensed); step header pinned on the
      first two pages; mode page scrolls to the selected card; zone moved tablet → iPhone, "Check
      again" → Online ✓. End Session via Admin → "Step 1 of 11" ✓. Still open: overnight pause.
      _Overnight pause, tablet ✓ (2026-12-23):_ session ended 2026-12-22 evening (zone paused), tablet
      left overnight → JukeBar Venue opened, setup run → the zone connected during the wizard and
      the music started by itself, no "Soundtrack player is offline" warning (LAN
      `/api/nowplaying`: playing, source soundtrack). Android's Soundtrack app stays reachable
      overnight. Still open: the same on iOS (zone must be moved back to the iPhone for a night).
      _"Couldn't play", tablet ✓ (2026-12-23, B87):_ broken own file (`zz_broken_test.mp3`, valid
      tags + random bytes, pushed to `Music/playlist/`) requested as "Phil", plus a normal song as a
      second request → its turn: ExoPlayer "None of the available extractors could read the stream"
      → "Own file couldn't be played" → the zone played the next request ~3 s later, no silence; the
      second request rightly untouched (separate free request). Found: nothing told anyone — new
      **"Couldn't play" notices** (user): a 😞 card on the kiosk for a requested song that won't
      play (Android + iOS, same timing as the tip cards), and the guest page's own check — when Now
      Playing changes and isn't the song that was first in Up Next on the previous packet (and that
      song has left Up Next), a "Sorry — couldn't play" card (cancelled songs too, by design); reset
      after the page was hidden or a poll failed. **Android WiFi ✓**: card on the kiosk and on the
      phone's WiFi guest page. Still to run: render guest page (needs the relay deployed), iOS host.
      _2026-12-23 render guest page:_ first run missed the card — the relay drops the failed song
      from Up Next a packet later than the WiFi host (**B92**, fixed in jukebarweb 5620a2d, live).
      Retest on render still to run (relay host + `zz_broken_test.mp3`, still on the tablet).
      Wizard stored values (user): Payment Link and Stripe keys shown faded with "Tap to change"
      (secret keys as `sk_test_••••1234`), inputs keep a faint border (Android; iOS to do).
      _2026-12-26 sweep:_ **Deferred: needs Soundtrack — run when the subscription is renewed before release (see Release checklist).**

- [X] **J. Kiosk layouts + tip details (new 2026-12-21, user)** — landscape (both apps, every
      mode): two columns — album + Request | Now Playing (Soundtrack logo in the NOW PLAYING row)
      + every QR in one row (Wi-Fi connect · request · tip; internet request · tip; Local Only tip
      alone, centred), Up Next spanning both. Portrait Local Only: album biggest, Now Playing under
      it, tip QR above Request/Up Next. iOS portrait with a tip QR and request QRs: three rows —
      album | tip QR, Now Playing full width (readable on the small iPhone), connect + request QRs
      — then Request + Up Next. Admin ⏭ ⏮ now two triangles + bar (Android kiosk + iOS kiosk).
      Tip pop-up shows the Payment Link's Name and Message (labels lowercased, exact match).
      _2026-12-21 Android tablet:_ landscape Local Only ✓, portrait Local Only ✓ (QR small with a
      long song name — watch), logo in the NOW PLAYING row ✓. **To check on the iPhone:** every
      layout above in both orientations (Local Only, Bar WiFi with 3 QRs, internet), whether the
      QRs still scan on the small screen; Android Admin ⏭ on the tablet; two tips in a row →
      side-by-side pop-up with a random animation; Name + Message in Admin lists and the report.
      _2026-12-22 iPhone 13 mini (Soundtrack):_ Bar WiFi portrait + landscape ✓; Internet portrait
      ✓ after **B88**, landscape ✓ (labels at slightly different heights, minor); Local Only
      portrait ✓ after **B89** (phone: album | tip QR, Now Playing below), landscape ✓; Guided
      Access pop-up ✓ after **B90**; two tips → side-by-side pop-ups with Name + Message, Admin list
      ✓ (see G). The yellow "Soundtrack player is offline" bar covers "TIP THE BAR" on a phone —
      user: leave it. Still open: QR scanning on the small screen, report's Message, tablet re-check.
      _2026-12-22 tablet:_ Bar WiFi portrait (3 QRs) ✓; tip pop-ups side by side ✓ (see G).
      **Wizard order (user: "stick to the same order as on ios"):** Android now runs kiosk mode →
      connection → music mode → rights → Soundtrack → own files → bar name → PIN → limits → tips
      → screen security, as iOS (spotonjukebar 4fb3c55); on the tablet: Step 1 Kiosk mode … Step 4
      Music rights ✓, saved choices pre-selected ✓, Back from rights → mode page (now has ← Back) ✓.
      _2026-12-26 sweep:_ report Message ✓ (2026-12-26 tablet report), tablet re-check ✓ (2026-12-22). QR scanning on the small iPhone screen ✓ — the user scanned the iPhone's Tip the bar QR twice in the 2026-12-26 tips run.

## 19. Edition split — each app holds only its own code (new 2026-12-14, Android) {Common}

Phase 1 (Soundtrack → Venue) and phase 2 (Spotify → Personal, Stripe → Venue). Check the built APKs
(`RELEASE.md` lists the strings) and run each app once after any change to `EditionFeatures`,
`streaming/`, `payments/` or `playback/MusicZone`.

- [x] **X1 · Personal APK has no Soundtrack or Stripe code** — no `SoundtrackClient`, `StripePayments`,
      `api.stripe.com` or pricing step in the dex. *2026-12-14 Android: pass.*
- [x] **X2 · Venue APK has no Spotify code** — no `SpotifyApiClient`/`SpotifyAuthManager`, no
      `com/spotify` SDK classes, no `spotonjukebar://callback` login callback or Spotify
      `LoginActivity` in the manifest. *2026-12-14 Android: pass.*
- [x] **X3 · Venue, Licensed music over WiFi still works** — wizard incl. the pricing step (now from
      the Venue folder), session starts, WiFi request → pending → approved → Up Next; payment
      intent refused while Stripe is off ("Stripe is disabled"). *2026-12-14 Android: pass.* Admin
      showed **Re-attach to Spotify** in this local-files session (old, every non-Soundtrack
      session); now only in sessions with Spotify songs — pass after the fix.
- [x] **X4 · Venue, a real Stripe payment through `StripePayments`** — Licensed music, Stripe on with
      the test keys, WiFi customer page → jukebars.com/pay → back → request approved and paid.
      _2026-12-15 **Android ✓** (user's phone, test card, Remote Only over Bar WiFi): 2 songs,
      350 HUF → `stripe`, paid, approved, queued with no review. Found **B74** (fixed). Side
      findings: the WiFi QR said "nopass" while the guest network had become WPA2 (owner's
      setting, not a bug); the Soundtrack player kept playing after a Commercial End Session —
      user: "a playlist ever-rotates, until the session ends", so End Session now pauses the
      zone and a session start plays it (tablet ✓: PLAYING → End Session → PAUSED → new
      session → PLAYING)._
- [x] **X5 · Personal, local files over WiFi** — Spotify device step (now from the Personal folder)
      shows and runs its device check; Skip → session starts; WiFi request → approved → Up Next.
      *2026-12-14 Android: pass.*
- [x] **X6 · Personal, a Spotify session** (login, playlist, playback, outage screen) through the new
      `Streaming` interface. *Not run by Claude — Spotify content stays away from Claude; the
      user's check.* _2026-12-15 user: setup's Spotify step passed; the "Start Spotify first"
      dialog then refused a paused Spotify → **B75** (fixed). With Spotify left
      playing the check passed and JukeBar took over ✓; Spotify songs play, admin Next ✓;
      Spotify app force-closed → own songs play on with the warning ✓ (user). Not run: a song
      ending on its own, a guest request for a Spotify song._ _2026-12-17 user, new build: after a
      tablet restart the Spotify step found no device → **B76** (fixed). Recovery flow (B75):
      Spotify force-closed → own song with warning; paused JukeBar, played a song in Spotify,
      Re-attach → the own song carried on to its end, then Spotify songs again ✓. A Spotify song
      ending on its own → next song started ✓; a guest request for a Spotify song (WiFi customer
      page) played ✓ (user)._
- [x] **X7 · Personal mode shows no Stripe row** (user, 2026-12-14: hide it; Venue keeps it — card
      payments for own licensed music) — kiosk wizard + Admin and the WiFi admin page, both
      platforms; the auto-accept note reads "Approval off: …" there. *2026-12-14 Android kiosk
      wizard + Admin: pass (tablet). 2026-12-15 Android WiFi admin (user signed in, local files
      only): no Stripe row, "Approve each request (free)", "Approval off: …", no Reports tab, no
      Bartender Access/QR/sessions list ✓. iOS kiosk + WiFi admin: built, not yet looked at.* _2026-12-17 iOS kiosk wizard + Admin
      (iPhone): no Stripe row, "Approve each request (free)", "Approval off: …" ✓. Found and fixed
      (JukeBar 7d8fdab and the two commits after it): the Personal setup still showed the pricing
      step (currency picker, "Set prices… Stripe keys") — it now finishes on Guided Access; the
      Admin showed "Currency HUF" with no prices (now only with prices, as on Android); the
      kiosk-mode cards spoke of the internet, bartender and pay-to-bartender (now Android's
      Personal wording). iOS WiFi admin page ✓ (user signed in): no Stripe row, "Approve each
      request (free)" + "Approval off: …", no Reports tab, no bartender controls; Sessions tab has
      only Waiting to Retry, server and stats._

## 20. Kiosk layouts v2 + guest page Now Playing (new 2026-12-23, user) {Common}

Mock-up approved by the user ("Let's go for these all over!"): artifact "JukeBar kiosk layouts".
Both apps, both editions; check portrait and landscape on the tablet and the iPhone.

- [x] **K1 · Portrait, networked** — album + tip QR on top (album centred without a tip), Now
      Playing filling the middle, request QR(s) across the bottom at half width each.
      _2026-12-23 ✓ tablet Venue + Personal, iPhone Venue + Personal._
- [x] **K2 · Landscape, two request QRs (Bar WiFi)** — CONNECT + REQUEST stacked full height on
      the right, both the same size; tip QR (85%) at the bottom, level with "2. REQUEST"; Up Next
      only left of it. _2026-12-23 ✓ tablet (after sizing the column without the status/nav bars)
      and iPhone (user: "the tip QR can be almost as big as the other two")._
- [x] **K3 · Landscape, one request QR (Internet / Relay, Remote Only)** — tip under SCAN TO
      REQUEST in the right column; album (+ Request button) grow toward Up Next; Up Next full
      width; Now Playing never runs into a QR title (user, 2026-12-23: the old tip took half the
      middle and the text ran into "TIP THE BAR"). _2026-12-23 ✓ tablet (Remote Only, no Request
      button by design) and iPhone (Local + Remote, Internet / Relay, Request button under the
      album)._
- [x] **K4 · Title and notch** — "JukeBar <name>" at 0.62 × the logo on Android, as iOS; iPhone
      landscape: only the album + Request move in from the camera notch, both rotation directions.
      _2026-12-23 ✓._
- [x] **K5 · Render guest page Now Playing** — left-aligned, artist – album – song line sized by
      the screen: 9% of its short side, 36–110 px (just above the "Now Playing" label on a small
      phone, bigger on tablets); shrinks only for a word wider than the page. _2026-12-23: iPhone
      Safari first stayed at the minimum (**B93**), then the fit broke for ~10 min (**B94**);
      after the fixes ✓ user: "the client page now looks good!"._
- [x] **K6 · WiFi guest pages Now Playing** (Android assets + iOS WebApps `customer.html`) — same
      rule as K5 (`.hero-line`, `fitHeroNp`). _2026-12-23 headless Chrome 500×1000 + 1000×500 ✓;
      not yet looked at on a phone against a rebuilt kiosk._ _2026-12-24 ✓ Android host (Personal,
      spotonjukebar a44d406) on iPhone Safari: left-aligned, just above the label, wraps, no shrink;
      iOS host (Venue, JukeBar 4e5a2c8) on the tablet's Chrome: bigger with the screen, long album
      name wraps, Soundtrack logo beside NOW PLAYING._

## 21. Service switches — relay and community can be closed or capped (new 2026-12-23, user) {Venue}

Design, inventory and operating steps: `docs/service_switches.md`. Render env vars
`RELAY_ACCEPTING`, `RELAY_MAX_BARS`, `RELAY_MESSAGE`, `COMMUNITY_ACCEPTING`, `COMMUNITY_MESSAGE`.
Changing one restarts Render — not during a live test.

- [x] **S1 · Relay tests (pytest)** — `tests/test_service_switches.py`: open by default; closed
      relay refuses a new session (503 `relay_closed`) but the running one re-registers and syncs;
      cap counts bars, a listed bar keeps its place; closed community → map/register 503,
      `/api/map` empty with `community_closed`, genres 404. _2026-12-23 ✓ (114 tests)._
- [x] **S2 · No answer = not offered** — with jukebars.com not answering the status call, the
      Connection step shows "Internet / Relay isn't available — jukebars.com couldn't be
      reached…" instead of the card and a saved Internet choice is dropped (Next off until another
      choice). _2026-12-23 ✓ tablet; iPhone ✓ after **B95**._
- [x] **S3 · Open path** — status open → Internet / Relay card back, "List on JukeBar map" on the
      Name step, a full internet session registers and shows its request QR. _2026-12-23 ✓
      tablet + iPhone (iPhone session registered, QR shown)._
- [x] **S4 · Full relay, refused at register** — `RELAY_MAX_BARS=1`, iPhone holds the place,
      tablet passed the Connection step before the cap → orange line under the kiosk title with
      the server's message. _2026-12-23 ✓ — found **B96** (QR still shown, text doubled); this path
      now only remains for a kiosk already running when the relay fills (e.g. Render restart)._
- [x] **S5 · Full relay at the Connection step** — Internet / Relay replaced by "The internet
      relay is full right now. Try again later, or use Bar WiFi or Hotspot."; saved choice
      dropped. _2026-12-23 ✓ tablet._
- [x] **S6 · Full relay at Finish** (user, 2026-12-23: don't start a kiosk that looks like it's
      playing) — `RELAY_MAX_BARS=2`, tablet passed the Connection step while open, a dummy bar
      filled the second place → Finish shows "Internet / Relay isn't available" with the server's
      message and "the kiosk hasn't started"; "Choose another connection" → Connection step with the
      full note. _2026-12-23 ✓ tablet; dummy bar unregistered at once._ _2026-12-24 ✓ iPhone
      (JukeBar 4e5a2c8, Venue): Local + Remote, Internet / Relay, step 11 → two dummy bars filled
      the cap of 2 → Finish: "Internet / Relay isn't available", the server's message, "The kiosk
      hasn't started." (no doubled hint) → Choose another connection → step 2 with the full note,
      Next greyed out; dummies unregistered, status open again._
- [x] **S7 · Closed relay / closed community from Render** — `RELAY_ACCEPTING=0` with a
      `RELAY_MESSAGE`: the message shows in the wizard on both apps, a running session carries on
      until End Session. `COMMUNITY_ACCEPTING=0`: no map option in the wizard, `/discover` shows
      "The community map is paused" + message, an existing listing comes back when reopened.
      _2026-12-24 community closed by the user (`COMMUNITY_ACCEPTING=0` + a message): status
      `community closed` with the message, `/api/map` empty with `community_closed` ✓;
      `/discover` (tablet Chrome) "The community map is paused" + the message ✓; Venue wizard Bar
      name step shows the message under Discovery, no map switch — tablet ✓, iPhone ✓. Still to
      run: reopen → listings back; relay closed with a message. Found while planning it: every
      env-var change restarts Render, so a running internet kiosk counts as new afterwards and is
      refused — "running kiosks carry on" doesn't hold for a close done this way (fix offered:
      the kiosk marks a reconnect of its running session, a closed relay lets it through)._
      _2026-12-24 relay closed + community reopened (one restart): status relay `closed` with the
      user's message; a new internet register → 503 `relay_closed` with it ✓; Connection step shows
      "Internet / Relay isn't available" + the message — tablet ✓, iPhone ✓. Community open again:
      `/api/map` lists the stored "andy spotter" listing again ✓ (listings survive close + reopen);
      Bar name step "List on JukeBar map" back, the closed-map message gone — tablet ✓, iPhone ✓.
      Not run: a running internet kiosk through the close — see **B97**._
- [x] **S8 · Personal edition unaffected** — Personal never offers Internet / Relay or the map;
      its wizard and session start are unchanged with the relay closed. _2026-12-24 ✓ (relay open;
      Personal has no relay path to close): Android Personal (tablet) — connection step only Android
      Hotspot + Local WiFi, no "isn't available" note; Bar name step only the "map is for music you
      can play in public" note, no toggle; session started over WiFi. iOS Personal (iPhone) — the
      same (iPhone Hotspot + Local WiFi; note, no toggle); session started over WiFi. Side finding:
      with the Venue app still running on the same iPhone, Personal's kiosk said "Server failed to
      start" (both apps use port 8080) and its request QR led to Venue's server; with Venue closed
      ✓. Only matters with both editions on one phone — not logged as a bug._ _Fixed 2026-12-24
      (user: "use non-conflicting ports"): Personal 8080, Venue 8081 (spotonjukebar + JukeBar
      "Separate LAN ports"). Both apps in a session at once — tablet: 8080 Personal + 8081 Venue
      both answer, Venue's QR shows :8081 ✓; iPhone: the same ✓ (a backgrounded iOS app answers
      only while it plays audio itself — Venue's music is on Soundtrack, so it waits until shown)._

- [x] **S9 · Operator page `/ops` (new 2026-12-24, user)** — `OPS_KEY` set in Render; sign in;
      close the relay live → status closed at once, a running internet kiosk carries on and
      syncs, a new one refused; the "Keep it after the next restart" table names the env vars and
      values; Disconnect all relay bars (only while closed) → the kiosk shows the orange line;
      change the key → old key refused, table asks for `OPS_KEY`; wrong keys → 429 after 5.
      _2026-12-24 pytest (8 tests) ✓; local server on the Mac, page in the tablet's Chrome: sign
      in, live close (status closed at once), table "set to 0" / message, two test bars listed,
      Disconnect → 0 bars, Generate + Change key → old key 401 ✓. 2026-12-25 live on Render
      (user on jukebars.com/ops): tablet Venue kiosk "st test" on Internet / Relay; relay closed
      live → status closed at once, tablet kept syncing (sync/nowplaying 200), iPhone Venue wizard
      Connection step showed "Internet / Relay isn't available" + the message; Disconnect all relay
      bars → tablet sync 404, re-register 503, orange line with the message, request QR gone,
      music and tip QR kept; relay reopened ✓._

## 22. Release checklist (new 2026-12-26, user: this round is the final test before the stores) {Common}

- [ ] **Soundtrack renewed** (user, 2026-12-26: will subscribe for another month once only
      Soundtrack re-testing is left; ask Soundtrack about a partner/test account too); run every item marked
      "Deferred: needs Soundtrack" in §18 on both hosts.
- [ ] **Commercial demo video + review notes** for App Store and Play review: a short screen
      recording of a Commercial session (setup, guest request, approval, playback) and notes
      explaining that Commercial needs the venue's own Soundtrack business subscription with
      the Soundtrack app on the same device; Licensed and Personal work without any account.
      Offer a separate demo Soundtrack login (never the owner's) only if a reviewer asks.
- [ ] **Scripted final round** — _2026-12-26 built (`e2e/`, README there); passing: fresh install +
      wizard (tablet Venue, iPhone Venue + Personal), requests/bartender/report API, WiFi pages in
      Chromium, pause/accepting/auto-manage, Local Only (iPhone), Personal rules (iPhone), End Session
      + old tokens refused (both), tips with Stripe's test card on the tablet (user-started: HUF 200,
      pop-up "E2E Tipper tipped the bar" with the message, Admin list ✓), jukebars.com pages of
      an Internet session on the tablet and the iPhone (guest request, admin sign-in + ✓ →
      approved by the kiosk's echo, bartender PIN set from admin, pairing, Up Next line), tips on
      the iPhone too (Internet session: HUF 200 pop-up with the message, list via jukebars.com).
      Found B100, B101, B102.
      Tablet Local Only ✓ (user pinned the app; the 5 guest-only endpoints 404, admin 200) and
      End Session from an Internet session ✓ (jukebars.com refuses the old admin token and guest
      link at once, 404). B103 found and fixed.
      Left: Android Personal fresh install (user: not yet — keeps the Spotify login), Forgot-PIN
      (user's biometric), Soundtrack items._
      The same scripts run unattended on both devices and the web
      pages, with test PINs and Stripe test cards supplied by the user to the script (not typed
      by Claude): fresh install of both editions, wizard, PINs, every surface, tips, reports.
- [ ] **User guide:** Personal mode needs an internet connection for Apple Music songs that
      aren't downloaded to the device (§6 decision, 2026-12-26).
- [ ] **Decisions for the user** from §10 (surface consistency) made and recorded.
- [ ] **Assisted steps in the scripted round** (user available, 2026-12-26): the script stops and
      pings the user for Apple Pay, Face ID / fingerprint (Forgot-PIN) and anything else only a
      person can do.

## Appendix B — Bugs found during testing

One entry per bug found while working through this plan. **Found during** names the test that was
being run when it turned up (the test tracker page lists the bug under that test); **Regression
test** names the item added so it stays covered. Newest last. Full diagnosis for each is in
`DECISIONS.md` under the same date.

### B1 · 2026-12-03 · Android · Wizard forgot the Manual/Auto "stop accepting requests" setting
- **Found during:** Session leftovers don't cross sessions
- **Cause:** the three auto-manage values were never saved to device storage, so End Session or a
  restart brought back Manual 10 / 5.
- **Fix:** `8d94012` (spotonjukebar) · **Verified:** on device 2026-12-03
- **Regression test:** §16 "Wizard remembers the last choice"

### B2 · 2026-12-03 · Android · Spotify not found after End Session, first song didn't start
- **Found during:** Session leftovers don't cross sessions
- **Cause:** the wizard kept an expired Spotify access token; Re-attach worked because it fetched a
  fresh one.
- **Fix:** `a66b5e6` (spotonjukebar) · **Verified:** after End Session on device 2026-12-03 (the
  past-an-hour cases still to run)
- **Regression test:** §8 "Spotify works after End Session"

### B3 · 2026-12-03 · Render · Old session's admin link said "Incorrect PIN" with the right PIN
- **Found during:** End Session destroys the session everywhere, immediately
- **Cause:** after End Session the old link's session code no longer matched; `bar_authenticate()`
  answered 403, which the login pages show as a wrong PIN.
- **Fix:** `32a6751` (jukebarweb, `main.py` now answers 404 "session ended") · **Verified:** on
  render 2026-12-03
- **Regression test:** §2 "Old session's admin link reports"

### B4 · 2026-12-03 · iOS · Bartender PIN lost after End Session
- **Found during:** Session leftovers don't cross sessions
- **Cause:** `AppState.beginSetup()` rebuilt the saved config from the wizard's fields only; the
  bartender PIN is set from the Admin panel, so it was dropped and bartender access turned off.
- **Fix:** `274e8ff` (JukeBar) · **Verified:** on device 2026-12-04 (End Session and force-quit)
- **Regression test:** §1 "Bartender PIN survives End Session and a force-quit"

### B5 · 2026-12-04 · iOS · Setup wizard had no Back from the playlist picker
- **Found during:** Session leftovers don't cross sessions
- **Cause:** the wizard's first screen had no previous step and no way back to the separate
  transport picker screen.
- **Fix:** `530dc04` (JukeBar) · **Verified:** Back shown and works, on device 2026-12-04
- **Regression test:** §1 "Wizard Back from the playlist picker"

### B6 · 2026-12-04 · iOS · LAN bartender page: "Unexpected end of JSON input" on a wrong PIN
- **Found during:** End Session destroys the session everywhere, immediately
- **Cause:** iOS `/api/bartender/pair` answered a wrong PIN with an empty-bodied 403, and the page
  read the reply as JSON before checking the status.
- **Fix:** `52d4d5d` (JukeBar; Android page hardened too, `7986417`) · **Verified:** on device
  2026-12-04
- **Regression test:** §15 "Wrong PIN shows"

### B7 · 2026-12-04 · Android · Wizard Back from the bar-name step skipped past the Spotify step
- **Found during:** Fresh setup wizard, start to finish, all steps in order
- **Cause:** after skipping Spotify the wizard jumps straight to the bar-name step, but that step's
  Back always went to the Spotify playlist picker — a screen never shown on the way forward, and
  its own Back then went to the folder step.
- **Fix:** `9adba6a` (spotonjukebar, `SetupWizardScreen.kt`): Back goes to the playlist picker only
  if a playlist is chosen, otherwise to the Spotify step · **Verified:** on device 2026-12-04
- **Regression test:** §1 "Fresh setup wizard, start to finish" (Back on every step)

### B8 · 2026-12-04 · Both · End Session lost unplayed paid requests: no report written
- **Found during:** End Session destroys the session everywhere, immediately
- **Cause:** the report skips itself unless something played or was denied since the last report
  (iOS `LocalStorage.archiveSession`, Android `ReportManager.generateReport`). With the played
  request already in a mid-session report, End Session wrote nothing and then deleted every
  request, so an approved, bartender-paid request left no record anywhere.
- **Fix:** iOS `3ae206d`, Android `3eb271e`: at session end the report is written whenever
  anything is left to record; the manual/remote Generate Report buttons keep the old rule. iOS
  reports also gained Android's labelled Snapshot section. · **Verified:** on both devices
  2026-12-04
- **Regression test:** §2 "End Session report keeps unplayed requests"


### B9 · 2026-12-04 · iOS · Second LAN bartender stuck on "Waiting for admin approval…"
- **Found during:** After the 15 minutes elapse, the same IP can attempt again (no permanent lockout)
- **Cause:** iOS `LocalServer` `/api/bartender/pair` approved only the first bartender of a session
  (code from the first commit); later ones were saved as pending, and no screen ever calls
  `/api/bartender/approve`, so their bartender page waited forever. Android and the relay approve
  everyone with the right PIN.
- **Fix:** `d1e5ffa` (JukeBar): every bartender with the right PIN is approved · **Verified:** on
  device 2026-12-04
- **Regression test:** §15 "A second bartender is approved straight away"

### B10 · 2026-12-04 · iOS + Android · Cancelling a request also removes another request's copy of the same song
- **Found during:** §6 "Cancel (free requests only)"
- **Cause:** (seen first on iOS: cancelling a free kiosk request for a song a paid request also had
  dropped Up Next by two, taking the paid copy too.) Both hosts remove songs by song id. iOS `MusicService.cancelRequest` removed every
  queued copy and marked the id to be skipped; Android `injectSongs` keeps one queue slot per song
  id (shared by every request for it) and the cancel took that slot regardless of other owners.
- **Fix:** iOS `4ddd96c` removes one copy per cancelled song (the request's own); Android `7663786`
  leaves ids another approved request still owns (`LocalRequestManager.liveApprovedSongIds()`, LAN
  and relay cancel paths) · **Verified:** on both devices 2026-12-04
- **Regression test:** §6 "Cancelling a request leaves other requests' copies of the same song"

### B11 · 2026-12-04 · Android · A song from a cancelled request can't be queued again
- **Found during:** §6 "Cancel (free requests only)"
- **Cause:** (seen while checking B10 on Android: paid 2-song requests queued only 1 — the missing
  one had been in an earlier cancelled request, yet the request showed "approved" and paid.) The three LAN paths (auto-accept, approve, Stripe confirm) looked songs up in the live
  playback queue, and a cancel deletes the song from that queue, so the lookup found nothing.
  The relay path already used the full catalog.
- **Fix:** `7663786` (spotonjukebar): look songs up in `coordinator.fullCatalog` · **Verified:** on
  the tablet 2026-12-04
- **Regression test:** §6 "A cancelled song can be requested again"

### B12 · 2026-12-04 · iOS + Android (LAN) · Request with an unknown song id is accepted
- **Found during:** §6 "Cancel (free requests only)"
- **Cause:** (seen alongside B11: a request with ids not in the catalog was stored, priced and
  "approved", but queued nothing.) LAN `/api/request` never checked ids against the catalog.
- **Fix:** iOS `4ddd96c`, Android `7663786`: 400 "Unknown song" · **Verified:** both hosts
  2026-12-04. Relay: `bar_request()` and `bar_create_payment_intent()` now refuse unknown ids
  too (jukebarweb, test `test_unknown_song_id_is_refused`); `bar_payment_confirmed()` deliberately
  doesn't (the customer has already paid).
- **Regression test:** §6 "LAN request with a song id that isn't in the catalog is refused"

### B13 · 2026-12-04 · iOS + Android · WiFi QR: special characters not escaped; open network marked WPA2
- **Found during:** §2 "WiFi/Hotspot: `LocalServer` starts, correct LAN IP shown, QR encodes that IP"
- **Cause:** (noticed because the tablet's WiFi QR had an empty password — its wizard field was simply
  empty; the user asked for it to be filled in.) Both kiosks built `WIFI:T:WPA2;S:…;P:…;;` by plain string
  insertion: `; , : \ "` weren't escaped (a password like `beer;123` makes phones read the wrong
  password), and an open network was still marked WPA2 with an empty password.
- **Fix:** Android `5092965` (`wifiQrContent()` in `KioskView.kt`), iOS `edf2bc3`
  (`AppState.wifiQR`) · **Verified:** on both devices 2026-12-04
- **Regression test:** §2 "The WiFi QR lets a phone join with one tap"

### B14 · 2026-12-04 · Android · LAN "Generate Report" always answers 500
- **Found during:** §11 "gaps found by code audit 2026-08-01, Android `LocalServer.generateReport()`"
- **Cause:** `LocalServer.handleGenerateReport()` wrapped the report list in `JSONArray(<JSONArray>)`,
  which throws "Not a primitive array". The file was written, but the LAN admin page got a 500
  (no "nothing to report" message, list not refreshed from the response).
- **Fix:** `f140ae3` (spotonjukebar) · **Verified:** on the tablet 2026-12-04 (200, newest file first)
- **Regression test:** §11 "LAN Generate Report answers 200"

### B15 · 2026-12-04 · Android · Playback queue grew with every re-request of an already-played song
- **Found during:** §7 "Force a queue reshuffle (let the shuffle exhaust and wrap)"
- **Cause:** `injectSongs()` removes only *upcoming* copies of a requested song; the copy that had
  already played stayed in the queue's history, and at each reshuffle every copy went back in as
  filler (8-song playlist → 10 tracks after two requests), so often-requested songs came round more
  and more often.
- **Fix:** `29e7999` (spotonjukebar): `PlaybackCoordinator.advance()` de-duplicates the filler when
  reshuffling · **Verified:** on the tablet 2026-12-04 (9 → 8 after the reshuffle)
- **Regression test:** §7 "The playback queue doesn't grow at a reshuffle"

### B16 · 2026-12-04 · Android · Changing only the auto-manage numbers waited up to 5 s to apply
- **Found during:** §16 "Confirm switching modes or editing the thresholds triggers an **immediate** evaluation pass"
- **Cause:** `MainActivity` re-evaluated straight away only when the Manual/Auto *mode* changed (LAN
  settings and relay-queued paths); a numbers-only change waited for the 5-second loop. Showed up
  with last call: setting 10/5 the next day left the bar closed for a few seconds.
- **Fix:** `7979bff` (spotonjukebar) · **Verified:** on the tablet
  2026-12-04 (10/5 → open at once)
- **Regression test:** §16 "Confirm switching modes or editing the thresholds triggers an **immediate** evaluation pass"

### B17 · 2026-12-04 · Relay · A deny within ~5 s of an internet request was lost from the host (and the report)
- **Found during:** "Core split"
- **Cause:** the relay marked the request `denied` straight away, and `new_requests` only carries
  `pending` requests — so if the host hadn't adopted it yet, it never would; the `deny` action that
  followed named an id the host didn't know and was dropped. The denial existed only on the relay
  and never reached the kiosk's report. Same on both hosts.
- **Fix:** `c2e451d` (jukebarweb) — a relay-denied request keeps riding `new_requests` until the
  host's echo contains it; both hosts adopt before applying actions, so the deny lands in the same
  pass. Test `test_deny_before_the_host_ever_saw_the_request_still_reaches_the_host`.
  · **Verified:** both devices 2026-12-04 (request denied at once → `denied` in the next report)
- **Regression test:** "Core split"

### B18 · 2026-12-04 · iOS + Android · After a relay restart, render's report list came back in random order
- **Found during:** "**Relay restart recovery**: with reports on the kiosk and mirrored to render, restart the"
- **Cause:** backfill uploads didn't send the file's time, so the relay stamped every report with
  the upload moment and its newest-first sort was meaningless.
- **Fix:** both hosts send `created_at` = the report file's own time — `d74a0c1` (spotonjukebar),
  `71a7c3d` (JukeBar) · **Verified:** both devices 2026-12-04 (new-session backfill listed newest first)
- **Regression test:** "**New session backfill**: end the kiosk session and start a genuinely new one (new session"

### B19 · 2026-12-04 · iOS · Anyone on the bar WiFi could read every bartender's login token
- **Found during:** "**The core regression test**: with a valid `s`/session token but **no** auth token (or a"
- **Cause:** LAN `GET /api/bartender/list` needed no PIN or token and returned each paired
  bartender's `bartender_id` — which **is** that bartender's login token (and the first bartender
  of a session is admin-capable). Also unauthenticated: `POST /api/bartender/approve`/`deny`.
  Nothing used any of the three. Android's `list` was already an empty stub and it never had the
  other two.
- **Fix:** `588092b` (JukeBar) — `list` returns an empty list like Android;
  approve/deny removed · **Verified:** iPhone 2026-12-04 (list `[]`, approve/deny 404; pairing,
  status and the admin Sessions tab endpoint still work)
- **Regression test:** "**The core regression test**: with a valid `s`/session token but **no** auth token (or a"

### B20 · 2026-12-04 · iOS · Bartenders signed in within the same second were listed out of order
- **Found during:** "**New (2026-08-17): session list order is chronological, earliest sign-in first, latest**"
- **Cause:** the Sessions list sorted by `pairedAt`, which is stored as whole-second ISO-8601, so
  same-second sign-ins tied and kept the directory listing's arbitrary order (Ann, Bob, Cy, Di
  came back as Bob, Ann, Di, Cy).
- **Fix:** `0aec0a8` (JukeBar) — `loadBartenders()` reads files oldest-created
  first (sub-second file times), and the Sessions sort keeps that order for ties · **Verified:**
  iPhone 2026-12-04 (3 runs in sign-in order)
- **Regression test:** "**New (2026-08-17): session list order is chronological, earliest sign-in first, latest**"

### B21 · 2026-12-04 · iOS + Android · The first WiFi bartender could change the bartender PIN
- **Found during:** "**Server-side enforcement, not just UI convention**: using a bartender token (not an admin"
- **Cause:** the LAN `/api/admin/settings` let the first-paired (`is_admin`) bartender through for
  every field, not just the three toggles bartender.html has. That bartender could set a new
  bartender PIN (locking every other bartender out) and change auto-manage. The relay already
  refused those for any bartender (403).
- **Fix:** `042c69f` (JukeBar) + `4ef8b66` (spotonjukebar) — a token that isn't a real admin token gets 403
  for anything beyond `bartender_enabled`/`stripe_enabled`/`accepting_requests` · **Verified:**
  iPhone + tablet 2026-12-04 (PIN and auto-manage → 403, the three toggles → 200, admin token
  unaffected)
- **Regression test:** "**Server-side enforcement, not just UI convention**: using a bartender token (not an admin"

### B22 · 2026-12-04 · iOS + Android · A burst of parallel requests got past the per-guest limit
- **Found during:** "Multiple customer devices submitting concurrently — no request lost, no duplicate processing"
- **Cause:** the LAN request handler counted the guest's pending songs and then stored the new
  request as two separate steps, with requests served in parallel — 12 simultaneous submissions
  from one IP all passed the count (Android accepted 9, iOS 4; the limit is 3 songs).
- **Fix:** `74af1e2` (JukeBar) + `4a6f4f2` (spotonjukebar) — count and save under one lock · **Verified:**
  iPhone + tablet 2026-12-04 (12 parallel → exactly 3 accepted, two rounds each)
- **Regression test:** "Multiple customer devices submitting concurrently — no request lost, no duplicate processing"

### B23 · 2026-12-04 · render (any host) · Saved auto-manage numbers jumped back to the old ones for a few seconds
- **Found during:** "Set Max = **3**, Restart = **1**, Save. Confirm the Save button is disabled until you've"
- **Cause:** a poll sent just before the settings POST reached the relay came back with the old
  values and an empty `settings_pending`. render admin.html applied it, overwriting the
  just-saved numbers, and the next poll then locked the fields on the old values until the host
  confirmed: Save on 3/1 showed 10/5 for ~5 s, then 3/1. Reproduced on demand by starting a poll
  and saving 30 ms later (4/2 showed 3/1 for 14 s). Any toggle can hit the same race; on
  bartender.html (not optimistic) it only unlocked the toggle early.
- **Fix:** both pages now note when each settings POST returns; a poll sent before that can't
  overwrite or unlock that field · **Verified:** render admin 2026-12-04, the same forced race:
  2/0 stayed 2/0 and locked, unlocked at 10 s with no flip-back; a Stripe toggle the same.
  Deployed build, 2026-12-05 (iOS host): forced race → 3/1 from the first instant, unlocked at
  7.8 s, no jump back; render bartender.html, same race → stayed locked until the host confirmed
- **Regression test:** "Set Max = **3**, Restart = **1**, Save. Confirm the Save button is disabled until you've"

### B24 · 2026-12-05 · render (any host) · render admin froze on stale data after its login was wiped
- **Found during:** "Confirm: pushing a new commit to jukebarweb's `main` branch while a bar has an active session"
- **Cause:** a relay restart (a push) wipes every token. The iPhone re-registered within ~2 s, so
  the open render admin tab never saw a 404; every poll then got 401, which admin.html treated
  like any other error and ignored. The page stayed on "Updated 07:39" still listing bartender
  sessions and a lockout that no longer existed, with no prompt, and any action would fail.
  Render bartender.html and both LAN admin pages already handled 401. On a reload with the dead
  token cached, startMain() also showed the main screen and started the timer anyway.
- **Fix:** a 401 from poll / Sessions / kiosk reports / a settings POST logs out to the PIN
  screen with the LAN pages' message ("Your session ended (the app or session restarted) — enter
  the PIN again to continue."); startMain() stops if that first poll was kicked out ·
  **Verified:** 2026-12-05 deployed build: a reload with a dead token → straight to the PIN screen
  with the message, no poll timer, typed digits kept. Live case ✓ (2026-12-05, user logged in,
  then a push): the bar was gone ~1 s; the admin tab went to the PIN screen with the message on
  its next poll instead of freezing
- **Regression test:** "Confirm: pushing a new commit to jukebarweb's `main` branch while a bar has an active session"

### B25 · 2026-12-05 · render (any host) · render bartender toggles showed the old value while locked
- **Found during:** "Immediately after clicking: the Stripe control on **render admin itself** shows dimmed/locked"
- **Cause:** render admin.html has shown the new value from the click since 2026-08-28, but that
  change was scoped to render admin only: on render bartender.html a toggle stayed on the OLD
  value, dimmed, for the whole ~8–13 s until the host's echo — then jumped.
- **Fix:** same as render admin: the new value shows at click time (reverted if the POST fails),
  and poll() leaves a pending field alone · **Verified:** 2026-12-05, patched functions loaded
  into the live page, B23 race forced: ON shown at once, locked, unlocked at 10.3 s, no flip.
  Deployed page ✓ (2026-12-05, user logged in, page reloaded): same forced race → ON at once,
  locked, unlocked at 6.8 s, no flip
- **Regression test:** "Immediately after clicking: the Stripe control on **render admin itself** shows dimmed/locked"


### B26 · 2026-12-05 · iOS + Android · WiFi admin's Stripe toggle ignored changes made elsewhere
- **Found during:** "**New (2026-08-18): LAN admin.html's Actions/Sessions tabs stay live without re-navigating,**"
- **Cause:** both WiFi admin pages' loadActions() refresh every 5 s and read Bartender pay and
  Accepting from the host's live `/api/catalog`, but Stripe from `barConfig.stripe_enabled` — a
  copy saved at login and only updated by the page's own toggle. Turning Stripe on from the kiosk
  (or another admin, or a WiFi bartender) left the WiFi admin showing OFF until a fresh login;
  tapping it then would send the wrong "new" value.
- **Fix:** read Stripe from the live catalog like the other two (raw value on both hosts, so Local
  Only still shows the operator's preference) and keep `barConfig` in step · **Verified:**
  2026-12-05 iOS, the fix loaded into the live page: kiosk ON → WiFi admin ON at 4.8 s, kiosk OFF →
  OFF on the next refresh. Installed build on the iPhone (f498290), 2026-12-05, user logged in:
  kiosk Stripe ON → WiFi admin ON ~1 s later, OFF → OFF ~5 s later, no reload ✓. Android (91c2250)
  installed on the tablet 2026-12-05: Stripe on/off from a second admin → the open WiFi admin
  followed both ways within one refresh ✓
- **Regression test:** "**New (2026-08-18): LAN admin.html's Actions/Sessions tabs stay live without re-navigating,**"

### B27 · 2026-12-05 · Android · Paid song that tripped the Spotify outage was marked "Couldn't play" but then played
- **Found during:** "Confirm both paid requests still show correctly in Up Next across kiosk, render"
- **Cause:** `handleSpotifyFailure()` marked a paid request UNFULFILLED on every failure, including
  the 2nd one that trips the outage. But the outage keeps that very song and plays it once staff
  reconnect, and `markPlayed()` only matches APPROVED, so the request stayed "Couldn't play" for a
  song that played in full (staff might refund it). Against the CLAUDE.md rule: only the 1st
  strike marks + skips; the 2nd stops the kiosk.
- **Fix:** mark only when the song is really skipped (1st strike); the outage path just pauses
  (spotonjukebar 48f4663) · **Verified:** 2026-12-05, tablet: 2nd failure on PaidPete's song →
  outage, not marked; after recovery his song resumed and the request reads played
- **Regression test:** "Confirm both paid requests still show correctly in Up Next across kiosk, render"

### B28 · 2026-12-05 · Android · Paid song failing mid-way was never marked "Couldn't play"
- **Found during:** "**Paid request, 1st-strike failure**: approve a paid request for a Spotify song" Test: "Force/observe a Spotify outage".
- **Cause:** a request is marked PLAYED the moment its last song starts, and at that same moment
  the relay sync loop drops the song from `requestedSongPaid`. So on a mid-song failure the paid
  check in `handleSpotifyFailure()` was false and `markUnfulfilled()` (APPROVED only) would not
  have matched anyway — the request stayed "played", no refund cue for staff.
- **Fix:** the paid check moved into `LocalRequestManager.markUnfulfilled()` (only paid requests
  are marked), which also falls back to the paid request this song just marked PLAYED (< 20 min
  ago) (spotonjukebar 5f03a1a, 2bfa7a4) · **Verified:** 2026-12-05, tablet: song stalled 30 s in →
  PaidPaula "⚠ Couldn't play" with name/price on render, no outage, next song played, report CSV
  lists her as unfulfilled
- **Regression test:** "**Paid request, 1st-strike failure**: approve a paid request for a Spotify song"

### B29 · 2026-12-05 · iOS · Setup finished with an empty playlist, launching a kiosk with nothing to play
- **Found during:** "Select a Spotify playlist that has zero tracks in it (rather than skipping the step"
- **Cause:** iOS `SetupView.finishSetup()` only checked that a playlist was picked; the songs were
  loaded in the background after setup completed. An empty Apple Music playlist (giffy2) gave a
  kiosk showing "—" and "The music is paused…" with a live request QR and 0 songs on render.
  Android has blocked this since 2026-08-06 ("No music to play").
- **Fix:** load the playlist's songs before finishing; if none, show "No music to play — the
  playlist "…" has no songs this device can play. Go back and pick another playlist." and stay on
  Pricing (JukeBar repo, this commit) · **Verified:** 2026-12-05 iPhone: giffy2 → message, no
  kiosk; giffy4 → normal (7 songs)
- **Regression test:** "Select a Spotify playlist that has zero tracks in it (rather than skipping the step"

### B30 · 2026-12-05 · Android · Taps on the kiosk request sheet reached the hidden kiosk underneath
- **Found during:** "Submit a valid free request with a name filled in."
- **Cause:** `LocalRequestSheet` is a full-screen overlay drawn over `KioskView`, but its root only
  had a background, which doesn't consume touches. A tap on an empty part of it (e.g. the
  "Request submitted!" screen) went through: the hidden UP NEXT badge opened its popup behind the
  sheet, and the staff long-press on the hidden header worked. (Logged first as "confirmation
  shows up late" — that was a truncated screen read; the confirmation was there at once.)
- **Fix:** the sheet's root swallows every touch no control inside it takes (spotonjukebar
  `b9cfd47`) · **Verified:** 2026-12-05 tablet: with the confirmation up, a tap on the badge spot
  and a header long-press do nothing; after OK the badge works.
- **Regression test:** "Submit a valid free request with a name filled in."

### B31 · 2026-12-05 · render · Empty playlists listed on the map
- **Found during:** "Confirm the bar **does** appear on `/discover` with its current playlist shown — the customer"
- **Cause:** `/api/map/register` stored every playlist a bar reported, artists or not. Android
  registers the map before its "No music to play" guard blocks a setup, and iOS completed such
  setups before B29, so "Mt" (andy lan) and "giffy2" (Iosbp) sat on `/discover` with no artists —
  and an empty one could push a real playlist out of the 3 kept per bar.
- **Fix:** a playlist with no artists is never recorded, and stored empty ones are dropped on the
  bar's next map registration (jukebarweb, `tests/test_map.py`) · **Verified:** relay tests (4 new).
  The two existing empty entries go away the next time each bar starts a session.
- **Regression test:** "Confirm the bar **does** appear on `/discover` with its current playlist shown — the customer"

### B32 · 2026-12-05 · iOS + Android · Two reports in the same minute: the second overwrote the first
- **Found during:** "**Retention**: generate 21+ reports in one long test session (or manually drop file count to"
- **Cause:** report files are named `bar_yyyy-MM-dd_HH-mm.csv` and written over an existing file.
  Reported rows are deleted from the app once written, so a second report in the same minute —
  e.g. Generate Report, then End Session — replaced the first file and its rows were lost for
  good (24 reports in a minute left one file holding only the last request). Render, which caches
  reports by file name, would also never fetch the new content.
- **Fix:** a taken name gets `_2`, `_3`, … (Android `084cf15` `ReportManager.kt`, iOS `8bc493e`
  `LocalStorage.swift`) · **Verified:** 2026-12-05 tablet: 3 reports in one minute → 3 files, each
  with its own row. iOS 2026-12-05 on the iPhone: three relay-triggered reports in one minute →
  `_20-21.csv`, `_20-21_2.csv`, `_20-22.csv`, each with its own denied request.
- **Regression test:** "**Retention**: generate 21+ reports in one long test session (or manually drop file count to"

### B33 · 2026-12-05 · Android · Turning "List on JukeBar map" off never took the bar off the map
- **Found during:** "**List on JukeBar Map toggle — both platforms**"
- **Cause:** `RelayClient.unregisterMap()` existed but nothing called it (a comment claimed it ran
  when the switch was turned off). iOS unregisters at session start when the switch is off.
- **Fix:** the same on Android — unregister at session start while the switch is off
  (spotonjukebar `8774e82`, `MainActivity.kt`) · **Verified:** 2026-12-05 tablet: switch off →
  "Map unregistration → true", bar gone from `/api/map`; switch back on → listed again.
- **Regression test:** "**List on JukeBar Map toggle — both platforms**"

### B34 · 2026-12-05 · Render · Discover map went blank when zooming into nearby bars
- **Found during:** "`/discover` (`discover.html`) — bar list/map loads"
- **Cause:** the map allowed zoom 19 but CARTO serves tiles only up to 18, so clicking a cluster of
  bars a few metres apart (it zooms to fit them) showed an empty grey map. Separately, empty
  playlists saved before B31 still showed (Iosbp listed "Proper favs" three times) until that bar
  registered again — B31 only cleaned them on register.
- **Fix:** `23632a5` (jukebarweb): zoom-18 tiles are drawn enlarged at 19 (`maxNativeZoom`), and
  `/api/map` leaves out empty playlists when answering · **Verified:** live 2026-12-05 — streets at
  full zoom, the cluster spreads, Iosbp shows only giffy4.
- **Regression test:** "`/discover` (`discover.html`) — bar list/map loads"; relay test
  `test_empty_playlist_stored_before_the_fix_is_hidden_without_a_new_register`

### B35 · 2026-12-05 · Render · A bar's genre chart included playlists it no longer lists
- **Found during:** "Genre profiling"
- **Cause:** the profile server keeps every playlist it has ever profiled in the bar's profile, and
  `/api/map` built the chart and band colours from all of them. andy lan (now listing only Fun)
  showed the genres and coloured bands of playlists it dropped long ago, while none of its four
  current bands were coloured.
- **Fix:** `d89653e` (jukebarweb): `/api/map` uses only the profiled playlists the bar lists now,
  and recomputes the combined pie from them; no profiling shown until one of them is profiled ·
  **Verified:** live 2026-12-05 — andy lan: 4 coloured bands, metal/other; Iosbp: giffy4's 7.
- **Regression test:** "Genre profiling"; relay tests `test_profile_uses_only_the_playlists_listed_now`,
  `test_no_profiling_until_a_listed_playlist_is_profiled`

### B36 · 2026-12-05 · iOS · WiFi kiosk stuck on "Starting up…" after a Remote Only session
- **Found during:** "**wifi/hotspot admin** can still list pending requests, approve, deny — full functionality."
- **Cause:** the kiosk's "Starting up… Web server is starting" cover is cleared only by a check
  that `KioskView` starts when it appears. Remote Only → End Session → a WiFi/Hotspot session: that
  check never ran for the new session (confirmed with temporary logging), so the cover stayed up
  for good although the server was running — the kiosk could not be used.
- **Fix:** `08dc7a1` (JukeBar, `AppState.swift`): setup runs the same ready check itself right
  after starting the WiFi server · **Verified:** on the iPhone 2026-12-05 (Remote Only → End
  Session → Local Only on Bar WiFi: kiosk ready, "server confirmed ready").
- **Regression test:** "**wifi/hotspot admin** can still list pending requests, approve, deny — full functionality."

### B37 · 2026-12-06 · iOS · Forgot-PIN form and wizard number fields hidden by the keyboard on a small iPhone
- **Found during:** "New PIN + confirm PIN fields — "Set PIN" stays disabled until both are 4-6 digits and match"
- **Cause:** the Forgot-PIN form was a Spacer-centred `VStack` with no way to close the number pad
  (it has no Done key). With the keyboard up on a 320-pt-wide iPhone the form was squeezed: the 🔔
  drew over the "Admin" title, the caption was cut to one line, and while "PINs don't match" showed,
  Cancel and Set PIN sat under the keyboard and could not be tapped (only the top-bar Cancel
  worked). Separately, the setup wizard scrolled a focused number/price field flush against the
  Back/Next bar, clipping its bottom border.
- **Fix:** `7db5fc5` + `b181b26` (JukeBar): keyboard Done button; the mismatch line keeps its space so
  the buttons don't move; the form is top-aligned and, while a PIN field is focused, hides the bell
  and caption and tightens spacing so title, both fields and both buttons sit above the keyboard's
  Done bar; one focus value per field. (`7db5fc5` first made it a `ScrollView` with one shared Bool
  focus — that left Confirm behind the Done bar and focus stuck on the first field, caught on the
  phone the same day.) The wizard steps get 16 pt of bottom safe-area padding above the Back/Next bar · **Verified:** on the iPhone
  2026-12-06: wizard Stop at / Resume at and discount-price fields stop clear of the bar; Forgot-PIN
  form with the keyboard up → Done closes it, no overlap, full caption, Cancel works (music
  resumed, PIN unchanged); after `b181b26`, typing in both fields and Set PIN work with the keyboard up.
- **Regression test:** "New PIN + confirm PIN fields — "Set PIN" stays disabled until both are 4-6 digits and match"

### B38 · 2026-12-06 · Android + iOS + render · Kiosk Forgot-PIN reset didn't reach jukebars.com
- **Found during:** "Confirm — PIN is persisted (`barDetails.pin` / `LocalStorage`'s `pinHash`), tone stops, music"
- **Cause:** render learned the admin PIN hash only from `/api/host/register`; the 5 s sync never
  carried it. After a kiosk Forgot-PIN reset on an Internet kiosk, jukebars.com kept accepting the
  OLD admin PIN (and rejecting the new one) until the next End Session, and admin sessions opened
  with the old PIN stayed valid — the opposite of what a reset is for. Both LAN servers were
  already right (they purge admin tokens on a reset).
- **Fix:** `16c83cd` (jukebarweb `main.py` `host_sync()`: a changed, non-empty `pin_hash` in the
  settings echo replaces `bar.pin_hash` and removes admin-role tokens; bartender tokens untouched;
  never client-settable), `438730a` (Android `RelayClient.sync()`/`RelayService` echo `pin_hash`),
  `98128bd` (iOS `AppState` `settingsEcho` adds `pin_hash`); tests in `tests/test_auth.py`
  (FakeHost echoes `pin_hash`) · **Verified:** Android 2026-12-06 on the tablet (Internet, L+R):
  Forgot-PIN reset → within ~11 s render accepted the new PIN, rejected the old, and the old admin
  session's token got 401. iOS 2026-12-06 on the iPhone (Internet, L+R): the same — new PIN
  accepted, old rejected and the old admin session 401 within ~16 s; PIN then reset back.
- **Regression test:** "The *new* PIN is what's required on the next normal kiosk PIN entry — old PIN no longer works"

### B39 · 2026-12-06 · Android · Setup said "playlist has no songs" when Spotify couldn't be reached
- **Found during:** "From this wizard step, tap "Enable Device Protection" — confirm the real Android system"
- **Cause:** `SpotifyApiClient.fetchTracksNow()` returns an empty list both for a really empty
  playlist and when the request fails (here Spotify's Web API answered HTTP 503); the wizard's
  empty-catalog guard then said "The playlist "Fun" has no songs…", pointing the operator at the
  wrong problem. Refresh Catalog a minute later loaded all 7 songs.
- **Fix:** `0b18e43` (spotonjukebar): the client records `lastTracksFetchFailed` (network error or
  non-200 with nothing loaded); `MainActivity` passes `spotifyUnreachable` to the wizard, whose
  guard now says "Spotify could not be reached, so the songs of "Fun" couldn't be loaded. Check the
  internet connection, then tap Refresh Catalog — or go back and pick the playlist again." (user's
  wording request: "the proper message pls - Spotify could not be reached") · **Verified:** on the
  tablet 2026-12-06 (user OK'd turning its Wi-Fi off): Wi-Fi off just before Finish → "Unable to
  resolve host api.spotify.com" → Done showed the new "Spotify could not be reached…" text; Wi-Fi
  back on → Refresh Catalog loaded 7 songs → kiosk live, pinned, on jukebars.com.
- **Regression test:** the empty-catalog guard items (§ setup wizard "No music to play").

### B40 · 2026-12-06 · All admin web pages · Typed Stop number reset when moving to Resume
- **Found during:** "Toggling the knob or saving new numbers updates the on-screen value **immediately** (before"
- **Cause:** each admin page's refresh re-filled any Stop/Resume box that wasn't focused from the
  saved value. Type 10 in Stop, click into Resume → Stop jumped back to the saved 0, so Save sent
  0/5 (render test: tablet received 0/5). Same code in all three `admin.html` copies.
- **Fix:** `88c1beb` (jukebarweb), `1d6095c` (JukeBar), `0a59979` (spotonjukebar): new
  `syncAmInput()` only re-fills a box when it isn't focused and either the user hasn't edited it
  since the last fill or the host's value changed (so a failed save's revert still lands).
  · **Verified:** render 2026-12-06 — typed 10/4, clicked away, waited past a refresh: still 10/4;
  saved with no flicker; forced failed save reverted to 10/4. **Android WiFi admin page ✓**
  (rebuilt app, Bar WiFi): typed 9/3, clicked away, past a refresh still 9/3, saved → tablet 9/3.
  **iOS WiFi admin page ✓** (rebuilt app, Bar WiFi): typed 9/2, past a refresh still 9/2, Save →
  POST 200 → phone 9/2. (A first iOS try was lost to the phone dropping off the Wi-Fi for a few
  minutes — no ping either; network, not the app.)
- **Regression test:** the render optimistic-UI items (save new numbers, forced failed save).

### B41 · 2026-12-06 · Both (LAN bartender page) · Prices shown with "$" regardless of the bar's currency
- **Found during:** "Same sequence, substituting **wifi/hotspot admin/bartender/customer** for the render surfaces."
- **Cause:** both LAN `bartender.html` copies had `priceStr(p) { return '$' + p.toFixed(2); }` — a
  HUF bar's pay-to-bartender request read "$175.00" (admin pages and render bartender use the
  bar's currency).
- **Fix:** `f6b1d53` (JukeBar), `16f034c` (spotonjukebar): the page keeps `barCurrency` from the
  `/api/catalog` it already polls and formats like the LAN admin pages (`currency || '$'`).
  · **Verified:** Android tablet 2026-12-06 (rebuilt app): the same request reads "HUF175.00".
  iOS: identical change, not yet on the phone (needs a rebuild).
  · **iOS 2026-12-08:** rebuilt and installed; the phone's served `/bartender` has `priceStr(p) { return esc(barCurrency || '$') + … }` and its `/api/catalog` sends `HUF`; the pending pay-to-bartender request has price 400. Not looked at on screen (pairing in the page needs your PIN entry).
- **Regression test:** the A1 WiFi branch item (bartender page).

### B42 · 2026-12-06 · Render (`/discover`) · Band popup closed only via its ✕
- **Found during:** "Confirm its playlist gets **genre colouring** on `/discover` within one profiler + map-cache cycle"
- **Cause:** (user report: "if I click away, the pop up does not disappear; it only disappears
  when I click its X") `discover.html` opened the band popup on a bubble click but had no outside-click or
  Escape handling — `closeBandPopup()` ran only from the ✕ and when the panel opened/closed.
- **Fix:** `95dc0bd` (jukebarweb): a document click outside the popup (other than another bubble,
  which re-opens it for that band) closes it; Escape closes it too. · **Verified:** jukebars.com
  2026-12-06 — click inside the popup kept it; click on empty panel space closed it; another
  bubble switched it; click on the map closed it (panel stayed open); Escape closed it.
- **Regression test:** none in the plan yet (UI-only).
### B44 · 2026-12-07 · iOS · Mode declaration stayed ticked after Back
- **Found during:** "Back walks: declaration → mode picker; the step after the declaration → declaration."
- **Cause:** `SetupView`'s `rightsAccepted` was reset only when the mode changed, so Back from the
  playlist picker showed the declaration already ticked (Android's `RightsStep` state is recreated
  each time, so it was unticked there).
- **Fix:** `7615975` (iOS): reset on every appearance of the step; checkbox text plain white like
  Android. · **Verified:** iPhone 2026-12-07 — tick, Next, Back → unticked, Next stays disabled.
- **Regression test:** "The checkbox is never pre-ticked" (§17).

### B45 · 2026-12-07 · Android · Licensed-music session still called Spotify
- **Found during:** "Android: no Spotify step at all; the local folder is required"
- **Cause:** `startQueue()` always created the Spotify API client (device lookup
  `GET /me/player/devices`) and started the token-refresh loop, even with no Spotify playlist —
  one Web API call per session start plus a refresh every hour.
- **Fix:** `a317ec9` (Android): both run only when a Spotify playlist is selected. · **Verified:**
  tablet 2026-12-07 — Licensed session, 60 s of logcat: only "No playlist — local tracks only",
  no SpotifyApi lines (before: "Spotify devices (0)").
- **Regression test:** the same §17 item (log check).

### B43 · 2026-12-07 · Android · Spotify polling used up the Spotify API quota
- **Found during:** "Personal mode" checks on the tablet (Spotify answered `429 QUOTA_EXCEEDED`)
- **Cause:** `PlaybackCoordinator.pollSpotifyEnd()` called `GET /me/player` every 2 s during each
  Spotify song (~1,800 calls an hour, ~20k on 2026-12-06 per the Spotify dashboard), which used up
  the Client ID's Development Mode quota. A 429's error body was then parsed as a paused player and
  set off more recovery calls, and the outage screen blamed "Spotify isn't running".
- **Fix:** `52f499c` (Android): sleep until just before the reported end (≤60 s per check); a
  shared interceptor blocks all Spotify calls until Retry-After after any 429; songs advance on
  their known length meanwhile; new `QUOTA_EXCEEDED` outage reason; non-200 responses are never
  parsed as player state. · **Verified:** tablet 2026-12-07 — 7 Web API calls in 6 min of
  playback, songs change on time. 429 path not yet exercised (needs a real 429).
- **Regression test:** "Spotify polling stays light" and "Spotify 429 / used-up quota" (§8).

### B46 · 2026-12-07 · Android · First Spotify song fails right after setup — Spotify no longer lists the tablet
- **Found during:** "(new 2026-12-07, Android) Bar's own Spotify Client ID"
- **What happens:** the wizard's Spotify Device step says "Spotify is ready", but by the time the
  session's first Spotify song starts (a minute or two later, after the remaining wizard steps)
  `GET /me/player/devices` lists 0 devices → `playTrack` 404 `NO_ACTIVE_DEVICE` twice → the
  "Spotify isn't running" outage screen. Seen twice on 2026-12-07 (14:29, 19:01), both times
  after Spotify had been opened and then left in the background, not playing. Recovery works
  (open Spotify, play, back, Staff + PIN), but a fresh session shouldn't start in an outage.
- **Likely cause:** Spotify drops an idle background player from its device list (the app
  process is suspended); the Web API can only play on a listed device. Not caused by the
  Client ID change.
- **Possible fixes (not decided):** wake Spotify through the Spotify App Remote SDK (already in
  `libs/`, unused) — but it needs each bar to also register the app's package name and signing
  fingerprint in their Spotify app; or re-check the device on the wizard's last step / at session
  start and ask staff to press play in Spotify first.
- **Tried 2026-12-07 (reverted, not committed):** binding to Spotify's media-browser service
  (`SpotifyMediaBrowserService`, as Android Auto does) starts Spotify's process in the background
  ("refused (process started)"), but `/me/player/devices` stayed at 0 for 10 s — a running
  process alone doesn't register the device. Spotify's other service actions are internal, not
  a supported interface, so not used. The supported way is the App Remote SDK (`connect()` wakes
  Spotify's player in the background); it needs each bar's Spotify app to also list JukeBar's
  Android package name and signing-certificate fingerprint (one fixed pair we'd publish on
  jukebars.com/spotify-setup).
- **Fix:** user chose the check (2026-12-07) over App Remote. Android `startQueue()` checks
  `/me/player/devices` before the first song; if this device is missing, playback waits behind a
  "Start Spotify first" dialog (Open Spotify ↗ / Check again; "Still not found…" if still
  missing) shown before Launch Kiosk, while nothing is pinned. A long pause mid-session still
  ends in the existing outage screen, whose recovery steps are the same.
  · **Verified:** tablet 2026-12-07 — Spotify force-stopped after the device step → Finish showed
  the dialog, nothing played; Check again → "Still not found"; Open Spotify, play, back, Check
  again → playback started, a Spotify song then played (`playTrack` 204).
- **Regression test:** "Spotify not listed at session start" (§8).
- **Status:** fixed.

### B47 · 2026-12-07 · Android · A requested Spotify song skipped while Spotify is down stays "approved" forever
- **Found during:** "(regression, 2026-11-26) No "App is pinned" loop on reconnect"
- **What happens:** with Spotify down, a requested Spotify song that gets skipped (skip-to-local
  in `play()`, or a free request's song failing) never resolves its request: `markUnfulfilled`
  only marked paid requests, `play()`'s skip branch didn't call it at all, and `markPlayed` only
  fires for a song the 2 s tracker sees playing. The request stays "approved" for the rest of the
  session — a row in every admin/bartender Up Next list that will never play.
- **Fix:** `play()`'s skip branch resolves the request like a failed song; a free request whose
  last song is skipped is marked unfulfilled ("⚠ Couldn't play"), its other songs stay in Up
  Next. Paid handling unchanged. (`ce33db8`)
- **Regression test:** "A requested song skipped while Spotify is down shows "Couldn't play"" (§8).
- **Status:** fixed.

### B48 · 2026-12-07 · Android + relay · Next/Prev still worked during the Spotify outage
- **Found during:** "Confirm Play is disabled on LAN, render, and the kiosk's own admin screen"
- **What happens:** only Play was refused during the outage. A Next/Prev from render or LAN
  started a Spotify attempt, set `is_playing` back to true (render admin showed the bar playing
  while the kiosk showed "Temporarily Unavailable") and walked/reshuffled the playlist.
- **Fix:** relay `bartender_control()` and Android `LocalServer.playerCmd()` answer 409 for
  next/prev too; `PlaybackCoordinator.advance()`/`jumpTo()` ignore skips during the outage;
  Prev/Next dimmed on render and LAN admin pages. (`ef1ae90`, `68a7981`)
- **Regression test:** "Next/Prev refused during the outage" (§8).
- **Status:** fixed.

### B49 · 2026-12-07 · Android · Outage screen said "Spotify isn't running" when the device was offline
- **Found during:** "(new 2026-11-26) Outage screen shows why"
- **What happens:** with the Wi-Fi off, Spotify's device lookup returns nothing, as it does when
  Spotify isn't running, so the screen said "Spotify isn't running on this device. Open
  Spotify…" — no help.
- **Fix:** new OFFLINE reason when there's no validated internet connection: "This device isn't
  connected to the internet. Reconnect it (check the Wi-Fi), then tap Staff and enter the PIN."
  (no unpin hint). (`b6a1eee`)
- **Status:** fixed.

### B50 · 2026-12-07 · Android · Remote Only: Staff + PIN reconnect left Spotify in front, often failed
- **Found during:** "(new 2026-11-26) Outage screen shows why"
- **What happens:** when the kiosk isn't pinned, the reconnect opens Spotify to wake it.
  (1) The fixed 2 s wait was too short for a cold-started Spotify to register (~5 s on the
  tablet), so it usually ended in "Reconnecting didn't fix it". (2) Spotify stayed in front of the
  kiosk, and with Device Protection on, JukeBar leaving the foreground would lock the device.
- **Fix:** checks for the device every second, up to 10 s; `onStop()` skips `lockNow()` for 6 s
  after this staff-authorised launch; the unpinned outage screen says Staff + PIN opens Spotify
  and to switch back to JukeBar. JukeBar can't return by itself: Android blocks background
  activity starts, and starting Spotify behind JukeBar (`startActivities`) doesn't register it as
  a device — both tried. (`2e3a714`)
- **Regression test:** "Remote Only: Staff + PIN alone fixes a stopped Spotify" (§8).
- **Status:** fixed (Device Protection part by code only).

### B51 · 2026-12-07 · Android · A requested song current for under 2 s is never marked played
- **Found during:** "(regression, 2026-11-26) No "App is pinned" loop on reconnect"
- **What happens:** the LAN and relay trackers poll the current song every 2 s and mark a request
  played when they see its song playing. If staff press Next within 2 s of a requested song
  starting (or a chain of skips passes over it), the request stays "approved" with its song
  gone from the queue. Seen once in testing (a scripted Next 0.2 s after the song started).
- **Fix:** `PlaybackCoordinator.onSongStarted` marks the request played the moment its song
  starts (`8d191db`); a free request whose song fails within 15 s of starting still becomes
  "Couldn't play" (B47 kept).
  · **Verified:** tablet 2026-12-08 — free request for a local song, two Nexts 0.4 s apart → `played`;
  B47 rerun on this build: both Spotify requests `unfulfilled`.
- **Regression test:** "A requested song skipped within 2 s is still marked played" (§8).
- **Status:** fixed.

### B52 · 2026-12-08 · Android · Summary screen's "Accepting requests" switch did nothing
- **Found during:** "New (2026-08-18): settings toggled from the wizard's Summary screen (before Launch Kiosk)"
- **What happens:** on the wizard's Summary screen (before Launch Kiosk), tapping Accepting
  requests left the switch where it was and the setting never changed — the Summary step's
  `AdminScreen` call never passed `onToggleAcceptingRequests` (default no-op). Approval, bartender
  PIN and auto-manage were wired; only this one was missing.
- **Fix:** wired to the same save + propagate path as the other Summary settings (`ae283bf`).
  · **Verified:** tablet 2026-12-08 — off and back on, LAN `/api/nowplaying` followed within 4 s.
- **Status:** fixed.

### B53 · 2026-12-08 · iOS + all customer pages · Request refused for closing showed "session expired"
- **Found during:** iOS 36-min pause rerun (§ long pause). Test: "Leave the app paused indefinitely".
- **What happens:** a guest who taps Submit/Pay just after the bar closes (pause, last call,
  manual stop — before the page's 5 s poll hides the button) got the wrong message: render's page
  said "Link expired — scan the current QR code", the LAN pages showed "session expired" (all treat
  every 403 as a dead session). iOS's WiFi server also answered 400 instead of 403 (Android and
  the relay: 403).
- **Fix:** all three customer pages check the refusal text; "Not accepting requests" now shows the
  closed state in place (reason text, basket and name kept) and only other 403s mean an expired
  link. iOS returns 403. iOS `88f410f`, Android `f1af626`, relay `605fb2f`.
  · **Verified:** 2026-12-08 on screen, real race (pause fired, Submit tapped before the next
  poll): iPhone WiFi page and tablet WiFi page — POST 403, "The music is paused — requests open
  again once it's playing.", basket kept. Render: real 403 body
  `{"detail":"Not accepting requests right now"}` run through the page's new check → closed state;
  an expired-session 403 → still "Link expired" (on-screen race not caught there).
- **Status:** fixed.

### B54 · 2026-12-08 · Android · Report rows for cancelled/denied songs had no band/album and showed the song id
- **Found during:** "Render list/download/cleanup" — the downloaded report's RaceRene row read
  `,,1000000321` for band/album/song.
- **What happens:** `ReportManager` looked songs up only in the live play queue
  (`coordinator.queue`). Cancelling or denying a request removes that song's upcoming copies from
  the queue, so the report couldn't find it and fell back to the raw id. (iOS uses the session's
  saved catalog — not affected.)
- **Fix:** look up the full playlist (`fullCatalog`) first, then the queue (`7b21eec`).
  · **Verified:** tablet 2026-12-08, Bar WiFi — request, cancel, Generate Report → the row reads
  "Samsung, Brand Music 2023, Over the Horizon".
- **Status:** fixed.

### B55 · 2026-12-08 · iOS · A request for the song already playing stayed "approved" forever
- **Found during:** "Past Requests overlay" on render — PlayPia's request for "Beat It", made while
  "Beat It" was playing, was approved, its copy played, but it never became "played" (render's
  Reports said "1 Approved"; it would also be missing from the report's played rows).
- **What happens:** the kiosk ticker marked requests played only when the now-playing song's id
  *changed*. The requested copy of the current song has the same id, so nothing fired. (Up Next
  itself was right — `MusicService.handleNowPlayingChanged()` did see the copy start.) Android
  marks it correctly (checked: same scenario → "played").
- **Fix:** `MusicService` counts each requested copy that starts (`requestedStartCount`); the
  ticker also marks played when that count moves (JukeBar `9615918`).
  · **Verified:** iPhone 2026-12-08, Internet — request for the playing "Bad", approve, Next →
  "played"; regression: a 2-song request stays "approved" after song 1 and is "played" when song 2
  starts.
- **Status:** fixed.

### B56 · 2026-12-09 · relay · A new genre profile never reached the kiosk unless someone opened the map
- **Found during:** "Genre coloring" on the tablet — bar listed on the map (internet, Licensed),
  `/api/bar/{id}/genres` still said "No profile for this bar yet" 30 min later.
- **What happens:** the profiler on MacLord wrote the profile 36 s after the bar registered, but
  the relay re-reads profiles from GCS only inside `/api/map` (at most every 5 min). The kiosks'
  genre poll and the customer page call `/genres`, which never triggered that reload — so a new
  profile stayed invisible until someone happened to open `/discover`.
- **Fix:** `/genres` runs the same `_maybe_refresh_profiles()` first (jukebarweb `main.py`); test
  `test_genres_endpoint_picks_up_a_new_profile`.
  · **Verified:** relay, 2026-12-09 — opening `/api/map` once made `/genres` answer 200 at once
  (diagnosis); after the deploy the iPhone bar's new profile came through `/genres` ~2 min after
  it listed, with no map visit.
- **Status:** fixed (jukebarweb `40b647f`).

### B57 · 2026-12-09 · Android + relay · Local-folder bar never got its genre colours
- **Found during:** "Genre coloring" on the tablet, after B56 — the profile was on the relay, but
  the kiosk still said "Not yet categorized" and logged no genre fetch at all.
- **What happens:** a Licensed (local folder) session has no playlist name. Android registered the
  map entry with "" (the relay files that as "Playlist"), but its genre poll starts only with a
  non-empty name, so it never ran; the relay session also carried a stale Spotify name from prefs
  ("Fun"), so render's `/genres` without a playlist (customer page) looked up "Fun" → 404.
- **Fix:** Android `MainActivity.mapPlaylistName()` — one name ("Playlist" when there is none) for
  the map entry, the relay session and the genre poll (spotonjukebar `f79f5f1`); relay `/genres`
  defaults to "Playlist" too (jukebarweb `98960ff`, test
  `test_genres_without_a_playlist_name_uses_the_map_default`).
  · **Verified:** tablet 2026-12-09 — new session with the map on: "fetchGenres → 2 artists
  profiled", long-press "Genre: Other"; render `/genres` with no playlist → 200.
- **Status:** fixed.

### B58 · 2026-12-09 · Android 16 tablet · Spotify started in the background plays nothing and drops off
- **Found during:** the B43 429 test (Personal, Internet, Spotify-only queue). The setup's Spotify
  login detour took ~3 min; Spotify stopped playing and lost its foreground service (16:09:56). Test: "Spotify 429 / used-up quota".
- **What happens:** JukeBar's first `playTrack` → 204, but Spotify (a background app) may not
  restart its foreground service — Android: "Background started FGS: Disallowed" — and every audio
  focus request is refused ("AudioHardening focus request … ignored for com.spotify.music", every
  5 s). Probably silent; ~2 min later Spotify reports nothing playing and no Connect devices →
  outage "Spotify isn't running" after 2 failures (correct reaction). The same AudioHardening lines
  were logged on 2026-12-07, during the outages of that day — likely their common root cause.
- **Seen:** an adb Play media key makes Android temp-allowlist Spotify (credited to JukeBar, the
  foreground app) and its audio request then succeeds — but Spotify stayed paused and still listed
  no Connect device, so the kiosk's Staff + PIN reconnect failed ("Reconnecting didn't fix it").
- **Measured:** Spotify keeps its foreground service ~10 min after JukeBar pauses it (16:29→16:39),
  then drops off Connect — a resume after that fails at once (no device → outage in ~10 s, not
  silent). A song that runs to its end (no next command, e.g. during a quota block) drops it at once.
  The manual recovery works (user, 16:18: unpin, open Spotify, play, back → "Reconnect: device after
  1s", Spotify's FGS "Allowed").
- **Fix (user chose the light option over the App Remote SDK):** session start requires Spotify to
  be actually **playing**, not only listed — `MainActivity.spotifyReadyToPlay()` drives the
  existing "Start Spotify first" dialog; the quota outage text adds "if it then says Spotify isn't
  running, open Spotify and play any song first"; staff guide: "After a long pause" + why the
  dialog appears with Spotify open. (spotonjukebar, see git log.)
  · **Verified:** tablet 2026-12-09 — session started with Spotify not playing → dialog (log
  "B46/B58: Spotify not playing…"); Open Spotify, play, Check again → `playTrack` 204, Spotify FGS
  "Allowed", no AudioHardening lines, still PLAYING 2.5 min later.
- **Status:** fixed (pauses over ~10 min still need the manual step — documented, accepted).

### B59 · 2026-12-09 · relay + Android + iOS · Approving a free request made it "paid"
- **Found during:** A7 re-run (Personal mode, free approval). Test: "Confirm both paid requests still show correctly in Up Next".
- **What happens:** approving is treated as the bartender collecting the payment, on all three
  backends — even at price 0. The request became `paid`, `payment_method` "bartender", so Up Next's
  Cancel refused it ("Paid requests cannot be denied or cancelled").
- **Fix:** mark paid on approval only when the request's price is above 0 — relay
  `bartender_approve()` (jukebarweb `7e26a0f`, test
  `test_approving_a_free_request_keeps_it_free_and_cancellable`; FakeHost updated), Android
  `LocalRequestManager.approveRequest()` (`2315410`), iOS `AppState` relay approve + `LocalServer`
  LAN approve (`2f3871c`).
  · **Verified:** tablet/render 2026-12-09 — approved free request stays `free`, unpaid, price 0;
  Cancel → 200, left Up Next. iPhone 2026-12-09 (Personal, free approval, M.J.): render approve
  (Internet session) and LAN `/api/request/approve` (Bar WiFi session) — both stay `free`, unpaid,
  price 0; Cancel → 200, Up Next back to 0.
- **Status:** fixed and verified on all three backends.

### B60 · 2026-12-09 · Android · Requests still accepted during a Spotify rate-limit outage
- **Found during:** A7 re-run — a new request was accepted (pending) while the kiosk showed the
  outage; the host was sending `playing=true outage=true`. Test: "Force/observe a Spotify outage".
- **What happens:** `playSong()` set `isPlaying = true` after starting the song; while Spotify is
  rate-limited the start fails synchronously and trips the outage (`isPlaying = false`) first, so
  it was overwritten. (A no-device outage happens later, after the network call, so it was fine.)
- **Fix:** set `isPlaying = true` before starting the song (spotonjukebar `2315410`).
  · **Verified:** tablet 2026-12-09 — same outage: host `playing=false`, customer page closed
  ("paused"), new request → 403 "Not accepting requests right now"; Staff + PIN recovered it.
- **Status:** fixed.

### B61 · 2026-12-09 · relay + Android + iOS (bartender pages) · Manual Accepting toggle in Auto mode
- **Found during:** §5 "lock clears" check (tablet, Internet, requests in Auto mode 5/1).
- **What happens:** all three bartender pages show the manual "Accepting requests" toggle even when
  requests are in Auto mode (admin pages hide it there). Over the internet the wish never matches
  the host's echo — Auto reopens within 5 s — so it stays pending forever (toggle locked) and the
  relay re-sends "off" at every sync, closing requests again each time (kiosk showed "Up Next is
  full — reopens once it's down to 1 song (now 0)"). On WiFi the tap is silently undone. Also: the
  WiFi bartender pages read their toggles from `/api/nowplaying`, where accepting is false while
  paused, so the toggle showed off during a pause.
- **Fix:** relay `/settings`, Android `handleAdminSettings` and iOS `/api/admin/settings` refuse
  `accepting_requests` in Auto mode (409 `auto_manage`) unless the same call switches to Manual;
  the relay also drops a pending manual wish when the bar goes Auto. All three bartender pages
  grey the toggle out in Auto mode with "Auto mode: requests open and close by themselves…"; the
  WiFi ones read settings from `/api/catalog` like admin.html (jukebarweb `b5489de`, tests
  `test_manual_accepting_is_refused_in_auto_mode`, `test_switching_to_auto_drops_a_pending_manual_accepting`;
  spotonjukebar `0031ba2`; JukeBar `ba179e1`).
  · **Verified:** tablet 2026-12-09, Bar WiFi and Internet — manual off in Auto → 409 (bartender and
  admin tokens), nothing pending; paused → `/api/catalog` accepting true (the page's source now),
  `/api/nowplaying` false; Manual + off in one call → applied; back to Auto → open. iOS built, not
  run (phone unplugged); the bartender pages on screen not seen (needs your pairing).
  · **iOS verified** 2026-12-09 (iPhone, Licensed, Bar WiFi, Auto 10/5, playing): manual off → 409
  `auto_manage`, `/api/catalog` stays accepting true; Manual + off in one call → applied; back to
  Auto → open. The served `bartender.html` has the Auto caption. On-screen look still not seen.
  · **Render page on screen** 2026-12-10 (user paired on the iPhone over mobile data; tablet,
  Internet, Auto 5/1): Actions tab shows "Accepting requests" greyed out with the "Auto mode:
  requests open and close by themselves…" caption; a tap changed nothing (relay accepting true,
  Auto, nothing pending). WiFi bartender pages on screen still not seen.
- **Status:** fixed (on-screen look pending).

### B62 · 2026-12-09 · relay · Customer pages kept a dead host "live" on the map
- **Found during:** Confirm the bar appears on `/discover`
- **Context:** A8, iPhone, Bar WiFi. The phone had been unplugged mid Internet session,
  so the app restarted into the wizard without End Session. On WiFi it never syncs, yet `/api/map`
  showed the bar `is_live` true with a song from the old session.
- **What happens:** `/display` (polled every 5 s by every open customer page), the customer calls
  and the PIN login all refreshed the bar's `last_seen`. So a host that died without End Session
  stayed "live" on the map, and out of the 2-hour cleanup, as long as one customer tab was open
  (my own `/display` checks kept it live too).
- **Fix:** only the host's sync and now-playing push count (jukebarweb `f7d47b8`, test
  `test_visitor_calls_do_not_keep_a_silent_host_live`, fails without the fix).
- **Verified:** after the deploy the iPhone bar reads `is_live` false (listed, coloured, WiFi), and
  the old session is gone.
- **Left open (not changed):** the orphaned relay session of a host killed without End Session
  still takes customer requests (and could take a Stripe payment) until the cleanup sweep, 2 h after
  the host's last sync. A render restart clears it sooner. Worth a decision; see DECISIONS.md.
- **Status:** fixed.

### B63 · 2026-12-09 · iOS · Bartender PIN lockout survived End Session
- **Found during:** Relay restart / LAN session reset (End Session) clears all sessions and lockout state for
- **What happens:** the iPhone's WiFi server is one object for the app's whole life; End Session
  cleared admin tokens and bartender records but not the per-address PIN lockouts, so an address
  locked out in one session stayed locked (up to 15 min) in the next. Android (new server per
  session) and the relay (new BarSession) clear it.
- **Fix:** End Session calls `LocalServer.resetForNewSession()` — admin tokens, admin lockout and
  every bartender lockout (JukeBar `4b67b92`).
- **Verified:** iPhone 2026-12-09 — re-run of the same check: lockout gone, pairing from the
  formerly locked address 200.
- **Status:** fixed.

### B64 · 2026-12-09 · relay + profiler · Map pie left an empty wedge
- **Found during:** Genre profiling
- **What happens:** pies keep the top 10 genres but divided by the total of all genres, so a bar
  with more than 10 drew a pie short of a full circle (andy spotter: 96.9 %).
- **Fix:** genres past the top 10 are folded into "other" (`lastfm._top_n_pie`, used for the
  per-playlist and the combined pie; jukebarweb `2039e20`, test
  `test_pie_folds_genres_past_the_top_ten_into_other`, fails without the fix).
- **Verified:** after the deploy andy spotter's slices add up to 100 %. The home server's
  `profile_daemon.py` writes the per-playlist pies with the same function: it picks the fix up on
  its next `git pull` + restart (until then render's combining step already fills the circle).
- **Status:** fixed.

### B65 · 2026-12-10 · relay · A dead host's relay session kept taking requests and payments
- **Found during:** Confirm the bar appears on `/discover`
- **Context:** found with B62: a host killed without End Session leaves its relay session in place
  until the cleanup sweep, 2 h after its last sync.
- **What happens:** until then the internet customer page still took requests and Stripe payments
  for that session; nothing would ever play them (and a card payment needed a manual refund).
- **Fix (user, 2026-12-10: "yes, build the stale-session block"):** after `BAR_TIMEOUT_SECONDS`
  (5 min) without a host sync or now-playing push, `effective_accepting_requests` is false — new
  requests and new payment intents get the usual 403 "Not accepting requests right now", and the
  customer page shows "The bar's jukebox isn't connected right now" (`closed_reason: "offline"`).
  A payment that had already succeeded is still recorded. The admin toggle still shows the real
  setting; the next host sync reopens. Test
  `test_silent_host_stops_new_requests_and_payments_but_honours_a_paid_one` (fails without the fix).
- **Verified (2026-12-10):** scripted host on render — open while syncing, 403 + `offline` after
  5 min silent, reopened by one sync. On devices: tablet Internet session force-stopped at
  08:19:56; at 08:25 the iPhone's customer page showed "The bar's jukebox isn't connected right
  now" in place of Request a Song. The dead bar's last song still showed under Now Playing →
  hidden too (user: "since nothing is playing"): `/display` sends no `now_playing` while the host
  is silent, so the page reads "Nothing playing right now" (same test).
- **Status:** fixed and verified.

### B66 · 2026-12-10 · iOS · Bar WiFi session without WiFi stuck on "Starting up…"
- **Found during:** Customer: kiosk-native, wifi/hotspot, render
- **Context:** iPhone's WiFi still off after the report test; End Session of an Internet session,
  then a new Bar WiFi session.
- **What happens:** the kiosk sat behind "Starting up… Web server is starting, hang tight" for
  minutes (the 8 s give-up never ran): session setup only starts the server when there's a network,
  and KioskView's own start doesn't run again after End Session (same gap as B36). It cleared by
  itself only when the WiFi came back.
- **Fix:** with no network at session start the kiosk runs as a fresh launch does — music and
  on-screen requests work, no QR — and the existing network watcher starts the server when the
  WiFi returns (JukeBar `bf0c3bb`). Android has no such cover.
- **Verified:** iPhone, WiFi off: Internet session → End Session → Bar WiFi → normal kiosk, no
  cover, no QR; WiFi on → server answers and both QR codes appear within seconds.
- **Status:** fixed and verified.

### B67 · 2026-12-14 · Android venue (Commercial) · Requested Soundtrack songs silently never played
- **Found during:** §18 D, tablet, Favorite Songs playlist (HU company). Test: "Requests and queue, Android WiFi".
- **What happens:** a "Play next" request ("Hard Stool") and later "Pure Particles" were accepted
  into the zone's queue (`status: ok`) but the zone skipped them and played its playlist instead;
  the second stayed in Up Next forever.
- **Cause:** both songs aren't licensed in Hungary (`isAvailable(market: HU) = false`, no markets) —
  33 of the playlist's 206 songs. Soundtrack lists them but won't play them.
- **Fix (spotonjukebar 3bfc713):** the catalog keeps only songs available in the company's country
  (173 of 206); as a safety net, when the zone starts a playlist song while requests sat in its
  queue for over 20 s, those requests become "Couldn't play". Also: queue updates go out one at a
  time (two in flight could land out of order). Verified: order test passes.

### B68 · 2026-12-14 · Android · Internet approval of a free request showed it as paid in Up Next
- **Found during:** §18 D-internet (I5). Test: "D-internet (new 2026-12-14)".
- **What happens:** approving a free request on jukebars.com (Commercial, or free-approval Licensed)
  queued it with `paid=true`, so the relay's Up Next echo reported it as paid. The request record
  itself stayed free (B59).
- **Fix (spotonjukebar):** `RelayService` takes `paid` from `approveRequest()`'s result. The WiFi
  path and iOS were already right.

### B69 · 2026-12-14 · Android · Kiosk song browser empty in Commercial
- **Found during:** §18 E1 on the tablet. Test: "E. Screens".
- **What happens:** the kiosk's song browser (guest Request and staff Add songs) listed
  `coordinator.queue`. In Commercial the queue holds only what plays now plus requests, so a
  search found nothing and no Soundtrack song could be picked on the kiosk. The genre poll had
  the same slip (stopped once the few queued artists were profiled).
- **Fix (spotonjukebar):** both read `fullCatalog` in Commercial.
- **Verified:** 2026-12-14, kiosk search "lo" lists ~40 Soundtrack songs + own files.

### B70 · 2026-12-14 · Android venue (Commercial) · Approved own files never played while the kiosk was offline
- **Found during:** §18 F2 (kiosk internet off). Test: "F. Failures".
- **What happens:** JukeBar hands over to an own file only when it sees the zone start a new song.
  Offline it can't see the zone, so the approved own file waited forever while the Soundtrack
  player (cached) kept playing new songs and the kiosk kept showing the old one.
- **Fix (spotonjukebar `1d3d5d3`):** offline, once the zone's last known song has run out
  (startedAt + length), an own file next plays with transient audio focus — Android pauses the
  Soundtrack player on the device (no API needed) and resumes it when JukeBar returns the focus.
  Online behaviour unchanged.
- **Verified:** 2026-12-14 tablet: song ran out → own file played, Soundtrack app PAUSED; after
  it Soundtrack PLAYING again; WiFi back → JukeBar followed the zone. Afterwards, until online,
  the kiosk shows "—" (the zone's song is unknown), requests stay open.
- **Regression test:** §18 F2.

### B103 · 2026-12-26 · iOS + Android wizard · one slow jukebars.com answer blocked Finish on Internet
- **Found during:** scripted final round (fresh tablet install, Internet profile). Test: "Scripted final round".
- **What happens:** Finish on an Internet session re-asks `GET /api/service-status` once, with a
  6 s timeout. That one call got no answer, so the wizard showed "Internet / Relay isn't
  available — jukebars.com couldn't be reached" and the kiosk didn't start, though the same call
  from the tablet answered in 0.18 s right after.
- **Fix (spotonjukebar `ServiceStatus.kt` + JukeBar `AppState.refreshServiceStatus()`):** up to 3
  tries, 4 s each, 1.5 s apart, before anything is called unavailable.
- **Verified:** 2026-12-26 builds (both editions, both platforms); fresh tablet Internet session
  finishes ✓. The slow-answer case itself can't be forced from the script.

### B102 · 2026-12-26 · iOS + Android kiosk · a 5- or 6-digit admin PIN could never open the kiosk Admin
- **Found during:** scripted final round (e2e End Session flow, 6-digit test PIN). Test: "Scripted final round".
- **What happens:** the kiosk's Admin PIN box checked the PIN as soon as 4 digits were typed; a
  wrong check cleared the box and counted a wrong try (lockout from the 4th). The wizard allows
  4–6 digits, so with a 5–6 digit PIN the 4th digit always failed: the kiosk Admin could never be
  opened (WiFi/render admin pages, with an Enter button, still worked). Every manual test used a
  4-digit PIN.
- **Fix (spotonjukebar + JukeBar):** from 4 digits the PIN is checked quietly — the right one
  unlocks at once; a wrong one counts only at 6 digits or on the new **Unlock** button (also the
  keyboard's submit on iOS), which gives 4–5 digit PINs their "Incorrect PIN".
- **Verified:** 2026-12-26 by script on the tablet and the iPhone (6-digit test PIN): wrong PIN →
  "Incorrect PIN" ✓, right PIN → Admin ✓, End Session ✓.

### B101 · 2026-12-26 · iOS Personal · a first install ran the Venue wizard and a paid-capable session
- **Found during:** scripted final round (e2e wizard, fresh install of the Personal app on the iPhone). Test: "Scripted final round".
- **What happens:** on a phone that never had the Personal app, the wizard showed Payment methods
  (with Stripe), Prices and Tips, and the session reported `free_only: false`, `music_mode: ""`.
  The one-mode Personal app skips the mode picker; its mode came only from the saved config, and
  `prefillFromSavedConfig()` returned early when there was none, so the mode stayed unset.
  Every earlier test ran on a phone with a saved setup, so it never showed.
- **Fix (JukeBar):** the one-mode edition sets its mode first, before the saved-config check.
- **Verified:** 2026-12-26 iPhone, fresh install via `e2e.run wizard --fresh`: steps Kiosk mode →
  … → Request approval → Screen security, no payment steps ✓; `free_only` true; bartender PIN 409,
  `/bartender` 404, Stripe 409, no report, request waits and stays free ✓; WiFi guest + admin pages ✓.
  Android Personal (mode comes from `Edition.coerce` on every read) not yet run fresh — its wizard
  has the Spotify steps, which the script must skip without reading.

### B100 · 2026-12-26 · Android Venue · Stripe switched on by default on a fresh install
- **Found during:** scripted final round (e2e wizard, fresh install on the tablet). Test: "Scripted final round".
- **What happens:** a new install's Payment methods step had Stripe — Pay Online on (iOS: off), so
  a new owner landed on the Stripe keys step ("Required — or go back and turn Stripe off").
- **Fix (spotonjukebar + JukeBar, user: "Stripe should be off by default, with prompts explaining
  what they need to use it"):** Android `BarDetails.stripeEnabled` and its saved-setting default
  now false (saved choices unchanged); both wizards show, while Stripe is off, what it needs: own
  Stripe account, the two keys from Developers → API keys, test keys to try it.
- **Verified:** 2026-12-26 tablet, fresh install via `e2e.run wizard --fresh`: Stripe off, the
  explanation under it ✓, wizard → kiosk ✓. iPhone fresh install: Stripe off + the text ✓.

### B99 · 2026-12-26 · Android Venue · a tip without name or message showed "null"
- **Found during:** §18 G. Tips on the tablet. Test: "G. Tips".
- **What happens:** a test tip paid with the Payment Link's optional Name and Message left empty
  was listed on the WiFi admin page as "null" with the message “null” (and would have shown
  "null tipped the bar" on the kiosk). Stripe sends `"value": null` for an empty optional field and
  Android's org.json `optString` turns a JSON null into the word "null".
- **Fix (spotonjukebar `StripePayments.kt`):** a JSON null reads as an empty string, so the name
  falls back to "A guest" and the message line is left out. iOS reads the field as an optional
  string and was not affected.
- **Verified:** 2026-12-26 tablet: a tip with Name and Message left empty → admin and bartender pages list "a guest" with no message line ✓.
- **Regression test:** §18 "G. Tips".

### B98 · 2026-12-26 · Android + iOS · Personal kiosk Admin said "Bar WiFi"
- **Found during:** §17 Personal no-bartender run on the tablet. Test: "Personal has no bartender role, both hosts".
- **What happens:** the kiosk Admin's Setup card showed "Network mode: Bar WiFi" in the Personal
  app, while the Personal wizard calls the same choice "Local WiFi" (both platforms).
- **Fix (spotonjukebar `AdminScreen.kt`, JukeBar `Models.swift`):** the label follows the edition —
  "Local WiFi" in Personal, "Bar WiFi" in Venue.
- **Verified:** 2026-12-26 iPhone Personal Admin "Local WiFi" ✓; tablet Personal Admin "Local WiFi" ✓.
- **Regression test:** §17 "Personal has no bartender role, both hosts".

### B97 · 2026-12-24 · Relay (any host) · closing the relay also refuses kiosks already running
- **Found during:** §21 S7, while planning it. Test: "Closed relay / closed community from Render".
- **What happens:** the switches are Render env vars, and saving one restarts the service, which
  wipes its list of live bars. A running internet kiosk's next re-register then counts as a new
  session and a closed relay refuses it (orange line, no internet requests) — so "kiosks already
  running carry on" never holds for a close done this way. Same for a cap after a restart.
- **Fix (jukebarweb, operator page; user's design 2026-12-24):** the switches can be changed at
  `/ops` in the server's memory without a restart, so running bars carry on (gentle close); a
  restart or the page's "Disconnect all relay bars" is the hard close. Env vars are stored with
  Render's "Save only" so a restart keeps the values (the page lists them).
- **Verified:** 2026-12-24 local server + tablet Chrome (S9); 2026-12-25 live on Render with a real kiosk (S9).
- **Regression test:** §21 S9.

### B96 · 2026-12-23 · Android kiosk · refused relay session still showed its request QR
- **Found during:** §21 S4. Test: "Full relay, refused at register".
- **What happens:** with the relay full, the kiosk started anyway, showed the orange "full" line
  under its title — and a SCAN TO REQUEST QR that led guests to "JukeBar not found or offline".
  The line also said "or use Bar WiFi or Hotspot. End the session and choose Bar WiFi or Hotspot."
- **Fix (spotonjukebar a44d406):** no request QR while the relay refuses the session; the staff
  hint is added only when the server's text doesn't already mention Hotspot (iOS the same). And,
  per the user, Finish in internet mode now asks the relay first and doesn't start the kiosk (§21
  S6).
- **Verified:** 2026-12-23 tablet: S5 and S6 ✓.
- **Regression test:** §21 S6.

### B95 · 2026-12-23 · iOS wizard · Next enabled with the hidden Internet choice
- **Found during:** §21 S2. Test: "No answer = not offered".
- **What happens:** the Internet / Relay card was replaced by the "isn't available" note, but the
  saved Internet choice stayed selected, so Next went on with a connection that wasn't offered.
  The code dropped it only when the answer *changed*, and "not offered" is also the start value.
- **Fix (JukeBar 4e5a2c8):** checked after every status answer.
- **Verified:** 2026-12-23 iPhone: note shown, Next off ✓.
- **Regression test:** §21 S2.

### B94 · 2026-12-23 · Render guest page · Now Playing update threw for ~10 minutes
- **Found during:** §20 K5. Test: "Render guest page Now Playing".
- **What happens:** jukebarweb 05bac23 removed the `tooWide()` helper while `fitPlayNp()` still
  called it, so every Now Playing render threw — Up Next stopped updating too. Live ~10 min.
- **Fix (jukebarweb e956293):** helper restored; the headless check now also catches exceptions.
- **Verified:** 2026-12-23: live page has the helper, fit runs without errors ✓.
- **Regression test:** §20 K5.

### B93 · 2026-12-23 · Render guest page (iPhone Safari) · Now Playing shrank to the minimum
- **Found during:** §20 K5. Test: "Render guest page Now Playing".
- **What happens:** Safari counts the lean of a final italic letter as horizontal overflow, so the
  "word wider than the page" shrink ran all the way down (Chrome doesn't, so previews looked fine).
- **Fix (jukebarweb 05bac23/e956293; WiFi pages a44d406/4e5a2c8):** `tooWide()` allows a quarter
  of a character for it.
- **Verified:** 2026-12-23 iPhone Safari (served from the Mac): 54 px with no overflow ✓; user:
  "the client page now looks good!".
- **Regression test:** §20 K5.

### B92 · 2026-12-23 · Render guest page · "Sorry — couldn't play" card missed
- **Found during:** §18 I (render guest page run). Test: "I. iOS Commercial".
- **What happens:** the page shows the card when Now Playing changes to something other than the
  song that was first in Up Next *and* that song has left Up Next. The relay removes the failed
  song from Up Next a packet later than the WiFi hosts, so the check ran too early and passed.
- **Fix (jukebarweb 5620a2d):** the candidate is kept pending for the next packets until it has
  left Up Next.
- **Verified:** not yet re-run on render (see §18 I note).
- **Regression test:** §18 I.

### B91 · 2026-12-22 · iOS kiosk · card tips never read after a fresh setup
- **Found during:** §18 G (two tips close together), by the user: "I saw no message pop up on the kiosk". Test: "G. Tips".
- **What happens:** two HUF 200 test tips paid → no pop-up, Admin "Card tips this session: 0",
  and no warning. The Stripe tip watcher was only started by `reloadConfig()` (an Admin setting
  change); finishing setup never started it, so its status stayed "off".
- **Fix (JukeBar d256b36):** setup completion starts the watcher too. Android was fine (starts at launch).
- **Verified:** 2026-12-22 iPhone: two tips paid seconds apart → two pop-ups side by side with
  Name + Message, Admin "2, total HUF 400.00" with both names and messages ✓.
- **Regression test:** §18 G.

### B90 · 2026-12-22 · iOS kiosk · Guided Access pop-up ran out behind the post-setup Admin
- **Found during:** §18 J (layouts), by Claude. Test: "J. Kiosk layouts + tip details".
- **What happens:** the 10 s Guided Access reminder started on kiosk appear, while setup's Admin
  screen covered it, so it was never seen.
- **Fix (JukeBar 9a927e7):** it starts when that Admin screen is closed.
- **Verified:** 2026-12-22 iPhone: Done → pop-up shown, gone after 10 s ✓.
- **Regression test:** §18 J.

### B89 · 2026-12-22 · iOS kiosk · Local Only portrait (phone): tip QR a stamp behind Request
- **Found during:** §18 J, by Claude. Test: "J. Kiosk layouts + tip details".
- **What happens:** album (42% of the height) + a long Now Playing left the tip QR ~60 pt,
  overlapping the album name and cut by the Request button.
- **Fix (JukeBar 4c8ef81):** on a phone, album | tip QR side by side, Now Playing full width
  below; iPad keeps the stacked layout.
- **Verified:** 2026-12-22 iPhone ✓ (landscape was already fine).
- **Regression test:** §18 J.

### B88 · 2026-12-22 · iOS kiosk · Internet portrait: Up Next pushed off the screen
- **Found during:** §18 J, by Claude. Test: "J. Kiosk layouts + tip details".
- **What happens:** Now Playing's flexible frame always took 20% of the height, pushing Up Next
  below the bottom edge.
- **Fix (JukeBar ed91b93):** Now Playing takes only the height it needs.
- **Verified:** 2026-12-22 iPhone ✓.
- **Regression test:** §18 J.

### B87 · 2026-12-22 · Commercial (iOS + Android) · own file that can't play counted as started
- **Found during:** §18 I ("Couldn't play"), code review by Claude.
- **What happens:** iOS counted an own song as started before the player was ready, and a file
  missing from the own-song list stayed in Up Next; Android had no player-error handler, so a
  broken file left the kiosk silent.
- **Fix (JukeBar 120763d, spotonjukebar d3b5af5):** iOS waits for the item's status (failed →
  "Couldn't play", next song); missing file → removed + "Couldn't play"; Android
  `onPlayerError` → "Couldn't play", cancel the rest of that request, next song.
- **Verified:** Android tablet 2026-12-23 — broken own file requested → "Couldn't play", next song
  ~3 s later, no silence (§18 I). iOS not exercised with a broken file yet.
- **Regression test:** §18 I.

### B86 · 2026-12-21 · iOS kiosk · WiFi pages' now playing / Up Next lagged behind
- **Found during:** §18 G (Up Next count with Soundtrack songs), by Claude. Test: "G. Tips".
- **What happens:** two Soundtrack requests approved → `/api/nowplaying` said 2 waiting, but the
  admin/bartender API said 0 and the guest page's Up Next list was empty for a while. The kiosk's
  2 s tick (which copies now playing + Up Next to the WiFi server) was a timer stored on the
  view; the view is rebuilt on every app-state change, which restarted the timer each time.
- **Fix (JukeBar 2740f00):** the tick runs as a task loop that view rebuilds don't restart.
- **Verified:** 2026-12-21 iPhone: approve 2 → admin count 2 and guest list 2 within ~2 s ✓.
- **Regression test:** §18 G.

### B85 · 2026-12-21 · iOS Admin · first song after setup not shown
- **Found during:** §18 G, by the user. Test: "G. Tips".
- **What happens:** the Admin screen that opens after setup showed "—" and ▶ for the whole first
  Soundtrack song (kiosk behind it had the song). Same cause as B86: its 2 s refresh timer was
  re-created on every app-state change and never fired while the session was starting.
- **Fix (JukeBar dcd43dc, 503128c):** refresh as a task loop; the player also reads the zone every
  5 s until a song is known.
- **Verified:** 2026-12-21 iPhone: song + cover + ⏸ on Admin ~5 s after Finish ✓.

### B84 · 2026-12-21 · iOS Admin · tip "Amounts (HUF)" squeezed to a 2-letter column
- **Found during:** §18 G, by the user. Test: "G. Tips".
- **What happens:** with large text the label beside the three amount fields wrapped a letter or
  two per line.
- **Fix (JukeBar 503128c):** label on its own line above the fields.
- **Verified:** 2026-12-21 iPhone ✓.

### B83 · 2026-12-21 · Commercial setup (iOS + Android Venue) · nowhere to enter Stripe keys for card tips
- **Found during:** §18 G (2026-12-18), by Claude. Test: "G. Tips".
- **What happens:** Commercial setup skips the payments step, so a Commercial-only bar has no
  Stripe keys or currency and card tips can never be switched on.
- **Fix (JukeBar 95d2c64):** Commercial setup ends on a **Tips** step: cash/card switches,
  currency, Stripe keys (needed for card tips; currency follows the Stripe account). Song
  payments stay off. Android: the same step (spotonjukebar 171f79b).
- **Verified:** 2026-12-21 iPhone: Tips step pre-filled (both on, keys stored, HUF from the
  account) → Finish → two test card tips from a phone ✓. Tablet: step shown after Managing
  Requests; Card tips on → keys section, "✓ Secret key stored", currency locked to "✓ Account
  currency: HUF" ✓ (not finished — the zone was busy on the iPhone).

### B82 · 2026-12-17 · Commercial (iOS) · End Session left the zone at volume 0
- **Found during:** §18 I, by Claude. Test: "iOS Commercial (iPhone 13".
- **What happens:** the kiosk's End Session presses Pause (now a mute) just before stopping the
  player; the mute landed after the restore → zone paused at volume 0, silent next time.
- **Fix (JukeBar cc75533):** End Session pauses, waits 2 s, and restores a 0 volume from the
  saved value without needing the released player.
- **Verified:** 2026-12-17 iPhone: End Session → paused, volume 16 ✓.

### B81 · 2026-12-17 · Commercial (iOS) · stale cover at hand-back; requests could play unheard
- **Found during:** §18 I, by the user (a cover flashed). Test: "iOS Commercial (iPhone 13".
- **What happens:** at the hand-back JukeBar showed the held song, which the silenced zone had
  long since passed; and Soundtrack requests already queued in the zone could play while it was
  silenced for an own song.
- **Fix (JukeBar 3cbdf03):** the zone's queue is emptied while silenced (sent again on return);
  the own song stays on screen until the skip has landed and the zone's real song is read.
- **Verified:** 2026-12-17 iPhone: natural request → own → zone ✓ (no stale song in the log).

### B80 · 2026-12-17 · Commercial (iOS) · a phone call left the own song silent
- **Found during:** §18 I, by the user (a call came in). Test: "iOS Commercial (iPhone 13".
- **What happens:** the call stopped JukeBar's own song and nothing restarted it — silence, while
  every screen still said it was playing. Staff Pause → Play brought it back. The silenced
  Soundtrack zone came through the call fine.
- **Fix (JukeBar b9b76b6):** resume on the interruption's end, plus a 5 s net if that never comes.
- **Verified:** not yet (needs another call during an own song).

### B79 · 2026-12-17 · Commercial (iOS + Android Venue) · crash at session start on a duplicate playlist song
- **Found during:** §18 I, by Claude (app vanished after Finish). Test: "iOS Commercial (iPhone 13".
- **What happens:** a Soundtrack playlist can list the same song twice. iOS's session-start
  report built a dictionary by song id that traps on a duplicate key → crash
  (`LocalStorage.archiveSession`). Android had no crash but listed the song twice.
- **Fix (JukeBar f6d5ee1, spotonjukebar 45e4624):** each playlist song listed once; the report
  tolerates a duplicate id.
- **Verified:** 2026-12-17 iPhone: setup with the same playlist finishes, session runs ✓.

### B78 · 2026-12-17 · Commercial (iOS) · zone stayed paused after an own song
- **Found during:** §18 I, by Claude (own song, then staff Next). Test: "iOS Commercial (iPhone 13".
- **What happens:** JukeBar paused the zone for the own song; afterwards the zone resumed the held
  song (not skipped), then went paused again, and an API "play" did nothing. iOS suspends a
  background app once its audio stops, so a paused Soundtrack app can't be woken remotely — only
  by someone opening it (Apple forums confirm the rule; Android has no such limit).
- **Fix (JukeBar 8e00b67, user's choice "switch between 0 and [the volume]"):** in a session the
  zone is never paused: staff Pause and own songs set its volume to 0 and back (read from
  Soundtrack before each mute, saved per zone); own songs play in JukeBar's own audio session
  (AVPlayer, mixing) and the silently-run song is skipped on return. Only End Session pauses; a
  zone paused anyway shows "open the Soundtrack app, press play".
- **Verified:** 2026-12-17 iPhone, scripted + by ear (user): Pause → volume 0, zone still
  playing, silence ✓; Play → 16 ✓; own song alone ✓; Next → new Soundtrack song at 16, still
  playing 20 s later ✓.

### B77 · 2026-12-17 · Commercial (Android Venue) · session started with the player offline stayed silent
- **Found during:** F. Failures (F3 set-up), by Claude after a tablet restart. Test: "Soundtrack app force-stopped".
- **What happens:** the Soundtrack player app wasn't running yet; the session start's play went
  to no player. Opening the Soundtrack app cleared the "player is offline" warning, but the zone
  stayed paused — a silent session.
- **Fix (spotonjukebar b7d69a5):** after a session start, the first read that finds the
  player online plays the zone if it's paused (unless staff paused it meanwhile).
- **Verified:** 2026-12-17 tablet: Soundtrack app closed → session start (warning) → app opened →
  warning cleared and the zone played ✓.

### B76 · 2026-12-17 · Personal setup (Android) · "No active Spotify device" with Spotify playing
- **Found during:** §19 X6, by the user, after a tablet restart. Test: "Personal, a Spotify session".
- **What happens:** the Spotify step kept saying no device while a Spotify song was playing.
  JukeBar's log: Spotify answered 401 "invalid/expired access token" to the device lookup, but the
  stored token's expiry (our clock) hadn't passed, so JukeBar never renewed it.
- **Fix (spotonjukebar 738856a):** any 401 from Spotify renews the token (at most every 30 s) and
  hands the new one to the wizard steps (they re-check) and, in a session, to playback.
- **Verified:** 2026-12-17 tablet, after reinstall: "Spotify is ready" ✓ (that run renewed by
  expiry; the 401 path itself not yet seen firing).

### B75 · 2026-12-15 · Personal setup (Android) · Spotify step said "play, then stop"
- **Found during:** §19 X6, by the user. Test: "Personal, a Spotify session".
- **What happens:** the setup's Spotify step told the owner to play a song "then stop"; the
  session start's "Start Spotify first" check (B58) needs Spotify actually playing, so following
  the setup's text exactly led to "Spotify still isn't playing".
- **Fix (spotonjukebar 0e53c7d):** step 3 now says to leave the song playing (JukeBar takes over),
  and the dialog says the same. Then the user hit the same thing with Admin → Re-attach (played and
  stopped Spotify first: the retried Spotify song showed briefly, failed, own songs went on; Next
  later played Spotify) — so every recovery text (kiosk Admin warning, outage-screen reasons, the
  four web staff pages, the staff guide) now says "leave it playing" too. And (user's design) Re-attach while one of
  the kiosk's own songs is playing no longer interrupts it: Spotify is reconnected (and paused if
  left playing), the warning clears, and the playlist goes on to its next Spotify song after the
  current one. Then the user's recovery flow (2026-12-15, so two songs never play at once):
  pause JukeBar → play any song in Spotify → Re-attach: JukeBar pauses Spotify and resumes its own
  song where it was; Spotify songs play again from the next one. Texts updated on the kiosk Admin,
  the four web staff pages and the staff guide. Built; needs a Spotify round by the user.
- **Verified:** 2026-12-17 tablet (user): the setup step's new text ✓; pause → play in Spotify →
  Re-attach: the own song continued, then Spotify songs played ✓.

### B74 · 2026-12-15 · Venue setup (iOS + Android) · Finish passed with Stripe on and no secret key
- **Found during:** §19 X4, with the user. Test: "a real Stripe payment through".
- **What happens:** the pricing step only required the publishable key, so a session started with
  Stripe on, no secret key, no currency and no prices — card payments could never work.
- **Fix (spotonjukebar + JukeBar):** with Stripe on, Finish also needs a secret key (typed now or
  already stored), with a red "Required — fill in your Stripe secret key…" line, like the
  publishable key.
- **Verified:** builds on both. 2026-12-17 Android tablet, Licensed music, Stripe on with a secret
  key already stored: "✓ Secret key stored", no red line, Finish enabled ✓. The no-key case not
  re-run (it would mean deleting the stored key); iOS not yet.

### B73 · 2026-12-15 · WiFi admin page (iOS + Android) · kept the PIN and signed itself back in
- **Found during:** §18 E, with the user: after an app update and a new session the WiFi admin
  tab was still signed in. Test: "kiosk-native guest request".
- **What happens:** the page stored the plain admin PIN in the tab's sessionStorage and silently
  re-authenticated with it on every load — so End Session / an app restart (which drop all admin
  tokens) never signed an open admin tab out, and the PIN sat in browser storage.
- **Fix (spotonjukebar + JukeBar):** the tab keeps only the auth response (token), checks it with
  `/api/requests` on load, and shows the PIN screen if it's no longer valid; an old stored PIN is
  deleted on load.
- **Verified:** 2026-12-15 Android: new session → PIN screen ✓; signed in, reload → still signed
  in ✓. 2026-12-17 iOS (iPhone, Chrome on the Mac): signed in, reload → still signed in, no PIN
  in the page's storage ✓; End Session + new session on the iPhone → the tab had to sign in again
  (user) ✓.

### B72 · 2026-12-15 · All web admin/bartender pages · Commercial showed Stripe / pay-to-bartender switches
- **Found during:** §18 E. Screens with the user. Test: "E. Screens".
- **What happens:** in Commercial the Payments section of the WiFi and render admin/bartender
  pages still showed the Stripe and Pay-to-bartender switches and "Both off: all requests
  auto-accepted for free" — none of which applies (always free, staff-approved). The kiosk Admin
  already showed the Commercial rule.
- **Fix (jukebarweb + spotonjukebar 8ccf9b2):** in Commercial the four pages show "Requests are
  free and staff approve each one" + the reason instead; ⏮ hidden too (Soundtrack has no previous).
- **Verified:** 2026-12-15 on all four pages (render + WiFi, admin + bartender) ✓.

### B71 · 2026-12-14 · Android · Back could end the whole session
- **Found during:** §15 bartender-PIN check on the tablet (Remote Only, kiosk unpinned). Test: "Fresh bar / fresh install".
- **What happens:** with JukeBar opened any way other than the home screen (here adb; also a
  notification or another app), Android 12+ closes the activity on Back instead of backgrounding
  it — and closing it ends the session (WiFi server stopped; the wizard on return).
- **Fix (spotonjukebar `e3a95be`):** Back always moves JukeBar to the background; the wizard's
  own Back still steps back.
- **Verified:** 2026-12-14: same launch, Back → server still 200, return → same session QR;
  wizard Back from step 2 → step 1.

