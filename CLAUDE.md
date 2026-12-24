# JukeBar — Relay (jukebarweb)

## Spec & docs
All product specs live in `docs/` in this repo:
- `docs/ios_spec.md` — full iOS product behaviour, API, session lifecycle, visual identity
- `docs/android_spec.md` — Android-specific differences (Spotify instead of Apple Music)
- `docs/render_spec.md` — planned discovery/genre-profiling pipeline (Last.fm + recommended playlist)
- `docs/architecture.html` — system architecture reference (entry points, API/route inventories,
  data flows, deployment topology) across all three repos + Home Mac Server. Hand-maintained, not
  generated — served at the unlisted `jukebars.com/youwouldnotguesss/architecture` route in main.py,
  not linked from any public page. **Keep it in sync**: when a task changes a file that's one of its
  16 diagram nodes (see the node list / info-panel content in the file itself), or adds/removes an
  API route, or changes what talks to what, update the diagram, the affected table row, and that
  node's info-panel entry in the same change — don't let it silently drift.

- `docs/full_system_test_plan.md` — master test plan; its Appendix B logs every bug found while
  testing. `docs/aatesting.txt` (untracked) is the user's short current-batch checklist. The
  **test tracker** artifact is generated from the master plan — after logging results, rebuild and
  republish it per `docs/test_tracker/README.md`.
- `tests/` — relay test suite (`.venv/bin/python -m pytest`, see `tests/README.md`). Run it after
  any `main.py` change; `FakeHost` in `tests/conftest.py` models the host protocol, so update it
  whenever register/sync/unregister change.

Architecture decisions belong in this CLAUDE.md, not in the spec files.

---

## What this service does
Render-hosted relay so bars can operate over the internet (not just LAN).
- Host registers at startup, syncs every 5 s
- Customer and bartender browsers poll this service
- Admin browser posts setting changes here; they queue as actions for the host

## Architecture: host is source of truth
The Android/iOS host app owns all state. The relay is a message-passing layer, never an independent
author of truth:
1. Host registers with full catalog + bar details
2. Admin/customer/bartender pages read from relay
3. Setting changes from admin → relay queues action → host picks up on next sync → host re-registers with new state

**Governing principle (2026-07-20): every surface writes to host app state; host app state
broadcasts itself out to every client.** A client action never updates relay state directly and
has that stand as truth — it must change the host's own state (directly if host-local, or via a
relay-queued action the host applies on its next sync), and the host's next sync unconditionally
re-asserts its full current state to the relay. Applies uniformly to settings, `now_playing`,
`up_next`, and song requests, regardless of origin (kiosk, LAN web, internet web, bartender,
admin). Two channels ride the same 5s heartbeat: **upstream** (`new_requests`, `actions`,
`desired_settings` — delivered in the sync *response*, since the relay can't push to a polling
host) and **downstream** (`settings` echo, `now_playing`, `up_next`, `requests` — broadcast
unconditionally every tick). Stripe fits without special-casing: a confirmed payment just joins
`new_requests` upstream like any other newly-known request.

**`bar.requests` full compliance:** `host_sync()`'s `requests` field carries the host's complete
local request list (any status) every call; the relay **upserts** each into `bar.requests` — never
deletes (a relay-born request may not be in the host's echo yet; host-aged-out history shouldn't
vanish). For an id the relay already knows (born relay-side), only `status`/`jump`/`approved_at`/
`paid` are trusted from the host — `price`/`payment_method`/`requester_name`/`song_ids` stay
whatever the relay originally recorded. Kiosk (iOS/Android) always just saves to host-local state
regardless of network/approval mode — one path, no relay-awareness at request-creation time.
`LocalStorage`/`LocalRequestManager` are the single request store per platform for every request
origin (see `DECISIONS.md`'s archive for the retired `played_request_ids`/`pendingRequests`
mechanisms this replaced). One piece of host-local bookkeeping stays separate by design:
`injectedRequestIds`/queue-position tracking (which currently-playing song belongs to which
request) — a live-queue-position question a flat request list doesn't answer, not request state.

**Settings propagation, single-slot design:** an admin/bartender toggle POSTs to
`/api/bar/{id}/settings`, which writes the desired value into `BarSession.desired_settings[field]`
— a single latest-write-wins slot per field, not a queue — and does **not** touch the live
`bar.*` field directly. The host picks up `desired_settings` on every `/api/host/sync`, applies it
locally, and its own current values — sent unconditionally on every sync regardless of who changed
them — are what actually update the live field on the relay (no version/ordering guard needed; the
host just re-asserts truth every 5s, so a dropped/out-of-order call self-heals next tick). A
`desired_settings` entry clears itself once the host's echo matches it. Client toggles stay locked
(dimmed) exactly as long as their field name appears in `settings_pending`
(`= list(bar.desired_settings.keys())`).

**Register is never used for a routine toggle** — only for startup, a genuinely new session, or a
catalog refresh. `host_register()` updates an existing `BarSession` in place (same `jukebar_id` +
`session`) rather than replacing it, so a settings change never risks wiping `now_playing`/
`up_next_queue`/pending requests — settings and playback-display state flow through completely
separate fields with no shared replace-the-whole-object step.

The admin `pin_hash` also rides the echo (2026-12-06, B38: a kiosk Forgot-PIN reset otherwise
never reached render) but has no `desired_settings` slot — host-only; a change drops render's
admin-role tokens. Covers today: `stripe_enabled`, `bartender_enabled`, `accepting_requests`, `bartender_pin_hash`,
`auto_manage_requests`/`auto_manage_max`/`auto_manage_restart`. **Any new admin/bartender toggle
needs**: `bar_settings()`'s field tuple, `host_sync()`'s echo/clear logic, the
`/api/bar/{id}/requests` response, both relay HTML files' Actions tab, iOS `AppState.swift`'s
`settingsEcho`/`applyDesiredSettings()` + `LocalServer.swift` (`/api/admin/settings`, LAN-only,
direct apply) + both LAN HTML files, and Android `RelayClient.kt`/`RelayService.kt` equivalents +
`LocalServer.kt` (`handleAdminSettings`) + both LAN HTML files. Missing one of these silently
breaks only that surface — exactly how `accepting_requests` went unnoticed for ten days before
this design existed. Full narrative history (the version-numbers design this replaced, and every
dated fix/feature built on top of it through 2026-08-28) is archived verbatim in `DECISIONS.md`
under "Archived from CLAUDE.md (2026-09-30)" — read it before touching any of this mechanism if
the summary above doesn't answer the question.

## UI surface matrix (13 surfaces, all must stay in sync)
JukeBar has three codebases — iOS (`~/dev/giffy/JukeBar`), Android (`~/dev/giffy/spotonjukebar`), and this relay (jukebarweb). Every page type exists across multiple delivery surfaces and (except Bartender) both host platforms. Any task touching admin/bartender/customer UI or behavior should be checked against every relevant cell below, not just the one surface mentioned. Look and feel should be near-identical (ideally identical) across all surfaces of a given page type. The Render (internet) cell is a single shared page regardless of which platform is hosting — there is no iOS/Android branching in `static/*.html` or `main.py`.

### Admin (5 surfaces)
| Surface | iOS | Android |
|---|---|---|
| Kiosk-native | `JukeBar/AdminView.swift` | `ui/AdminScreen.kt` |
| WiFi-served LAN HTML | `JukeBar/WebApps/admin.html` (served by `LocalServer.swift`) | `assets/admin.html` (served by `local/LocalServer.kt`) |
| Internet (Render), shared | `static/admin.html` — this repo | same |

### Bartender (3 surfaces — no kiosk-native; bartenders use their own device, not the host kiosk)
| Surface | iOS | Android |
|---|---|---|
| WiFi-served LAN HTML | `JukeBar/WebApps/bartender.html` | `assets/bartender.html` |
| Internet (Render), shared | `static/bartender.html` — this repo | same |

### Customer request (5 surfaces)
| Surface | iOS | Android |
|---|---|---|
| Kiosk-native | `JukeBar/KioskView.swift` | `ui/KioskView.kt` + `ui/LocalRequestSheet.kt` |
| WiFi-served LAN HTML | `JukeBar/WebApps/customer.html` | `assets/customer.html` |
| Internet (Render), shared | `static/customer.html` — this repo | same |

### Kiosk-native customer surface — confirmed cross-cutting invariants (verified 2026-07-17)

Kiosk-native (`JukeBar/JukeBar/KioskView.swift`, `spotonjukebar/.../ui/KioskView.kt` +
`ui/LocalRequestSheet.kt`) is a separate implementation from `customer.html` (LAN and Internet), not a
shared codepath — see the matrix above. Three behaviors that are easy to assume are "web-only" are
**already implemented on kiosk-native too, on both platforms**, confirmed by direct source read:

1. **`accepting_requests` gates local request submission, not just the web pages.** iOS:
   `allowsLocalRequest` in `KioskView.swift` checks `cfg?.acceptingRequests`. Android:
   `showLocalRequestButton` in `KioskView.kt` checks `barDetails?.acceptingRequests`. When off, the
   kiosk still shows now-playing/QR (people can still see what's playing and browse the playlist
   from their phone — confirmed as the intent by the user 2026-12-04) but hides/disables the
   Request button — it does not silently keep accepting local requests.
2. **`requesterName` is the field name kiosk-native uses too**, not a legacy `customerName`. iOS:
   `CatalogBrowseView.swift`'s local-request sheet (`requesterName` state var, passed through to both
   the relay post and the local `SongRequest`). Android: `LocalRequestSheet.kt` (`requesterName` state
   var → `onSubmit(requesterName, ...)`).
3. **Up Next has kiosk-native equivalents of the web badge behavior**, not the same HTML/CSS but the
   same intent: a small always-visible preview strip (row count driven by screen height, iOS
   `upNextRowCount()` / Android `upNextRowCount()`), plus a tap-to-expand full-queue overlay that
   **self-dismisses after 15s of no interaction** (iOS `ApprovedQueueOverlay.resetIdleTimer()`, Android
   `LaunchedEffect(...) { delay(15_000) }` in the queue overlay) — both re-verified identical between
   platforms.

**Why this note exists:** these three were flagged as unverified "does kiosk need the same treatment?"
open questions in a testing checklist before being checked against source — they were already correct,
but nothing had documented that a kiosk parity check should look here first before assuming a gap. Save
the re-investigation next time: check these three call sites before treating kiosk-native as behind.

## Key decisions

This section is a condensed index of standing decisions/current behavior. **Full narrative detail
for every entry below — what was tried first, exact bugs, user quotes, why alternatives were
rejected — is archived verbatim in `DECISIONS.md` under "Archived from CLAUDE.md (2026-09-30)".**
Read the archive before making a related change if a one-liner here isn't enough context; don't
assume the short form captures every edge case the original entry reasoned through.

**Music rights → modes of operation (user, 2026-12-07 — product-defining):**
- Spotify (Developer Policy + consumer terms) and Apple Music subscriptions are **personal use
  only**; neither may be monetised in a venue. The wizard's **first screen picks a mode**, which
  fixes what's available for the session (changed only via End Session):
  - **Personal** — Spotify (+ local folder) on Android, any playlist incl. Apple Music songs on
    iOS. **No payments at all** (free auto-accept or free approval); a "personal use" note is
    always shown on the kiosk and admin surfaces. **Never on the community map and never genre-profiled**
    (relay `/api/map/register` → 409 for a free_only bar; leaving the map — unregister or that 409
    — also deletes the bar's stored `map/{id}/profile.json`). Fair-use example: a family trip where the kids
    pick the next song. Wire: host-only `free_only = true` (register + every sync echo, no
    `desired_settings` slot); relay, both LAN servers and the hosts refuse Stripe while set (409).
    **No reports** in Personal mode on any platform (user, 2026-12-10): Android
    `ReportManager.generateReport` / iOS `LocalStorage.archiveSession` return nothing (covers
    every trigger incl. session end), the relay refuses `reports/generate` (409 `free_only`), and
    the kiosk Admin Reports section and all three admin pages' Reports tab are hidden.
    **Personal mode never uses the internet relay** (user, 2026-12-11): transports are the owner's
    own WiFi or the device's hotspot, on both platforms (Android's WiFi, dropped 2026-12-10, is
    back; plain http on a private WPA2 network is an accepted small gap from Spotify's Annex II).
    The relay refuses a free_only register (409). **No bartender role** in Personal either: the
    admin approves ("Approve each request (free)") or auto-accept with the Stop at / Resume at
    limits; the bartender PIN is cleared and hidden on every surface and both LAN servers refuse
    setting one (409 `free_only`). Spotify's terms also forbid putting
    Spotify content (track names, cover art, playlists) into AI coding tools, so Claude tests
    Android with the local-folder songs, never Spotify screens or logs. The Spotify login is
    stored encrypted (`EncryptedSharedPreferences` "spotify_auth_secure", migrated once from the
    old plain file; both encrypted pref files are excluded from Auto Backup, 2026-12-11). The
    wizard's Spotify step has **Remove JukeBar's Spotify access** (confirm; the Spotify app stays
    logged in; deletes JukeBar's token, Client ID and chosen
    playlist, points to spotify.com/account/apps), and a cleared playlist is removed from
    `setup_state` instead of coming back on the next launch.
  - **Licensed music** — Android local folder only (no Spotify step); iOS only the playlist's own
    (`!MPMediaItem.hasProtectedAsset`) songs, catalog and queue both filtered. Full payments, after
    a declaration that the owner owns/has the rights incl. a **public-performance licence**.
  - **Commercial (Soundtrack)** — the venue's Soundtrack player, bartender
    approval + voluntary tips (independent of requests). Waiting on Soundtrack's answer (staff-
    approved requests OK? tips? owner pre-approved paid requests?) — emailed 2026-12-07 to
    api.support@soundtrack.io, text in `docs/soundtrack_inquiry.md`. Built as a third mode of the
    same apps, not separate codebases. **Built on both platforms** (Android Venue 2026-12-15,
    iOS Venue 2026-12-17, both tested): a session plays the zone and End Session pauses it
    (user, 2026-12-15: the playlist rotates "until the session ends"). The kiosk device runs
    Soundtrack's own player app in the background (never the web player); JukeBar drives it
    through the API (GraphQL + websocket subscription) and plays the bar's own songs itself.
    **iOS difference (B78, user's choice 2026-12-17):** iOS freezes a paused background app, so a
    paused Soundtrack app can't be restarted remotely — during an iOS session the zone is never
    paused: staff Pause and own songs set its volume to 0 and back (volume read before each mute,
    saved per zone), own songs mix over the silent zone (AVPlayer) and the silently-run song is
    skipped on return. Android pauses the zone as before. Owner steps (connect the player, move a
    zone between devices): `docs/soundtrack_device_setup.md`; design + tests:
    `docs/commercial_mode_design.md`, test plan §18.
- **Two store apps, one codebase (user, 2026-12-11):** **JukeBar** (personal: Personal mode only —
  Spotify and/or own music files on Android, any playlist on iOS; always free) and **JukeBar Venue**
  (Licensed music with payments; Commercial = Soundtrack + own music). Android product flavors
  `personal` (`com.giffy.spotonjukebar`, kept) / `venue` (`com.giffy.jukebar.venue`); iOS build
  configurations Debug/Release vs Debug-Venue/Release-Venue (`giffy.JukeBar.venue`, Swift flag
  `VENUE`). `Edition.kt`/`Edition.swift` fix the wizard's modes; with one mode the mode picker is
  skipped. Song-request payments happen on jukebars.com in the customer's browser, never in the
  app, so they're not in-app purchases (user's reading, agreed; keep store copy from selling
  "song requests" as an in-app feature).
- **Edition split (user, 2026-12-14: "separate common, personal, venue artifacts"):** Android
  `app/src/main` = shared; `app/src/venue` / `app/src/personal` = edition-only code, reached from
  shared code only through `EditionFeatures` (one object per flavor, same signatures; Personal's is
  empty) and interfaces like `playback/MusicZone`. **Phase 1 done:** Soundtrack (`soundtrack/`,
  the wizard's Soundtrack step, its logo drawables) is in the Venue APK only — the Personal APK
  has none (checked in the dex). New edition-only code goes in its flavor folder, never behind a
  runtime `Edition` check in `main`. **Phase 2 done (2026-12-14, user: "separate out, then continue with full
  test" — before going live, not as a later update):** Spotify (client, login, wizard screens, SDK
  libraries, login callback) is Personal-only behind `streaming/Streaming` (Venue: `NoStreaming`);
  Stripe calls (`payments/StripePayments`) + the pricing step are Venue-only behind
  `payments/CardPayments` (Personal: `NoCardPayments`). Checked in both APKs. Versions per
  edition in spotonjukebar `versions.properties`; release steps in its `RELEASE.md` (upload key
  only from `~/.gradle/gradle.properties`). Test plan `##` headings end in `{Common}` /
  `{Personal}` / `{Venue}`; the tracker filters by app (an app's tests + shared ones). The six web
  pages still carry the small Soundtrack logo snippet in both apps (shared HTML). iOS (2026-12-17):
  the Soundtrack code is under `#if VENUE` and its images in `Venue.xcassets`, which the
  Personal configurations exclude (`EXCLUDED_SOURCE_FILE_NAMES`) — checked: the Personal app has
  no Soundtrack images or strings.
- **Edition logos (user, 2026-12-14):** the grapefruit with a dark red (#8b1414) note on top —
  **single note = JukeBar (Personal), double note = JukeBar Venue**. The note never spins with the
  logo. One source of truth: `docs/brand/notes.py`; `docs/brand/make_assets.py` regenerates the
  iOS AppIcon / AppIcon-Venue sets (Venue configs use `AppIcon-Venue`) + `note_single`/`note_double`
  imagesets, Android flavor launcher icons (`src/personal|venue/res`) + `ic_note_*` vectors, and
  `static/brand/`; `docs/brand/make_web_snippet.py` writes the note script into every page with the
  logo (render + bartender pages: double; WiFi customer/admin: from the host's `free_only`). In-app:
  iOS `GrapefruitLogoView`, Android `GrapefruitLogo`, both by `Edition.isVenue`. Info pages:
  `jukebars.com/personal` and `/venue` (what each app can do, typical uses) — keep them in step
  with the modes.
- Each mode's declaration page has a required checkbox, never pre-ticked. Licensing is the owner's
  responsibility; the same disclaimer goes on the store listings. JukeBar is a one-time purchase.
- Licensed business-music services checked for a paid-request engine: Soundtrack's API can queue
  tracks but its docs forbid visitor control of playback; Rockbot's Engage API only queues by
  artist; Apple Music for Business no longer exists.

**Transport / kiosk mode / Stripe interaction:**
- Transport (`wifi`/`hotspot`/`internet`) is always chosen independently of kiosk display mode
  (`localOnly`/`localAndRemote`/`remoteOnly`) and payment mode — admin/bartender must stay
  reachable regardless of whether customers get a remote path. `localOnly` = hard lockout (404/503)
  of the 4 customer-exclusive endpoints only, at every layer including the relay — never folded
  into a shared "is this LAN" check (iOS once had this bug; Android/relay never did).
- `effective_stripe = stripe_enabled and kiosk_mode != "localOnly"` (relay `require_approval`,
  Android `effectiveStripeEnabled`, iOS `AppState.effectiveStripeEnabled`) — the raw toggle value
  is preserved and always shown to the operator; only *behavior* reads the effective value. The
  actual kiosk button-visibility gate must be checked directly on each platform, not inferred from
  a property others "should" have deferred to.
- Stripe stays **visible but disabled** (not hidden) in Local Only mode, with an explanatory
  caption, on every admin/wizard surface. **Personal mode hides the Stripe row entirely**
  (user, 2026-12-14 — that app never takes payments; Venue keeps it: card payments for own
  licensed music), and its auto-accept note reads "Approval off: …" instead of "Both off: …".

**Requests & payments:**
- `SongRequest.price` and `payment_method` (`"free"|"bartender"|"stripe"`) are frozen at creation,
  never recomputed from current bar settings. A bartender's Approve tap **is** the payment
  confirmation for the bartender-pay path (`paid=True`, `payment_method="bartender"`) — only when
  the request's price is above 0 (B59, 2026-12-09: a free-approval request stays "free" and
  cancellable).
- Single ISO currency field for both bartender cash display and Stripe.
- **Every Stripe payment is taken on jukebars.com** (2026-12-09, user: "I would involve our
  jukebars.com site for https payments"). The LAN customer pages are plain `http://192.168…`,
  where Apple Pay/Google Pay never appear and Stripe expects HTTPS with live keys, so after the
  host creates the PaymentIntent (bar's own secret key, unchanged) they hand the phone to
  `jukebars.com/pay` with the bar's pk, the client secret, bar name and return URL in the
  `#fragment` (never sent to the server — render keeps no state). Stripe returns the phone to the
  LAN page, which calls the host's `payment-confirmed` as before. `/pay` returns only to
  private-network `http://` addresses (no open redirect) and shows the amount/description read
  from Stripe, not from the link. Risk reviewed with the user (2026-12-09): a customer in one of
  our bars can't be handed a foreign `/pay` link by our system (the link is built from the bar
  device's own PaymentIntent); a QR sticker would need a working copy of the bar's live page, and
  any foreign payment fails the host's own Stripe check on return (song never plays → staff see
  it). Tampering on the bar's own plain-http WiFi is accepted. Only leftover: `/pay` links sent
  elsewhere borrowing our domain's name (can only return to a LAN address). Money always goes to the bar's own Stripe account;
  the one owner step is adding `jukebars.com` under Stripe Dashboard → Settings → Payments → Payment method
  domains, for Apple Pay only — said in both wizards' Stripe step and `static/{ios,android}.html`.
- "Cancel" on Up Next (`bartender_deny()`) only works on `payment_method == "free"` requests,
  unconditionally (checked regardless of status, since a Stripe request's `payment_method` is set
  at creation, before `status` even reflects it).
- Relay's `bartender_requests()` computes a **display-only** status (a raw-`"pending"` Stripe or
  pure-auto-accept request reads as `"approved"` to the client) so the UI doesn't show a
  review-queue row for something that will never need review — raw stored status is untouched.
- `new_requests` can't distinguish a host's own echoed-back request from a genuinely foreign one —
  any consumer must adopt by checking local existence (e.g. `LocalRequestManager.getRequest(id)`),
  never a separately-tracked "have I seen this" set (Android had this bug; iOS's file-keyed upsert
  never could).
- Both LAN hosts' `/api/nowplaying` embeds a filtered, minimal `requests` array (approved/
  `approved_jump` only — no `price`/`payment_method`/`customer_id`) for the LAN `customer.html`
  pages' Up Next badge, mirroring the relay's own public `bar_display()`. It is **one entry per
  song still waiting, built from the host's live queue** (2026-10-11), never an approved
  request's full stored song list — a multi-song request only flips to played on its last song,
  so request-based lists keep showing already-played songs (the admin pages' Up Next lists still
  work per request; known, unfixed — the bartender pages show pending requests only, by design
  since 2026-06-13, no Up Next list; since 2026-12-18 they show the host's `up_next_count` as
  "Up Next: N songs waiting to play", plus the Auto stop/reopen numbers, so staff can judge whether
  to approve more). **Not** the
  admin/bartender-only `GET /api/requests` (`isValidActionToken`-gated on Android,
  `isValidAdminToken || isValidBartenderToken`-gated on iOS) — an anonymous customer page has no
  token for that endpoint and will silently get a 401 on every poll if pointed at it (a real
  regression that shipped 2026-08-02 and went unnoticed until 2026-10-11, since the kiosk's own
  on-screen Up Next strip reads `PlaybackCoordinator`/`AppState` directly and was never affected —
  see `DECISIONS.md`'s archive for the full diagnosis).
- Auto-accept is a mode, not a timer — no `auto_accept_minutes` fallback exists anywhere.
- Payment labels everywhere: "Stripe 💳", "Pay to bartender", "Auto (free requests)". "Both off:
  all requests auto-accepted for free" is unconditionally visible (not reactive-only) on every
  Payments surface.
- Pausing implicitly blocks **new** request submission for as long as it's paused
  (`effective_accepting_requests = accepting_requests and is_playing`), on every transport
  (relay + both LAN hosts + kiosk buttons) — replaces a deleted 30-min idle-pause
  auto-rotate/re-pause mechanism. Never applied to an already-succeeded Stripe payment, and never
  used for the raw `accepting_requests` echo (admin toggle always shows the operator's true
  configured preference). No refund-reconciliation mechanism exists anywhere (matches every other
  manual/cash-by-staff refund path in this system).
- **Auto-manage mode for `accepting_requests`** (2026-08-28, all 13 surfaces): Manual (existing
  toggle) or Auto (two watermarks, default max=10/restart=5), mutually exclusive
  and applied immediately on any change (mode *or* thresholds). **Last call** (2026-12-04, user's
  design): Stop at ≤ Resume at — equal and 0/0 included, one rule — means stop taking new requests
  and stay closed while Up Next plays out, i.e. the same as Manual + off; raising Stop at above
  Resume at (e.g. back to 10 the next day) reopens. Every place with the controls (7) shows a
  "Last call…" hint saying so. Replaced the old "both zero = inert" valve, and removes the
  close/reopen flapping an equal or inverted pair used to cause. Wire contract: `auto_manage_requests`/`auto_manage_max`/
  `auto_manage_restart`, same self-healing echo pattern as other settings. A manual `accepting_requests`
  while in Auto is refused (409 `auto_manage`, relay + both LAN servers) unless the same call
  switches to Manual, and the bartender pages grey their toggle out (B61, 2026-12-09). Evaluation is entirely
  host-side. The watermarks count **songs still waiting in Up Next, not requests** (2026-10-11 —
  a request holds up to 3 songs, so the old request count let "stop at 5" reach 7+ songs), read
  from each host's live queue (iOS `MusicService.upNextSongIds`, Android
  `PlaybackCoordinator.upNextSongs`); pending requests aren't in Up Next so are still **excluded**
  (closes a no-show-spam abuse angle). One multi-song request can overshoot max by up to 2 songs —
  accepted by the user, not engineered around. Every admin page's "Currently N" shows the host's
  own `up_next_count` (in the relay sync payload and both LAN hosts' `GET /api/requests`), never a
  client-side recount. A separate, complementary **per-requester pending-song throttle**
  (`MAX_PENDING_SONGS_PER_REQUESTER = 2`) blocks a requester at 3+ pending, non-Stripe songs,
  matched by the union of source IP and `customer_id` — applied only at the 3 anonymous
  network-request entry points, never at kiosk-native or post-payment endpoints.
- Per-requester/auto-manage UI went through several iterations before landing on a two-position
  slide "knob" (not a boolean toggle) for Manual/Auto, because a plain on/off switch kept implying
  one position was "disabled" when neither is. Render's settings controls are now fully optimistic
  (flip immediately, gated by `settings_pending` to avoid a flip-back-then-forward flicker).

**Bartender PIN / sessions / security:**
- Admin and bartender have independent PINs/secrets; bartender PIN is optional, empty = bartender
  role off entirely (404/503 everywhere, no QR, pairing rejected pre-comparison). PIN comparison is
  SHA-256 on all three surfaces for both fields (Android's admin PIN was plaintext until
  2026-08-08, since fixed with a one-time migration for existing installs).
- **Bartender Sessions tab** (remote admin only, not kiosk-native): Active Sessions (Kill, via an
  opaque `session_id` distinct from the real bearer token — closed a LAN credential-exposure gap
  the same way) + "Waiting to Retry" (a courtesy un-stick tool, explicitly reframed away from
  "security/attacker tracking" language after user pushback — the underlying per-IP throttle is
  unchanged and still valuable). Requires a true **admin** token, stricter than the bartender
  token, for all three endpoints.
- PIN lockouts (relay): 3 wrong per (bar, address, role) → 15 min; IPv6 is also counted per
  (bar, /64, role) — 10 wrong within 15 min lock the whole /64 for 15 min (2026-12-05, user
  decision: one network can rotate addresses at will). A correct PIN doesn't reset the network
  count; IPv4 has only the per-address count. A locked /64 shows in Waiting to Retry, and Let Retry
  Now on an address also lifts its /64. LAN hosts keep per-address only.
- Bartender names must be unique among currently-active sessions (case-insensitive, checked at
  pair time on all 3 backends) and required, minimum 2 characters — closes a real
  who-do-I-Kill ambiguity. Sessions list sorts earliest-sign-in-first (iOS had a latent
  unordered-filesystem-listing bug here; Android/relay were already correct or fixed to match).
- Turning off bartender access now immediately purges existing paired sessions on all 3 backends
  (previously they stayed alive indefinitely) and the bartender page returns a friendly styled 404
  instead of a bare JSON blob when access is off. Tab-close detection is confirmed not solvable
  (no reliable browser signal) and intentionally not attempted.
- Changing the admin PIN now purges all previously-issued admin tokens on both host platforms
  (closes a stale-session-survives-PIN-reset gap); an Android LAN foreground-service lifecycle bug
  (`onTaskRemoved()` missing, `START_STICKY`) was the likely root cause of a stale LAN admin/
  bartender session surviving an app swipe-away, and was fixed directly.
- Bartender pairing has **no automatic expiration** — confirmed intentional; only End Session or an
  explicit Kill revokes it.
- Both LAN and render surfaces gained bartender/admin session-kicked handling (a stale/revoked
  token now produces a visible re-login prompt instead of silently failing every action or showing
  a misleading "ended by admin" message for a session that was never actually live).

**Kiosk lock-down (Android Device Protection / iOS Guided Access):**
- Android: `startLockTask()` (Screen Pinning) for real enforcement in `localOnly`/`localAndRemote`,
  plus `DevicePolicyManager.lockNow()` from `Activity.onStop()` ("Device Protection", requires
  lightweight Device Administrator consent, not full Device Owner/MDM) whenever the kiosk is live
  in **any** display mode including `remoteOnly` — forces the OS's own lock screen the instant the
  app leaves the foreground, for any reason — one exception: the 6 s after a staff-authorised
  Spotify-outage reconnect opens Spotify on an unpinned kiosk (B50, 2026-12-07). Has its own
  non-blocking wizard step. An earlier
  polling-based "detect an unpin and show a PIN-recovery screen" layer was built, misfired twice,
  and was **removed entirely** in favor of Device Protection alone (a plain lifecycle callback beats
  polling `lockTaskModeState` on a timer). Screen Pinning re-asserts itself on Admin-panel close and
  every `onResume()`.
- iOS has **no programmatic equivalent at all** for either capability — Guided Access is
  user-triggered only (triple-click gesture, no app-startable API), and Apple exposes no
  third-party device-lock API outside Supervised+MDM. The app can only detect/warn
  (`UIAccessibility.isGuidedAccessEnabled`) and has its own non-blocking wizard step for it. This
  asymmetry is a hard platform ceiling, not an inconsistency to fix.
- MDM (Jamf/Intune/Apple Business Manager) is the only path to a genuinely unbreakable kiosk on
  either platform — explicitly out of scope as a business/procurement decision, not a code gap.

**Reports:**
- Unified generation logic (`ReportManager`/`archiveSession`) used by every trigger (kiosk button,
  LAN admin button, session-end, remote relay-queued trigger). Played+denied+unfulfilled requests
  are written to the CSV **and deleted from live memory**; pending+approved get a snapshot, never
  deleted. No-op gate: nothing written if there's nothing played/denied to report — except at
  session end, where pending/approved alone still produce a report (bug B8, 2026-12-04). Retention:
  newest 20 files kept locally (by mtime).
- Relay mirrors report files (`BarSession.reports`) purely so an internet-transport admin can pull
  a report without LAN/physical kiosk access — not a durability/backup mechanism. Downloading a
  report from render **is** the cleanup action (no separate delete endpoint).

**Other standing facts:**
- `STRIPE_MINIMUMS` is a curated list, not the complete Stripe currency list.
- `stripe_enabled` is derived from key presence only when not explicitly sent
  (`body.get("stripe_enabled", bool(pk))`).
- Android's Spotify-failure handling: one `consecutiveSpotifyFailures` counter covers startup and
  mid-song failures and resets only on a successful Spotify play. **Since 2026-12-07** (user: "We
  can skip on Spotify as these are personal playlist not paid ones that we need to honor" —
  Spotify is Personal-mode only): if the queue has any local songs, every Spotify failure skips
  ahead to the next **local** song (Spotify songs in between skipped too) and Spotify is retried
  after it. Only a queue with no local songs keeps the 2026-08-08 rule: 2nd consecutive failure
  trips the PIN-gated outage screen. At session start, a missing Spotify device shows the "Start
  Spotify first" dialog instead (B46). While Spotify songs are being skipped, every screen shows a
  "Spotify isn't responding" warning (`spotify_unavailable`, host push → relay `/nowplaying` +
  `/display`). During the outage, Play **and Next/Prev** are refused (409) on every surface (B48);
  a skipped requested song's request becomes "Couldn't play", never a stale "approved" (B47).
  **B58 (2026-12-09):** on Android 14+ a Spotify that sits idle in the background can't restart
  its foreground service when JukeBar tells it to play ("Background started FGS: Disallowed") —
  silent, then it drops off Spotify Connect. Spotify keeps it ~10 min after a pause. So session
  start requires Spotify to be actually **playing** (the "Start Spotify first" dialog, not just
  listed), and a pause over ~10 min ends in the outage screen on resume (fast, not silent) →
  manual recovery, as in the staff guide. User chose this "light" fix over the App Remote SDK.
- **End Session destroys everything session-scoped, immediately, on every transport**
  (2026-10-11): requests, Up Next/requested-song bookkeeping, bartender sessions, admin tokens,
  plus the relay's whole `BarSession` (unregister, retried up to 4x). The session-end report is
  written first and is the only surviving record of anything still pending/approved — so at
  session end it is written even if nothing played/denied (the no-op gate applies only to the
  manual/remote Generate Report buttons; bug B8, 2026-12-04). Kept on
  purpose: report files, bar config (wizard pre-fill), the map entry, Android's Spotify refresh
  token on a kiosk End Session. iOS `LocalStorage.endCurrentSession()`, Android
  `MainActivity.clearSessionState()` (+ `LocalRequestManager.reset()` again at every session
  start, any transport).
- Android's queue-exhaustion reshuffle keeps not-yet-played Up Next requests in their existing
  relative position (a song stops being "requested" once playback moves off it —
  `PlaybackCoordinator.forgetRequested()`, 2026-10-11; before that every song ever requested was
  re-queued as Up Next at each reshuffle), only shuffling the filler portion — no dedup between the two groups (accepted
  as a minor, non-engineered-around cosmetic edge case). iOS has no equivalent (native opaque
  shuffle).
- 13-UI-surface parity passes (admin/bartender/customer × kiosk/LAN/internet × iOS/Android) found
  and fixed numerous small divergences through mid/late August 2026 — section ordering, copy
  accuracy (e.g. Android's "Local Only" wizard copy falsely implying forced auto-accept), header
  truncation, keyboard-dismiss gaps, nav-bar pinning/insets, switch styling, QR-code availability.
  See the archive for the full list if auditing a specific surface for parity.
- Practical lesson recorded from a live-testing session: **avoid pushing to jukebarweb's `main`
  while the user is actively live-testing** — Render auto-deploys on every push, which restarts the
  process and wipes all in-memory `BarSession` state (bartender tokens included), and this was once
  mistaken for a client-side session bug.

- **Map listing + genre profiling is an opt-in community extra** (user, 2026-12-06; Licensed music
  mode only since 2026-12-07): an
  experimental bonus, not part of what's sold, and may be dropped later. A bar with `listOnMap` on
  is profiled whenever its device has internet, on **any** transport (wifi/hotspot included) — the
  profiler works from `map_entries.json`, never from a relay `BarSession`. The map's live dot (`MapEntry.live`, 2026-12-11, user) is set by a session start (map register, any transport incl. WiFi/hotspot) and cleared only by End Session (`/api/map/session_end` from both apps, or host unregister); a kiosk that crashes stays "live" — accepted. The relay's stale-session cleanup counts only the host's own sync and now-playing calls, never customer/kiosk page polls (B62, 2026-12-09). After 5 min of host silence the relay also refuses new requests and payment intents (`effective_accepting_requests`, `closed_reason: "offline"`) and `/display` drops the stale `now_playing`; an already-succeeded payment is still recorded (B65, 2026-12-10).
- **Tip the bar (Venue; user, 2026-12-21):** card tips are the bar's own **Stripe Payment Link**
  (`tip_link`), shown as "TIP THE BAR ONLINE" + QR on the kiosk in every mode incl. Local Only,
  or nothing at all — **no cash-tip option** (user, 2026-12-21: people know they can tip the bar;
  `tips_cash` stays on the wire, ignored); guests pay on Stripe's page, never via
  jukebars.com. With the bar's secret key, the host's `TipWatcher` reads completed payments from
  Stripe every 20 s (pop-ups in a row with a random animation, Admin list, report); without it
  the owner sees tips in Stripe only. Details: `docs/tips_design.md`.
- **Service switches (user, 2026-12-23):** the internet relay and the community extras (map,
  genre profiles) can each be closed to new kiosks, or the relay capped (pilot throttle), from
  Render env vars (`RELAY_ACCEPTING`, `RELAY_MAX_BARS`, `RELAY_MESSAGE`, `COMMUNITY_ACCEPTING`,
  `COMMUNITY_MESSAGE`). Both apps' wizards ask `GET /api/service-status` and offer only what is
  open; no answer = not offered. Register refuses new sessions (503), running sessions carry on,
  stored map listings are kept. Bar WiFi/Hotspot, tips, Soundtrack and `/pay` never depend on
  them. Inventory, operating steps, the later subscription idea (`access: "account"`):
  `docs/service_switches.md`. **Operator page `/ops`** (user, 2026-12-24; key `OPS_KEY`)
  changes them in memory without a restart (gentle close: running bars carry on), disconnects
  all relay bars (hard close), changes the key, and lists the env vars to store with Render's
  "Save only" so a restart keeps them — env vars alone restart Render, which drops running
  relay bars (B97).
- **"Like JukeBar?" (user, 2026-12-18):** a link + pop-up (`static/jb-support.js`) on jukebars.com
  pages only (map, help, personal, venue, internet guest page) — never in the apps, WiFi pages or
  kiosk (store rules: a developer tip in an app must be an in-app purchase). It says support pays
  for the community extras (map, genre profiles) and points to concertsnearby.com (free). Wording
  is "support", never "donation". Support/Rate buttons show only once their links are filled in
  `LINKS`; hidden on the guest page while a Soundtrack song plays.
- **Staff text look (2026-12-11, user: "we have our text look!")**: every admin/bartender/setup
  surface uses DM Sans — section headers light yellow capitals (#ffd47a, no emoji), setting titles
  bold orange (#fda185), descriptions large near-white, warnings yellow. Render
  `static/jb-type.css`; WiFi pages embed the font; Android `ui/theme/StaffType.kt`; iOS
  `DMSansFont.swift` (Dynamic Type). Customer screens keep their own look. New staff text should
  use these styles, not small grey captions. Bartender Actions mirror admin's (cards, wording).
- **Staff "Add songs"** (2026-12-11, user, all modes): admin + bartender pages (render and Wi-Fi)
  open the customer page in staff mode in the same tab (`?staff=1`; token from that tab's
  sessionStorage, never in the link); the kiosk Admin screen opens its song browser in staff mode.
  A request with a valid staff token (`staff_token`) is free, approved at once, never on the
  review list, ignores accepting/auto-manage/pause/Local Only and the throttle; end of Up Next by
  default, `jump` = Play next. Relay → host via `new_requests.staff`. Also the way to replay a
  song that was cut off, with no refund or re-request.
- **Render pages long-poll** (2026-12-11, Render bandwidth): `/display` (customer) and
  `/requests` (admin/bartender, now also carrying now-playing) take `?v=<fingerprint>&wait=1`;
  same state → held up to 25 s, then 204. The fingerprint is a hash of the answer, never a
  counter. Held polls wake on `_poke(bar)`: host sync/now-playing, register/unregister, and every
  POST under `/api/bar/{id}/` (middleware); re-checked every 5 s anyway. Hidden tabs don't poll
  at all. Album art is served once per song at `/api/bar/{id}/art/{hash}`, never inside a poll.
  The relay keeps every bar in one process's memory (~0.55 KB per catalog song).
- `discover.html`'s CARTO map tiles need an API key (keyless requests get a placeholder tile):
  Render env var `CARTO_API_KEY`, injected into the page by `discover()`. It's a browser-visible
  key, not a secret — the env var only keeps it out of git and rotatable.

## Planned next
- Song counts from iOS/Android on register: `artists: [{name, song_count}]` instead of `[String]` — improves pie chart accuracy
- Stripe live key: apply under own business account to validate payment flow end-to-end before bar rollout
- Apple Pay: domain file is served and `/pay` covers every transport; each owner adds `jukebars.com` in their own Stripe dashboard (wizard says so). Already added in the test Stripe account (Enabled, Apple Pay enabled, since 2026-06-14); Apple Pay paid end to end on 2026-12-09 (iPhone Safari → tablet's WiFi page → /pay)
- LLM fallback for obscure artists (no Last.fm data): deferred — needs API cost/rate infrastructure first
- **Band-lookup efficiency task (user, 2026-12-06, deferred):** retry no-Last.fm-data bands (today
  cached as "other" forever), case-insensitive names, split multi-artist credits, and consider
  moving `band_cache.json`/profiles to the Neon Postgres band table concertsnearby already uses
  (30-day not-found retry there). **Decided (user, 2026-12-06): a separate Neon project for
  JukeBar** — not a shared table or a second DB in concertsnearby's project: CNB's `bands` table
  is central to its albums/votes/harvester schema, the two band sets barely overlap, and a separate
  project keeps quotas and credentials apart. Reuse CNB's *design* (lower(name) key, not-found
  table with `retry_after`, row-per-playlist), not its data. Until then the `jukebar-data` GCS bucket lives in the
  `grapefruitplayer` Google Cloud project — deleting that project or its billing breaks the map.
- **Scaling plan if the relay ever outgrows one server (user, 2026-12-11; not needed below
  ~1,000 live internet-mode bars):** each bar gets a **home relay server** at session start;
  jukebars.com is the front door that sends a bar's links there. The **map is its own dedicated
  service** on its own tables in the JukeBar Neon DB (map entries, profiles, band cache), plus
  `/discover`; home servers and hosts call it by URL. The map's live/offline dot changes only on
  transitions (user, 2026-12-11: freshness doesn't matter, people just need to know a bar plays
  this kind of music): the map hears only of session start (live) and End Session (offline).
  A kiosk that crashes without ending simply stays "live" on the map until its next session —
  accepted, no detection (user, 2026-12-11: "Let's simplify there!"). No heartbeat to the map. Cheap prep: let the apps accept a relay
  address from the register response.
- Recommended playlist pipeline: deferred (see `docs/render_spec.md`)
- **Spotify quota (user, 2026-12-07) — each bar brings its own Spotify Client ID.** Spotify's
  Development Mode quota is one pool per *developer account* (5 allowlisted users per app), and
  Extended Quota is out of reach (organisations with an established service only), so the shared
  hard-coded `SpotifyConfig.CLIENT_ID` can't serve many bars. Plan: (1) **B43 done 2026-12-07**
  (`52f499c`): `pollSpotifyEnd` sleeps until just before the reported end (≤60 s per check, ~6
  calls per 4-min song instead of ~120); a shared OkHttp interceptor (`SpotifyRateLimit`) stops all
  Spotify calls after a 429 until Retry-After, songs then advance on their known length, and the
  outage screen has a `QUOTA_EXCEEDED` reason. Spotify App Remote SDK (`libs/`, unused) is still an
  option if polling ever needs to go to zero; (2)+(3) **done 2026-12-07**
  (user: "I do not want to maintain my own client ID for potentially hundreds of clients"): the
  shared ID is gone; Android's Connect Spotify screen (`SetupScreen.kt`) explains the steps, links
  to `jukebars.com/spotify-setup` (`static/spotify-setup.html`), and requires the bar's Client ID
  (32 hex), stored by `SpotifyAuthManager` — a changed ID drops the old login; a login without a
  stored ID is never used, so existing installs re-connect once.
  A spent quota recovered by 2026-12-07 14:04 (ran out ~06:10 the same day / late Dec 6: roughly
  8–30 h; Spotify publishes no number).
- **Done 2026-12-08 (user request 2026-12-05): staff guide for the Android Spotify outage** —
  `docs/admin_guide_spotify_outage.md` (+ screenshots in `docs/admin_guide_assets/`): the
  skip-to-local warning, the outage screen and each reason, unpinning, the pin prompt, Staff +
  PIN, Remote Only (PIN alone opens Spotify; switch back to JukeBar), "Reconnecting didn't fix
  it", Admin → Re-attach, "Start Spotify first". Keep it in step with the outage screen texts.
