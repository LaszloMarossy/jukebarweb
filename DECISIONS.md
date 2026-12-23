# jukebarweb — Architecture Decisions Log

jukebarweb is the shared cloud relay backend for the JukeBar product family. It runs on Render (free tier) and is the only internet-facing component. All client apps (iOS JukeBar, Android SpotOnJukeBar) share it unchanged.

> SPEC is implicit — see the docstring at the top of `main.py` for the full API surface. This file captures decisions and the session log.

---

## Client apps that use this relay

| App | Platform | Playback source | Status |
|---|---|---|---|
| JukeBar | iOS (Swift/SwiftUI) | Apple Music / MusicKit | Active |
| SpotOnJukeBar | Android (Kotlin/Compose) | Spotify + local MP3s | In development |

Both clients speak the same relay API. No relay code changes are needed for SpotOnJukeBar — it is a drop-in second client.

---

## Decision: Render free tier — memory-only BarSessions, GCS-persisted MapEntries

`BarSession` objects (catalog, requests, pending actions) are held in memory only — iOS re-registers within 5 s of any restart so memory-only is safe. `MapEntry` records (discover map) are persisted to GCS so they survive Render cold starts and instance recycling. Falls back to local disk when `GCS_BUCKET` env var is absent (local dev).

---

## Decision: Single relay serves all connection modes

The relay has no concept of "which client app" is connected. Both JukeBar (iOS) and SpotOnJukeBar (Android) register via `POST /api/host/register` with the same fields. The relay is client-agnostic.

---

## Decision: Map / discover layer is always-on, relay sessions are opt-in

`POST /api/map/register` is called by all bars regardless of connection mode (WiFi, hotspot, internet, local). The discover map shows all registered bars. `POST /api/host/register` is only called in internet mode and creates a live `BarSession` for relay traffic.

---

## Decision: Cleanup intervals

- `BAR_TIMEOUT_SECONDS = 300` — bar shown as offline on the map after 5 min without a sync
- `BAR_CLEANUP_INACTIVE = 7200` — BarSession eligible for cleanup after 2 h without sync
- `BAR_CLEANUP_MIN_AGE = 1800` — session must also be at least 30 min old before sweep
- `CLEANUP_INTERVAL = 300` — sweep runs every 5 min

---

## Session log

---

### 2026-05-23 — SpotOnJukeBar Android project created; relay confirmed as shared backend

**Context:** Decision made to build an Android sibling app (SpotOnJukeBar) using Spotify + local MP3 files as the playback engine. Apple Music / MusicKit are iOS-only; Android has no equivalent SDK.

**Key decisions made (documented in SpotOnJukeBar/DECISIONS.md):**
- Spotify Android SDK as primary shuffle engine (streaming, requires Premium)
- ExoPlayer for local MP3 file playback
- Coordinator layer manages handoff between the two players at track boundaries
- Spotify app stays in permanent warm-pause state in background — no cold-start overhead per handoff
- Development on Spotify Personal Premium; switch to Soundtrack by Spotify for commercial bar use

**Impact on jukebarweb:** None. The relay API is identical for both clients. SpotOnJukeBar will call the same endpoints (`/api/host/register`, `/api/host/sync`, `/api/map/register`, `/api/bar/{id}/*`) with no changes needed server-side.

**SpotOnJukeBar project location:** `/Users/laszlo/dev/giffy/spotonjukebar`
**GitHub:** https://github.com/LaszloMarossy/spotonjukebar

---

### 2026-05-23 — iOS bug fix: "Starting up" overlay stuck in internet/local mode

**iOS JukeBar bug (fixed in commit 502e7e3):** After completing setup in internet-only or local mode, `beginSetup()` set `showAdminAfterSetup = true` before `isServerReady` was true. KioskView's overlay waited forever because no local Swifter server starts in those modes.

**Fix:** Set `isServerReady = true` before `showAdminAfterSetup = true` for modes that don't use the local server.

**Impact on jukebarweb:** None.

---

### 2026-06-01 — approved_request_ids sync field; Android map pins

**Context:** SpotOnJukeBar Android app wired up the relay sync loop.

**`approved_request_ids` field added to `/api/host/sync`:**
Previously only `played_request_ids` was sent. Android sends `approved_request_ids` as a separate list so the server can set request status to `"approved"` (with `approved_at` timestamp) immediately when the bartender approves, before the song actually starts playing. This keeps the admin HTML "Up Next" section populated. The server processes `approved_request_ids` in `host_sync` by setting `status = "approved"` for any pending request whose ID appears in the list.

**Android map pins:**
iOS already sent `lat`/`lng` from `CLLocationManager`. Android was sending only a text `location` string, so entries had `lat=None` and were filtered out by `discover.html` (`b.lat != null && b.lng != null`). Fixed: Android now sends `lat`/`lng` via `LocationManager.getLastKnownLocation()`. No server-side change needed — the endpoint already accepted and stored coordinates.

---

### 2026-05-23 — playlistNote and playlistDisplayName added to map registration

**iOS JukeBar change (commit 502e7e3):** Two new optional fields added to `BarConfig` and `registerOnMap()`:
- `playlist_note` — DJ's short note (e.g. "every Thursday night!")
- `playlist_display_name` — human-friendly name override for the playlist

**jukebarweb change required:** `POST /api/map/register` already accepts and stores these fields via the `playlists` array (`note`, `display_name` keys). The `map_register` endpoint was already updated in a previous session to handle per-playlist metadata. No further server changes needed.

---

### 2026-06-29 — Hotspot/WiFi mode: offline operation and limitations

**Advantage — works with zero internet:**
When the iOS host device has no WiFi and no cellular, it can open a personal hotspot and run JukeBar entirely offline, provided Apple Music songs are downloaded to the device. The local HTTP server binds to the hotspot IP (typically `172.20.10.1`); customers and the bartender connect over that LAN. MusicKit plays downloaded tracks without internet. Admin actions take effect immediately with no relay round-trip — this is a concrete latency and reliability advantage over internet mode.

Android + Spotify does **not** work offline: the Spotify App Remote SDK requires an authenticated Spotify session and cannot play tracks (even downloaded ones) without internet. A future local-file mode (MediaStore + ExoPlayer) would remove this constraint.

**Limitations in no-internet hotspot mode:**
- Stripe payments cannot process (requires internet to reach Stripe's API). Use auto-approve or pay-to-bartender instead.
- The relay (`jukebarweb` on Render) is unreachable — internet mode is unavailable, but LAN mode needs no relay.
- **The option to list the bar on the community page at jukebars.com will not work** — map registration (`POST /api/map/register`) requires the relay, which is internet-only.

---

### 2026-06-19 — Per-artist song count weighting in genre profiling

**Context:** The profiling daemon was treating every artist as equally important (song_count=1), regardless of how many tracks they appear on in the playlist. A bar where The Cure plays 25 times looked the same as one where they appear once.

**Change:** iOS (`AppState.swift`) and Android (`RelayClient.kt` + `MainActivity.kt`) now count tracks per artist and send `[{name, song_count}]` instead of `[String]` to `POST /api/map/register`. The relay normalises legacy format on the way in. The daemon unpacks the count and passes it to `resolve_artist()` which multiplies tag weights by `song_count` — so an artist with 20 plays contributes 20× more to the pie.

**Backward compat:** Relay accepts the old `[String]` format and converts it to `[{name, song_count: 1}]` so un-updated clients keep working.

**Logging added:** Daemon prints top-5 artists by song count per playlist so the weighting effect is visible in the log.

---

### 2026-06-01 — Map clustering; map persistence policy confirmed

**Map clustering (`discover.html`):**
Added Leaflet.markercluster (1.5.3 via CDN). Nearby bars now collapse into a single cluster pin showing the count; clicking zooms in and eventually spiderfies individual bar markers. Cluster icons use the grapefruit brand colour (`--accent: #fda185`) with a count badge. Single bars continue to use the existing `jb-marker` `divIcon`.

**Map persistence policy (Android fix):**
Android was calling `unregisterMap` in both `restartSession()` and `resetSetup()`, causing bars to vanish from the map on every app restart. Removed those calls — `MapEntry` records are now long-lived on the server (GCS-persisted). A bar shows as dormant with its last-active date after the 5-min `BAR_TIMEOUT_SECONDS` expires. This matches iOS behaviour. `unregisterMap` should only be called when the user explicitly disables the map listing in the wizard.

---

### 2026-07-10 — architecture.html: resolved `@todo` review comments

**Context:** User dropped ~20 `@todo` comments into `docs/architecture.html` (route inventory, flow diagrams) asking "who calls this, for what, what does it do" for handlers whose purpose wasn't obvious from the diagram alone.

**Resolved by reading `main.py`, iOS `LocalServer.swift`/`AppState.swift`/`AdminView.swift`, and the `static/*.html` fetch call sites:** filled in caller + purpose for every `/api/bar/{id}/*` route and the iOS `LocalServer.swift` route column (which previously had bare function names while the Android column already had descriptions); expanded flow A step 3 into an explicit two-way payload list for `/api/host/sync`; clarified that flow C (free/pay-to-bartender) and flow D (Stripe/CC) are disjoint paths — a paid request never touches the pending-approval queue described in flow C step 2; clarified that `host_register()` (flow A) and `map_register()` (flow E, community map opt-in) are independent registrations that happen to both carry "playlist" data, which was the source of one mix-up.

**Answered live, not written into the doc (per explicit instruction not to change that passage):** yes, the relay's optimistic-apply in `bar_settings()` — patching `BarSession` in memory before the host re-registers — is still exactly what's in `main.py` today (also documented in this repo's `CLAUDE.md`); there's no "wait for host propagation before displaying" branch in the current code, so there are no coded exceptions to it right now.

---

### 2026-07-10 — Confirmed: "pending, locked, awaiting host confirmation" UI exists only on request approve/deny, not on payment toggles

**Context:** User recalled fixing host/admin-screen desync by queuing intent, locking the acted UI element (uneditable, recolored) until the host's confirmation came back, and asked (via git research, no code change) whether this landed on all Render (internet-mode) clients — noting it was never a problem on the LAN/kiosk WiFi-hotspot pages.

**Found via `git log -p -- static/admin.html static/bartender.html`:** commit `a85e852` (2026-06-29, "bartender/admin: color and disable acted request cards immediately") added this to **both** `static/admin.html` and `static/bartender.html` — on Approve/Deny/Play-next click the clicked button relabels to "✓ Sent"/"↑ Sent"/"✗ Sent", siblings fade to `opacity:0.15` + `pointer-events:none`, and an `actedRequests` Map keeps that locked badge showing across every ~5s poll until the request's status stops being `"pending"` (i.e. the host actually confirmed it via `up_next`/`/api/host/sync`).

**Not applied to the payment/settings toggles** (Stripe/Bartender/Auto) in either file — those still flip instantly client-side and just re-fetch true state after a fixed 12s delay (`loadPaymentState`, commit `1977145`), no locked/greyed visual in between. `customer.html` has no equivalent list to lock; its own submit/pay button just does a simpler one-shot "Sending…/Processing…" disable.

**Confirmed absent on the LAN-served variants** (`JukeBar/WebApps/{admin,bartender}.html`, spotonjukebar `assets/{admin,bartender}.html`) — no `actedRequests`/acted-badge code there, consistent with there being no relay round-trip to wait out on those pages.

---

### 2026-07-31 — Full system test plan generated; reconfirmed map registration is transport-agnostic by design

**Context:** User asked for a comprehensive, hierarchical (not tabular — needs to paste cleanly into an
external doc) test case list covering both host platforms, all transports, all modes/features. Saved to
`testing.md` in this repo. Also flagged that Stripe test-key Apple Pay on iOS completes as a success
without an actual charge — noted as a safe repeatable manual test path (test key only).

**Self-correction during this pass, worth recording precisely:** while writing the Community/Discover
Map section, an initial grep of the Android codebase for `listOnMap` was truncated by a `head -10` before
reaching Android's matches (iOS's many hits filled the buffer first, since `~/dev/giffy/JukeBar` was
listed before `~/dev/giffy/spotonjukebar` in the combined grep) — wrongly concluded Android had no
equivalent feature. User corrected this immediately (their own playlist was visibly listed on
jukebars.com from an Android host at the time). Re-investigated properly: Android has it
(`BarDetails.listOnMap`, `ui/setup/NameEntryStep.kt`, `RelayClient.registerMap()`).

**Then a second, more substantive mix-up while investigating the *iOS* side**, also caught and corrected
by the user: initially reported iOS's `registerOnMap()` as gated behind `config.internetMode`. On a
closer re-read, that gate actually belongs to a *different* function, `AppState.swift`'s
`startGenrePoll()` (populates the discover-map genre pie-chart data) — `registerOnMap()` itself
(`AppState.swift:440`) has no transport gate at all, matching Android exactly. This matches the
already-existing decision above ("Map / discover layer is always-on, relay sessions are opt-in" —
`/api/map/register` called regardless of connection mode) — re-confirmed still true in both clients'
current code, not something that needed fixing. `startGenrePoll()`'s gate is legitimate, not a bug: it
depends on a relay `BarSession` existing at all, and `hostRegisterOnRelay()` is correctly
`internetMode`-only (LAN-only bars' admin/bartender are reached via the LAN pages directly, no relay
session exists for them) — so a wifi/hotspot-only bar can appear on `/discover` (name/location/playlist)
but without genre coloring, which is expected, not a gap.

**User's stated principle, worth keeping for future map/connectivity work:** "being on the net should be
a feature for all modes... that can be a runtime determination, not something we code around." Any
future feature that depends on outbound connectivity should default to attempting the call and letting
it fail naturally rather than gating on the configured transport mode, unless (like `hostRegisterOnRelay`)
there's a real structural dependency, not just a plausible-sounding restriction.

## 2026-08-08 — Item 13 (final backlog item): exhaustion-reshuffle no longer scatters pending requests

User's own words closing out the design discussion, after walking through and rejecting two more
elaborate dedup-window alternatives themselves: "why not just freely shuffle the entire playlist, and
play that darn song again, if that is what luck brings." Agreed and shipped the simplest version:
`PlaybackCoordinator.advance()`'s exhaustion-reshuffle now partitions the queue into not-yet-played
requested songs (kept untouched, in place) and filler (freely shuffled) — no deduplication between the
two groups, no windowing, no recursion. Android-only, no relay/iOS involvement. This closes the entire
13-item gap-review backlog opened 2026-08-01.

## 2026-08-08 — Closed two "deliberately out of scope" gaps: LAN player/reports auth, Android admin-PIN hashing

Reviewing the session's accumulated scope-boundary notes, user picked two of four to actually close:
"Go ahead on both 1 and 2" (LAN's unauthenticated `/api/player/*` + `/api/reports*` endpoints, and
Android's plaintext admin-PIN comparison). Left alone: LAN's exposed bartender credential (real refactor,
LAN's physical-presence threat model still holds) and the MDM/kiosk-lockdown ceiling (not fixable from
app code at all, removed from the tracked list entirely rather than carried as a pending item).

Both fixes are Android + iOS only, no relay changes. Player/reports endpoints now require
`isValidAdminToken` on both platforms (previously reachable by anyone on the bar's LAN, no PIN needed).
Android's admin PIN is now SHA-256 hashed everywhere (was the only plaintext holdout — iOS and the relay
already hashed it), with an in-place migration for existing installs' saved plaintext PIN and a small,
deliberate UX change: the wizard's PIN step no longer prefills the old PIN when re-running setup, since
there's nothing meaningful left to prefill with once only a hash is stored.

## 2026-08-09 — Closed item #3: LAN bartender-credential exposure via the Sessions tab

Left as "a real refactor, not worth it" the day before. Revisited after walking through the actual
exploit path concretely (passive LAN sniffing, no detection signal since a stolen token is
indistinguishable from the real bartender using it) — user: "I would not think checking the
bartender tab would be a regular event at all... But if we can implement a prevention of this, then
let's do it!" Turned out much cheaper than the original assessment: added an opaque `session_id`
used only by the Sessions tab's list/kill endpoints, mirroring the relay's existing pattern exactly
— bartenders' actual bearer token (`bartenderId`/`BartenderRecord.id`) is untouched everywhere else.
Both platforms, no relay changes.

## 2026-08-09 — Removed item #4 (MDM/kiosk-lockdown ceiling) from the tracked list

User: "close item 4 too, remove it from the tracked list." Unlike items 1-3, this was never a
deferred-but-doable fix — it's a fact about what's achievable in app code (true unbreakable kiosk
lockdown on either platform requires enterprise MDM device provisioning, a hardware/procurement
decision, not a code change). No code touched; only cleaned up a cross-reference that read as if it
were still an open item. All four items from the 2026-08-08 scope-boundary review are now resolved.

## 2026-08-17 — Android kiosk physical security: Device Protection replaces failed unpin-detection, gets its own wizard step, and now self-heals

User's real concern turned out to be broader than the original ask ("require PIN to unpin"): "someone
unlocking the pinned device and looking around on the device, including the settings... The app pin is
not a solution here." Built Device Protection instead — `DevicePolicyManager.lockNow()` via a
lightweight Device Administrator grant, triggered from `onStop()` — which force-locks the real OS lock
screen the instant the kiosk app is exited by any means, in any kiosk mode including `remoteOnly`. This
replaced an earlier app-level polling+PIN-recovery mechanism (`KioskUnpinnedScreen`) that misfired live
in testing twice in a row (a false "unpinned" trip right after launch, unresolved even after a warm-up-phase
fix attempt) — rather than chase a third timing bug, removed that layer entirely in favor of the plain
lifecycle-callback approach, which doesn't have that class of bug at all.

User then noticed the new feature was undiscoverable ("I do not recall being asked about agreeing to
this device admin role") — it only ever lived on the live admin screen. Gave it its own non-blocking
wizard step (`WizardStep.DEVICE_PROTECTION`, right after Admin PIN) explaining the gap before asking for
anything.

Final follow-up: once confirmed working, user asked what happens after pinning is exited — nothing
re-established it. User's own proposed fix ("re-press Done from the kiosk admin screen should
re-activate Pinned App") is now wired in, alongside a more general `onResume()`-based re-pin covering
paths that don't go through Admin (e.g. returning through Device Protection's own lock screen). Android
only, no relay or iOS involvement anywhere in this arc.

## 2026-08-17 — Guided Access given its own wizard step, iOS

Follow-up to confirming iOS has no `lockNow()` equivalent at all (checked directly against
`KioskView.swift`, not assumed). User: "ios guided access is EXACTLY what we need... too bad Android
does not have this" — asked for the same wizard-step treatment Android's Device Protection just got.
New `SetupStep.guidedAccess` step in `SetupView.swift`, inserted right after the payment-choices
screen (Stripe/bartender-pay toggles) and before Pricing, explaining the gap and giving the three
manual steps to enable it (Settings → Accessibility → Guided Access; set a passcode/Face ID; triple-click
once the kiosk is running). Deliberately non-blocking — Apple gives no API to check the Settings-level
toggle from inside setup, so there's nothing to gate "Next" on. Build-verified (`xcodebuild ... build`).
No relay or Android changes — Android has nothing equivalent to mirror this into.

## 2026-08-17 — "Both off = free" explanation made always-visible, all three repos (two attempts)

User reported not seeing this explanation on either kiosk-native admin screen. Traced to the text
being purely reactive (only shown once both toggles are already off) on every surface that has it —
kiosk-native (both platforms), `static/admin.html`, and `static/bartender.html` alike. Confirmed via
a quick check that both toggles were in fact off before concluding anything; user then toggled both
off live, saw the text appear, and said: "this should be on all the time!"

First attempt added a *second*, new persistent caption above the toggles, leaving the original
reactive line untouched below. User then reported it missing on the wizard's final/summary screen
— several rounds of diagnosis later, it turned out to be there, just not what was wanted: "I want
the warning that appears BELOW the buttons when I click both buttons to OFF... I want the orange
warning to be there all the time" — plus a wording correction, dash to colon: "Both off: all
requests...". Redone correctly: removed the new caption, made the *original* line unconditional in
its original spot/styling, wording updated on all four surfaces to match.

## 2026-08-17 — iOS setup wizard: Back/Next pinned to the bottom on every step

User: some wizard screens had Back/Next fixed at the bottom with scrollable content above, others
required scrolling all the way down to reach them, "so that if I restart, I do not have to scroll
down to push them all the time." Traced to three steps (name, PIN, pricing) embedding the shared
nav bar inside their own scrollable Form instead of using the already-pinned shared one every other
step used. Removed the three duplicates; all steps but the upload spinner now share one
always-pinned bar. iOS only, not audited on Android.

## 2026-08-17 — Same fix ported to Android's wizard — turned out worse there

User: "check Android's wizard for the same issue." Found it was universal, not partial like iOS —
every one of 9 reachable wizard steps wrapped its entire content and the Back/Next row in one
scrollable Column, so nav always scrolled away, worst on the two steps with potentially long lists
(local folder browser, Spotify playlist picker — one file's own comment admitted "buttons scroll
with the list"). Fixed the same way as iOS: split scrollable content from a pinned nav row on all 9
files. Found and left alone two genuinely dead files with the same pattern (`SetupSummaryStep.kt`,
`FolderPickerDialog.kt` — zero call sites, confirmed via grep) rather than fixing unreachable code.

## 2026-08-17 — iOS bartender PIN field's keyboard couldn't be dismissed

User: entering a new bartender PIN on the live Admin screen left the number-pad keyboard stuck on
screen with no way to close it. Root cause: `.numberPad` has no Return/Done key on iOS, and nothing
else in this field was wired to drop focus. Added `@FocusState` + a keyboard-toolbar Done button
(same pattern already used for the setup wizard's currency field), and made Save also clear focus.
Audited the rest of the Form for the same gap — this was the only affected field.

## 2026-08-17 — Android Spotify Playlist step's nav buttons leaned into the system nav bar

User: buttons on that step sit lower than every other wizard step, into the nav bar area. Every
other step's nav row already had `.windowInsetsPadding(WindowInsets.navigationBars)`; this one file
never did — a pre-existing gap carried forward, not introduced, by the earlier same-day pinned-nav
fix. Added the missing inset to match every sibling step.

## 2026-08-17 — Bartender Access PIN control simplified, both kiosk-native Admin screens

User: "way too much content for this one setting" — proposed a single field that shows masked
dots when a PIN is set (tap to clear and re-enter), with Save appearing only when there's an actual
pending change, including clearing to empty meaning "disable." Implemented on both iOS and Android,
folding the old separate always-visible status text + field + Save + Turn Off button into one
control. Footer collapsed to the user's own suggested one-liner. `static/admin.html`/LAN admin.html
have the identical overloaded pattern but were deliberately left alone — scoped to "both platforms"
meaning native apps, not a sweep of every surface.

## 2026-08-17 — Android "List on JukeBar map" switch style unified with Payments switches

User noticed the styling mismatch and asked why; no documented reason found, just an unreconciled
one-off (black thumb + solid track vs. every Payments switch's Coral thumb + translucent track).
User: "Yes, go ahead and fix it." Unified. While checking for the same issue on iOS, found a
similar-shaped but not identical mismatch (Payments toggles have an explicit `.tint(.orange)`,
"List on JukeBar map" has none) — flagged to the user, left unfixed since the ask was Android-only.

## 2026-08-17 — Admin screen header split into two rows so long bar names can't be truncated

User: "do not truncate to force onto a single row" — both platforms crammed logo/JukeBar/bar
name/Admin/Done into one line (Android: plain Row, could overflow; iOS: toolbar .principal item
with lineLimit(1), actually truncated with an ellipsis). Split into two rows on both: row 1 is
logo + JukeBar + bar name (wraps), row 2 is "Admin" + Done. iOS needed a bigger change since a
toolbar principal item can't grow taller — pulled the header out of the toolbar into a plain
VStack above the Form, hiding the nav bar entirely; Done became a plain button in that header.

## 2026-08-17 — Two small iOS polish fixes: Admin header logo size, Guided Access caption wording

User asked for both together. (1) Admin header logo (22pt, added in the two-row header fix above)
enlarged to match the customer/kiosk page's capped logo size (80/104pt) — logo only, text sizes
left as-is since that's what was asked. (2) Kiosk's Guided Access warning caption shortened from a
full sentence to "Enable Guided Access!" — user: "the rest is not on the screen." The fuller
explanation still lives in the wizard's dedicated Guided Access step; this caption was always meant
as a brief nudge, not the primary explanation.

## 2026-08-17 — Render bartender.html now asks for a name (closes a real multi-bartender gap)

User confirmed a round of live testing (render admin/bartender, iOS host): PIN set/unset showing/
hiding the QR, logging in as bartender, Kill + bundled PIN-change all worked. While answering their
question about whether name-taking still happens on LAN, found render's `bartender.html` never
collected one at all despite the relay backend already supporting it — every internet bartender
showed up as the literal "Bartender" on the Sessions tab. User: "without taking names we will have
a clusterfuck.. How would I know which session to kill if there is a hacker bartender?" Added the
same "Your name" field LAN already has; no backend change needed, the field was already accepted
and stored, just never sent from render's own page.

## 2026-08-17 — Correction: bartender QR is kiosk-native only, not on render/LAN admin.html

I'd claimed QR codes show on 3 places (kiosk-native + LAN admin.html + render admin.html). User
pushed back, correctly: "QR codes for bartender logins ONLY are displayed on either iOS kiosk admin
page or android kiosk admin page." Checked directly (grep for QR-generation code) rather than
re-asserting — user was right. Render and LAN admin.html only show status text, no image, no
visible link at all; only kiosk-native (`QRImageView`/`generateQrBitmap`) actually renders one.
Fixed a wrong "QR appeared on render" annotation I'd just added to the test plan in the process.

## 2026-08-17 — Bartender QR added to render/LAN admin.html Sessions tab; sort order fixed

User: "let remote admin surfaces carry the bartender QR code... Do it!" Implemented on all three
(relay via new Python `qrcode` dependency, iOS/Android LAN via each platform's already-proven QR
generator, reused not reimplemented) — round-trip-verified the relay's output before shipping
(encoded, decoded with OpenCV, confirmed match). User redirected placement mid-build: "the QR codes
should go under the Sessions tab above the already connected sessions" — moved from the
Bartender-Access-PIN card to a new card atop the Sessions pane on all three.

Separately, same message: "sessions should be listed in chronological order of sign in, earliest
first, latest last (possible duplicates, hackers...)" — relay was sorting latest-first, flipped.
Android was already correct (in-memory append-ordered list, no sort needed). Found a real bug on
iOS while checking: its list came from a filesystem directory listing with no guaranteed order at
all — added an explicit sort. Been silently unordered since the Sessions tab shipped 2026-08-02,
never caught before.

## 2026-08-17 — Bartender's own name now shown on their own screen; "Updated" moved off the header

User's live-testing round on render (names propagate to admin, multiple bartenders login, Kill
works) surfaced two gaps: "the bartender's name is NOT displayed on their own screen... right after
[bar name] - [bartender name]; use diff color... the text Updated [datetime]... should go onto the
scrollable area top... make sure you do these changes also to the lan-based bartender/admin pages."
Fixed on all three: render's previously-hidden `.header-role` div now shows the bartender's own
name in the existing peach accent color, and its "Updated" badge moved into the scrollable
requests pane. LAN's "Updated" was already correctly placed (confirmed by reading the code, not
assumed) — only the name-display gap needed fixing there, via a new `name` field on both LAN
platforms' pair/status responses.

## 2026-08-18 — iOS: fixed a real "no auto-restore" bug that silently rotated sessions

User: bartender session on render said "no longer valid" despite not closing the kiosk app — asked
me to confirm sessions only expire via explicit new-session or Kill. Traced to a genuine gap:
`AppState.swift` never restored `isSetupComplete` on a cold launch (its own comment said "no
auto-restore"), so any process kill — not just an intentional End Session — landed back on the
wizard, and completing it (even via pre-filled fields) minted a new session, silently invalidating
every bartender token. Android already did this correctly (confirmed by reading
`MainActivity.restoreSetupState()`). Fixed with the same shape of restore, plus a dedicated
persisted "setup complete" flag (not just inferring from file presence, since End Session
deliberately leaves those files on disk) and a migration for already-live installs upgrading to
this fix.

## 2026-08-18 — Reverted the above same day: user's explicit design call, plus a corrected diagnosis

Two things overturned it: the original report's host was actually Android, not iOS ("the host must
have been on Android"), so the iOS fix was never the real explanation; and an explicit reversal of
the whole premise: "if the session restarts... the session RIGHTFULLY should end... so kiosk
session restart should wipe the sessions and force a new session." Reverted `AppState.swift` in
full back to "no auto-restore." Actual likely cause of the original report: Render auto-deploys on
every push to jukebarweb's `main`, and this session pushed to `main.py` repeatedly while the user
was live-testing — each deploy restarts the relay process and wipes `_bars` (in-memory only),
killing every bartender token with zero host involvement. Accepted as expected/by-design, not
fixed — matches the user's own stated position. Lesson: avoid pushing to jukebarweb's `main` while
the user is actively live-testing a session.

## 2026-08-18 — Bartender names must be unique among active sessions, all three pairing backends

User tested pairing two bartenders as "Ted" on Android LAN — allowed, shouldn't have been ("we
talked about bartender names under a bar's sessions should be unique"). Asked me to check all
platforms including LAN and "kiosk back end." Fixed in all three independent implementations
(relay `main.py`, Android `LocalRequestManager`, iOS `LocalServer.swift`) — case-insensitive
uniqueness check against currently-active sessions only (confirmed Kill genuinely removes records
on each platform, not just marks them, so a freed name is immediately reusable), 409 on conflict.
Android/iOS bartender.html pages needed no JS changes (already had a generic error fallback);
render's did need one explicit branch added.

## 2026-08-18 — Bartender name now required (min 2 chars), all three backends + pages

Same testing round as the uniqueness fix above: render's bartender login "allowed me to log in
without giving a name" — every backend still silently defaulted blank to "Bartender," which is
exactly the ambiguity the whole feature exists to prevent. User: "length should be 2 or greater;
not 4" (name minimum is separate from the PIN's 4-digit one) and "all surfaces and platforms."
Fixed in all three backends (relay, Android LAN, iOS LAN) with the same PIN → name-length →
name-uniqueness ordering, plus client-side gating added to all three `bartender.html` pages — the
two LAN pages' Pair buttons previously had no gating at all (always clickable).

## 2026-08-18 — LAN admin.html's standalone "System" tab merged into "Sessions"

User: LAN admin has "no Session tab but have System tab instead (that render does not)" and the
bartender QR "is not present... despite your earlier claims." Checked directly — the QR and
Sessions tab were both genuinely already there (added earlier this session); the real bug was LAN
having 5 tabs (with an unfamiliar System tab right before Sessions) vs. render's 4, so live testing
landed on System first and concluded nothing was there. Followed the user's exact fix direction:
removed System as a separate tab on both platforms, moved its content (`#system-info`) to the
bottom of the Sessions panel, below the QR/session-list/lockout stack that was already correctly
ordered. Both LAN pages now have 4 tabs, matching render.

## 2026-08-18 — LAN bartender.html: misleading "ended by admin" message before ever pairing

User: entered correct PIN but a short name on LAN bartender login, got "Your access was ended by
the admin — enter the PIN again to continue" — a misleading message. Traced past the obvious
suspect first: the short-name client-side guard was already correctly blocking submission, so the
message couldn't have come from a rejected pairing attempt at all. Real cause: both platforms'
`setInterval(loadRequests, 15000)` runs unconditionally from page load, unlike its sibling
`loadPaymentState`'s interval which only starts after pairing succeeds — an unpaired page has an
empty `bartenderId`, so the interval's own background call sent an empty token, got a genuine 401,
and fired the "kicked" message on a session that never existed. Fixed with a one-line guard
(`if (!bartenderId) return;`) at the top of `loadRequests()` on both `assets/bartender.html`
(Android) and `WebApps/bartender.html` (iOS). Render's equivalent interval was already correctly
scoped inside `startMain()` — confirmed, no fix needed there.

## 2026-08-18 — Turning off bartender access didn't kill existing sessions, all three backends

User on render: turned off bartender access with a bartender session live — the tab eventually
showed a raw `{"detail":"Not found"}` JSON blob instead of a friendly message, and the killed
session kept listing as "active" on the Sessions tab. Root cause: clearing the PIN never touched
`bartender_tokens`/local bartender-session stores at all — only *token presence* was ever checked,
never whether a PIN is currently set — so an existing token authenticated forever, and the only way
to see any "kicked" state was a hard page reload hitting the pre-existing hard-lockout 404 gate
(built for "never had bartender access," not "access was just revoked," so it had no friendly
response). Fixed with two changes on all three backends: (1) immediately purge every active
bartender-role session the moment the PIN goes empty (relay's `host_sync()` echo, Android's
`purgeAllBartenderSessions()`, iOS's `deleteAllBartenders()` — no host round-trip needed, same
shape as the existing Kill action), and (2) the PIN-off 404 now returns a small styled "Bartender
access unavailable" HTML page instead of bare JSON/empty body, on all three page routes. Tab-close
detection (also asked about) is confirmed not solvable server-side and not attempted — matches this
codebase's existing "no automatic expiration" design for bartender sessions.

## 2026-08-18 — LAN admin.html's Actions/Sessions tabs weren't live-refreshed, Android + iOS

User enabled bartender access from the kiosk-native Admin screen while on LAN — the already-open
LAN admin.html kept showing it off, no QR on Sessions. Traced the data path before assuming
anything: `barDetails` propagation to the LAN `LocalServer` was correct and synchronous, and
`/api/catalog` read it live on every call — not a propagation bug. The real gap: `loadActions()`
(drives both the Actions toggle display and the Sessions tab's QR visibility) was only ever called
on page load or an explicit Actions-tab click, never on `switchTab('sessions')` and never on a
timer — unlike Requests/NowPlaying, which already have their own poll loops. Fixed on both
platforms by extending the existing gated 5s poll timer to also call `loadActions()` whenever
either the Actions or Sessions tab is active. Render's `static/admin.html` already polls
unconditionally every 5s and already refreshes this state — confirmed via code read, no fix
needed there.

## 2026-08-18 — Android startup race could drop a kiosk-set bartender PIN, Android only

User set the bartender PIN from kiosk-native Admin right after starting the app — kiosk's own
screen correctly showed the QR, but LAN admin kept saying access was off, and scanning the kiosk's
own QR hit the new "Bartender access unavailable" page. Traced to `startLocalServer(details)`
baking a one-time `details` snapshot into the new `LocalServer` before finally reassigning
`localServer = server` — a settings change made via the Admin screen (reachable the instant
`isLaunchKiosk` flips true, independent of whether `startQueue()`'s coroutine has reached
`startLocalServer()` yet) could land on the not-yet-reassigned `localServer` reference and get lost
when the new object then pointed at its already-stale baked-in snapshot. Fixed by re-syncing from
the live `barDetails` immediately after `localServer = server`. iOS confirmed to have no equivalent
bug — its LAN routes read config fresh from disk on every request, no in-memory snapshot to go
stale. A related claim (a LAN admin tab left open across a restart "kept working") wasn't
independently confirmed as a distinct bug — flagged back to the user to retest since this race may
have been the actual cause.

## 2026-08-18 — Follow-up: the real bug wasn't a race, it was a missing propagate call

User's precise counter-repro (deliberately unhurried, waited) ruled out timing entirely. Real cause:
`AdminScreen` is wired from two places — the live post-launch overlay's callbacks correctly call
`propagateBarDetails()`, but the wizard Summary screen's `onBarDetailsSaved` handler never did,
so any toggle made there (PIN, Stripe, Bartender, AcceptingRequests) updated `barDetails` (kiosk's
own QR read it fine) but never reached the running `LocalServer`/`RelayService` at all — a
permanently missing wire, not a window. Fixed by adding the missing call; safe unconditionally
even pre-launch. iOS has no equivalent split (`AdminView` always reads/writes the same
`AppState`/`LocalStorage` singleton, wizard or live).

## 2026-08-18 — Bartender Sessions list still needed manual refresh, all three admin surfaces

After confirming the missing-propagate fix worked, user noticed the Sessions *list* itself
(paired bartenders + lockouts) still needed the manual Refresh button or a tab round-trip, unlike
everything else on that tab. The earlier live-refresh fix only wired up `loadActions()` (QR card +
Actions toggles), never `loadBartenderSessions()`/`loadSystem()`. User asked me to check render
too rather than assume LAN-only — correct guess, same gap existed there (`poll()` never called
`loadBartenderSessions()`). Fixed on all three `admin.html` files: LAN pages' poll timers and
render's `poll()` now also refresh the session list while the Sessions tab is active.

## 2026-08-18 — LAN bartender.html: stale localStorage credential poisoned a fresh pairing attempt

A second bartender opening the LAN page on a device that had paired a different bartender before
saw "ended by the admin" without ever submitting anything. `bartenderId` seeds from `localStorage`
(shared across any bartender who ever paired on this device) — `checkStatus()`'s failure branch
fell back to the pair screen correctly but never cleared it, so the still-unconditionally-armed
15s `loadRequests()` interval picked up the stale id moments later, got a real 401, and showed the
alarming message. Fixed by clearing `localStorage`/`bartenderId` in that failure branch too, both
platforms. Render unaffected — its `sessionStorage` is scoped per-tab by design.

## 2026-08-18 — LAN admin.html had no session-expiry detection at all, both platforms

User asked directly whether LAN admin sessions survive a restart. Server-side: no —
`LocalRequestManager.reset()` clears admin tokens on every wizard-completion cycle, which always
re-runs on restart. Client-side: `admin.html` had zero 401 handling anywhere (unlike
`bartender.html`'s `bartenderKicked()`), so a dead token just made every admin action silently
fail with no visible message — likely the real explanation for the earlier "leftover tab kept
working" observation (public endpoints kept updating, masking that authenticated actions were
actually broken). Added a shared `adminKicked()` wired into the highest-traffic admin-token-gated
calls (main poll, Sessions list, the three payment toggles, bartender PIN save/clear) on both LAN
admin.html files. Render already handles this correctly via its existing "Session expired" path —
not touched.

## 2026-08-18 — LAN admin token survived a real app restart; closed via PIN-reset purge

User's controlled test (full swipe-off restart, walked through wizard, then toggled a setting on
an already-open, never-reloaded LAN admin tab) confirmed the pre-restart admin token still worked
— contradicting the expectation that a fresh `LocalRequestManager` starts empty. Root cause not
conclusively pinned down (would need live Logcat/PID inspection); user reframed the actual
requirement correctly: a stale session surviving on the same trusted device is minor, but there
needs to be a *reliable* way to kill a genuinely bad admin session, independent of restart
mechanics. Found that neither platform's admin PIN reset ("Forgot PIN" flow) ever invalidated
already-issued tokens — defeating its whole purpose as a security-recovery flow. Added
`purgeAdminTokens()` on both platforms, called right after the PIN is saved.

## 2026-08-18 — Likely real root cause: missing onTaskRemoved(), Android only

User correctly rejected the PIN-reset mitigation as not actually explaining or fixing the restart
behavior, then independently described the standard correct architecture (session restart should
mint a fresh id, everything reconnects, closing the session should break all connections) —
prompting a proper re-investigation. Found `LanForegroundService` (exists purely to stop OEM
battery managers from freezing the LAN server, holds no reference to the real server) never
overrode `onTaskRemoved()` — the Android hook specifically for "task was swiped away," since a
foreground service can otherwise outlive that. Combined with `START_STICKY` (no reason to
self-resurrect), this could let the *previous* NanoHTTPD listener — with its own never-reset
admin tokens — keep answering requests independently of whatever a later launch starts. Fixed:
`onTaskRemoved()` now tears down the real server via a registered callback and stops the service
immediately; switched to `START_NOT_STICKY`; wrapped the previously-uncaught server bind call in
try/catch as a second safety net. Not yet independently confirmed against a live repro.

**Update, same day**: user confirmed the fix — stale tab kept showing now-playing but got kicked
to the PIN screen the moment a real action was tried. Asked if iOS has similar protections; found
a worse, unconditional gap: iOS's `LocalServer.shared` is a true process-lifetime singleton whose
`adminTokens` was never cleared anywhere, including `resetSetup()` (End Session) — an admin token
stayed valid across any number of new sessions for as long as the app process lived. Fixed by
calling `purgeAdminTokens()` from `resetSetup()`.

## 2026-08-28 — Auto-manage requests: Manual/Auto mode for accepting_requests, all 13 surfaces

Implemented the "Managing requests" feature recorded as a design-only placeholder in CLAUDE.md on
2026-08-22. User: manual mode keeps today's Start/Stop button; auto mode uses two watermark
numbers (default 10 stop / 5 resume) to auto-manage `accepting_requests`, mode switches take
effect immediately, and both must live in the same UI area as the existing toggle rather than a
new section. Resolved the design doc's open question (outstanding = pending + up-next, not just
pending-awaiting-approval) in favor of the broader definition. Relay: three new self-healing
`BarSession` fields (`auto_manage_requests`/`auto_manage_max`/`auto_manage_restart`), riding the
exact same desired_settings/echo mechanism as the three existing toggles, admin-token-gated.
`static/admin.html`'s Requests card got the Manual/Auto switch + threshold fields; smoke-tested the
full register→settings→sync-echo→pending-clear cycle directly against a local server before
trusting it. iOS and Android implemented in parallel (background forks) — both independently
arrived at the identical wire contract, confirmed by diff review; each added a shared
`setAcceptingRequests()`/equivalent setter used by both the manual toggle and the new host-side
watermark evaluator (transport-independent: iOS's existing 2s ticker, Android's new 5s loop
started in `startQueue()`), a new wizard step, and matching kiosk-native + LAN admin.html UI with
the manual toggle disabled while Auto is active. Verified all three repos build clean myself
(fresh `xcodebuild`/`gradlew compileDebugKotlin`) rather than trusting fork self-reports alone,
after one fork's report described briefly touching the other platform's repo when it hit a
same-agent-can't-nest-fork limitation — working-tree diffs on both host repos came out as single,
coherent, non-duplicated changesets, so no corruption resulted.

## 2026-08-28 — Auto-manage copy rewrite + "outstanding" narrowed to approved-only

User gave exact copy for the auto-manage section ("Choose how you want to stop accepting more
requests:" / "Manually" / "Automatically" / "Start/Stop on the Admin screens." / "Automatically
stop taking requests when reaching set number of outstanding approved requests, and resume when
this number falls below set number.") — applied verbatim across all 13 surfaces (render
admin.html, both LAN admin.html files, both kiosk-native Admin screens, both wizard steps).
Reviewing that exact wording ("outstanding approved requests") against the shipped counting logic
(which still included `pending`) surfaced a real gap: a bad actor could spam pay-to-bartender
requests with no intent to pay, inflating the outstanding count to trip auto-stop and freeze
requests for real customers. User asked whether per-IP request throttling could help, and whether
customers get distinct IPs over hotspot/wifi (yes — the host's own DHCP/router assigns each device
a distinct LAN-local IP in both modes, same assumption the existing per-IP PIN-lockout mechanism
already relies on) — but then proposed a simpler fix instead of IP tracking: exclude `pending`
requests from the count entirely, since an unreviewed request can't do anything until a bartender
approves it (which is also the payment-confirmation moment for pay-to-bartender), and a suspicious
burst of pending requests is already visible to the bartender to deny directly. Implemented across
all three repos — only `approved`/`approved_jump` count toward the watermark now. Closes the abuse
angle architecturally, no new anti-abuse mechanism needed. All three repos rebuilt clean and
re-pushed.

## 2026-08-28 (later same day) — Per-requester outstanding-request throttle, complementary to auto-manage

User's follow-up scenario: even with auto-manage narrowed to approved-only, one anonymous guest
could still spam free/pay-to-bartender requests to clutter the admin/bartender Requests screen
(no cost, no auto-stop trigger since it's all pending). Asked whether per-IP throttling works over
WiFi/Hotspot — confirmed yes (each device gets its own DHCP-assigned local IP, same assumption the
bartender-PIN lockout already relies on), but flagged internet-mode customers can share a public
IP behind CGNAT/café NAT. User then proposed combining IP with the existing customer_id
(browser-persisted localStorage id already sent with every request) rather than IP alone.
Implemented as a union of both signals (not their intersection): a request is rejected if the
requester's own outstanding (pending+approved, not yet played/denied) count already exceeds 2,
matching on either the same source IP or the same customer_id — so an abuser has to evade both to
reset their count. Relay, iOS LocalServer, and Android LocalServer all check this at request-
creation time (bar_request()/handleSubmitRequest equivalents), not at kiosk-native or Stripe
payment endpoints. Smoke-tested directly: 3 requests from one customer_id succeed, the 4th 429s;
a different customer_id sharing the same source IP also correctly collides, confirming the
union-match behaves as designed. Found and fixed a latent Android bug along the way: jsonError()
had no 429 case (would have returned 500). All three customer.html copies show a lightweight
alert() on 429, not the heavier full-screen error state used for expired/offline sessions.

## 2026-08-28 (later still) — Per-requester throttle refined: pending songs only, approved excluded

User walked through a concrete scenario: X requests 3 songs, approved and queued to play — X
should still be able to request 3 more (0 songs actually awaiting review); only after that second
batch (bringing pending to 3) should X be barred, until it drops below 3. "Already approved (and
paid) requests do not count here" — explicit. Reworked to count individual songs (not request
objects) in status=="pending" AND payment_method != "stripe" requests only. Renamed
MAX_OUTSTANDING_REQUESTS_PER_REQUESTER -> MAX_PENDING_SONGS_PER_REQUESTER,
_requester_outstanding_count() -> _requester_pending_song_count(). First manual retest looked
broken (2nd submission still blocked after approving the 1st) - traced to bartender_approve()'s
own documented behavior ("host confirms via up_next on next sync", raw status stays "pending"
until then) - not a bug, the architecture working as designed. Retested with a simulated
/api/host/sync call echoing the confirmed status in between submissions - behaved exactly as
specified. iOS/Android LAN approve handlers flip status synchronously (no host round-trip needed
there), so this timing note is relay-only.

## 2026-08-28 (later still) — Auto-manage number fields: select-all-on-focus + visible styling

User: hard to see the auto-manage number fields are inputs, hard to select the existing number to
overwrite it. Root cause on the HTML surfaces: `.am-num-field`'s background was essentially the
same shade as its own container card, border nearly invisible. Fixed with a lighter fill + more
visible border on all three admin.html copies, plus `onfocus="this.select()"` so a tap highlights
the existing digits for immediate overwrite.

## 2026-08-28 (later still) — Mode selector redesigned as an either/or knob, all 7 places

User: the Manually/Automatically button pair "is more like seeing options" than an either/or
setting; wanted "a knob that they either turn toward Manually or toward Automatically," and only
the controls for the currently active mode should display at all - not the other mode's controls
faded/disabled underneath. Replaced the two-button row with the existing single-switch component
(`.toggle-track` on render, `.lan-toggle` on both LAN pages - reused, not reinvented) whose label
text flips between "Manually"/"Automatically". Below it, only the active mode's block renders in
the DOM at all. Same redesign applied to iOS (Toggle) and Android (Switch) kiosk-native + wizard
surfaces in the same pass. Dead .mode-switch/.mode-btn CSS removed from all three admin.html
copies.

## 2026-08-28 (later still) — Knob redesigned again: slide control replaces on/off switch

User caught a second, distinct issue with the previous fix: a boolean switch still implies
"off = disabled" regardless of what label sits next to it, which doesn't fit two equally-valid
named positions. Proposed: show both labels above a wide, fat slide control where thumb position
alone (not color-as-enabled) conveys the setting. Replaced the toggle-track/lan-toggle switch with
a wider track whose thumb fills exactly half and sits on whichever side is active. Applied to all
7 places: 3 admin.html copies (new .am-knob-track/.am-knob-thumb/.am-knob-labels CSS), iOS
(new ModeKnob.swift, HStack+Spacer trick), Android (new ui/ModeKnob.kt, fillMaxWidth(0.5f) +
alignment).

## 2026-08-28 (later still) — iOS ModeKnob bug: thumb was always full-width solid orange

User caught live on-device: the knob was solid orange with no visible position/movement. Root
cause: a bare Shape (RoundedRectangle) has no intrinsic size and expands to fill all available
space in a stack, same as Color - the HStack+Spacer trick used to try to get "half width" didn't
actually constrain it, it just filled the entire track regardless of state. Fixed with an explicit
GeometryReader-computed width/offset. Android and the HTML surfaces were never affected (Compose's
fillMaxWidth(fraction) and plain CSS width are unambiguous).

## 2026-08-28 (later still) — All settings controls made optimistic; mode knob got "...updating"

User: the mode knob had no "...updating" indicator at all, leading to repeated re-clicks while
waiting on the relay's next host-sync cycle. Investigating surfaced a broader gap: every settings
control froze showing the OLD value while pending instead of the desired one - S.stripeEnabled
etc. were never touched until poll() received the host's real echo. Fixed by setting the
optimistic value immediately in togglePayment()/setAutoManageMode()/saveAutoManage(), before
marking the field pending - poll()'s unconditional resync corrects it either way, so a success is
invisible and a failure reverts via a saved previous value. Added #am-knob-updating for the mode
knob's missing indicator. Scoped to render only - checked both LAN admin.html copies first and
confirmed the same multi-second-wait problem doesn't apply there (synchronous apply, no host-sync
cycle to wait through).

## 2026-08-28 (later still) — Fixed flip-back-then-forward flicker during "...updating"

User: settings toggles (Pay to bartender named specifically) visibly jumped back to the old value
then forward to the new one during "...updating" instead of moving once and staying put. Root
cause: poll() ran every 5s and unconditionally overwrote S.stripeEnabled/etc. with the relay's raw
stored value, which only updates from the host's own sync echo - it kept reporting the OLD value
the whole time confirmation was pending, stomping the optimistic value on the very next poll tick,
then the real confirmation arrived a tick later and flipped it forward again. Fixed by gating each
field's overwrite on the server's own freshly-fetched settings_pending list - skip entirely while
still pending, apply once confirmed (a no-op by then, since values already match). Verified
directly against a live local relay: raw value + pending status both stayed unchanged across two
polls before a simulated host sync confirmed.

---

## Archived from CLAUDE.md (2026-09-30) — full historical detail

CLAUDE.md exceeded the 150k-char instruction-file limit (it had grown to ~207k chars).
The two sections below were moved here verbatim, unedited, to bring it back under budget.
CLAUDE.md now carries only a condensed, current-state summary of this same material, with a
pointer back to this file. Nothing here is stale by virtue of being archived — treat it as
equally authoritative to anything else in this log, just not auto-loaded every session.

### Part 1 — full text of the pre-2026-09-30 "Architecture: host is source of truth" narrative
(the governing-principle / bar.requests / settings-propagation / register-never-for-toggle detail)

**Governing principle (2026-07-20): every surface writes to host app state; host app state broadcasts**
**itself out to every client.** This applies uniformly to settings, `now_playing`, `up_next`, and song
requests — regardless of which client (kiosk, LAN web, internet web, bartender, admin) originated the
change. A client action never updates relay state directly and has that stand as truth; it must change
the host's own state (directly if it's already host-local, or via a relay-queued action the host applies
on its next sync), and the host's next sync unconditionally re-asserts its full current state to the
relay — the same self-healing, no-version-numbers-needed pattern already used for settings (see below).
Two channels ride the same 5s heartbeat: **upstream** ("requested stuff" the host needs to know about
and make official — `new_requests`, `actions`, `desired_settings`, all delivered in the sync *response*
since the relay can't push to a polling host any other way) and **downstream** ("confirmed stuff" the
host broadcasts out unconditionally every tick — `settings` echo, `now_playing`, `up_next`, and now
`requests` too). A request is *born* wherever a customer/bartender/kiosk acts, but only becomes official
once it's host state; from there it propagates out to every reader (LAN pages read host state directly,
no relay hop; relay-served pages read the mirrored copy `host_sync()` maintains). Stripe fits this
without special-casing: the relay is simply the only thing Stripe can talk to, so a confirmed payment
just joins `new_requests` upstream like any other newly-known request.

**`bar.requests` full compliance, landed 2026-07-20:** `host_sync()`'s `requests` field carries the
host's complete local request list (any status) every call; the relay **upserts** each into
`bar.requests` — never deletes, since a customer-web/Stripe request the relay just created may not be in
the host's echo yet (not yet adopted), and history the host has stopped keeping locally shouldn't vanish
just because it aged out of the echo. For an id the relay already knows (born relay-side via
`bar_request()`/`bar_payment_confirmed()`), only `status`/`jump`/`approved_at`/`paid` are trusted from
the host — `price`/`payment_method`/`requester_name`/`song_ids` stay whatever the relay originally
recorded, since that's authoritative for anything born there, not something the host reconstructed.
`new_requests` (upstream) also now carries `price`/`payment_method` so a host adopting a relay-born
request doesn't have to guess them (iOS previously recomputed price from *current* bar settings here,
missing 3-song-bundle pricing — now trusts the relay's frozen value directly). This retired the
free-mode-only kiosk-POSTs-directly patch from earlier the same day: kiosk (iOS `CatalogBrowseView.submit()`,
Android `MainActivity.handleLocalRequest()`) now **always** just saves to host-local state
(`LocalStorage`/`LocalRequestManager`) regardless of network mode or approval mode — one path, no
relay-awareness at request-creation time at all, matching how LAN mode always worked. **iOS is fully
unified**: `LocalStorage` was already the single request store for every origin, so the old
`played_request_ids` mechanism (and its `pendingPlayedIds` bookkeeping) was deleted outright, fully
superseded by the `requests` echo. **Android is now fully unified too, as of the same day's follow-up**:
`LocalRequestManager` — previously only for kiosk/LAN-web-originated requests — is now also where
`RelayService.handleSyncResponse()` adopts internet-web/Stripe requests (`addRequest(requestId = req.id,
...)`, keeping the relay's own id so later approve/deny actions can find it), and where bartender
approve/deny actions and played-detection (`nowPlayingJob`'s song-changed check) write, replacing the old
`pendingRequests`/`PendingRequest`/`approvePending()`/`denyPending()` bookkeeping (all deleted — confirmed
unused by any UI before removal). `played_request_ids`/`approved_request_ids` are gone from both the
Android client and `host_sync()`'s handling — the `requests` echo alone now covers status for every
origin on both platforms. `RelayService` still keeps one small piece of its own bookkeeping,
`injectedRequestIds: Map<songId, requestId>` — that's a live-queue-position question (which currently
playing song belongs to which request, for `up_next`'s display and for pulling a cancelled song back out
of the ExoPlayer queue) that a flat request list doesn't answer, not request *state*, so it stays
separate from `LocalRequestManager` by design, matching how iOS's `PlaybackCoordinator`/`AppState` queue
tracking is also kept separate from `LocalStorage`. `LocalRequestManager.markPlayed()` also gained the
same "only the request's last song" guard iOS's `markRequestPlayed()` already had — previously it flagged
a whole multi-song request as played the moment its first song started.

**Settings propagation, single-slot design (replaces both the old optimistic-apply hack and a**
**short-lived versioned-echo design):** an admin/bartender toggle on `admin.html`/`bartender.html`
POSTs to `/api/bar/{id}/settings`, which writes the desired value into
`BarSession.desired_settings[field]` — a single latest-write-wins slot per field, not a queue. It does
**not** touch `bar.stripe_enabled`/`bartender_enabled`/`accepting_requests` directly. The host picks up
`desired_settings` in every `/api/host/sync` response, applies it locally, and its **own current
values** — sent unconditionally on every sync call regardless of who changed them or why — are what
actually update the live field on the relay (`bar.field = echo.value`, no version/ordering guard: the
host just re-asserts its truth every 5s, so any single dropped or out-of-order call self-heals on the
next tick). A `desired_settings` entry clears itself once the host's echo matches it; if a newer
request overwrote it in the meantime, the echo won't match and it simply keeps re-sending the newer
value. Client toggles stay locked (dimmed) exactly as long as their field name appears in
`settings_pending` (`= list(bar.desired_settings.keys())`).

**Register is never used for a routine toggle** — only for startup, a genuinely new session (End
Session/restart), or a catalog refresh. `host_register()` updates an existing `BarSession` in place
when it's the same ongoing session (same `jukebar_id` + `session`), rather than replacing it, so it
never wipes `now_playing`/`up_next_queue`/pending requests — but the real fix for that class of bug was
removing register from the toggle path entirely: a settings change is decoupled by construction from
playback-display state, because they now flow through completely separate fields with no shared
replace-the-whole-object step.

Covers three fields today: `stripe_enabled`, `bartender_enabled`, `accepting_requests`. **Any new
admin/bartender toggle needs**: `bar_settings()`'s field tuple, `host_sync()`'s echo/clear logic, the
`/api/bar/{id}/requests` response, both relay HTML files' Actions tab, iOS `AppState.swift`'s
`settingsEcho`/`applyDesiredSettings()` + `LocalServer.swift` (`/api/admin/settings`, LAN-only, direct
apply, unrelated to this mechanism) + both LAN HTML files, and Android `RelayClient.kt`/`RelayService.kt`
equivalents + `LocalServer.kt` (`handleAdminSettings`) + both LAN HTML files. Missing one of these
silently breaks only that surface, which is exactly how `accepting_requests` went unnoticed for ten
days before this design existed.

(2026-07-18: this replaced a same-day earlier version of this section describing per-field version
numbers and a `settings_pending`/`settings_version`/`settings_confirmed_version` triple. That design
worked but was more machinery than the problem needed — the version numbers were insurance against
network-reordering that the heartbeat's own repetition already bounds to one cycle, and the queue-style
`pending_actions` entry for settings updates was redundant with a plain latest-value slot.)


### Part 2 — full text of the pre-2026-09-30 "Key decisions" section
(every dated entry from 2026-07-22 through 2026-08-28, verbatim)

## Key decisions

**Kiosk display mode is orthogonal to transport (fixed 2026-07-22)** — three independent axes
govern a session: transport (`wifi`/`hotspot`/`internet`, always one of these — see below),
customer-facing kiosk mode (`localOnly`/`localAndRemote`/`remoteOnly`), and payment mode
(free/bartender-pay/Stripe). Before this date, picking "Local Only" in the setup wizard
incorrectly set a fourth, since-removed `PreferredNetworkMode.local`/`networkMode="local"` value
that skipped choosing a transport entirely — meaning `LocalServer` never started and no relay
registration happened, so **admin and bartender had no way to be reached at all**, even though
approvals can be needed any time payment mode changes to bartender-pay. Root cause: "no remote
customer access" and "no network for anyone at all" were conflated into one flag. Fixed by
retiring the standalone local-only transport value — a transport is now **always** chosen via the
network-picker wizard step, for all three kiosk display modes, since admin/bartender need one
reachable at all times regardless of whether customers get one. `kioskDisplayMode == .localOnly`
now means exactly one thing: no customer-facing QR, and the local Request button is the only way
customers can submit — a deliberate **hard lockout**, not just an unadvertised URL, since the
reason an operator picks it is often "someone's been abusing the QR from next door." Enforced at
every layer that could otherwise still accept a customer submission: both hosts' `LocalServer`
customer page/write endpoints (`/api/request`, `/api/create-payment-intent`,
`/api/payment-confirmed`, `/api/request/:id`, and the customer page route itself) return a real
404/503 — not a friendly error page — and so does the relay's own customer surface
(`bar_page()`, `bar_request()`, `bar_request_status()`, `bar_create_payment_intent()`,
`bar_payment_confirmed()`) for the internet-transport case, via a new `BarSession.kiosk_mode`
field sent once at `host_register()` time (kiosk mode is fixed for a session's lifetime, only
changeable via End Session + re-setup — no live toggle, so no `host_sync()` echo needed). Stripe
stays **visible but disabled** (not hidden) whenever `kioskDisplayMode == .localOnly`, in both the
setup wizard and the live Admin screen (iOS `SetupView.swift`/`AdminView.swift`, Android
`ApprovalModeStep.kt`/`AdminScreen.kt`) — a caption explains why ("no customer page exists to pay
from"). First cut just left it fully enabled with no visual difference, which the user flagged
after testing as actively confusing: a setting that's shown as freely toggleable but silently has
no effect looks broken, not discoverable. Disabled-but-visible is the middle ground — the operator
learns Stripe exists without being misled that flipping it does anything right now.
`KioskDisplayMode.localRemote` was
also renamed to `.localAndRemote` (Android: `"localRemote"` → `"localAndRemote"`) for clarity —
zero relay involvement in that rename, kiosk display mode was never part of any wire payload
before this fix.

**Stripe's stored value must never be read raw for behavior once `kioskDisplayMode == .localOnly`
exists (follow-up fix, same day)** — disabling Stripe's toggle in Local Only mode (previous
decision) only stops the *user* from flipping it; the underlying `stripeEnabled`/`stripe_enabled`
value stays whatever it was before the mode switch, by design, so the operator's preference
survives switching back later. But that means anything computing "does this bar need approval /
is Stripe an active payment method" from the raw value gets it wrong the moment Bartender Pay is
also turned off: `stripeEnabled=true, bartenderEnabled=false` reads as "still needs approval" even
though Stripe can't actually be used — hiding the kiosk's own Request button entirely, the same
symptom as `accepting_requests` being off, when the bar is actually free/auto-accept. Fixed by
introducing one **effective** value per platform that both discounts Stripe whenever `kiosk_mode
== "localOnly"`: relay `BarSession.require_approval` (the single property everything already
funneled through) now computes `effective_stripe = stripe_enabled and kiosk_mode != "localOnly"`
before ORing with `bartender_enabled`. Android: `BarDetails.effectiveStripeEnabled`/`requireApproval`
fixed the same way, in one place, since `kioskMode` already lived in the same struct as
`stripeEnabled` — every consumer (`MainActivity.handleLocalRequest()`, `RelayService`'s
auto-approve) already read through `requireApproval`, so fixing the property fixed all of them for
free. iOS needed a new `AppState.effectiveStripeEnabled` computed property (since `kioskDisplayMode`
lives on `AppState`, separate from `HostConfig`) threaded manually into every behavioral call
site — and the *first pass at that (still same day) missed the actual kiosk button-visibility
gate*, `KioskView.swift`'s `allowsLocalRequest`, which reads `cfg?.stripeEnabled` directly rather
than going through `AppState` at all — exactly the bug the user then hit and reported. Lesson: when
sweeping raw-value consumers on a platform with no single natural choke point, grep isn't enough —
the actual UI-visibility gate has to be checked directly, not inferred from the properties it
should have deferred to. Register/sync payloads and admin toggle UI display still intentionally
read the **raw** stored value everywhere (never the effective one) — that's what keeps the
toggle showing the operator's true preference, greyed out, rather than silently flipping it off.

**The `kioskDisplayMode == .localOnly` hard lockout must never be folded into a check shared with
admin/bartender routes (follow-up fix, same day)** — iOS's `LocalServer.swift` has one
`checkLocalMode()` function used by all 15 LAN routes: the 4 genuinely customer-exclusive ones
(`/api/request`, `/api/create-payment-intent`, `/api/payment-confirmed`, `/api/request/:id`), but
also every admin-facing route (`/api/request/approve`, `/api/request/deny`), every
bartender-facing one (`/api/bartender/pair`/`status`/`list`/`approve`/`deny`), and shared ones
(`/api/catalog`, `/api/requests`, `/api/genres`, `/api/init`) — it was originally built solely for
wifi/hotspot IP-range isolation, nothing customer-specific about its name. The first version of
the Local-Only lockout added `guard kioskDisplayMode != .localOnly else { return false }` directly
inside `checkLocalMode()` itself, which meant **every one of those 15 routes** started rejecting
in Local Only mode — admin.html could no longer even list pending requests (`/api/requests`),
bartenders couldn't pair or approve/deny anything, none of it just the 4 routes that were actually
supposed to be locked out. Symptom the user hit: "requests made to bartender do not show up on
the WiFi admin page" — not a request-visibility bug at all, but the entire admin/bartender LAN
surface silently broken. Fixed by splitting the lockout into its own `checkCustomerAllowed()`,
applied only at the 4 customer-exclusive routes; `checkLocalMode()` reverted to its original sole
job. Android and the relay never had this bug — both already kept an equivalent narrow check
(`LocalServer.kt`'s `checkCustomerAllowed()`, main.py's per-endpoint `kiosk_mode` checks inside
`bar_request()`/`bar_payment_confirmed()`/etc., never folded into the shared `_customer_bar()`
used by 13+ endpoints) separate from day one. Lesson: before adding a hard lockout to an existing
shared helper, grep every call site first — a name like `checkLocalMode` doesn't tell you its
actual blast radius.

**`SongRequest.price` is frozen at creation time, not recomputed live** — mirrors iOS's `SongRequest.price: Double` (`let`) and Android's `LocalRequest.price: Double` (`val`), both already immutable. `bar_request()`/`bar_payment_confirmed()` compute it once via `_compute_price()` at the moment the request is created; `admin.html`'s `requestCard()` reads `r.price` rather than recomputing from the bar's *current* `price_per_song`/`price_for_three` — otherwise historical (played/denied) rows would show today's pricing instead of what was actually charged/quoted.

**Single currency field** — one ISO currency code for both bartender cash display and Stripe processing. No separate "display currency" vs "Stripe currency".

**`SongRequest.payment_method` (added 2026-07-18): `"free"` | `"bartender"` | `"stripe"`** — `paid`
(bool) is true for both `bartender` and `stripe`, false only for `free`. A bartender tapping Approve on
a pending request **is** the payment confirmation (cash/card collected in person) — `bartender_approve()`
sets both `paid=True` and `payment_method="bartender"` unconditionally, since this endpoint only ever
fires for the human-review path (Stripe-paid requests auto-inject via `new_requests` without ever
needing an approve tap, so there's no ambiguity). Mirrored on both host apps' local approval handlers
(iOS `AppState.swift`/`LocalServer.swift`, Android `LocalRequestManager.approveRequest()`) so their own
local `paid` flag agrees with the relay's. `admin.html`/`bartender.html`'s Up Next list renders this as
💳 (stripe) / 💵 (bartender) / a muted "Free" badge — the relay-side field alone drives that display,
since it's built from `bar.requests` which `bartender_approve()` mutates directly; no host-side
`payment_method` plumbing was needed for the admin display to work. Android's relay-mode Up Next echo
to the customer-facing `/api/bar/{id}/display` endpoint used to always send `paid: false` regardless of
reality — fixed same day by adding `PlaybackCoordinator.requestedSongPaid: Map<String, Boolean>`
alongside the existing `requestedSongNames` map, threaded through all 7 `injectSongs()` call sites.

**"Cancel" button on Up Next (added 2026-07-18)** — bartender/admin can pull an already-approved **free**
request back out of the live queue; paid ones (Stripe or bartender) cannot be cancelled this way at all.
Reuses the existing `POST /api/bar/{id}/deny` endpoint/action rather than a new one — `bartender_deny()`
rejects (403) whenever `payment_method != "free"`, unconditionally regardless of status. This has to be
unconditional, not just "once approved": a Stripe request's `payment_method` is set to `"stripe"` at
creation and never changes, so it needs blocking even during the brief window it's still raw
`status == "pending"` (not yet host-confirmed) — a status-gated check alone would have missed that
window. A still-pending *bartender-flow* request is unaffected (its `payment_method` only becomes
`"bartender"` at actual approval time, so it reads `"free"` until then and stays deniable pre-approval,
same as always). The host-side "pull it out of the live queue" mechanism already existed on iOS
(`MusicService.cancelRequest()`, built for LAN mode but never wired to the relay-driven `"deny"` action)
— just needed connecting. Android had no equivalent at all; added `PlaybackCoordinator.cancelRequestedSongs()`,
which only ever removes songs strictly after the current queue position (never touches the
currently-playing song) and skips immediately via `advance()` if one of the cancelled songs already lost
the race and became current — mirrors iOS's "let it flash then auto-skip" behavior for that same edge
case. Both platforms wired this into their LAN deny handler too (Android's LAN deny previously did
nothing beyond marking the status, another gap fixed as part of this).

**"Requests" vs "Up Next" display status is computed, not raw storage status (fixed 2026-07-18)** —
`bar.requests[rid].status` legitimately stays `"pending"` on the relay until the host's own `up_next`
echo confirms it (see `host_sync()`) — that's also what makes it appear in `new_requests` for the host
to pick up at all, so it can't just be flipped to `"approved"` at creation without breaking delivery.
But a Stripe-paid or pure-auto-accept-mode request was never actually going to need a bartender's
approve/deny tap, so showing it in the pending section with action buttons for that in-between window
was pure noise (and confusing — it would "pop down" to Up Next moments later on its own). `bartender_requests()`
now computes a display-only status: a `"pending"` request reads as `"approved"` to the client whenever
`payment_method == "stripe"` or the bar's `require_approval` is currently false (pure auto-accept mode)
— covers both "always skips review" (Stripe) and "this bar isn't reviewing anything right now" (free
mode). The raw stored status is untouched, so `new_requests`/host-confirmation logic is unaffected. This
is relay-only — LAN mode never had this bug, since both host apps already compute the correct status
synchronously at request-creation time with no async confirmation round-trip in between.

**LAN admin.html gets the same payment_method badges + Up Next rename (added 2026-07-18)** — both host
apps' LAN admin pages had the identical misleading-badge bug the relay pages had before today's earlier
fix (`r.paid ? 💳 : ''` — showed a card icon for cash-paid requests too), plus their approved/queued
section was still labeled "Approved — in queue" instead of "Up Next", and had no per-request Cancel for
free ones (the `actions === 'cancel'` branch existed in the JS but was dead code, never invoked). Both
host apps' local request models gained a `paymentMethod`/`payment_method` field mirroring the relay's
(`Models.swift`'s `SongRequest`, Android's `LocalRequestManager.LocalRequest`), set at the same points as
the relay version: `"stripe"` at Stripe-payment creation, `"bartender"` at the moment a bartender
actually approves (both LAN's own approve endpoint and the relay-driven approve action), default
`"free"`/nil otherwise. Both LAN `deny` endpoints also gained the same `payment_method != "free"` 403
gate as the relay's `bartender_deny()`, for the same reason — a Stripe/bartender-paid request must never
be cancellable through this one-click action, on any surface. LAN `bartender.html` on both platforms only
ever shows *pending* requests (no Up Next section exists there at all), so nothing needed changing there
— left as a known scope boundary, not silently skipped.

**"Past Requests" overlay for played/denied history (added 2026-07-19, relay `admin.html` only)** — the
relay's `bartender_requests()` (the live Requests/Up Next feed) has always excluded `"played"`/`"denied"`
entries by design (`if r.status in ("pending", "approved", "approved_jump")`) — that data was never lost,
it just had nowhere to render: the only unfiltered endpoint, `bar_history()`, was consumed solely by the
Reports tab for a numeric count, never an inline list. Rather than broaden the live feed (and permanently
crowd the screen with history), added a "📜 Past Requests" button that opens a bottom-sheet overlay,
fetching `bar_history()` on demand — nothing loads until asked for. `bar_history()` was enriched to
return the same shape as `bartender_requests()` (`song_details`, `payment_method`, etc.) so the existing
`requestCard()` renderer could be reused as-is. That reuse surfaced a latent bug: `requestCard()`'s
non-actionable branch **hardcoded "In queue" regardless of actual status** — harmless before, since it
was only ever called with genuinely-approved rows, but wrong the moment played/denied rows started
flowing through the same renderer. Fixed to branch on `r.status` properly (`.req-badge.played`/`.denied`
added). **LAN admin.html on both platforms got the equivalent restructuring**, but simpler: their
`/api/requests` was never filtered by status to begin with (`renderRequests()` already received
everything and did its own client-side grouping into Pending/Up Next/Played/Denied, always rendering all
four inline) — so no backend change was needed, just moving the already-correct Played/Denied rendering
out of the main scroll and into the same on-demand overlay pattern, reusing already-fetched data with no
extra network call.

**STRIPE_MINIMUMS is a curated list** — not the complete Stripe currency list. Only currencies we actively support with known minimums.

**`stripe_enabled` derived from key presence on register** — relay register handler originally derived `stripe_enabled = bool(pk)` (key present = enabled). Now uses `body.get("stripe_enabled", bool(pk))` so host can explicitly disable Stripe while keeping the key stored. Android client sends `stripe_enabled` explicitly; iOS sends empty key when disabled.

**Auto-accept is a mode, not a timer** — `auto_accept_minutes` is gone from all surfaces. There are three approval modes: Stripe payment required, pay-to-bartender, or auto-accept (free requests, no approval). No timer fallback exists or is planned.

**Payment labels (all admin pages):** "Stripe 💳", "Pay to bartender", "Auto (free requests)"

**`host_sync()`'s `new_requests` cannot tell a host's own echoed-back request from a genuinely**
**foreign one (fixed on Android 2026-07-22)** — `new_requests` is built purely from `bar.requests`
filtered to `status == "pending"` (see `host_sync()` docstring), with no origin tag distinguishing
"born on the relay via customer-web/Stripe" from "born on this very host (kiosk/LAN) and already
echoed up via the `requests` field on an earlier tick." A host that naively adopts every entry in
`new_requests` as if it might be new will, the first time its own kiosk/LAN request comes back down
still pending, try to adopt an id it already has locally. Android's `RelayService.handleSyncResponse()`
did exactly this, gated only by a volatile in-memory `seenRequestIds` set — `LocalRequestManager.addRequest()`
has no id-uniqueness check, so this created a second `LocalRequest` object sharing the same `requestId`,
permanently stuck at `PENDING` (approve/getRequest only ever resolve the *first* match). Since both
copies get serialized into every later sync's `requests` array, and `host_sync()`'s upsert loop applies
them in array order, the stale duplicate (sorted after the original) kept overwriting the just-approved
status back to `"pending"` on every tick — symptom: admin's Requests/Up Next split never happened, the
request just sat at the bottom of one list forever showing "Sent" after being tapped, while playback
(a separate, already-correct path) proceeded normally and Reports stayed empty since the request never
reached "played" server-side either. Fixed by gating adoption on `localRequestManager.getRequest(id) !=
null` (a durable, accurate "do we already know this" check) instead of the separate volatile set, which
was removed outright. **iOS doesn't have this bug** — `LocalStorage.saveRequest()` writes to a file
keyed by request id, a true upsert, so iOS reprocessing its own echoed-back request just overwrites with
equivalent data, never creating a duplicate object. Any future client-side consumer of `new_requests`
must adopt by checking local existence first, not a separately-tracked "have I seen this" set — the
relay has no way to help by tagging origin, since by design it doesn't track which host any given
request came from.

**Admin/bartender PIN split (2026-08-01), all three surfaces** — admin and bartender used to share
one PIN (`BarSession.pin_hash` / iOS `BarConfig.pinHash` / Android `BarDetails.pin`), found while
scoping the still-pending "Bartender Sessions" admin tab: rotating a shared bartender PIN would have
silently rotated the admin's own PIN too. Split into two independent secrets. **Bartender PIN is
optional and empty by default — not derived from or defaulted to the admin PIN** — when empty, the
bartender role is off entirely for that bar: no bartender QR/URL is shown anywhere, `/bartender/{id}`
(relay) and both hosts' LAN `/bartender` + `/api/bartender/pair` return 404/503, and pairing is
rejected without even attempting a PIN compare. Admin does approve/deny/control/settings directly
instead — nothing new needed there, that capability already existed. Admin sets/changes/clears the
bartender PIN in place, a genuinely new capability — previously PIN changes were wizard-only on both
host platforms (still true for the *admin* PIN, untouched). New "Bartender Access" control added to
every Admin surface: kiosk-native (iOS `AdminView.swift`, Android `AdminScreen.kt`), LAN admin.html
(both), and render `static/admin.html` (this repo).

Wire contract (relay `main.py`): `BarSession.bartender_pin_hash: str = ""`, sent by the host in
`host_register()`'s body and every `host_sync()`'s `settings` echo (now `dict[str, bool | str]`, not
`dict[str, bool]` — empty string is a meaningful desired value, not "field absent"), self-healing
exactly like the three bool settings. `POST /api/bar/{id}/authenticate` gained a `role` field
(`"admin"` | `"bartender"`, defaults `"admin"`) so it can check the right secret — `bar.pin_hash` for
admin, `bar.bartender_pin_hash` for bartender — since previously this one endpoint had no concept of
which page was calling it. Per-IP lockout is now keyed `(bar, ip, role)`, not just `(bar, ip)`, so
repeated bad bartender guesses from a shared bar IP no longer also lock out that IP's admin PIN.
`bar_settings()` accepts `bartender_pin_hash` in its body alongside the three existing toggle fields —
admin-only by UI convention (only admin.html exposes the control) but the endpoint itself doesn't
enforce that distinction, same as the three pre-existing toggles which bartender.html can already
post too.

**PIN comparison is hash-based (SHA-256) for the bartender field on all three surfaces, including
Android** — at the time this shipped (2026-08-01), a deliberate departure from Android's admin-PIN
comparison, which was still plaintext (`BarDetails.pin`, pre-existing inconsistency vs iOS/relay,
not in scope for this pass). **That inconsistency was closed on 2026-08-08** — see the entry further
below ("Two 'deliberately out of scope' gaps closed") — Android's admin PIN is now hashed
(`BarDetails.pinHash`) the same way. The bartender field had no existing plaintext-comparison
precedent to preserve, and a hash keeps LAN
and render consistent: render's admin.html hashes client-side (has Web Crypto, served over https) and
sends a hash straight through; both hosts' plain-http LAN admin.html pages have no `crypto.subtle`
available, so they send the raw entered PIN over `/api/admin/settings` and the **host hashes it
server-side** before storing — both iOS and Android converged on this same approach independently.
Either way, only a hash is ever what's compared against or forwarded to the relay.

**Bartender Sessions admin tab (2026-08-02), on remote admin only — LAN admin.html both**
**platforms + render `static/admin.html`, deliberately NOT kiosk-native.** Surfaces data that
already existed as bookkeeping for other purposes (paired-bartender records, PIN-lockout attempt
counters) behind a new "Sessions" tab: an **Active Bartender Sessions** list (name, paired-at,
source IP, per-row **Kill**) and a **Waiting to Retry** list (last name attempted, IP, attempt
count, remaining wait time, per-row **Let Retry Now**). All three new endpoints/routes on every
surface require a true **admin** token specifically — deliberately excludes LAN's
isAdmin-promoted-first-bartender path (`isValidSettingsToken`/Android's equivalent), since
managing *other* bartenders' sessions and PIN lockouts shouldn't be something even the "admin
bartender" can do to peers. Relay: `_require_admin_token()` (stricter than the pre-existing
`_require_bartender_token()`), checking a new `role` field now stored per `bartender_tokens`
entry (minted with `role` at `bar_authenticate()` time, same call that already carries it from
the PIN-split work). `bar_settings()`'s `bartender_pin_hash` field was tightened to also require
admin token specifically, closing what was previously only a UI convention.

**Kill** revokes one bartender's credential immediately — their next call to any protected
endpoint 401s. Relay mints a separate opaque `session_id` per token (alongside the real bearer
token) specifically so admin.html never has to hold or display a working bartender credential to
list/kill sessions. **LAN gained the identical separation on 2026-08-09** (was previously a known,
accepted scope boundary — see the entry below, "LAN bartender-credential exposure closed," for why
it turned out cheaper than originally assessed) — `bartenderId`/`BartenderRecord.id` remains the
actual bearer token used for approve/deny/list, but the Sessions tab's list/kill endpoints now go
through a separate opaque `sessionId`, mirroring the relay exactly.

**Kill's confirm flow bundles a convenience**: "also change the bartender PIN so they can't just
re-pair" — reuses the existing bartender-PIN-set mechanism (the Actions-tab control from the PIN
split above) rather than being a separate feature; killing and rotating are still two independent
calls under the hood, just offered together in one UI flow since a hacker who already knew the
old PIN needs both to actually be locked out.

**Killed bartenders now get a clean client-side logout, not a silently-stuck UI**: none of the
three `bartender.html`/`WebApps/bartender.html`/`assets/bartender.html` poll loops previously
handled a 401 response at all — a revoked session would just poll into 401s forever with the UI
frozen on stale data. All three gained a `sessionKicked()`/equivalent: clears the cached
token/bartenderId and drops back to the PIN/pair screen with an explanatory message.

**Incidental bug found and fixed on Android during this work**: `LocalServer.kt`'s `jsonError()`
had no `401` case in its status-code `when` block, so all 4 pre-existing `jsonError(401, ...)`
call sites (approve/deny/list/settings auth failures) were actually returning HTTP 500, not 401 —
silently wrong for as long as the token-auth layer has existed. Fixed as part of wiring the new
endpoints' own 401s (which needed it to work at all), incidentally fixing the pre-existing ones too.

**Renamed "Locked-Out IPs" → "Waiting to Retry" the same day, after user pushback**: the original
framing implied a maintained blocklist of "malicious IPs" worth identifying/tracking — user
correctly pointed out this doesn't hold up: a determined attacker just retries from a different
IP (the lockout is per-IP, not global, by earlier deliberate design — see the PIN-split section
above), and once the PIN itself is changed in response to a real attack, any given IP's lockout
state is moot anyway. **The underlying per-IP throttle in `bar_authenticate()`/LAN pairing is
unchanged and still valuable** — it still stops the common case (one unthrottled script hammering
the endpoint) from brute-forcing a short numeric PIN in seconds, which "just change the PIN
reactively" can't help with if nobody's watching closely enough to notice first. What changed is
purely the *framing and purpose* of the admin-facing list: not a security/hacker-tracking view,
but a courtesy tool for un-sticking a legitimate bartender who fumbled their own PIN and doesn't
want to wait out the full cooldown ("bail Joe out" — the phrase from the original design
discussion for this exact action). Row copy changed from "locked"/"failed attempts" to "waiting"/
"attempts so far," and the action button from "Clear" to "Let Retry Now," across all three admin
surfaces (relay + both LAN admin.html files) — copy-only, no endpoint/field/behavior changes.

**Kiosk lock-to-app (2026-08-02), iOS + Android only — no jukebarweb involvement, wire-contract-free.**
Prevents casual escaping to device Settings/other apps while a kiosk session is live. Gated on
`kioskDisplayMode` being `localOnly` or `localAndRemote` only — `remoteOnly` means customers never
touch the kiosk screen directly (their own phones via QR only), so there's nothing to lock down for
them. **The two platforms are structurally asymmetric, and this can't be fixed in software**:
- **Android**: `Activity.startLockTask()` is callable by any app, no special device provisioning —
  real enforcement. `MainActivity.kt` reacts to `(isSetupComplete, barDetails.kioskMode)` via a
  `LaunchedEffect`, guarded against `IllegalStateException` by checking
  `ActivityManager.lockTaskModeState` before calling start/stop. Not unbreakable — exiting still
  needs a physical gesture (back+overview held, or swipe-up-hold depending on nav mode/OS version),
  optionally gated further by the device's own lock-screen credential if one is set. That's the
  ceiling of what's achievable without Device Owner provisioning (factory-reset QR/ADB enrollment) —
  deliberately out of scope, a deployment decision not an app change.
- **iOS has no programmatic equivalent at all.** Guided Access (the relevant Accessibility feature)
  can only be started by the *user*, manually, via a triple-click gesture each session — Apple
  provides zero API for an app to trigger it, only to read current status
  (`UIAccessibility.isGuidedAccessEnabled`) and observe changes
  (`UIAccessibility.guidedAccessStatusDidChangeNotification`). `KioskView.swift` detects and shows a
  small persistent warning caption (same visual slot as the existing `serverError` caption) when
  Guided Access isn't currently active, live-updating via the notification with no relaunch needed.
  True forced lockdown on iOS requires Supervised+MDM enrollment (Apple Business Manager or Apple
  Configurator) — same category as Android's Device Owner path, same reason it's out of scope here.
- **MDM** (Mobile Device Management — Jamf/Intune/etc.) is the enterprise provisioning layer both
  platforms' *true* unbreakable kiosk modes ultimately depend on. Neither this feature nor anything
  else in the app can substitute for it; it's a business/procurement decision for however bar owners
  buy and set up their hardware, not a toggle. Explicitly not pursued this pass.
- **Setup-wizard advisory, added same day, asymmetric by necessity**: Local Only / Local + Remote
  cards on both platforms' `DisplayModeStep.kt`/`DisplayModeGateView.swift` now recommend enabling
  the platform's lockdown mechanism first. **iOS's version is a real conditional check** (reads
  `UIAccessibility.isGuidedAccessEnabled` fresh each render, appends the warning only if it's off)
  since the API to detect it exists. **Android's version is a static recommendation, not
  conditional** — confirmed via research that no public API exists to query whether the user has
  pre-enabled Settings → Security → Screen Pinning (unlike Guided Access, this isn't something an
  app can detect; `ActivityManager.lockTaskModeState` only reports *current* pinned state, not the
  underlying Settings toggle). This asymmetry is a hard platform limit, not an inconsistency to fix.

**Android: empty admin PIN was a real, reachable full auth bypass — found and fixed 2026-08-02,
no jukebarweb involvement.** Traced end to end, not just theorized: `AdminPinStep.kt`'s
`canProceed` lets the operator leave the PIN field blank when re-running the wizard on an existing
bar (`hasSavedPin == true`), intending "leave blank to keep your current PIN." But
`SetupWizardScreen.kt`'s `onNext` for `WizardStep.ADMIN_PIN` did `barDetails.copy(pin = pin)`
unconditionally — an empty field meant `pin = ""`, which **overwrote** the real PIN with an empty
string rather than preserving it, silently breaking the promise the UI text made. That empty PIN
then fed straight into `KioskView.kt`'s `AdminPinEntry.verify()`, which had
`if (adminPin.isEmpty() || enteredPin == adminPin)` — once `adminPin` was empty, **any PIN
whatsoever unlocked the kiosk admin panel**. Fixed at both points: `SetupWizardScreen.kt` now
resolves a blank field to the existing PIN (`pin.ifEmpty { barDetails?.pin ?: "" }`) before saving,
so the "keep current PIN" promise is actually honored; `KioskView.kt` also dropped the
`isEmpty()` bypass entirely as defense-in-depth (fail closed, not fail open — an empty stored PIN
should mean "nothing matches," recoverable only via the existing device-biometric-gated "Forgot
PIN?" flow, never "anyone gets in"). **iOS never had this bug** — `SetupView.swift`'s
`advanceFromPin()` already left `pinHash` untouched (not overwritten) when the field was blank,
and `AdminView.swift`'s `verify()` has never had an `isEmpty()` bypass to begin with; Android's fix
brings it to parity with iOS's already-correct fail-closed design, not the other way around.

**Bartender pairing has no automatic expiration — confirmed intentional (2026-08-02), not a gap.**
A paired bartender's credential (Android `LocalBartender.bartenderId`, iOS `BartenderRecord.id` —
both double as their own bearer token) stays valid indefinitely until either End Session or the
admin manually revokes it via the Bartender Sessions tab's Kill action. The backlog item that
raised this compared it against "the customer session token, which does rotate mid-session" —
that comparison turned out not to hold up: that rotation is a 30-min-idle-pause-triggered
mechanism for invalidating stale customer QR codes/links, unrelated to credential security
lifetime, and (see below) has since been removed entirely anyway. A bartender pairs once per
shift and should stay usable for the whole shift; the actual "revoke a compromised/departed
bartender" need is already served by Kill. Adding auto-expiry would just log bartenders out
mid-shift for no real security gain, given LAN already assumes physical presence as the trust
boundary. No code change — confirmed as-is.

**The 30-minute idle-pause auto-mechanism was removed entirely (2026-08-02), both platforms —**
**not fixed, deleted.** Investigating the bartender-expiration question above surfaced it: on
both platforms, whenever playback transitioned to not-playing (any cause — manual pause,
whatever), a 30-minute timer armed; if still not resumed when it fired, iOS just re-paused
(itself a fix from earlier this same session, replacing an older version that used to also
rotate the session/QR and wipe the live queue) while Android rotated the session/QR (invalidating
old customer links) without touching the queue — the two platforms were themselves inconsistent
with each other. Its original purpose: stop an overnight session from staying live and acceptable
if the bartender went home without ending it. **User's call, after discussion**: this mechanism
is no longer needed at all, given the replacement below — "when the night ends, the admin should
put the app into End Session... if they fail to do that, it is on them. No need to trigger
[anything] if they accidentally did this through the Pause button." Fully deleted, not gated
behind a flag: iOS's `pauseTimerTask`/`hasEverStartedPlaying`/`stopPlaying()`/`startPauseTimer()`/
`cancelPauseTimer()` and the `MPMusicPlayerControllerPlaybackStateDidChange` observer that armed
it (`AppState.swift`); Android's `PlaybackCoordinator.onSessionTimeout`/`pauseTimerJob`/
`hasEverStartedPlaying`/`startPauseTimer()`/`cancelPauseTimer()`, plus the now-dead
`MainActivity.rotateSession()` and `LocalRequestManager.rotateSession()` it was the sole caller of.

**Replacement: pausing implicitly blocks new request submission, for as long as it's paused, no**
**timer, no escalation.** New `BarSession.effective_accepting_requests` property (relay, mirrors
the existing `require_approval`/`effective_stripe` raw-vs-effective pattern) =
`accepting_requests and is_playing`. Used in `bar_request()`, `bar_create_payment_intent()`
(blocks submission) and `bar_catalog()`'s echo to `customer.html` (hides/disables the Request
button proactively, not just a 403 after tapping) — catalog browsing itself is untouched.
Deliberately **not** used in `bar_payment_confirmed()` (an already-succeeded Stripe payment must
still be honored even if playback paused in the interim) or in the admin-facing
`bartender_requests()` response or `host_register()`/`host_sync()`'s `accepting_requests` field —
those keep echoing the raw stored value, so admin.html's toggle keeps showing the operator's
actual configured preference rather than getting silently flipped by pause state, same reasoning
as `effectiveStripeEnabled`'s raw/effective split. Both host platforms' local kiosk Request button
gained the identical gate (`MusicService.shared.isPlaying` / `coordinator.isPlaying`), so the
in-person kiosk button and the remote/QR path behave identically. No refund-reconciliation
mechanism exists anywhere in this codebase for a request that becomes stuck this way (confirmed
via grep — refunds are documented everywhere else as manual/cash-by-staff, never automated) — not
a gap introduced by this change, matches how every other refund scenario in this system already
works, and this new mechanism doesn't wipe or touch existing Up Next entries at all, only blocks
*new* submissions while paused.

**Gap found and closed the same week (2026-08-06): LAN transport was missed by the pause-blocks-**
**requests work above.** The first pass only touched the relay (internet transport) and the local
kiosk button — LAN-mode remote customers are served entirely by the host's own `LocalServer` and
never touch the relay at all, so they'd kept gating purely on the raw `acceptingRequests` value
with no play-state check. Closed by giving LAN its own copy of the same fix: iOS
`LocalServer.swift`'s `/api/nowplaying` echo, `/api/request`, and `/api/create-payment-intent`,
and Android `LocalServer.kt`'s `handleNowPlaying()`/`handleSubmitRequest()`/
`handleCreatePaymentIntent()`, all now require `isPlaying` alongside the existing
`acceptingRequests` check. Deliberately left untouched: both platforms' cached full-catalog
response (`preloadCatalog()`/`catalogJson()`) — baking a live value into a cache that only
rebuilds occasionally would go stale immediately, so the *live-polled* `/api/nowplaying` is where
LAN's effective gating has to live, mirroring the relay's own cached-catalog-vs-live-poll split.
Lesson for next time a fix spans "internet + LAN + kiosk-native": grep for the *other* two
surfaces before considering a fix done, even when the task at hand only mentions one of them.

**Android: setup now blocks launching a kiosk with nothing to play (2026-08-06), Android only —**
**iOS not investigated, out of scope for this item.** Skipping both the Spotify device step and
the local-folder step during setup (a two-tap path, no gating existed) used to complete setup
silently with an empty `coordinator.fullCatalog` — the kiosk would show a frozen "—" now-playing
tile with the Request button hidden, indistinguishable from a normal pause, no explanation
anywhere. Two fixes: (1) `SetupWizardScreen.kt`'s SUMMARY step (which reuses the same `AdminScreen`
composable as the *live* in-kiosk admin overlay) now checks `coordinator.fullCatalog.isEmpty()`
before calling through to `onLaunchKiosk`, showing a blocking `AlertDialog` instead — checked
*here*, not inside `AdminScreen.kt` itself, because `AdminScreen`'s `onDone` means something
completely different when shown live (`KioskView.kt`: just closes the admin overlay) — the guard
must only ever fire during setup completion, never when an operator is just dismissing the live
admin panel for an unrelated reason. (2) `KioskView.kt`'s now-playing tile (both portrait and
landscape layouts) now shows "No music to play" instead of the generic "—" specifically when
`fullCatalog.isEmpty()`, as a backstop for any other path that could still leave the catalog empty
(e.g. a selected Spotify playlist that turns out to have zero tracks — the wizard-level check
catches this too, since it looks at the actual resulting catalog size, not just "did you skip the
steps") — the normal "—" placeholder for an ordinary paused moment with a non-empty catalog is
unchanged.

**Report generation redesigned + mirrored to the relay (2026-08-07), all three repos — closes**
**backlog items 9/10/11 together, not separately.** Old behavior (both platforms had near-identical
independent implementations, clearly ported from one to the other, same bugs in both): silently
no-op on an empty session with zero feedback; dumped every request regardless of status (pending/
approved included, not just finalized); no dedup between runs (two reports in one session fully
overlapped); no file retention limit.

**New unified generation logic** (Android: new `local/ReportManager.kt`, extracted out of
`LocalServer` so `RelayService` — no `LocalServer` instance in internet-only mode — can trigger it
identically; iOS: `LocalStorage.archiveSession(sessionId:)`), used by every trigger (kiosk button,
LAN admin.html button, session-end teardown, and the new remote trigger below) with no third,
subtly-different path:
- **Played + denied requests** (both terminal/finalized) get written into the report, then
  **deleted from live memory** — a real deletion (`LocalRequestManager.removeRequests()` /
  `LocalStorage.deleteRequest()`), not just excluded from the report, so they also disappear from
  anything reading the same store (e.g. LAN admin.html's own Played/Denied history sections).
  Once reported, the CSV is the permanent record — deliberate, confirmed with the user.
- **Pending + approved/approved-jump** get a snapshot in the same report, every time, **never**
  deleted — still live/unresolved, the admin screen is where those are managed. Can legitimately
  reappear in a later report if still unresolved by then.
- **No-op gate**: exactly "are there any played+denied requests right now" — since they're deleted
  immediately after being reported, their mere presence already means "not yet reported," no
  separate tracking needed. Empty → no file written, explicit "No report created — no unreported
  requests yet" feedback on every UI trigger (previously identical visual feedback whether a report
  was actually created or silently skipped). A pending-only session with zero plays also produces
  nothing — not even the snapshot alone; the gate checks played+denied specifically.
- **Retention**: newest 20 report files kept locally, oldest deleted on any new generation
  (sorted by file mtime, not filename, so this stays correct regardless of naming) — unconditional,
  even if a file was never downloaded.

**New remote trigger + relay report mirror**, since render admin.html can't reach the kiosk
directly (that's the whole reason the relay exists): a new "Generate Report Now" button on render
queues a `{"type": "generate_report"}` action via the existing `pending_actions` delivery
mechanism (same as approve/deny/control), applied by the host on its next sync through the
identical `ReportManager`/`archiveSession` path as the two local buttons.

**Why the mirror exists, corrected**: NOT a data-durability/backup concern — reports living only on
the kiosk is already the normal, accepted case for WiFi/Hotspot/Local transport, same as everywhere
else in this system. It's specifically so an admin on **internet** transport can pull a report down
to their own phone/device without needing physical or LAN access to the kiosk at all — a reachability
problem, not a fragility one. The relay mirrors whatever reports exist on the kiosk (`BarSession.
reports: dict[filename, {content, created_at}]`, no cap of its own — the host's 20-file local
retention is the only real limit) so render can list/download without that LAN/physical dependency:
- Every `/api/host/register`/`/api/host/sync` call now also sends `report_filenames` (just names,
  cheap, full current list every call — same self-healing full-reassert pattern as
  settings/requests, not a delta) — `_reconcile_reports()` prunes anything cached that's no longer
  in this list (kiosk-local delete → relay's mirror drops it too, no separate propagation needed
  for that direction).
- Both endpoints' responses now include `reports_needed` — filenames the relay has no content
  cached for (after a relay restart, a genuine new session replacing the `BarSession` outright, or
  a dropped upload) — the host reads this and re-uploads via the new dedicated
  `POST /api/host/report_upload` (kept out of the regular 5s sync payload; CSV content isn't cheap
  enough to resend every tick the way settings fields are — event-driven, called once right after
  local generation, and once per `reports_needed` entry).
- **Downloading a report IS the cleanup action** — no separate delete endpoint. Render's
  `GET /api/bar/{id}/reports/{filename}` removes it from the relay's mirror immediately on success
  and queues `{"type": "delete_report", "filename": ...}` for the host to remove its own local copy
  on the next sync. User's explicit framing: "after a client admin downloaded the report, the
  system needs to be cleaned."
- Report endpoints gated by `_require_admin_token` (not the looser `_require_bartender_token`) —
  stricter than the three payment toggles bartender.html can already touch, since these are
  financial/accounting records.
- Render's pre-existing "Download CSV" button (`downloadCSV()`, a live client-side export built
  from whatever's currently in `bar_history()`) is architecturally unrelated and untouched — kept
  as its own always-fresh live view, distinct from the new file-mirror system. No wipe/dedup
  concept applies to it since it was never a stored file to begin with.

All three build-verified (`py_compile`, `xcodebuild`, `./gradlew :app:compileDebugKotlin`) and the
full wire contract spot-checked directly against the actual diffs on both platforms (not just
trusted from agent reports) — field names, endpoint shapes, and the no-op gate's exact behavior
all confirmed to match.

**Follow-up, same day: "can the kiosk get a report onto its own device's file system" — resolved**
**with no code change.** Considered making reports land in a genuinely public location (Android:
`MediaStore.Downloads`, safe and straightforward; iOS: exposing the reports folder via
`UIFileSharingEnabled` in the Files app) — but iOS has no way to expose just one subfolder of
Documents without exposing the whole thing, and Documents is exactly where `config.json` (Stripe
secret key, admin PIN hash) and all session/request/bartender data already live. Doing this safely
on iOS would have meant relocating everything else out of Documents into Application Support
first — real, security-sensitive scope, not a small addition. Turned out to be unnecessary: the
user's actual underlying goal was "get reports off the host to somewhere people can consolidate
them" — and both platforms' kiosk Reports sections already have this via their existing Share
buttons (Android's `Intent.ACTION_SEND` chooser; iOS's `ShareLink`) — email, Drive, AirDrop,
Messages, Save-to-Files, whatever's installed. No redundant second export path added.

**Spotify never silently skips a song anymore (2026-08-08), Android only — settled after three**
**rounds of design on the same day, landing on one unified mechanism.** Backlog item 12 originally
flagged one gap (the per-song "no device" cooldown-skip below the old 3-consecutive-failure breaker
threshold). The design went through real back-and-forth the same day — worth recording the
progression since the final shape isn't obvious from just the end state:

1. **First pass**: treat the two failure surfaces — `playSpotify()`'s startup failure (trying to
   *start* a song) vs. `pollSpotifyEnd()`'s mid-song failure (a song that already started going
   wrong) — completely differently. Startup trips the outage-recovery screen immediately on the
   first failure; mid-song never trips at all, just marks the request `UNFULFILLED` and skips.
2. **User caught a real problem with that split**: the *old* pre-this-session behavior (before any
   of today's changes) was exactly "keep skipping Spotify songs and playing local ones instead,
   indefinitely" during a genuine disconnect — and the user was explicit that this must never
   happen again in any form: **"in no case we should do that."** A purely "mid-song never trips"
   rule would silently recreate that exact failure mode if a disconnect happened to manifest
   through the mid-song path instead of the startup path.
3. **Final, unified design** (what's actually implemented): one mechanism for *both* surfaces, via a
   new `consecutiveSpotifyFailures` counter in `PlaybackCoordinator` and a shared
   `handleSpotifyFailure(song)` function called from all 5 failure-exhaustion points (1 in
   `playSpotify()`, 4 in `pollSpotifyEnd()`):
   - **1st consecutive Spotify failure** (any type, any path, any payment status): if the song
     belongs to a currently **paid** request (`requestedSongPaid[trackId] == true` — narrower than
     the first pass's `requestedSongIds.contains()`, since "we only need to mark PAID requests as
     unfulfilled - we don't care about FREE requests"), mark it `RequestStatus.UNFULFILLED` and
     pull that request's other not-yet-played songs off Up Next via the existing
     `cancelRequestedSongs()` (reused from the bartender Cancel-button feature, not reimplemented).
     Free/filler failures aren't marked or removed. Either way: `advance()`, keep playing.
   - **2nd consecutive failure**: instead of advancing again, call `tripSpotifyOutage()` — full
     stop, same PIN-gated recovery screen as before. The counter deliberately counts *every*
     Spotify failure toward this threshold, not just paid ones ("count any Spotify failure, not
     just paid ones" — user's explicit call after I flagged that a paid-only counter would let a
     bar running only free/filler Spotify songs never escalate during a real outage).
   - Resets to 0 on any Spotify song actually playing successfully (both success branches in
     `playSpotify()`, the healthy end-of-track branch in `pollSpotifyEnd()`, and a fresh
     `buildQueue()`) — **deliberately NOT reset inside `reconnectSpotify()`**: if a reconnect
     attempt doesn't actually fix anything, the very next failure should re-trip immediately
     rather than requiring two more strikes first.

`PlaybackCoordinator` still has zero direct reference to `LocalRequestManager` — `onSongUnfulfilled`
is now typed `(songId: String) -> Set<String>?` (returns the matched request's full `songIds`, not
just `Unit`) so `handleSpotifyFailure()` can feed them straight into `cancelRequestedSongs()`;
`markUnfulfilled()`'s return type changed from `Boolean` to `LocalRequest?` to supply this. Unlike
`markPlayed()` (last-song-only), `markUnfulfilled()` matches **any** song in a multi-song request —
the failing song could be at any position, and this data model still only has one status per whole
request (same limitation already accepted for item 5).

`UNFULFILLED` joins `PLAYED`/`DENIED` in `ReportManager`'s report-and-wipe bucket. Found along the
way: `RelayClient.kt`'s exhaustive `when` on `RequestStatus` (building the host→relay sync payload)
had no `UNFULFILLED` branch — Kotlin's compiler caught it as a build error, not a silent runtime
gap. Relay itself needed no logic changes for any of this (status is stored/forwarded as a raw
string, no server-side validation) beyond what was already built for the outage-broadcast wire
protocol (`spotify_outage_active`, Play disabled on all three surfaces while it's active) — that
part of the design didn't change across any of the three rounds, only *when* it gets triggered did.
**Kiosk-native `AdminScreen.kt` has zero request-status display of any kind, deliberately out of
scope** — LAN and render admin.html are the intended bartender-facing surfaces.

Both repos build-verified across all three rounds, and the final consolidated implementation
spot-checked directly against the diffs (all 5 `handleSpotifyFailure()` call sites, the 4 reset
points, the `onSongUnfulfilled`/`markUnfulfilled()` signature change) — not just trusted from the
forks' reports.

**Exhaustion-reshuffle no longer scatters not-yet-played requests (fixed 2026-08-08, item 13, Android
only)** — `PlaybackCoordinator.advance()`'s exhaustion branch (fires when the queue wraps at the end of a
full pass) used to do a flat `queue = queue.shuffled()` over the whole list, with no distinction between
ordinary filler songs and a customer-requested song still sitting unplayed in Up Next. A request could
land anywhere in the reshuffled order, worst case delayed by up to a full catalog length before its turn
came back around. (The existing "resurrection fix" in `RelayService.kt` only prunes a song from
`requestedSongIds` once it's actually played — it never addressed *position* for a request that hadn't
played yet.) Fixed by partitioning the queue at reshuffle time: `val (upNextLeftover, filler) =
queue.partition { it.id in requestedSongIds }`, then `queue = upNextLeftover + filler.shuffled()` — Up
Next leftovers stay exactly where they were, in their existing relative order, completely untouched;
only the filler portion gets freshly shuffled. Deliberately **no deduplication** between the two groups —
an earlier design draft considered removing an Up-Next song from the first N positions of the fresh
shuffle if it also appeared there (to avoid a played-then-immediately-replayed near-term repeat), first
with N = Up Next size, then reconsidered as a larger constant window (10-15) once the dynamic N was
found not to fully prevent near-term repeats — but a constant window needs a recursive "reshuffle until
clean" loop to actually guarantee no near-term duplicate, which risks a starvation bug on a small
playlist (everything eligible could get excluded, leaving nothing to select). Rejected as not worth the
complexity for what's ultimately a minor cosmetic imperfection — a requested song coincidentally landing
again soon after in the freshly-shuffled filler is accepted as ordinary shuffle luck, not something worth
engineering around. iOS was not touched — `MPMusicPlayerController.applicationQueuePlayer`'s shuffle is
native/opaque, no equivalent flat-list reshuffle exists to fix. This fix does not change how
`injectSongs()` places a newly-approved request added mid-shuffle — it still lands near-term exactly as
before.

**Two "deliberately out of scope" gaps closed, Android + iOS only, no relay involvement**
**(2026-08-08).** Reviewing the standing list of scope boundaries this session had accumulated
(LAN's unauthenticated player/report endpoints, Android's plaintext admin PIN, LAN's exposed
bartender credential, MDM's hard platform ceiling), the user asked to close the first two —
cheap, real hardening — and leave the latter two as-is (LAN credential separation is a genuine
refactor; MDM isn't fixable from app code at all). **Update, 2026-08-09: the third item (LAN's**
**exposed bartender credential) turned out cheaper than assessed and was also closed** — see its
own entry further below. **The fourth (MDM) was removed from the tracked list entirely the same
day** — it was never a deferred-but-doable item, just a fact about what app code can and can't
achieve; see the "Kiosk lock-to-app" entry above for the full explanation, which stands
permanently and isn't expected to change.

1. **LAN playback control and report endpoints had zero auth gate.** `/api/player/{play,pause,
   next,prev}` and all of `/api/reports*` (list/generate/download/delete) on both platforms'
   `LocalServer` took no token at all — confirmed by direct code read, not assumption. Anyone on
   the bar's wifi/hotspot, no PIN needed, could pause/skip the live show or pull/delete session
   report CSVs. Both only ever get called from admin.html (bartender.html has no player section
   and never touches reports on either platform, confirmed via grep) — gated with
   `isValidAdminToken` specifically (not the looser `isValidActionToken`/`isValidSettingsToken`),
   same admin-only reasoning already applied to the relay's own report endpoints and the
   Bartender Sessions tab (financial records, least-privilege). Android: routing in
   `LocalServer.kt` now threads `session` through to `playerCmd()`/`handleListReports()`/
   `handleGenerateReport()`/`handleDownloadReport()`/`handleDeleteReport()`, each checking
   `requestManager.isValidAdminToken(session.parms["token"] ?: "")` before doing anything. iOS:
   the same 6 `LocalServer.swift` closures gained `[weak self]` + `self.isValidAdminToken(req.
   queryDict["token"])`, with `/api/player/*`'s pre-existing `checkSession`/`sessionExpired()`
   check kept as a separate, prior guard (a different, general "is this a live LAN session at
   all" check, not actor authorization — the two are complementary, not redundant). Both
   `assets/admin.html` and `WebApps/admin.html` updated identically to append
   `&token=`/`?token=` (already-cached `barConfig.token` from the existing PIN-auth flow) to
   every one of these fetch calls.

2. **Android's admin PIN was compared in plaintext** (`BarDetails.pin`), inconsistent with the
   bartender PIN (SHA-256, added earlier this session) and with iOS/relay, both of which already
   hash the admin PIN (iOS: `BarConfig.pinHash`, hashed on-device via `CryptoKit` at every
   compare/save site — confirmed by reading `AdminView.swift`/`SetupView.swift`/`LocalServer.swift`
   directly, used as the exact template for Android's fix). Renamed `BarDetails.pin` →
   `BarDetails.pinHash`; every write site now hashes (`SetupWizardScreen.kt`'s wizard PIN step,
   `KioskView.kt`'s on-device Forgot-PIN reset flow) and every compare site hashes-then-compares
   (`KioskView.kt`'s on-device `AdminPinEntry.verify()`, `LocalRequestManager.checkAdminPin()` for
   LAN auth, called from `LocalServer.kt`'s `handleAdminAuth()`) — mirrors the exact idiom
   `LocalRequestManager.pairBartender()` already used for the bartender field (hash internally,
   caller always passes the raw value). `RelayClient.kt`'s register/sync payload used to compute
   `sha256(barDetails.pin)` client-side on every call — now sends `barDetails.pinHash` directly,
   since it's already hashed (leaving the old `sha256()` helper in place would have double-hashed
   silently, desyncing the relay's copy from what LAN/kiosk accept — caught and fixed before it
   shipped, not after).
   - **On-device storage migration, not a breaking change**: existing installs have a plaintext
     PIN already saved in `SharedPreferences` under `bar_pin`. `MainActivity.kt`'s restore-state
     read now migrates it in place, once: a real SHA-256 hex digest is always 64 characters, a
     stored plaintext 4-6 digit PIN never is, so a value that isn't 64 chars gets hashed and
     immediately re-persisted under the same key. No forced Forgot-PIN recovery on update.
   - **Real, deliberate UX side effect**: the wizard's PIN step (`AdminPinStep.kt`) used to
     prefill both PIN fields with the actual current plaintext PIN when re-running setup on an
     existing bar — convenient (just tap Next to keep it unchanged) but only possible because the
     value was plaintext. With only a hash on hand, there's nothing meaningful left to prefill
     with. Changed to start blank always; leaving it blank and tapping Next still means "keep my
     current PIN" (unchanged `hasSavedPin`-driven behavior, just without ever displaying the old
     PIN on screen) — arguably a small security improvement in its own right (the PIN no longer
     flashes on screen just from re-entering the wizard), and matches iOS's `SetupView.swift`,
     which was already built this way from the start (never prefilled, since it was always
     hash-only on that platform).

   Both platforms build-verified (`./gradlew :app:compileDebugKotlin`, `xcodebuild ... build`).
   No relay changes for either fix — purely host-app hardening. Not committed as of this
   writing in this pass; per the standing [[feedback_relay_push_policy]] policy, ship together
   with jukebarweb once this doc update lands.

**LAN bartender-credential exposure closed (2026-08-09), Android + iOS only, no relay involvement**
**— the third "deliberately out of scope" item from the previous day, revisited and fixed.** The
concern (see the entry above): `GET /api/bartender/sessions` had to return each paired bartender's
real identifier so admin.html could offer per-row Kill — but that identifier doubled as the actual
bearer token checked on every approve/deny/list call, so the response (sent over plain LAN HTTP)
carried a working credential for every currently-paired bartender, not just a display id. Originally
assessed as a real refactor and left alone alongside the render fixes the day before. On revisiting
with the user (prompted by walking through the actual exploit path — passive LAN sniffing gated on
the admin visiting the Sessions tab at some point during the capture window, with no way for the
admin to detect after the fact that a token had been skimmed, unlike PIN brute-forcing which shows
up as failed-attempt counters), the fix turned out much smaller than the original assessment: **it
doesn't require splitting identity from credential everywhere** — bartenders still authenticate
with `bartenderId`/`BartenderRecord.id` exactly as before, unchanged, everywhere except the Sessions
tab's own two endpoints. Added one new field, `sessionId` (opaque, minted alongside the real id at
pairing time, mirrors the relay's identical `session_id`/token split in `bar_authenticate()`):
`GET /api/bartender/sessions` now returns `session_id` instead of the real id; `POST .../kill` now
accepts `session_id` and looks up the matching bartender internally before deleting by its real id.
The admin's browser — and anything sniffing the LAN traffic in transit — now only ever sees an id
that's useless for authenticating as that bartender.

**iOS needed a migration, Android didn't** — Android's bartender records are in-memory only
(`CopyOnWriteArrayList`, cleared on process restart), so every instance goes through the current
constructor and always has a `sessionId` from the moment the updated build runs; no existing state
to reconcile. iOS's `BartenderRecord` is disk-persisted (one JSON file per bartender via
`LocalStorage`), so a bartender paired before this update has no `session_id` key in their saved
file. Added `sessionId: String?` (Optional, mirroring the exact precedent this same struct already
set for `ip: String?` — "records persisted before this field existed still decode fine") and a
self-healing migration at the point of first read: `GET /api/bartender/sessions`'s handler assigns
and persists a fresh `sessionId` for any record still missing one, the same lazy-migrate-on-read
shape as the Android admin-PIN-hash migration from the day before.

Both platforms build-verified (`./gradlew :app:compileDebugKotlin`, `xcodebuild ... build`) and the
diffs spot-checked directly — confirmed the pairing/approve/deny/list code paths that authenticate
*as* a bartender were untouched, only the two Sessions-tab endpoints and their `assets/admin.html`/
`WebApps/admin.html` call sites changed. No relay changes — this was purely a LAN-only asymmetry
the relay never had in the first place.

**Novice/external beta-tester guide added (2026-08-16), `docs/beta_tester_guide.md`.** User needs
12 outside, non-developer testers to run through the request-flow scenarios — `docs/full_system_test_plan.md`'s
section A (9 end-to-end cross-surface scenarios) is written for developers and leans on internal
names throughout (`AppState.swift`, `effective_stripe`, `desired_settings`, etc.), which isn't
usable by someone with no codebase knowledge. Rather than multiple small per-case files (considered
and explicitly rejected — user wants one file people can be handed a section of, not a folder to
navigate), this is one document with 9 sections, each covering the same ground as `docs/full_system_test_plan.md`'s
A1–A9 but **fully self-contained and deliberately repetitive** — a tester assigned one section
should never need to read another section or scroll elsewhere for context, so setup steps are
restated in full every time rather than cross-referenced. Every section follows the same shape:
What You'll Need → Setup → What To Do → Success Looks Like → Something's Wrong If.

**UI copy was verified against the actual code, not invented** — every button/toggle/label name
quoted in the guide ("Stripe 💳", "Pay to bartender", "Accepting requests", "Local Only" / "Local +
Remote" / "Remote Only", "Use Internet Mode", "Enter the admin PIN to continue", "Request", "Please
ask staff for assistance", "Re-attach to Spotify", "Cancel", etc.) was grepped directly from
`static/admin.html`/`static/customer.html` (platform-shared, so exact wording is trustworthy for
any host) and Android's setup-wizard/kiosk Compose files. Where iOS's exact wizard copy wasn't
independently verified with the same confidence, instructions were phrased descriptively rather
than risk quoting wrong text to an iOS tester (e.g., "the screen where you choose how customers
should connect" instead of assuming an exact iOS button label matches Android's).

**Setup-flow accuracy, worth remembering**: kiosk display mode (Local Only / Local + Remote /
Remote Only) has no live in-session toggle — changing it requires End Session + redoing setup from
scratch (same fact already documented earlier in this file). The guide's kiosk-mode-switching steps
(test cases 6 and 8) were written this way from the start after cross-checking against that
existing note, not assumed.

**Android's "Local Only" setup-wizard copy was factually wrong, found and fixed 2026-08-16,**
**Android only.** Surfaced while writing the beta tester guide above — comparing the wizard's three
display-mode cards against iOS's found Remote Only and Local + Remote already at good wording
parity, but Android's Local Only card claimed *"Requests are auto-accepted"* (badge) and *"Requests
are auto-accepted — no QR code"* (detail). That's wrong: display mode and payment/approval mode are
independent choices (see `KioskDisplayMode` vs. payment-mode notes elsewhere in this file) — a bar
in Local Only can still pick "Pay to bartender" on the very next wizard screen, which requires
approval same as any other mode. iOS's copy already got this right (*"free vs. pay-to-bartender is
still your choice on the next screen"*) and additionally clarified that admin/bartender stay
reachable over WiFi/Hotspot/Internet regardless of display mode, a point Android's copy omitted
entirely. Fixed `DisplayModeStep.kt`'s Local Only card to match iOS's accurate framing verbatim for
the first two sentences, keeping Android's own correct Screen Pinning recommendation (vs. iOS's
Guided Access one) as the platform-specific third sentence — same pattern the Local + Remote card
already used successfully. Build-verified (`./gradlew :app:compileDebugKotlin`). This was a real
operator-facing bug, not cosmetic verbosity — a bar owner reading the old copy could reasonably
have believed Local Only forced auto-accept and picked "Pay to bartender" thinking it wouldn't
actually apply.

**Android's Bar WiFi setup card duplicated the detected network name in a redundant, editable**
**field — found and fixed 2026-08-16.** User noticed the WiFi step showed the joined network in
green (correct, matches iOS) but Android *also* showed a separate, editable "WiFi network name"
text field pre-filled with the same value — implying the two might legitimately diverge, when
they shouldn't. iOS's equivalent card (`NetworkGateView.swift`'s `wifiCard`) never shows an
editable field at all, only the green detected-network badge plus a password field. Checked why
Android has the field before just deleting it to match: `wifiStatus()`'s own comment explains SSID
detection genuinely can fail on Android without `ACCESS_WIFI_STATE`/location permission (iOS
doesn't have this failure mode) — so the field isn't pure duplication, it's an undifferentiated
fallback shown unconditionally instead of only when actually needed. Fixed
`NetworkModeStep.kt` to compute `ssidDetectionFailed = wifiConnected && detectedSsid == null` and
only render the editable name field in that case — when detection succeeds (the common case),
behavior now matches iOS exactly: green badge only, no redundant/editable duplicate. Android-only,
no iOS or relay involvement (iOS was already correct). Build-verified.

**Kiosk-native Admin screen brought to full parity between platforms (2026-08-16), both**
**`AdminScreen.kt` and `AdminView.swift` — content/order/labels, not a visual redesign.** User
audited the two screens side by side (this doubles as the wizard's SUMMARY step, since both
platforms reuse the same live-admin composable there) and found several real divergences:

1. **Section order didn't match, and neither matched the remote admin pages.** Payments, Requests,
   and Bartender Access were scattered after Session/Setup on both platforms — nowhere near each
   other. `static/admin.html`'s Actions tab already groups these three back-to-back (Payments →
   Requests → Bartender Access). Both kiosk screens now use that same order, moved up to sit right
   after the player-controls card, with Session and Setup pushed down below them.
2. **iOS never showed kiosk display mode (Local Only / Local + Remote / Remote Only) anywhere on
   the admin screen at all** — its Setup section had a row simply labeled "Mode," which is
   actually *network* mode (wifi/hotspot/internet), not kiosk mode. This ambiguity is exactly what
   led to the confusion in the first place — the user's own description of "where iOS shows kiosk
   mode" pointed at this mislabeled row. Fixed two ways: renamed to "Network mode" (matching
   Android's existing correct label) and added a genuinely new "Kiosk mode" row to the Session
   section on iOS, matching Android's (which already had it, just needed to move — see above).
3. **"For three" (iOS) vs "Bundle (3 songs)" (Android)** — unified on Android's clearer wording.
4. **Session ID / Jukebar ID question — kept on both, deliberately not prominent.** These aren't
   operationally useful to a bar owner day to day, but they're the one lightweight way to trace a
   specific device/session against relay-side records if something needs debugging (e.g. during
   beta testing with external testers who can't read logs themselves) — worth keeping for that
   reason alone, at the low cost of two de-emphasized rows. Android didn't show them before; both
   platforms now do, in the same truncated (`.take(8)`) style already used for other identifiers
   on this screen.
5. **Bartender Access status text didn't explain cause and effect.** Old copy ("no bartender QR
   code or bartender page exists...") stated the *symptom* without saying *why*. Reworded on both
   platforms to state the cause explicitly: "Off — no bartender PIN has been set, so no bartenders
   can register or use the bartender page." / "On — a bartender PIN is set, so the bartender QR
   code and page are active."
6. **Android's "Generate Report Now" button was at the bottom of the Reports section, styled as an**
   **outlined/ghost button** — unlike iOS, which already had it as the section's first row. Moved
   to the top on Android (list of past reports now follows it, matching iOS's order) and restyled
   to the same filled Coral button used for every other primary action on this screen (Save, Turn
   Off, End Session) instead of the one-off outline style it had.

Section title wording was also aligned where it had silently drifted (iOS's "Pricing & Payments" →
"💳  Payments", "Bartender Access" → "🍸  Bartender Access", matching Android's emoji-prefixed
titles exactly). Both platforms build-verified (`./gradlew :app:compileDebugKotlin`,
`xcodebuild ... build`) and the full diffs spot-checked directly — confirmed final section order
matches exactly (`grep`'d both files' card/section titles top to bottom) and that no functional
logic (toggle handlers, report generation, QR generation) changed, only presentation/order/copy.

**Admin screen parity follow-up (2026-08-16), both platforms — four more fixes found in the same**
**audit pass as the section above.**

1. **"Approve/deny... happen here in Admin" was factually wrong on the kiosk-native screens
   specifically.** `AdminScreen.kt`/`AdminView.swift` have zero request-approval UI of their own
   (confirmed elsewhere in this file: "Kiosk-native `AdminScreen.kt` has zero request-status
   display of any kind... LAN and render admin.html are the intended bartender-facing surfaces")
   — so when Bartender Access is off, approve/deny does NOT happen "here" on this exact screen,
   it happens on whichever Admin page (LAN or render) is actually connected to the kiosk. Fixed on
   both platforms: "Approve/deny/settings happen on the Admin pages connected to this kiosk
   instead." `static/admin.html`'s identical-looking copy was deliberately left unchanged — "here
   in Admin" is accurate there, since that page genuinely is where the action happens.
2. **iOS never showed the bar's own name anywhere on the admin screen — not in Session, not in the
   header, nowhere.** Android's header already does (logo + "JukeBar" + bar name + "· Admin," a
   custom Compose Row). Added the same content to iOS via a `.principal` toolbar item (SwiftUI's
   `NavigationStack`/`Form` combo doesn't support a rich custom title the way Android's plain
   `Column` header does, so this is the closest equivalent — reused the exact same
   `GrapefruitLogoView`/`RainbowText` views the app's own setup-wizard screens already use for
   their headers, not new components) — `.navigationTitle("Admin")` kept alongside it purely for
   VoiceOver, since the principal view is what actually renders.
3. **Once the bar name is in the header on both platforms, the "Bar" row in the Session section is
   redundant** — removed from Android (which had it in both places); iOS never had it duplicated
   to begin with, so no change needed there beyond not adding it.
4. **Android's Refresh Catalog button was a one-off tonal/light-Coral style** — every other
   primary action on this screen (Save, Turn Off, End Session, Generate Report Now) uses solid
   filled Coral with black text. Unified to match; iOS's equivalent buttons were already
   self-consistent (plain default Form-row style throughout) and didn't need a change.

Both platforms build-verified. No relay changes.

**Stripe publishable-key display fixed on both platforms (2026-08-16) — the displayed key looked**
**like it "didn't match" what was typed, but the underlying data pipeline was fine.** User reported
the key shown on Android didn't match what was set on the pricing wizard step. Traced the actual
data flow (`PricingStep.kt`'s pre-filled/editable `stripePublishableKey` state → `onFinish` →
`SetupWizardScreen.kt`'s `barDetails.copy(stripePublishableKey = stripePk, ...)` → `AdminScreen`'s
`barDetails` param) before touching anything — no structural bug found there. The real cause:
Android's display only ever showed the **last 6 characters** (`"pk_…${key.takeLast(6)}"`), which
is close to impossible to visually cross-check against the full key on the previous screen. iOS
showed more (first 14 chars) but still truncated, plus a separate "Secret key: ✓ Stored" row that
added noise without telling the operator anything actionable. Since a *publishable* key is
explicitly safe to expose — that's the entire reason Stripe calls it that, distinct from the
secret key. Both platforms briefly showed the full, untruncated key as a plain caption under the
Stripe toggle — **corrected same day**: the full key doesn't fit on a narrower device at this font
size, wrapping/truncating unpredictably (this is what actually produced the "pk_ … end-of-key"
layout the user then noticed on Android). Settled on first 15 characters + "…" on both platforms
(`key.take(15)` / `pk.prefix(15)`, identical truncation point) — long enough to visually confirm
against the pricing step's value (distinguishing test/live and catching a wrong paste), short
enough to always fit on one line. The "Secret key: Stored" row is still gone from iOS entirely
(Android never had one). iOS kept its "⚠ No publishable key" warning (a genuinely actionable
message, unlike the routine "stored" status) and `.textSelection(.enabled)` so the truncated key
can still be long-pressed to copy/compare. Both platforms build-verified. No relay changes.

**Kiosk lock-to-app, item 14 follow-up (2026-08-16), Android only: re-lock after an unpin,**
**without restarting the app or session. — SUPERSEDED 2026-08-17, this entire approach was**
**removed; see the "polling-based unpin-detection layer... was removed entirely" entry further**
**below for why and what replaced it.** Kept here for the historical record of how the design got
there, not as a description of current code. User noticed the standard Android unpin gesture (hold
Back+Overview, or swipe-up-hold on gesture nav) works for anyone, not just staff — the original
item 14 design already documented this as the ceiling of what `startLockTask()`-only pinning can
do without Device Owner provisioning, but hadn't built a mitigation. Two real Android platform
facts surfaced while building this, both confirmed directly rather than assumed after the first
one turned out wrong:

- **`Activity.onLockTaskModeChanged(Int)` does not exist.** Checked directly against the compileSdk
  36 stubs via `javap` — `Activity` only exposes `startLockTask()`/`stopLockTask()`/
  `showLockTaskEscapeMessage()`, no mode-changed callback at all. (This was a wrong recollection on
  my part — worth remembering not to assume a plausible-sounding Android API exists without
  checking, same lesson as elsewhere in this file about not trusting memory over the current
  state of things.)
- **`DevicePolicyManager.ACTION_LOCK_TASK_ENTERING`/`ACTION_LOCK_TASK_EXITING` exist but are**
  **`@SystemApi`-restricted** — present in the stub jar's bytecode (hence visible to `javap`) but
  genuinely unusable from a normal third-party app; referencing either produces a real "Unresolved
  reference" compile error, not just a runtime permission issue.

With no callback or broadcast available, the actual mechanism is **polling**
`ActivityManager.lockTaskModeState` once a second inside the existing pinning `LaunchedEffect`
(`MainActivity.kt`) — at a 1s interval this is indistinguishable from a true callback in practice,
since whoever did the unpin gesture is bounced into a full-screen block (`KioskUnpinnedScreen`,
new in `KioskView.kt`, styled identically to the existing `SpotifyOutageScreen` block-and-recover
pattern) well before they could realistically reach the home screen or another app. Re-entering
the admin PIN there calls `updateLockTaskPinning(true)` to re-pin immediately — genuinely no app
or session restart needed, which was the second half of the ask. Made `kioskUnpinned` itself a key
on the `LaunchedEffect` (alongside the existing `isSetupComplete`/`kioskMode` keys) specifically so
clearing it (via a correct PIN) restarts the effect and resumes polling for the *next* unpin — the
first draft only polled once per session and would have silently stopped protecting the kiosk
after the first recovery. iOS is untouched — same hard platform asymmetry as the rest of item 14
(no programmatic Guided Access trigger or equivalent state-change signal exists on that platform
at all, so there's nothing to build there). Build-verified
(`./gradlew :app:compileDebugKotlin`). No relay changes.

**Kiosk re-lock: false-positive fixed + device lock-screen advisory added (2026-08-16, same day**
**as the feature above), Android only.** **The false-positive fix described here turned out not to**
**be the actual fix — the same bug recurred the next day and this whole mechanism was removed; see
below.** The device lock-screen advisory text added in the same pass is unaffected and still
current. User caught a real regression live, minutes after the
re-lock feature shipped: after finishing the wizard and tapping "Launch Kiosk," the device
genuinely pinned (OS confirmed it), but the app flipped into `KioskUnpinnedScreen` about a second
later anyway — a false positive, not a real unpin. Root cause: the polling loop's first check ran
exactly at the 1s mark, and `startLockTask()` doesn't take effect instantly — the very first time
a device ever pins, Android shows a one-time "Screen pinned" system tutorial that can push the
actual `lockTaskModeState` transition out past a single 1-second check. Fixed by splitting the
effect into two phases: a warm-up loop (up to 5s, checking every 500ms) that waits for pinning to
be genuinely confirmed before ever starting to watch for an unpin, followed by the steady-state
1s watch loop from before. If warm-up never confirms pinning at all (OEM restriction, etc.), the
effect exits quietly rather than showing a false unpin prompt for something that was never pinned
— `updateLockTaskPinning()` already logs that failure separately.

Same message also raised a second, distinct point: even with pinning working perfectly, the kiosk
keeps the screen on indefinitely (`FLAG_KEEP_SCREEN_ON`, unrelated to lock-task mode) — but a
bystander can still manually sleep the screen with the physical power button, which
`FLAG_KEEP_SCREEN_ON` does nothing to prevent. Without a device-level lock-screen credential,
waking it back up lands directly back in the (still-pinned) kiosk with no gate in between; with
one, waking requires passing the OS's own lock screen first — a real, independent security
boundary neither `startLockTask()` nor this session's app-level PIN-recovery screen can provide on
their own. Added a matching recommendation to the same wizard advisory that already recommends
enabling Screen Pinning (`DisplayModeStep.kt`'s Local Only / Local + Remote cards) — same
placement, same "why" framing. iOS not touched for this specific point: Guided Access, iOS's
equivalent lockdown mechanism, already has its own built-in exit-passcode gate as an inherent part
of turning it on, so the same underlying concern is already covered there once an operator follows
the existing Guided Access advisory — no parallel change needed. Build-verified.

**Device Protection: force-lock on exit, in every kiosk mode (2026-08-16), Android only.** User
clarified the actual threat model behind the device lock-screen advisory above: not "someone puts
the screen to sleep," but "someone exits the pinned app — by any means, unpinning or otherwise —
and then has unsupervised access to the device's home screen and Settings." The app-level PIN
screen from earlier the same day doesn't solve this: it can only ever show while the app is in the
foreground, so if someone leaves without ever returning to it, that screen never appears at all.
Explicitly requested this apply **even in `remoteOnly` mode** — unauthorized physical access is a
concern regardless of whether customers were ever meant to touch the screen.

The real mechanism is `DevicePolicyManager.lockNow()`, called from `Activity.onStop()` — which
fires the instant the Activity leaves the foreground for *any* reason (unpinning, Home, recent-
apps switch), unlike the Screen Pinning watch loop above which only reacts to a specific gesture.
`lockNow()` requires the app to be an active **Device Administrator** — the lightweight, standard
Android permission grantable via a one-time system consent dialog
(`Settings.ACTION_ADD_DEVICE_ADMIN`), explicitly not Device Owner/MDM provisioning, which stays
out of scope everywhere else in this feature. New `KioskDeviceAdminReceiver` (a minimal
`DeviceAdminReceiver`, only declares the `force-lock` policy — no password-quality control, no
remote wipe, nothing else requested) registered in the manifest; `onStop()` calls `lockNow()`
whenever the kiosk is live (`isSetupComplete`, no kiosk-mode filter at all — deliberately broader
than Screen Pinning's scope) and the admin is confirmed active.

New "🔒 Device Protection" card in `AdminScreen.kt` (placed right after Bartender Access, in the
same security-cluster group moved up earlier this session) shows current status and an
Enable/Turn Off button. Also checks `KeyguardManager.isDeviceSecure()` and shows a warning if the
device has no lock-screen credential of its own — `lockNow()` does nothing meaningful without one,
same dependency as the wizard advisory added earlier the same day. No direct callback exists for
"the system consent screen just closed," so status re-checks on every `ON_RESUME` via a
`LifecycleEventObserver` — standard pattern for a permission/settings screen with no result
callback, first use of this specific idiom in the codebase.

**Caught and fixed one real XML gotcha before it shipped**: both the manifest comment and the new
`device_admin_policies.xml`'s comment originally used `--` as a plain-prose em-dash substitute
(this session's own writing convention elsewhere) — but a literal `--` inside an XML comment is
invalid and fails resource/manifest parsing outright. `./gradlew :app:compileDebugKotlin` alone
didn't catch this (Kotlin compiles fine regardless of XML validity); `:app:assembleDebug` did,
which is why that was run as the final check here rather than stopping at the Kotlin-only build
this session otherwise defaults to. Fixed by using a real em dash character instead. No relay or
iOS changes — iOS has no equivalent Device Administrator concept to build against, consistent with
the rest of item 14's platform asymmetry.

**The polling-based unpin-detection layer (`KioskUnpinnedScreen`) was removed entirely (2026-08-17),**
**one day after shipping, in favor of Device Protection alone.** It misfired live in testing right
after it shipped (a false "unpinned" trip on every kiosk launch), got a real fix attempt the same
day (a warm-up phase before the watch loop starts), and **still misfired after that fix** — caught
by the user on a fresh rebuild the next day. Rather than chase a third timing bug in a
poll-against-`lockTaskModeState` design, removed it outright: `MainActivity.kt`'s `LaunchedEffect`
is back to the original one-line `updateLockTaskPinning(shouldPin)` from before any of this, no
`kioskUnpinned` state, no watch loop; `KioskView.kt`'s `KioskUnpinnedScreen` and its
`kioskUnpinned`/`onRePin` parameters are gone. **Screen Pinning itself
(`startLockTask()`/`stopLockTask()`) is untouched** — still active for `localOnly`/
`localAndRemote`, still a real deterrent; only the "detect an unpin and show a PIN-recovery
screen" layer built on top of it the day before is gone.

This wasn't just abandoning a broken feature — the user's own observation made it clearly the
right call, not just the path of least resistance: Device Protection's `onStop()` → `lockNow()` is
strictly better for this exact job. It's a plain Activity lifecycle callback (`onStop()` fires
reliably and promptly whenever the Activity leaves the foreground, for any reason, guaranteed by
the platform) rather than a poll racing against `ActivityManager.lockTaskModeState` on a timer —
no warm-up window to get wrong, no steady-state interval to misfire. It also reacts to leaving the
app *at all* (Home, recent-apps switch, the unpin gesture, anything), not just one specific
gesture, and forces the device's actual OS lock screen rather than an app-level PIN entry that
could only ever help if someone came back to this app afterward — a limitation already known and
accepted about the polling approach even before its two live failures.

**Root-caused why the user never saw the Device Admin consent dialog during the wizard, since**
**it looked like a separate bug at first but wasn't one**: "Enable Device Protection" only exists
on the live admin screen (reachable by unlocking Admin from the kiosk's now-playing view with the
admin PIN) — never something the wizard prompts for automatically, by design, same as every other
admin-screen-only setting in this app. `KioskUnpinnedScreen` misfiring on every launch meant the
user could never get far enough into a normal session to reach that screen at all, so the consent
dialog was never reached to be shown — not evidence Device Protection itself was broken, just
evidence it was unreachable. Confirmed this reasoning explicitly rather than asserting it, since a
plausible-sounding root cause is still a guess until it's traced end to end. Build-verified via the
full `:app:assembleDebug` (not just `:app:compileDebugKotlin`) after the removal, matching the
lesson from the Device Protection feature's own XML comment mistake the day before — a
Kotlin-only build doesn't validate manifest/resource changes, and this removal touched enough
surface area to be worth the fuller check again.

**Device Protection given its own wizard step (2026-08-17), Android only.** The Enable/Turn Off
control had only ever existed on the live admin screen, reachable by unlocking Admin from the
kiosk — nothing in setup ever prompted for it, so in practice it went unused (this is also root of
why the user never saw the Device Admin consent dialog during the wizard: nothing pointed there).
New `WizardStep.DEVICE_PROTECTION`, inserted right after Admin PIN — "you just secured admin
access with a PIN, now secure the device itself" reads as one continuous idea, and it's the
natural place given the step is otherwise about device-level security. New
`DeviceProtectionStep.kt` explains the actual gap in plain language before asking for anything
(the admin PIN alone doesn't stop someone from just leaving the app and reaching Settings
directly), shows live status, and reuses the same `KioskDeviceAdminReceiver`/`isAdminActive()`/
resume-triggered-recheck pattern as the existing `AdminScreen.kt` card — that card is unchanged
and still there for enabling/disabling later, the wizard step doesn't replace it.

**Deliberately still skippable, not a blocking gate** — granting Device Admin is a real system
permission with its own consent dialog; forcing it would be worse than clearly recommending it and
moving on if declined, same philosophy already established for the non-blocking Screen Pinning /
device-lock-screen advisories on the Display Mode step. The Next button's label reflects this
plainly rather than pretending it's neutral: "Next →" once enabled, "Skip for now →" while it
isn't — visible, honest friction instead of a silent bypass. Build-verified via
`:app:assembleDebug`. No relay or iOS changes — iOS has no Device Administrator equivalent to
build a matching step around.

**Screen Pinning never re-established itself after being exited (2026-08-17), Android only.**
User confirmed Device Protection works exactly as intended (screen locks immediately on exit,
requiring the device's own PIN), then asked the natural follow-up: once pinning is exited, is there
any way back into a pinned state short of tearing down the whole session? There wasn't — the
pinning `LaunchedEffect` only reacts to `isSetupComplete`/`kioskMode` *changing*, and neither
changes just from returning to the app (via the unpin gesture and back through Device Protection's
lock screen, or any other path), so pinning silently stayed off indefinitely once lost. User's own
proposed fix — re-pin when closing the kiosk's Admin panel via "Done" — was exactly right and is
now wired in (`KioskView.kt`'s `onAdminClosed` callback, invoked alongside the existing
`showAdminScreen = false`). Added a second, more general fix alongside it: `MainActivity.kt`'s
`onResume()` now also reasserts pinning on every return to the foreground, covering paths the
Admin-Done trigger can't reach — most importantly, coming back through Device Protection's own
lock screen, which is a real Activity pause/resume cycle. Both routes share one new
`reassertLockTaskPinning()` helper (guarded by the existing `updateLockTaskPinning()`'s
already-pinned no-op check, so calling it redundantly from both paths is harmless). Build-verified
via `:app:assembleDebug`. No relay or iOS changes.

**Device Protection's ~1s unpin-to-lock window is accepted as the practical ceiling (confirmed**
**2026-08-17, Android), and iOS has no equivalent capability to build at all — checked, not**
**assumed, same day.** User tested live: after unpinning, other apps/Settings are briefly reachable
(roughly a second) before the screen goes dark and asks for the device PIN. Root cause isn't a gap
in the app's logic — it's Android's own unpin-gesture animation plus `lockNow()`'s render time,
both outside the app's control. The only way to close it further would be firing from `onPause()`
instead of `onStop()`, which triggers earlier but also fires for transient interruptions (a
permission dialog, the notification shade, even Device Protection's own consent dialog) — would
falsely lock the device during ordinary use, including possibly while the operator is *trying* to
grant Device Protection in the first place. Confirmed correct to leave on `onStop()`.

**iOS**: re-checked whether an equivalent "lock the device when focus leaves the app" is possible
at all — it is not, and for a structurally different reason than Android's timing gap. Android's
`lockNow()` exists because Google exposes "force lock" as one of a small set of permitted Device
Administrator actions to any app. Apple has no public API of any kind for a third-party app to lock
the device screen — the only path is the MDM `DeviceLock` remote command, which requires Supervised
enrollment, the same ceiling item 14 already documents for Guided Access. Guided Access (existing,
manually-enabled-only, already detected and warned-about in `KioskView.swift`) remains the closest
iOS analog — arguably a stronger mitigation in one sense, since once active it blocks leaving the
app at all rather than locking a moment after. No code change; confirmed via direct source read
(`KioskView.swift:26-33`, the existing "no public API" comment) rather than re-litigating from
memory.

**Guided Access given its own wizard step (2026-08-17), iOS only — the mirror-image of Android's**
**Device Protection step, for the platform that has no programmatic equivalent at all.** Once the
prior research confirmed Apple exposes zero API for a third-party app to lock the device or
start/stop Guided Access (see the entry above this one), the user's own reaction was that Guided
Access is "EXACTLY what we need" and asked for it to get the same wizard-step treatment Android's
Device Protection just got, right after the payment-choices screen. New `SetupStep.guidedAccess`
case, inserted between `.approvalMode` (the "enable one or both payment methods" screen — the
actual "payment choices" screen the user meant, confirmed by the step's own on-screen copy) and
`.pricing`; `SetupView.swift`'s `previousStep`/`bottomNavBar` switches rewired accordingly, and the
old `Step 6/7` `// MARK:` comments renumbered to `7/8` to keep the sequence honest. New
`guidedAccessStep` view explains the gap in plain language (admin PIN protects the app's settings,
not the device itself), then gives the exact three manual steps (Settings → Accessibility →
Guided Access → on; set a passcode or Face/Touch ID; triple-click the side/Home button once the
kiosk is running, every session) — deliberately advisory-only and skippable via the same
"Next"-always-enabled pattern the rest of this wizard already uses for non-blocking steps, since
there's nothing to gate on: `UIAccessibility.isGuidedAccessEnabled` only reflects an active
session, not the Settings-level toggle, so it would read false at this point in setup regardless of
whether the operator actually did anything. No live status shown here for that reason — the
existing `KioskView.swift` warning caption (unaffected, unchanged) remains the only place this app
can ever detect and react to Guided Access state, once the kiosk is actually running. Build-verified
via `xcodebuild ... build` (clean). No relay or Android changes — Android has no Guided Access
equivalent to mirror this into.

**"Both off = free" explanation made always-visible on every Payments surface (2026-08-17), all**
**three repos — two-step design, first attempt was the wrong shape.** The "Both off — all requests
auto-accepted for free" line already existed everywhere (kiosk-native `AdminScreen.kt`/
`AdminView.swift`, `static/admin.html`, `static/bartender.html`) but was purely reactive —
conditional on the toggles already both being off, so an operator only ever saw it *after* leaving
both off, never as a heads-up beforehand. First reported as "I don't see this text anywhere" (kiosk
screens), traced to this exact conditional gating (confirmed by asking whether both toggles were
off — they were), then the user toggled them off live, saw it appear, and said: "this should be on
all the time!"

First fix attempt added a *second*, separate persistent caption above the toggles (reusing the
wizard's `ApprovalModeStep` intro wording) while leaving the original reactive line as-is below the
toggles — modeled on the wizard's own two-tier pattern (persistent rule statement + reactive
confirmation). This shipped, built clean on both platforms, but the user reported it missing on
"the wizard final screens on both kiosks... which is also the admin kiosk UI" — several rounds of
diagnosis (confirming rebuild status, confirming toggle state) before the user clarified what they
actually meant: the new caption *was* there, correctly, above the currency rows — but they wanted
the **existing orange warning below the toggles** to be the one made permanent, not a second new
line added elsewhere. Lesson: "add an explanation" was underspecified on which of two visually
distinct spots was meant, and the first-attempt design (mirroring the wizard's two-line pattern)
was a reasonable guess but not what was asked for — should have clarified placement before
building, given the ask referenced an existing specific element ("there is an explanation below").

Second, corrected fix: removed the newly-added top-of-card caption entirely on all four surfaces,
and instead removed the conditional gating from the *original* line, making it unconditionally
visible in its original position and styling (orange/yellow, below the toggles) — reworded per the
user's explicit correction from an em-dash to a colon: "Both off: all requests auto-accepted for
free" (`static/bartender.html`'s equivalent: "Both off: requests are free and auto-accepted."). On
`static/admin.html`/`static/bartender.html` this meant removing the JS that was toggling the
`show`/`display:none` state (`updatePaymentUI()`/`updatePaymentToggleUI()`) and marking the element
visible by default in markup instead. Both platforms build-verified
(`:app:compileDebugKotlin`, `xcodebuild ... build`).

**Setup wizard Back/Next now pinned to the bottom on every step, iOS only (2026-08-17).** User:
"some screens feature a Back Next button that is fixed on the bottom of the screen, and content
above is scrollable — yet, some screens feature buttons on the very bottom of the page, that I have
to scroll to." Root cause: `SetupView.swift` already had a single shared `bottomNavBar`, pinned
outside the scrollable per-step content — but three steps (`nameStep`, `pinStep`, `pricingStep`)
instead embedded that same `bottomNavBar` as the *last Section inside their own Form*, so on those
three specifically it scrolled away with the rest of the content instead of staying pinned, exactly
the inconsistency the user hit repeatedly on restart. Fixed by removing those three embedded
Sections and dropping their steps from the exclusion list that suppressed the shared pinned bar —
every step but `.uploading` (which has no nav buttons at all) now uses the one shared, always-pinned
`bottomNavBar`, no per-step duplication. Build-verified (`xcodebuild ... build`). No relay or
Android changes — Android's equivalent wizard screens were never reported as having this
inconsistency and weren't audited as part of this fix.

**Android setup wizard had the identical Back/Next scroll bug — worse, universally not just on**
**some steps (2026-08-17), Android only.** Follow-up audit after the iOS fix above, at the user's
request ("check Android's wizard for the same issue"). Every reachable Android wizard step
(`NameEntryStep`, `AdminPinStep`, `DeviceProtectionStep`, `ApprovalModeStep`, `PricingStep`,
`NetworkModeStep`, `LocalFolderStep`, `SpotifyDeviceStep`, `SpotifyPlaylistStep` — 9 of 11 files
under `ui/setup/`) wrapped its entire content *and* its Back/Next Row in one single
`Modifier.verticalScroll(...)` Column, so the nav buttons scrolled away with the rest of the form
on every single step — a strictly worse version of the iOS bug, which only affected 3 of iOS's 8
steps. `LocalFolderStep` and `SpotifyPlaylistStep` were the worst offenders in practice, since both
can show a long scrollable list (folder browser / Spotify playlists) pushing Next far off-screen.
`SpotifyPlaylistStep` had a doc comment that said the quiet part out loud: "Buttons scroll with the
list, appearing just below the last item."

Fixed with the same shape as iOS: split each step's single scrolling `Column` into an outer
`Column(Modifier.fillMaxSize())` containing an inner `Column(Modifier.weight(1f).verticalScroll(...))`
for content and a nav `Row` as a sibling after it, outside the scroll. `SpotifyPlaylistStep`
needed a different fix shape since its Loaded state used a `LazyColumn` with Back/Next appended as
the list's own last `item` (duplicated a second time for the Loading/Error states, which already
rendered nav correctly outside content) — consolidated to one shared nav `Row` after the `when`
block for all three states, computing `enabled` from the current state instead of hardcoding it per
branch. Two files with a `verticalScroll` reference were found to be **dead code** during this audit
(`SetupSummaryStep.kt`, `FolderPickerDialog.kt` — confirmed via grep, zero call sites for either
composable anywhere in the app) and deliberately left untouched — not reachable, not worth fixing.
`DisplayModeStep.kt` (the wizard's first step) has no persistent nav row at all by design (each
option card advances immediately on tap) and needed no change. Build-verified via both
`:app:compileDebugKotlin` and the fuller `:app:assembleDebug`. No relay or iOS changes — this pass
was Android-only, mirroring a fix iOS already had.

**Bartender PIN field's keyboard couldn't be dismissed on the iOS live Admin screen (2026-08-17),**
**iOS only.** `AdminView.swift`'s "New bartender PIN" `SecureField` uses `.keyboardType(.numberPad)`
— iOS's numeric keypad has no Return/Done key of its own by design, so with no other dismiss
mechanism wired up, the keyboard stayed on screen indefinitely once focused, with no way to get rid
of it. Fixed by adding a `@FocusState private var bartenderPinFocused: Bool`, binding it to the
field via `.focused($bartenderPinFocused)`, and adding a `ToolbarItemGroup(placement: .keyboard)`
with a "Done" button to the Form's existing `.toolbar` block that clears it — the same idiom
`SetupView.swift`'s currency field already established elsewhere in this app for exactly this
class of no-Return-key field. Also clears focus automatically from `saveBartenderPin()` itself, so
tapping Save (not just the keyboard's Done) drops the keyboard too. Audited the rest of
`adminPanel`'s `Form` for the same pattern (grepped for `SecureField`/`TextField`/`keyboardType`
within it) — this was the only field affected, so no broader sweep was needed. The "should show
dots as I type" part of the original bug report needed no fix — `SecureField` already masks input
with dots natively; only the missing dismiss mechanism was a real bug. Build-verified
(`xcodebuild ... build`). No relay or Android changes — Android's equivalent bartender PIN field
uses a different (non-SwiftUI) IME that isn't subject to this iOS-specific numberPad quirk.

**Android Spotify Playlist step's nav row was missing the system nav-bar inset, follow-up to the**
**pinned-nav-bar fix above (2026-08-17).** User: buttons on that step "lean into the nav bar below
it," unlike every other wizard step. Root cause: `SpotifyPlaylistStep.kt`'s nav `Row` never had
`.windowInsetsPadding(WindowInsets.navigationBars)` — every other step's nav row already had it
(`NameEntryStep`, `AdminPinStep`, `DeviceProtectionStep`, `ApprovalModeStep`, `PricingStep`,
`NetworkModeStep`, `LocalFolderStep`, `SpotifyDeviceStep`), this one file was the one omission, and
it predated the same-day pinning fix — consolidating the three previous nav render sites in that
file carried the gap forward rather than introducing it. Fixed by adding the same inset modifier,
matching every sibling step exactly. Build-verified (`:app:compileDebugKotlin`). No relay or iOS
changes.

**Bartender Access PIN control simplified on both kiosk-native Admin screens (2026-08-17), iOS +**
**Android.** User: "way too much content for this one setting" — the old design permanently showed
a two-branch on/off status paragraph, an always-visible text field, an always-visible (but
disabled-until-4-digits) Save button, and — only when a PIN was already set — a separate "Turn Off
Bartender Access" button that opened its own inline confirm row. Redesigned to a single control:

- **A set PIN displays as a masked, tap-to-edit placeholder** (`•` repeated
  `bartenderPinDisplayLength` times, default 4) instead of a persistent status sentence — tapping
  it clears into an editable field, exactly the "click on the field would get rid of the ****"
  behavior asked for. No PIN set → the field is simply empty and already editable, no tap needed.
- **Save is not a permanent fixture** — it only renders once there's an actual pending change:
  `hasChange = isEditing && (entry.isEmpty ? currentlyOn : entry.length >= 4)`. Typing 1–3 digits
  (not yet actionable) shows nothing; clearing an existing PIN back to empty *is* treated as a real
  pending change ("no digits = no bartender access", the user's own framing) and surfaces Save
  labeled "Save (turns off bartender access)" rather than the plain "Save" a new/changed PIN gets.
  Tapping it in the empty case reuses the existing destructive confirm dialog (unchanged) rather
  than disabling immediately — still a two-step action for something that immediately kicks any
  paired bartenders.
- **The separate always-visible "Turn Off Bartender Access" button is gone** — folded into the
  same field+Save flow above, one control instead of two.
- **Footer text collapsed to one line**, reusing wording close to the user's own suggested copy:
  "Enable bartender access by setting a PIN, or leave it empty to disable."

`bartenderPinDisplayLength` is session-local only — a stored value is a SHA-256 hash, which carries
no length, so a fresh screen load with an existing PIN falls back to a generic 4-dot placeholder;
only immediately after a same-session Save does the mask reflect the actual digit count typed.
iOS: new `@State private var isEditingBartenderPin`/`bartenderPinDisplayLength`, wired through the
existing `@FocusState bartenderPinFocused` from the keyboard-dismiss fix above. Android: same two
new `remember { mutableStateOf(...) }` locals inside the `AdminCard`. Both platforms build-verified
(`xcodebuild ... build`, `:app:compileDebugKotlin`). No relay changes — purely local UI state, no
wire-contract involvement. LAN `admin.html` (both platforms) and render `static/admin.html` have
the **same** overloaded pattern (status text + always-visible field/Save + separate always-visible
Turn Off button, confirmed by reading `static/admin.html` directly) but were deliberately **not**
touched — user scoped this explicitly to "both platforms," meaning iOS/Android native, not a
request to sweep every surface. Worth revisiting there later for the same simplification, not done
as part of this pass.

**"List on JukeBar map" switch style unified with the Payments switches (2026-08-17), Android**
**only.** User noticed `NameEntryStep.kt`'s Discovery toggle looked different from Stripe/Bartender
Pay on the same platform — checked CLAUDE.md and git history first, found no documented reason for
the divergence, just an unreconciled one-off: black thumb + solid Coral track, vs. every Payments
switch (`AdminScreen.kt`'s Stripe/Bartender/Accepting-requests, `ApprovalModeStep.kt`'s wizard
toggle) using Coral thumb + translucent (40%) Coral track. Unified to the latter. Build-verified
(`:app:compileDebugKotlin`). Android only — not extended to iOS: while checking whether iOS had the
same problem, found `AdminView.swift`'s Payments toggles explicitly set `.tint(.orange)` while
`SetupView.swift`'s "List on JukeBar map" `Toggle` has no explicit tint at all, inheriting the
app-wide accent (`ContentView.swift`'s root `.tint(...)`, a peach/Coral color) instead — a similar
*shape* of inconsistency to the one just fixed on Android, but not identical and not yet confirmed
visually distinguishable on-device. Flagged to the user, not fixed — this task was scoped to
Android only ("on Android" in the original question), and fixing an unrequested iOS issue wasn't
part of what was asked.

**Admin screen header split into two non-scrolling rows so a long bar name can't force truncation**
**(2026-08-17), both platforms — this is the wizard's SUMMARY step too, same composable.** User:
"do not truncate to force onto a single row." Both platforms previously crammed logo + "JukeBar" +
bar name + "Admin" label + Done button into one single-line row — Android via a plain `Row` with no
wrap capability (long names would overflow past the Done button), iOS via a toolbar `.principal`
item with `.lineLimit(1)` (long names literally truncated with an ellipsis, since a nav-bar toolbar
item can't grow taller). Fixed identically on both: row 1 is logo + "JukeBar" + bar name (Android:
`Modifier.weight(1f, fill = false)` on the name `Text` so it wraps within available width instead
of overflowing; iOS: no `lineLimit` at all, so `Text` wraps naturally), row 2 is "Admin" + Done,
`SpaceBetween`. **iOS needed a bigger structural change than Android**: a toolbar `.principal` item
is fixed-height and can't reasonably hold two rows, so the header was pulled out of the toolbar
entirely into a plain `VStack` above the `Form`, with `.toolbar(.hidden, for: .navigationBar)` on
the whole `adminPanel` and the Done button now a plain `Button` in the custom header instead of a
`ToolbarItem(placement: .confirmationAction)`. The keyboard-dismiss `ToolbarItemGroup(placement:
.keyboard)` from the bartender-PIN fix earlier this session is unaffected — keyboard accessory
toolbars attach to the responder chain, not the navigation bar, so hiding the nav bar doesn't
touch it. Android's change was smaller — same `Column`-based header as before, just split into two
rows instead of one `Row`. Both platforms build-verified (`xcodebuild ... build`,
`:app:compileDebugKotlin`). No relay changes.

**Two small iOS-only polish fixes (2026-08-17), both requested together.**

1. **Admin header logo enlarged to match the customer/kiosk page.** `AdminView.swift`'s header
   logo (added earlier this session as part of the two-row header fix) was `size: 22` — small next
   to `KioskView.swift`'s customer-facing `topBar()`, whose `logoSize` is dynamic but caps at
   `isIPad ? 104 : 80`. Added the same `@Environment(\.horizontalSizeClass)`/`isIPad` pattern
   `KioskView.swift` already uses, and matched those capped values exactly rather than replicating
   `topBar()`'s full dynamic-height formula (Admin's header is a fixed compact bar, not a
   variable-height container, so there's no equivalent height to derive a dynamic size from).
   Deliberately logo-only per the request — the adjacent "JukeBar"/bar name text sizes were left
   untouched, not scaled up to match, since only the logo size was asked for.
2. **Guided Access warning caption shortened.** `KioskView.swift`'s `topBar()` warning (shown when
   `kioskDisplayMode != .remoteOnly` and Guided Access isn't active) read "⚠︎ For kiosk security,
   enable Guided Access (Settings → Accessibility), then triple-click the side button" — user:
   "the warning should simply be 'Enable Guided Access!' - the rest is not on the screen [i.e. not
   visible/needed]." Shortened to "⚠︎ Enable Guided Access!", `lineLimit` dropped from 2 to 1 since
   it now always fits on one line. `topBar()` is a single shared function called from all 4 kiosk
   layout variants (portrait/landscape × two contexts), so this was one edit, not four. The fuller
   explanation (Settings path, triple-click gesture) still lives in the setup wizard's dedicated
   Guided Access step from earlier this session — this caption was always meant as an in-the-
   moment nudge, not the primary place to learn the mechanic.

Both build-verified (`xcodebuild ... build`). No relay or Android changes — both fixes were scoped
to iOS specifically by the user, and Android has no equivalent runtime warning caption (Screen
Pinning's advisory lives only in the setup wizard, not on the live kiosk screen).

**Render `bartender.html` now collects a name before the PIN, closing a real multi-bartender gap**
**(2026-08-17), relay only.** Found while confirming what the user had tested: LAN `bartender.html`
(both platforms) has always asked "Your name" before pairing, feeding `BartenderRecord`/
`LocalBartender`'s `name` field — but render's `bartender.html` only ever sent `{pin_hash, role}`
to `bar_authenticate()`, even though the relay backend already reads and stores `body.get("name")`
(`main.py`'s `bar_authenticate()`, falling back to the literal string `"Bartender"`) and the
Bartender Sessions tab is built to display that name per-session. Since the frontend never
collected one, every internet-authenticated bartender showed up identically as "Bartender" —
user, on realizing this: "without taking names we will have a clusterfuck.. How would I know which
session to kill if there is a hacker bartender?" Fixed by adding the same "Your name" field to
`static/bartender.html`'s PIN screen (styled as a lighter-weight `.name-field`, distinct from the
heavily-styled numeric `.pin-field`), sent as `name` in the `/authenticate` POST body — **no
backend change needed at all**, since `bar_authenticate()` already accepted and stored this field;
the gap was purely that render's own frontend never asked. Optional, same "Bartender" fallback the
backend already had if left blank, matching LAN's permissiveness exactly. Not build-verified via a
compiler (`static/*.html` is plain markup/JS, no build step) — reviewed directly instead.

**Correction: only kiosk-native admin screens actually render a bartender QR image — render and**
**LAN `admin.html` never have, confirmed 2026-08-17 by direct grep, not assumption.** I'd told the
user QR codes appear on 3 places (kiosk-native, LAN admin.html, render admin.html); they pushed
back that it's kiosk-native only. Checked directly rather than re-asserting from memory:
`AdminView.swift` has `QRImageView` (×4), `AdminScreen.kt` has `generateQrBitmap`/zxing's
`QRCodeWriter` (×5) — both genuinely render a QR bitmap for the Bartender/Admin URL. `static/
admin.html` has zero matches for any QR-generation pattern; `WebApps/admin.html`'s 3 "canvas"
matches turned out to be an unrelated iOS-Safari video-keepalive hack, not QR. Both render and LAN
`admin.html` only ever show status text ("bartender QR code and bartender page are active") — no
image, and **no visible link either** — there is currently no way to get the actual bartender URL
from render or LAN admin.html at all, only by physically going to the kiosk's own screen. Not fixed
— flagged to the user as a real gap worth deciding on, not silently patched. Also corrected a
test-plan annotation from the immediately-preceding session turn that had repeated this same wrong
"QR appeared on render" claim (`docs/full_system_test_plan.md`, the "Admin sets a bartender PIN
from each of the 5 admin surfaces" checkbox) — the underlying PIN/pairing mechanics the user
actually tested (status flipped to "on," login via the bartender.html URL succeeded) are still
correctly recorded as confirmed; only the "QR appeared" wording was wrong and has been struck.

**Bartender QR image added to render and LAN admin.html's Sessions tab, closing the gap from the**
**correction above (2026-08-17), all three repos.** User: "let remote admin surfaces carry the
bartender QR code so they can show it to bartenders without having to mess with the kiosk... Do
it!" Deliberately reused each platform's already-proven QR generator rather than writing a new
JS QR encoder from scratch (correctness risk for a hand-rolled implementation — Reed-Solomon/mask
selection is easy to get subtly wrong) or loading a third-party JS QR library from a CDN (LAN pages
must work with zero internet dependency by design):
- **Relay** (`main.py`): new `GET /api/bar/{id}/bartender_qr.png`, admin-token-gated like the
  report endpoints. Uses the `qrcode` Python library (new dependency, `qrcode[pil]` added to
  `requirements.txt`) server-side — round-trip verified before shipping (encoded a URL, decoded
  the resulting PNG back with OpenCV's `QRCodeDetector` in a throwaway venv, confirmed it matched
  exactly) rather than trusting an unfamiliar library blind.
- **iOS LAN** (`LocalServer.swift`): new `GET /api/admin/bartender_qr.png`, same admin-token gate.
  Reuses `QRCodeView.swift`'s existing CoreImage `CIFilter.qrCodeGenerator()` logic — extracted
  the generation code into a shared top-level `makeQRImage()` function so the SwiftUI view and the
  new PNG-serving endpoint call the exact same, already-working code path, not a second
  implementation.
- **Android LAN** (`LocalServer.kt`): new `GET /api/admin/bartender_qr.png`, same gate. Reuses
  `AdminScreen.kt`'s existing `generateQrBitmap()` (zxing) directly via import — same reasoning,
  zero new QR logic.
- **Placement, all three**: initially added under the Bartender Access card (where the PIN is
  set), then the user redirected mid-implementation — "the QR codes should go under the Sessions
  tab above the already connected sessions" — moved to a new card at the top of the Sessions
  tab/pane, shown/hidden by the same `bartenderAccessEnabled` state already driving the existing
  status text, with the `<img src>` cache-busted (`&t=Date.now()`) on every show so toggling
  access off-then-on always fetches fresh rather than risking a stale browser-cached image.

**Bartender Sessions list re-sorted to chronological (earliest-first), same pass — closes a**
**latent iOS-only ordering bug found while implementing.** User: "sessions should be listed in
chronological order of sign in, earliest first, latest last (possible duplicates, hackers[...])" —
the earliest sign-in under a given name is presumed legitimate; a later duplicate (re-sign-in or
an impostor) should sort to the bottom where it stands out, not jump to the top. Relay's
`bartender_sessions()` was doing the opposite (`sorted(..., reverse=True)`, latest-first) — flipped
to ascending. **Android was already correct without any change**: `LocalRequestManager.
listBartenderSessions()` returns a `CopyOnWriteArrayList` in append order with no sort applied at
all, so pairing order (= chronological) was already what shipped. **iOS had a real, previously
undiscovered bug**: `LocalServer.swift`'s `/api/bartender/sessions` read `storage.loadBartenders()`,
which lists a directory (`FileManager.contentsOfDirectory`) — filesystem directory listings have
no guaranteed chronological order at all, unlike Android's in-memory list. Added an explicit
`.sorted { $0.pairedAt < $1.pairedAt }` — this had been silently unordered (whatever order the
filesystem happened to return) since the Sessions tab shipped 2026-08-02, never caught before now
because nobody had paired enough bartenders in one session to notice. `_bartender_lockouts`'
"Waiting to Retry" sort (`locked_until`, still descending) was deliberately left untouched — that's
a different list sorted for a different reason (soonest-to-retry visibility), not "sign-in order,"
and the user's request was specific to sessions.

All three platforms build/import-verified (`xcodebuild ... build`, `:app:compileDebugKotlin`,
direct Python import with the new `qrcode` dependency installed).

**Bartender's own name shown on their own bartender.html screen; "Updated" timestamp relocated out**
**of the header (2026-08-17), all three surfaces.** User's round of live testing on render (names
propagate to admin, multiple bartenders can log in, Kill works) surfaced two real gaps: "the
bartender's name is NOT displayed on their own screen - it should - right after [bar name] -
[bartender name]; use diff color for bartender name; the text Updated [datetime] next to bar and
bartender name should go onto the scrollable area top... make sure you do these changes also to the
lan-based bartender/admin pages."

- **Render `bartender.html`**: `.header-role` (an existing but `display: none`'d div right below
  the bar name) was repurposed to show the bartender's own name in the peach accent color
  (`var(--accent)`) instead of staying hidden — set from `verifyPin()`'s already-known `name`
  variable at login (no server round-trip needed, the client already sent it), and persisted
  alongside the cached auth token in `sessionStorage` (`jb_name_{id}_{session}`) so it survives the
  cached-token reconnect path on page reload, not just a fresh login. The `.refresh-badge`
  ("Updated [time]") moved from the sticky `.header` into `#requests-pane` as its first child —
  previously pinned next to the bar name permanently, now scrolls away with the rest of the content
  like everywhere else in this app's design language.
- **iOS/Android LAN `bartender.html`**: structurally different from render's (no persistent
  sticky-header timestamp to move at all — `#last-refresh` was *already* inside the scrollable
  `.refresh-row`/`#reqs-pane`, confirmed by reading the code before assuming a fix was needed, so
  the "Updated" part of this request needed zero changes on either LAN page). The name-display part
  did need fixing: `#header-sub` existed but was actively cleared to empty on iOS
  (`subEl.textContent = ''`) and only ever showed the bar name (not the bartender's own name) on
  Android. Both platforms' `/api/bartender/pair` and `/api/bartender/status` responses gained a new
  `"name"` field (previously the server already stored the paired bartender's name but never
  returned it to that same bartender's own client) — iOS's `updateHeaderTitle()` now sets
  `#header-sub` to `– {name}` instead of clearing it; Android's appends `– {name}` after the
  existing bar-name text it was already showing there. Both reuse `header p`'s pre-existing peach
  color (`#fbbe84`) — already visually distinct from the white/rainbow title, so no new styling
  needed to satisfy "use diff color."

All three build/compile-verified (`xcodebuild ... build`, `:app:compileDebugKotlin`; render is
static HTML/JS, reviewed directly). No relay Python changes — `main.py`'s `bar_authenticate()`
already accepted and stored `name` from the earlier same-day fix, this pass only touched what the
client displays with it.

**iOS: a real "no auto-restore" gap silently rotated the session on every cold app launch,**
**invalidating every bartender token and the customer QR without anyone choosing End Session**
**(fixed 2026-08-18), iOS only.** User: "the bartender session may expire early... I do not
remember closing the kiosk app, yet... it said the session is no longer valid" — asked me to
confirm bartender sessions only expire via an explicit new session or an explicit Kill, as
designed. Traced end to end, not assumed: `AppState.swift`'s `init()` had a comment stating outright
"no auto-restore" — `isSetupComplete` defaulted `false` and nothing anywhere else ever set it back
to `true` except `finishSetup()` itself. This means **every cold process launch** — iOS killing the
app in the background under memory pressure, a crash, a device reboot, not just an intentional
force-quit — landed back on the setup wizard from scratch, pre-filled from `savedConfig`. Tapping
through a pre-filled wizard looks harmless, but its Finish button calls
`LocalStorage.startNewSession()`, which mints a brand-new session id and archives/wipes the old
one — silently invalidating every paired bartender's token (`bar.bartender_tokens` gets replaced
wholesale on the relay once it sees a different `session` value) and the customer-facing QR link,
with no "End Session" ever having been chosen. `_validate_session()`'s exact error
("Invalid session") is the literal message the user saw.

**Android never had this bug** — confirmed by reading `MainActivity.kt`'s `restoreSetupState()`,
which already reads `isSetupComplete = setupPrefs.getBoolean("complete", false)` plus the
persisted `session_id` itself from SharedPreferences on every launch. iOS had no equivalent at all.
Fixed by adding the same shape of restore to `AppState.init()`: if a saved `BarConfig` + session
exist on disk, restore `hostConfig` and set `isSetupComplete = true`, letting `KioskView`'s own
`.task` → `startServerIfNeeded()` handle actually starting the server exactly as it already does on
any other launch — deliberately did **not** duplicate that server-starting logic inline, and
deliberately did **not** set `showAdminAfterSetup` (that's a first-time-setup nicety, not wanted on
an ordinary resume).

**A second, less obvious problem surfaced while building this and was caught before shipping, not**
**after**: `resetSetup()` (End Session) intentionally leaves the underlying `BarConfig`/session
files on disk untouched — it only clears in-memory `hostConfig`/`isSetupComplete`, because the
wizard pre-fills from those same files. That means "does a config+session file exist" alone can't
distinguish "genuinely live, resume me" from "End Session was just chosen, wizard hasn't been
re-finished yet" — using presence-of-files as the sole signal would have resumed an *ended* session
if the app were killed in that specific window. Added an explicit persisted flag,
`setup_complete_v1`, set `true` at the end of `finishSetup()` and `false` in `resetSetup()`, checked
*in addition to* the files existing. **Also handled the upgrade case**: an install already live
before this fix won't have the new flag set yet — added a one-time migration (flag absent →
infer completion from the old file-existence heuristic, then backfill the flag) so upgrading
doesn't spuriously bounce an already-live bar to the wizard once on its first post-update launch.

Build-verified (`xcodebuild ... build`). No relay or Android changes — Android was already correct,
confirmed by reading the code rather than assumed innocent by default.

**Reverted the iOS session-survives-app-kill fix above, same day — user's explicit design call,**
**not a bug in the fix itself.** After shipping it, the user gave two pieces of new information
that together fully overturned the premise: (1) "I have seen these errors on iOS, meaning, the
host must have been on Android" — the original report's host was Android, not iOS, so the iOS fix
was never actually the explanation for what they saw; and (2) an explicit, unambiguous design
call: "if the session restarts (either by me or reloading the app, or anything), the session
RIGHTFULLY should end... there is just no way we should try to managing keeping an ongoing session
during this time in our complex system... so kiosk session restart should wipe the sessions and
force a new session." This directly overturns the fix's whole premise (that a restart should be
survivable) — reverted in full: `AppState.swift`'s `init()` is back to the original "no
auto-restore" comment/behavior, `setupCompleteKey` and its three call sites (`init()`, `finishSetup()`,
`resetSetup()`) all removed. Android's already-correct `MainActivity.restoreSetupState()` was never
touched by any of this and remains as-is — **not because it's now considered wrong**, but because
reverting it would be a separate, unrequested behavior change on a platform the user didn't ask
about; this note exists so a future pass doesn't assume Android needs to match iOS's now-reverted
"no restore" behavior for consistency's sake — the two platforms are deliberately left asymmetric
here, matching the user's Android-specific "session restart should force a new session" framing
without touching working Android code.

**The actual likely cause of the original report: Render auto-deploys on every push to jukebarweb's**
**`main` branch, and this session pushed to `main.py` repeatedly while the user was live-testing** —
each deploy restarts the `uvicorn main:app` process, wiping `_bars` (in-memory only, documented
throughout this file and `docs/architecture.html`) entirely, including every `bartender_tokens`
entry, with zero involvement from either host platform. This fully explains "I do not recall any
changes to the host" — there weren't any; the relay was what restarted. Confirmed via `render.yaml`
(a standard Render web service, no explicit auto-deploy override) plus the sheer volume of `main.py`
pushes this same session (bartender QR endpoint, sort-order fix, name field, etc.) landed while
testing was ongoing. **Accepted as expected, by-design behavior, not fixed** — this matches the
user's own just-stated position that session continuity across any kind of restart isn't something
worth engineering resilience for. Practical lesson for future sessions: avoid pushing to jukebarweb's
`main` while the user is actively live-testing a session, since every push is a relay restart.

Both iOS build-verified after the revert (`xcodebuild ... build`). No relay or Android changes.

**Bartender names must be unique among currently-active sessions for a bar (2026-08-18), all three**
**pairing backends.** User tested creating two bartender sessions under the same name ("Ted") on
Android LAN — the system let it through; asked me to check and fix on every platform, "also on lan
bartender pages and kiosk back end." This directly serves the reason names were added in the first
place (so Kill can reliably target the right person) — two active "Ted"s makes that impossible.
Fixed identically in all three independent pairing implementations:
- **Relay** (`main.py`'s `bar_authenticate()`, role == "bartender" only — admin has no such
  ambiguity concern): case-insensitive check against `bar.bartender_tokens.values()` before minting
  a token, `HTTPException(409, ...)`.
- **Android LAN** (`LocalRequestManager.pairBartender()`): case-insensitive check against the
  in-memory `bartenders` list before adding, new `PairResult.Failure.nameTaken` flag surfaced by
  `LocalServer.kt`'s handler as NanoHTTPD's `Response.Status.CONFLICT` (409).
- **iOS LAN** (`LocalServer.swift`'s `/api/bartender/pair`): case-insensitive check against
  `storage.loadBartenders(sessionId:)` before creating a `BartenderRecord`, `.raw(409, "Conflict",
  ...)`.

All three check only *currently-active* sessions, not history — confirmed for each platform that
Kill genuinely removes the record rather than just marking it (relay: `del bar.bartender_tokens[...]`;
Android: `bartenders.removeIf { ... }`; iOS: `storage.deleteBartender()` removes the file), so a
freed-up name becomes available again immediately, not permanently reserved. None of the three
client pages (`static/bartender.html`, both LAN `bartender.html` files) needed JS changes for the
error path on Android/iOS — both already had a generic `if (!r.ok) throw new Error(d.error || ...)`
fallback that picks up the new `{"error": "..."}` body automatically; only render's `verifyPin()`
needed an explicit `409` branch added (its error handling was more branch-per-status than
Android/iOS's generic fallback). All three backends build/import-verified
(`xcodebuild ... build`, `:app:compileDebugKotlin`, direct Python import).

**Bartender name is now required, minimum 2 characters, all three pairing backends + all three**
**bartender.html pages (2026-08-18).** Found in the same testing round as the uniqueness fix
above: render's bartender login "allowed me to log in without giving a name" — every backend still
silently defaulted a blank name to the literal `"Bartender"`, which defeats the point of collecting
one in the first place (the very first person to leave it blank becomes an unidentifiable generic
"Bartender" on the Sessions tab, exactly the ambiguity this whole feature exists to prevent). User's
follow-up refinement: "length should be 2 or greater; not 4" (some client-side PIN-length gating
code was `< 4`, for the *PIN* field — this clarified the *name* minimum is a separate, smaller
threshold, not a copy-paste of the PIN one) — and "all surfaces and platforms."

- **Relay** (`main.py`): `bar_authenticate()`, role == "bartender" only, rejects `len(raw_name) < 2`
  with `HTTPException(400, "Name must be at least 2 characters")` — the old `or "Bartender"`
  fallback is gone entirely, replaced by this hard requirement.
- **Android LAN** (`LocalRequestManager.pairBartender()`): new `PairResult.Failure.nameRequired`
  flag, checked before the uniqueness check (same order as the relay: PIN validity → name length →
  name uniqueness), surfaced by `LocalServer.kt` as `Response.Status.BAD_REQUEST`.
- **iOS LAN** (`LocalServer.swift`'s `/api/bartender/pair`): `guard rawName.count >= 2 else { ... }`
  returning `.raw(400, ...)`, same ordering.
- **All three `bartender.html` pages** gained matching client-side gating — previously render's Pin
  button was already gated on PIN length but not name length at all, and both LAN pages' Pair
  buttons had **no gating whatsoever** (always clickable, even with both fields empty). All three
  now disable their submit button until the name field has ≥2 trimmed characters (render also still
  requires PIN length ≥4, unchanged), and all three surface the new 400 response's `error` message
  on submission as defense-in-depth against a direct API call bypassing the disabled button.

All three build/import-verified (`xcodebuild ... build`, `:app:compileDebugKotlin`, direct Python
import). Ordering note for future reference: PIN check → name-length check → name-uniqueness check,
consistently across all three backends — a wrong PIN never leaks whether a name would also have
been rejected, and a too-short name never leaks whether it's also already taken.

**LAN admin.html's standalone "System" tab merged into "Sessions," both platforms (2026-08-18) —**
**closes a real discoverability gap, not just a naming mismatch.** User: LAN admin had "no Session
tab but have System tab instead (that render does not)" and separately flagged the bartender QR
"is not present on the LAN admin page despite your earlier claims" — checked directly and the QR
*was* already there (added earlier this session, confirmed via `git log` timestamps predating the
report), inside a "Sessions" tab that genuinely did already exist too. The actual bug: LAN
admin.html has always had **5** tabs (Requests/Reports/Actions/**System**/Sessions) while render
has only **4** (no System at all) — the unfamiliar extra "System" tab, sitting directly before
Sessions in the tab order, was different enough from render's layout that the user's own live
testing landed there first and concluded the QR/session content wasn't there at all, since System's
panel (server/session stats, bar config, Stripe status) has nothing to do with bartenders.

User's fix direction, followed exactly: rename/merge System into Sessions rather than keep both —
"push below session content after renaming System tab Session... QR code... on top of Session tab,
then the list of bartender sessions, then the current System tab content underneath." Implemented
on both `assets/admin.html` (Android) and `WebApps/admin.html` (iOS) identically:
- Removed the standalone `System` `<div class="tab">` button and its `#tab-system` panel entirely.
- The System panel's sole content div (`#system-info`) moved to the bottom of `#tab-sessions`,
  below the existing QR card → Active Bartender Sessions → Waiting to Retry stack (which was
  already in the right order — the QR-not-present complaint traced to the wrong tab, not wrong
  content).
- `switchTab()`'s tab array dropped `'system'`; `loadSystem()` (unchanged function, still targets
  `#system-info` by id) now fires alongside `loadBartenderSessions()` whenever the Sessions tab
  opens, instead of only on its own now-removed tab.

Tab count on both LAN pages is now 4 (Requests/Reports/Actions/Sessions), matching render exactly.
Pure static HTML/JS on both platforms — no Kotlin/Swift touched, no build step applicable beyond
reviewing the diff directly (both files' structure double-checked for balanced markup after the
edit). No relay changes.

**LAN bartender.html showed "Your access was ended by the admin" before ever pairing, both**
**platforms (2026-08-18) — a real bug, not a messaging tweak.** User: "on lan bartender login page
I entered correct pin but short name - system responded by: Your access was ended by the admin -
enter the pin again to continue; which is misleading message; it was because of short name
entered." Traced precisely rather than assumed: the short-name rejection itself was working
correctly (client-side `doPair()` already has `if (name.length < 2) return;`, confirmed by direct
re-read) — the misleading message came from somewhere else entirely, running in the background
regardless of what the user was doing. Both platforms' `bartender.html` have `setInterval
(loadRequests, 15000)` registered **unconditionally at page-load time**, not gated to only start
once actually paired (unlike its sibling `loadPaymentState`'s interval, which correctly only starts
inside `showMain()`). `loadRequests()` itself sends `token=${bartenderId || ''}` with no guard — on
a freshly-loaded, never-paired page `bartenderId` is empty, the server correctly 401s an empty
token, and `bartenderKicked()`/`sessionKicked()` fires its "ended by the admin" message — a message
that only makes sense for a *previously valid* session that got revoked, firing here for a session
that never existed at all. The user's short-name PIN entry was real but incidental — this interval
was going to fire this exact wrong message on *any* freshly-loaded, not-yet-paired LAN bartender
page within 15 seconds, regardless of what was being typed.

Fixed by adding `if (!bartenderId) return;` as the first line of `loadRequests()` on both
`assets/bartender.html` (Android) and `WebApps/bartender.html` (iOS) — the two legitimate call
sites (`doPair()`'s success branch, `checkStatus()`'s approved branch via `showMain()`) both already
set `bartenderId` before calling it, so this only suppresses the spurious unconditional
interval-driven calls before pairing, no regression to the real flow. Render's equivalent
(`S.pollTimer`) was already correctly scoped inside `startMain()`, itself only reachable after a
successful login — confirmed via direct re-read, no fix needed there. Pure static HTML/JS on both
platforms, no build step applicable.

**Turning off bartender access left existing paired sessions alive indefinitely, all three**
**backends — a real bug, not a UI staleness issue (2026-08-18).** User, testing on render: turned
off bartender access while a bartender session was live, saw the tab eventually show a raw
`{"detail":"Not found"}` JSON blob instead of a friendly message ("your session was ended by admin
or system"), and separately noticed the killed session kept showing as "active" on the Sessions
tab. Also asked whether closing a bartender tab could be detected the same way.

Traced precisely: turning off bartender access clears `bartender_pin_hash`, but nothing in
`host_sync()`'s echo-confirm block (or the LAN/kiosk-native equivalents) ever touched
`bartender_tokens`/`bartenders`/`storage.loadBartenders()` — `_require_bartender_token()` and its
LAN/iOS equivalents only check *token presence*, never whether a PIN is currently set, so an
already-issued token kept authenticating indefinitely. This explains both symptoms at once: the
Sessions tab genuinely still had an active record (nothing had ever deleted it), and a live
bartender tab's own polling (`/api/bar/{id}/requests` etc.) kept succeeding rather than ever
401ing — so the only way to see a "kicked" state at all was a hard page reload, which hit
`bartender_page()`'s pre-existing hard-lockout gate (`bar.bartender_pin_hash` empty → real 404,
2026-08 PIN split, mirrors the customer `localOnly` lockout) and got FastAPI's bare default JSON
error body, since that route had never needed a friendly response before — the gate was built for
"this bar has never had bartender access," not "a legitimate bartender's access was just revoked."

Fixed with two independent changes, all three backends:
1. **Session purge.** Whenever the bartender PIN transitions to empty, immediately delete every
   currently-active bartender-role session: relay (`host_sync()`'s echo block filters
   `bar.bartender_tokens` down to non-bartender roles), Android (`LocalRequestManager
   .purgeAllBartenderSessions()`, called from both `LocalServer.handleAdminSettings()` — the LAN
   remote-admin path — and `MainActivity`'s kiosk-native `onSetBartenderPin` callback), iOS
   (`LocalStorage.deleteAllBartenders(sessionId:)`, called from both `LocalServer.swift`'s
   `/api/admin/settings` handler and `AdminView.swift`'s `clearBartenderPin()`). None of these
   need a host round-trip — this is the same "just delete it now" shape as the existing
   Kill-session action, not something that waits for host confirmation. Internet-mode Android/iOS
   have no local bartender-session store at all (those bartenders pair against the relay
   directly), so only the relay-side fix applies there — confirmed structurally, not assumed.
2. **Friendly 404.** `bartender_page()` (relay), `/bartender` (both LAN `LocalServer`s) now
   return a small styled HTML page ("Bartender access unavailable... Please check with bar
   staff.") instead of a bare JSON/empty 404 body when the PIN is off — still a real 404 status
   (the hard-lockout intent from the PIN-split design is unchanged, no page/feature is exposed),
   just no longer looking like a crash. Deliberately generic wording — doesn't distinguish "never
   configured" from "just turned off," so it reveals nothing more than the plain 404 already did.

**Tab-close detection: confirmed not solvable, not attempted.** No `beforeunload`/`sendBeacon`
kill-call exists on any of the three `bartender.html` pages, and none was added — a browser tab
close is not reliably detectable server-side (network drop, backgrounding, and an actual close all
look identical from the server's perspective; `beforeunload` handlers are unreliable across mobile
browsers specifically). This matches the already-established, explicitly-confirmed design decision
elsewhere in this file ("Bartender pairing has no automatic expiration — confirmed intentional") —
a paired bartender's session is meant to stay valid until an explicit Kill or the bar's own
End Session, not lapse from inactivity or a closed tab. The one thing that *is* now reliably
detectable end-to-end, per this fix, is the admin explicitly turning bartender access off.

**LAN admin.html's Actions/Sessions tabs never live-refreshed — a polling gap, not a propagation**
**bug (2026-08-18), Android + iOS LAN only, render unaffected.** User: enabled bartender access
from the kiosk-native Admin screen (not the LAN admin page) while on WiFi/hotspot transport — the
already-open LAN admin.html kept showing bartender access as off on the Actions tab, and no QR
appeared on the Sessions tab either. Guessed it might be a violation of the "host state broadcasts
itself out" architecture principle — it wasn't; traced the actual data path first rather than
assuming: kiosk-native's `onSetBartenderPin`/`clearBartenderPin` correctly call
`propagateBarDetails()`/`pushPaymentSettings()`, which synchronously update the LAN `LocalServer`'s
own `barDetails` in-process (Android: `localServer.barDetails = details`; iOS: same shape via
`reloadConfig()`). `/api/catalog` (`catalogJson()`) reads that live property fresh on every call —
so the *data* was never stale, confirmed by reading the code, not assumed correct.

The actual bug: both LAN `admin.html`'s `loadActions()` (the only thing that calls
`updateLanBartenderPinUI()`/`updateBartenderPinUI()`, which drives both the Actions tab's toggle
display *and* the Sessions tab's QR-card visibility) was only ever invoked on page load or on an
explicit `switchTab('actions')` click — never on `switchTab('sessions')`, and never on any
recurring timer. Requests and NowPlaying already have their own 5s/3s poll loops; Actions/Sessions
never got one, so any host-side change made while the admin was sitting on either tab (or had
already passed through it once) simply never surfaced until they manually left and came back.
Fixed identically on both platforms: the existing gated `pollTimer` interval (already conditional
on `activeTab === 'requests'` for `loadRequests()`) gained a second condition,
`if (activeTab === 'actions' || activeTab === 'sessions') loadActions();` — reuses the existing 5s
timer rather than adding a new one, and only fetches when one of the two relevant tabs is actually
visible, matching the existing gating idiom instead of polling unconditionally in the background.

**Render's `static/admin.html` already had no equivalent gap, confirmed by reading the code, not**
**assumed safe by default**: its `poll()` runs unconditionally every 5s regardless of `activeTab`
(no gating at all, simpler than LAN's per-tab structure) and its response already includes
`bartender_access_enabled`; `updatePaymentUI()` (called every poll) already ends by calling
`updateBartenderPinUI()`. No render change needed.

**Android: a real startup race could silently drop a kiosk-native settings change made right**
**after Launch Kiosk, Android only (2026-08-18).** User: set the bartender PIN from the kiosk-native
Admin screen right after starting the app — the kiosk's own screen correctly showed the bartender
QR (proof `barDetails.bartenderPinHash` was set), but the LAN admin page kept saying no bartender
access, and scanning the kiosk's own QR led to the just-added "Bartender access unavailable" page.
Traced to a genuine race in `MainActivity.startLocalServer(details: BarDetails)`: it took `details`
as a one-time parameter snapshot, baked it into the newly-constructed `LocalServer` at
`server.barDetails = details`, then ran `localRequestManager.reset(sessionId)` and
`server.startLanServer()` before finally doing `localServer = server`. Android always re-shows the
setup wizard on restart (pre-filled) and only flips `isSetupComplete = true` — making the kiosk
view and its Admin overlay reachable — from a separate, synchronous `onLaunchKiosk` tap that does
**not** wait for `startQueue()`'s coroutine (Spotify playlist fetch, then eventually
`startLocalServer()`) to finish. A PIN set via the Admin screen during that window called
`propagateBarDetails()`, whose `localServer?.let { it.barDetails = details }` found `this.localServer`
still pointing at the *previous* server (or null) — not yet reassigned — so the update landed on
the wrong object and was silently lost the moment `localServer = server` then pointed at the new
object's already-stale baked-in snapshot. The kiosk's own UI never showed anything wrong because it
reads `barDetails` directly, never through `LocalServer` at all — only the LAN HTTP routes
(`checkBartenderAllowed()`, `catalogJson()`, etc.) were affected, since those are what actually read
`LocalServer.barDetails`. Fixed by re-syncing from the *live* `barDetails` immediately after
`localServer = server` (`server.barDetails = barDetails ?: details`) — closes the window regardless
of exactly when a change happens during construction, without needing to touch the trigger sites.
**iOS has no equivalent bug** — checked directly, not assumed: iOS's `LocalServer.swift` route
handlers all call `storage.loadConfig()` fresh from disk on every single request (no in-memory
`barDetails` cache at all), so there's no snapshot to go stale in the first place.

**Related claim, not independently confirmed**: same report also described a LAN admin.html browser
tab left open from before a restart appearing to "keep working" against the new kiosk session.
Investigated `LocalRequestManager.reset(sessionId)` (called every `startLocalServer()`, clears
`adminTokens`/`bartenders`/`sessionToken`) — this should already invalidate a stale admin token on
a genuine restart+relaunch. Public, unauthenticated LAN endpoints (`/api/catalog`, `/api/nowplaying`)
legitimately keep working for anyone on the LAN regardless of session freshness, by design (same as
`customer.html`) — a stale tab continuing to *display* data isn't itself a bug. Whether a stale tab
can still perform an actual *authenticated* action (settings/approve/deny) after a genuine restart
wasn't independently reproduced — flagged to the user to retest specifically for that, since the
race-condition fix above may have been the actual cause of what looked like session staleness.

**Follow-up, same day: the actual bug wasn't a race at all — a genuinely missing propagate call**
**on the wizard's Summary screen, Android only.** User pushed back on the race-condition theory
above with a precise counter-repro: they deliberately took their time on the wizard's Summary
screen (no fast action), connected a phone to the LAN admin page via its QR, *then* set the
bartender PIN on the kiosk, and waited — the LAN admin page never picked it up, no matter how long.
That ruled out timing entirely and pointed at something structurally missing instead of a narrow
window. Found it: `AdminScreen` (the same composable) is wired up from **two different places**
with two different callback implementations — the live post-launch overlay's `onSetBartenderPin`/
`onToggleStripe`/etc. (inside `KioskView`'s block in `MainActivity.kt`) each correctly call
`propagateBarDetails()` after updating `barDetails`, but the wizard's Summary step
(`SetupWizardScreen.kt`) routes all of its own `AdminScreen` callbacks through one shared
`onBarDetailsSaved` handler that only did `barDetails = details; savePartialState()` — **never**
`propagateBarDetails()`. So any toggle made on the Summary screen (not just bartender PIN — Stripe/
Bartender/AcceptingRequests too) updated `barDetails` (which is why the kiosk's own QR correctly
showed the new state — it reads `barDetails` directly) but never reached the already-running
`LocalServer` or `RelayService` at all. Not a window to beat, a permanently missing wire — this is
why waiting never helped. Fixed by adding `propagateBarDetails()` to `onBarDetailsSaved` — safe to
call unconditionally even during earlier wizard steps before any server exists yet, since
`propagateBarDetails()` already no-ops safely when `localServer` is still null. iOS confirmed to
have no equivalent split: `AdminView` reads/writes through the same `AppState`/`LocalStorage`
singleton regardless of whether it's shown from the wizard or live, so there was never a second,
diverging callback implementation to begin with — this class of bug is specific to Android's
callback-wiring structure. Lesson: when the same composable/view is instantiated from two call
sites with hand-written callback wiring at each, drift between them is the default risk, not the
exception — worth grepping for every call site of a shared admin/settings component whenever one
of its actions doesn't seem to propagate, not just the one path most recently touched.

**Bartender Sessions list still needed a manual refresh after the Actions/Sessions live-refresh**
**fix, all three admin surfaces (2026-08-18 follow-up).** User, after confirming the missing-
propagate fix above worked (bartender access toggling now correctly hides/reveals the QR and
status on both kiosk-native and LAN admin, and PIN/name-uniqueness/reuse-after-delete all still
work): noticed the Sessions **list** itself (paired bartenders + lockouts) still required tapping
"↻ Refresh" or leaving-and-re-entering the tab, unlike everything else on that tab which now
auto-updates. Root cause: the earlier same-day fix (extending each page's poll timer to call
`loadActions()` while on Actions/Sessions) only refreshes what `loadActions()` itself drives — the
QR-visibility card and Actions-tab toggles — it never touched `loadBartenderSessions()`/`loadSystem()`,
which are separate functions only ever called from `switchTab('sessions')` or the manual button.
Same gap existed on render too (`poll()` already runs unconditionally every 5s and refreshes the
QR/status via `updatePaymentUI()`, but never called `loadBartenderSessions()`) — user asked to check
render directly rather than assuming it was LAN-only, correctly guessing the same class of bug.
Fixed on all three: both LAN admin.html's poll timers now also call `loadBartenderSessions()` +
`loadSystem()` while on the Sessions tab; render's `poll()` now also calls `loadBartenderSessions()`
under the same `S.activeTab === 'sessions'` condition it already tracks. No iOS/Android Kotlin/Swift
changes — purely the three `admin.html` files (`static/`, both `WebApps/`/`assets/`).

**LAN bartender.html: a stale localStorage credential from a previous bartender could poison a**
**second bartender's fresh login attempt, both platforms (2026-08-18).** User: a second bartender
opening the LAN bartender page on a device that had paired a *different* bartender before, saw
"Your access was ended by the admin" despite never submitting the pair form at all — same message
as the earlier `loadRequests()`-before-pairing bug fixed the same day, but a genuinely different
trigger. Root cause: `bartenderId` is seeded from `localStorage.getItem('bt_id')` at page load —
shared across *any* bartender who has ever paired on this device/browser, not scoped per-login-
attempt. `checkStatus()`'s failure branch (`if (!r.ok) { showPair(); return; }`, hit when
`/api/bartender/status` 404s on an id that no longer exists) correctly fell back to the pair
screen, but never cleared `bartenderId`/localStorage — so the module-level variable stayed set to
the stale, invalid id. The earlier same-day fix's guard (`if (!bartenderId) return;` in
`loadRequests()`) only checks *truthiness*, not *validity* — a stale-but-non-empty id sails right
through it, and the still-unconditionally-armed `setInterval(loadRequests, 15000)` fires moments
later with that same bad id, gets a real 401, and `bartenderKicked()` shows its "ended by the
admin" message for a credential that was never actually revoked mid-session — it just never
belonged to this login attempt to begin with. Fixed by clearing `localStorage`/`bartenderId` in
`checkStatus()`'s `!r.ok` branch too, mirroring exactly what `bartenderKicked()` already does —
both `assets/bartender.html` (Android) and `WebApps/bartender.html` (iOS). Render's equivalent
uses `sessionStorage` (not `localStorage`) keyed by `jukebarId`+`session`, which is scoped per-tab
by browser design — a genuinely new tab starts with no cached token at all, so this specific class
of cross-bartender staleness doesn't arise there; not fixed, not needed.

**LAN admin.html had zero session-expiry detection at all, unlike bartender.html — closed**
**2026-08-18, both platforms.** User asked directly: do LAN admin sessions survive an app/session
restart? Answer traced precisely: **no, not server-side** — `LocalRequestManager.reset(sessionId)`
(called every `startLocalServer()`, i.e. every wizard-completion cycle, which always re-runs on
restart since Android always re-shows the wizard) clears `adminTokens` unconditionally. But
**client-side, a left-open admin.html tab had no way to find out** — unlike `bartender.html`
(which has `bartenderKicked()`, wired into its main poll since day one), `admin.html` had *no*
401-detection anywhere across its ~15 `barConfig.token`-bearing fetch calls. A dead token meant
every admin-gated action just silently failed (`if (!res.ok) return;`/`throw` with no visible
message) — a settings toggle wouldn't visibly flip, the Sessions list showed a generic "could not
load," with nothing telling the operator to re-enter the PIN. This is very likely what produced
the earlier same-day "leftover tab kept working" observation — the *public* endpoints (`/api/catalog`,
`/api/nowplaying`) genuinely don't need a token and kept updating, giving the appearance of a live
session, while any actual authenticated action would have been silently broken.

Fixed by adding a shared `adminKicked()` (mirrors `bartenderKicked()` exactly: clears `barConfig`,
calls `showPinScreen()`, shows an explanatory message) wired into the highest-traffic
admin-token-gated call sites on both LAN `admin.html` files: `loadRequests()` (main 5s poll while
on the Requests tab), `loadBartenderSessions()` (Sessions tab, both periodic-poll and manual-
refresh calls — iOS already had a 401 branch here but it only showed inline text, never actually
logged the admin out), `toggleLanPayment()` (Stripe/Bartender/AcceptingRequests toggles), and the
bartender-PIN save/clear functions. Deliberately **not** exhaustively wired into every single
admin.html fetch (report generation, kill-session, clear-lockout) — those are rarer, one-off
actions where a silent failure is far less confusing (the button visibly does nothing, versus a
toggle that looks like it should have flipped) — scoped to the paths that run continuously or are
tapped often, not a full sweep of every endpoint. Render's `static/admin.html` was not touched —
it already handles the analogous case correctly via its 403 "Session expired" `showError()` path.

**A LAN admin session, once authenticated, could survive a genuine app restart — investigated at**
**length, not fully root-caused, but closed via a reliable mitigation (2026-08-18), both platforms.**
User did a careful, controlled test: swiped the Android app fully off (not just IntelliJ's Run
button, ruling that theory out), reopened it, walked through the wizard start to finish (confirmed
`startQueue()` — which mints a fresh `sessionId` and eventually calls
`LocalRequestManager.reset()`, clearing `adminTokens` — always fires here, it's the only path that
reaches the Summary step) — then, **without reloading** an already-open LAN admin browser tab from
before the restart, toggled a setting. It worked, and the change genuinely reached the kiosk. This
means the pre-restart admin token was still being accepted by whatever was actually answering
requests, despite every code path saying a freshly-constructed `LocalRequestManager` (a plain
instance field, no cross-instance sharing) should have started with an empty `adminTokens` list.

Traced as far as static reading of the code allows: `MainActivity.startLocalServer()`'s first line
(`localServer?.stopLanServer()`) is a safe-call against *that instance's own* `localServer`
property — if the previous `LocalServer`/NanoHTTPD/`LanForegroundService` somehow outlived the
Activity restart (no `android:process` override on the service, so it should die with the app
process; default `stopWithTask` behavior should also stop it on task removal — checked the
manifest directly, found nothing that should prevent teardown), the new instance has no reference
to it and can't stop it. Whether that's actually what's happening, or something else about Android
process/task reuse that isn't fully within app-code control, wasn't conclusively pinned down —
would need live Logcat/PID inspection across a real restart to settle, which wasn't available in
this session.

**User's own reframing, correctly separating the two concerns**: "I am starting to think this is
acceptable in most cases... However if there is a bad admin session, then restarting will not cure
and get rid of it." A convenience-preserving stale session on the *same* trusted device is a minor
UX question; a way to reliably kill a *compromised* admin credential is a real security
requirement, and it shouldn't depend on an OS process-lifecycle detail nobody can fully guarantee.
Rather than continue chasing the exact restart mechanism, closed the actual gap this exposed:
**changing the admin PIN never invalidated already-issued admin tokens, on either platform** — the
existing kiosk-native "Forgot PIN" recovery flow (Android `MainActivity`'s `onPinReset`, iOS
`AdminView.swift`'s `showForgotPin` "Set PIN" button) only ever updated the stored hash going
forward; a token minted before the reset kept working indefinitely regardless. That defeats the
entire point of a PIN-reset-as-security-recovery flow — if you suspect someone unwanted has your
PIN, changing it should also cut off any session they may have already opened with it. Added
`purgeAdminTokens()` to both platforms' admin-token stores (Android
`LocalRequestManager.adminTokens.clear()`, iOS `LocalServer.adminTokens.removeAll()`), called from
both Forgot-PIN flows immediately after saving the new hash. This gives a reliable, in-app-code
mechanism for the user's actual concern, independent of whatever restart/process-lifecycle
uncertainty remains unresolved. Both platforms build-verified
(`:app:compileDebugKotlin`, `xcodebuild ... build`).

**Likely actual root cause found for the stale-LAN-admin-session-survives-restart saga: missing**
**`onTaskRemoved()`, Android only (2026-08-18).** User's response to the PIN-reset mitigation
above was exactly right: "Did you force a pin change over restart? ... If the stale tab will
likely keep working, then what exactly did you change??" — correctly rejecting a workaround for
a problem that deserved an actual fix, and then independently arrived at the right underlying
principle: a session restart should mint a fresh session id and everything connected should have
to reconnect, "that should be the right behavior... but when we do intend to close the session,
that should break all connections, no?" — exactly the standard in-memory-session-invalidates-on-
restart pattern this codebase's own `LocalRequestManager.reset()` is already supposed to implement.

That prompted going back to find why `reset()`'s `adminTokens.clear()` wasn't taking effect for
the actual, currently-serving object. Found a real, standard Android pitfall in
`LanForegroundService.kt` (started by `MainActivity.startLocalServer()` purely to keep the LAN
server's process from being frozen by OEM battery managers — it holds no reference to the actual
`LocalServer`/`LocalRequestManager` at all, by design): it never overrode `onTaskRemoved()` — the
specific Android hook that exists precisely because **a foreground service can outlive its task
being swiped away from Recents**, and it used `START_STICKY`, telling the OS to resurrect it on
its own after being killed, for no reason this service actually needs. Without `onTaskRemoved()`,
swiping the app away doesn't guarantee `MainActivity.onDestroy()` (and thus `stopLocalServer()`)
fires promptly, or at all, before the process is genuinely reclaimed — leaving a real possibility
that the *previous* `LocalServer`'s NanoHTTPD listener (bound to port 8080, holding its own,
never-reset `adminTokens`) keeps answering requests independently of whatever a subsequent app
launch starts. This fully explains every observed symptom: a stale, never-reloaded LAN admin tab
kept working because it may genuinely have still been talking to the *old* listener the whole
time, not a fresh one that somehow inherited old credentials.

Fixed: `LanForegroundService.onTaskRemoved()` now invokes a listener (`onTaskRemovedListener`, a
static callback `MainActivity.onCreate()` points at its own `stopLocalServer()`, re-registered on
every fresh instance) and calls `stopSelf()` — the moment the task is swiped, the real server gets
torn down immediately, not whenever/if `onDestroy()` eventually runs. Switched
`START_STICKY` → `START_NOT_STICKY` since nothing should ever restart this service except
`MainActivity` explicitly asking it to. As a second, independent safety net,
`LocalServer.startLanServer()`'s previously-uncaught `start()` call (NanoHTTPD's own bind, which
throws `IOException`) is now wrapped in try/catch with a clear log line — if a port conflict still
somehow occurs despite the fix above, it now fails loudly and safely instead of propagating an
uncaught exception or silently leaving `localServer` pointing at a server that never actually
bound. Build-verified (`:app:compileDebugKotlin`). Not yet independently confirmed against a real
device repro (would need the user to retest the exact swipe-off scenario) — this is the most
concrete, standard-pitfall explanation found via code reading, not a live-verified fix. iOS not
touched (for this specific race) — its process lifecycle has no equivalent foreground-service/
task-removal ambiguity; a force-quit there reliably kills everything.

**Follow-up, same day: iOS had its own, more unconditional version of the admin-token gap.** User
asked directly whether "similar techniques" existed on iOS. Checked rather than assumed parity —
found a real, worse-than-Android gap: `LocalServer.shared` is a true app-process-lifetime
singleton (unlike Android's per-`MainActivity`-instance `LocalRequestManager`), and its
`adminTokens` Set was **never cleared anywhere**, not even by `AppState.resetSetup()` (End
Session) — `LocalServer.shared.stop()` only stops the Swifter listener, never touches
`adminTokens`. Unlike bartender records (disk-persisted, keyed per `sessionId`, so a new session
naturally can't see an old session's bartender list), admin tokens had no session-scoping or
clearing mechanism at all — an admin token minted in one session stayed valid across *any number*
of End Session → new setup cycles, for as long as the app process itself stayed alive. This isn't
a race like Android's, it's unconditional. Fixed by calling the same `purgeAdminTokens()` added
earlier the same day (for the Forgot-PIN fix) from `resetSetup()` too. Build-verified
(`xcodebuild ... build`).

**"Managing requests" — auto-manage mode for `accepting_requests`, implemented 2026-08-28, all 13**
**UI surfaces + relay.** Closes the design placeholder recorded 2026-08-22 (see that day's open
questions, resolved below). Two mutually exclusive modes for controlling request acceptance, on
every Admin surface (kiosk-native both platforms, both LAN `admin.html`, render `static/admin.html`)
grouped in the same "Requests"/"🚫 Requests" card as the pre-existing Accepting-requests toggle,
per explicit user direction not to scatter it into a new section:
- **Manual** (default, unchanged): the existing Start/Stop toggle, admin-controlled.
- **Auto**: two operator-set watermarks, default **10** (`auto_manage_max` — stop accepting once
  outstanding count reaches this) and **5** (`auto_manage_restart` — resume once it drops to this
  or below). Both zero = inert even if Auto is selected (safety valve before an operator fills in
  real numbers). Outstanding = every live request not yet in a terminal state (pending + approved/
  up-next, i.e. not `played`/`denied`/`unfulfilled`) — resolves the 2026-08-22 open question in
  favor of the broader definition (reflects actual backlog, not just the review queue).
- **Mutual exclusivity enforced, not cosmetic**: selecting Auto greys out the manual toggle
  (read-only, mirrors the existing disabled-but-visible idiom already used for Stripe in Local
  Only mode) so a human tap and the host's own watermark evaluation can never race over the same
  `accepting_requests` field. Selecting Manual fades the two number fields instead of hiding them,
  so the operator can still see the configured values.
- **Switching modes (or editing the thresholds) takes effect immediately** — every apply path
  (kiosk-native direct edit, LAN's synchronous `/api/admin/settings`, and a relay-queued
  `desired_settings` change landing via sync) triggers one evaluation pass right away rather than
  waiting for the next periodic tick.

**Wire contract** — three new fields ride the exact same self-healing pattern as the existing
`bartender_enabled`/`stripe_enabled`/`accepting_requests`/`bartender_pin_hash` settings, no new
concept: `BarSession.auto_manage_requests` (bool, default `False`), `auto_manage_max` (int, default
`10`), `auto_manage_restart` (int, default `5`). Sent top-level in `host_register()`'s body (like
`accepting_requests`), nested under `settings` in every `host_sync()` call (host's unconditional
every-5s echo of its own truth — the relay just trusts and stores it, same as the three bools), and
may appear in a sync response's `desired_settings` for the host to apply. `bar_settings()` requires
an **admin** token specifically for all three (like `bartender_pin_hash` — not exposed on
bartender.html, admin-only by UI convention there too). `bartender_requests()`'s response — what
`admin.html` polls — now also echoes the three raw current values so the UI can render current
mode/thresholds; the existing `settings_pending` list (`= list(desired_settings.keys())`) covers
these three automatically, no separate plumbing needed.

**The evaluation itself is entirely host-side, per the governing "host is bible" principle** — the
relay never computes or overrides `accepting_requests`, it only ever echoes whatever the host
already decided, exactly like the manual toggle always worked. Both host platforms implement one
setter (`AppState.setAcceptingRequests()` / `MainActivity.setAcceptingRequests()`) shared between
the manual UI control and the new `evaluateAutoManageRequests()`/`evaluateAutoManage()` watermark
check, so auto-manage never introduces a second parallel path to the same field. Runs regardless of
transport (internet/WiFi/hotspot) since it's driven by a transport-independent hook on each
platform — iOS: the existing 2s `KioskView` ticker (already ran in every mode, previously only used
to push now-playing/mark-played); Android: a new 5s coroutine loop started alongside playback in
`startQueue()` (not gated to the internet-only branch), independent of whether `RelayService` or
`LocalServer` end up running that session.

**Setup wizard**: new step on both platforms, inserted right after the payment/approval-mode step
(iOS: `.autoManage`, between `.approvalMode` and `.guidedAccess`, wizard `MARK: Step N` comments
renumbered 6→9 to stay honest; Android: `WizardStep.AUTO_MANAGE`, between `APPROVAL_MODE` and
`PRICING`, new `ui/setup/AutoManageStep.kt`) — same Manual/Auto + two-field UI as the live Admin
screen, always-valid defaults so Next never blocks, matching the non-blocking-advisory philosophy
already established for Device Protection/Guided Access.

Both platforms build-verified (`xcodebuild ... build`, `:app:compileDebugKotlin` +
`:app:assembleDebug`) and diffs spot-checked directly against the wire contract above — field
names/shapes confirmed identical between the two independent implementations. iOS's own
`DECISIONS.md` was deliberately left untouched — its "Session log" section stopped being maintained
on 2026-07-22 (confirmed via `git log`), with this CLAUDE.md having been the sole cross-repo record
since; Android's got a dated entry anyway (added mid-implementation before that inconsistency was
noticed) — left in place rather than reverted, but the asymmetry is noted here so a future pass
doesn't assume both repos follow the same convention. All three repos committed and pushed the same
day, per the standing cross-repo push policy — verified independently (fresh `xcodebuild`/
`gradlew` rebuilds + direct diff review on both host repos, not just trusted from the two
implementing forks' self-reports) after one fork's completion report described briefly touching
the other platform's repo mid-task; both repos' working trees came out as single, coherent,
non-duplicated changesets, so nothing was actually corrupted.

**"Outstanding" narrowed to approved/up-next only, same day, closing an abuse angle before it**
**shipped to real users.** User's own review of the exact wizard/kiosk copy above ("outstanding
approved requests") surfaced a mismatch: the copy already said "approved," but every
implementation's counting logic included `pending` too. Thinking through why prompted the real
question — a bad actor could otherwise spam pay-to-bartender requests with no intent to pay or
show up, purely to inflate the outstanding count and trip the stop-accepting watermark, freezing
requests for genuine customers. First instinct was IP-based request throttling per source address
to prevent this; user proposed a simpler, architecturally cleaner fix instead: **exclude `pending`**
**from the count entirely** — a still-pending pay-to-bartender request hasn't been reviewed *or*
paid for yet (a bartender's Approve tap **is** the payment confirmation, per the `payment_method`
design elsewhere in this file), so it can't do anything until a human actually approves it, and
the bartender already sees a suspicious burst of pending requests directly and can deny them. Only
`approved`/`approved_jump` (already-vetted or pre-approved, e.g. Stripe-paid) count toward the
watermark now — a flood of no-show pending requests literally cannot trip auto-stop, no IP
tracking needed. Fixed in all 6 places that computed this count: relay `static/admin.html`'s
`S.outstandingCount`, both LAN `admin.html` files' outstanding-count fetch, iOS
`AppState.evaluateAutoManageRequests()` + `AdminView`'s live count caption, Android
`MainActivity.evaluateAutoManage()` — plus every "Outstanding = …" caption across all 13 surfaces
reworded to state the exclusion explicitly, not just silently changed. All three repos
rebuilt/re-verified clean after the change and re-pushed.

**Per-requester outstanding-request throttle, added 2026-08-28, same session — a separate,**
**complementary anti-abuse mechanism, not a replacement for the auto-manage narrowing above.**
Follow-up scenario the user raised: even with auto-manage's watermark now immune to a pending-
request flood, one anonymous, unauthenticated guest could still spam the free/pay-to-bartender
path purely to clutter the admin/bartender Requests screen (no cost to them, no auto-stop
triggered since it's all `pending`). User first asked whether per-IP throttling is viable over
WiFi/Hotspot — confirmed yes: each device gets its own DHCP-assigned local IP in both LAN modes
(same assumption `_bartender_lockouts` already relies on), but internet/relay-mode customers can
share a public IP behind carrier CGNAT/café NAT, so IP alone risks false-positives there — then
proposed combining IP with `customer_id` (the browser-persisted localStorage id every request
already carries, previously used only for admin.html's truncated device-label display). Landed as
a **union of the two signals**, not their intersection: a new request is rejected
(`MAX_OUTSTANDING_REQUESTS_PER_REQUESTER = 2`, i.e. blocked once the requester already has 3+
outstanding) if the count of the requester's own not-yet-played/denied/unfulfilled requests
matching **either** the same source IP **or** the same `customer_id` already exceeds the limit —
matching on just one signal alone doesn't let an abuser reset their count, they'd need to evade
both simultaneously (new IP *and* cleared browser storage). Deliberately the broader outstanding
definition (pending **+** approved/up-next, not the auto-manage narrowing above) — the whole point
here is stopping pending-request spam specifically, unlike auto-manage's counter which exists to
protect the venue's overall pipeline capacity.

Implemented on the three surfaces that actually receive an anonymous request over the network —
**not** kiosk-native (no meaningful "requester IP" for a walk-up guest at the physical device, and
trivially self-limiting since a human bartender/staff is right there) and **not**
create-payment-intent/payment-confirmed (a completed Stripe charge is real money changing hands,
already self-limiting, and blocking post-charge would be customer-hostile):
- **Relay** (`main.py`): new `SongRequest.requester_ip` field (captured via `request.client.host`,
  same idiom `bar_authenticate()`'s `client_ip` already established), new `_requester_outstanding_
  count()` helper, checked in `bar_request()` only — returns `429` with a clear message on
  rejection. Smoke-tested directly against a local server (3 requests from the same customer_id
  succeed, the 4th correctly 429s; a different customer_id sharing the same source IP also
  correctly collides — confirms the union-match works as designed, not just asserted).
- **iOS** (`LocalServer.swift`'s `/api/request`): new `SongRequest.requesterIp` field (`String? =
  nil` — must have an explicit default for Swift's synthesized memberwise init to treat it as
  omittable, easy to get wrong), captured via `req.address` (Swifter, already used elsewhere for
  hotspot/wifi IP-range detection), same union-count check inline in the handler.
- **Android** (`LocalServer.kt`'s `handleSubmitRequest`): new `LocalRequest.requesterIp` field,
  captured via `session.remoteIpAddress` (NanoHTTPD, already used for bartender-pairing IP
  recording), same union-count check. Incidentally found and fixed a real latent gap while wiring
  this up: `jsonError()`'s status-code `when` block had no `429` case (would have silently
  returned `500` instead) — same class of bug as the pre-existing 401 gap documented earlier in
  this file, fixed the same way.
- **All three `customer.html` copies** (`static/`, `WebApps/`, `assets/`) gained a `res.status ===
  429` branch in `submitRequest()`/`reqSubmit()`, surfaced via a plain `alert()` (not the heavier
  full-screen `showError()` state the 403/404 cases use) — deliberately lighter-weight, since this
  isn't a dead-end: the guest's basket selection is still valid, they just need to wait for an
  existing request to resolve, unlike a truly expired/offline session.

All three repos rebuilt clean (`xcodebuild ... build`, `:app:compileDebugKotlin` +
`:app:assembleDebug`) and pushed per the standing cross-repo policy.

**Per-requester throttle refined to count PENDING SONGS only, same day, after user walked through**
**a concrete example.** User's scenario: guest X requests 3 songs, they get approved and queued to
play — X should still be able to request 3 more (since 0 songs are actually awaiting review at
that point); only after that second batch is submitted (bringing the to-be-approved count to 3)
should X be barred, and only until that count drops back below 3. Explicitly: "already approved
(and paid) requests do not count here" — a fundamentally different rule than what shipped a few
hours earlier, which counted `pending + approved/approved_jump` together (mirroring auto-manage's
*original*, pre-narrowing outstanding definition — the two features had drifted back toward the
same bug auto-manage itself was fixed for earlier the same day). Reworked all three
implementations: counts **individual songs** (not request objects — a 3-song bundle is common via
the `price_for_three` feature, and the user's own example is phrased in songs, not requests) in
requests that are `status == "pending"` **and** `payment_method != "stripe"` (a Stripe item can
transiently read raw-status "pending" too, before the host's own echo confirms it — see
`bartender_requests()`'s docstring on relay-side pending/approved display timing — but it was
never headed for bartender review, so it must never count). `MAX_OUTSTANDING_REQUESTS_PER_REQUESTER`
renamed to `MAX_PENDING_SONGS_PER_REQUESTER` (relay), `_requester_outstanding_count()` renamed to
`_requester_pending_song_count()`; iOS/Android equivalents renamed/reworked the same way. The
union-of-IP-and-customer_id identity design from the initial cut is unchanged — only what counts
as "outstanding" changed.

**Caught a real relay-side timing subtlety while re-testing, not a bug — the architecture working**
**as designed.** A first manual smoke test (bartender-approve a bundle via `bar_authenticate()` +
`bartender_approve()`, immediately resubmit) showed the second submission still blocked — traced
to `bartender_approve()`'s own docstring: "Don't mark approved here — host confirms via up_next on
next sync." The relay's raw `bar.requests[rid].status` genuinely stays `"pending"` until a real
connected host's next 5s sync echoes back the confirmed status (same async window
`bartender_requests()`'s display-status override exists to paper over for the *admin's own view*,
which this new count doesn't get to use since it needs the raw stored status, not a display
computation). Re-tested with a simulated `/api/host/sync` call carrying the confirmed status in
between the two submissions — behaved exactly as designed (2nd bundle succeeds, 3rd blocked at
3 pending songs). **iOS and Android don't have this lag at all** — confirmed by reading both
platforms' local bartender-approve handlers directly: `LocalServer.swift`'s `/api/request/approve`
and `LocalRequestManager.kt`'s `approveRequest()` both flip `status` to `.approved`/`APPROVED`
synchronously, in the same call, since LAN mode has no separate host to wait for.

**Auto-manage number fields: select-all-on-focus + visible-as-an-input styling, all 7 places**
**(2026-08-28).** User: "hard to see that the numbers are actually input fields; also hard to
select the number to delete it" — traced the visibility complaint to real low-contrast CSS/colors
(the HTML surfaces' `.am-num-field` used a background essentially the same shade as its own
container card, with a near-invisible border), fixed on all three `admin.html` copies with a
lighter fill + more visible border, plus `onfocus="this.select()"` so a tap highlights the
existing digits (JS's own native behavior, no extra plumbing needed). Android's Compose fields
needed converting from a plain `String` state to `TextFieldValue` + `Modifier.onFocusChanged {
if (it.isFocused) field = field.copy(selection = TextRange(0, field.text.length)) }`, done
identically on both `AdminScreen.kt` and `AutoManageStep.kt`, plus the same lighter-fill/
more-visible-border treatment via `OutlinedTextFieldDefaults.colors()`'s container/border params.
**iOS needed real UIKit bridging** — SwiftUI's native `TextField` has no select-all-on-focus
capability at all (tapping in only places a cursor); new `SelectAllTextField.swift` wraps a plain
`UITextField` (`UIViewRepresentable`, first new Swift file added this session — confirmed the
project uses Xcode's synchronized-file-groups feature so it needed no manual `.pbxproj` edit,
picked up automatically by a rebuild) with `textFieldDidBeginEditing` calling `selectAll(nil)`,
matching env `isEnabled` for the Requests card's disabled-in-Manual-mode state, and its own
`inputAccessoryView` Done button — a bridged `UITextField` isn't tracked by SwiftUI's
`.focused()`/`.toolbar(.keyboard)` mechanism the way a native field is, and `.numberPad` has no
Return key, so the existing shared `autoManageFieldFocused` `@FocusState` (no longer needed once
these two fields stopped being native `TextField`s) was removed, along with a direct
`UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder)...)` call replacing
its one remaining use (dismissing the keyboard programmatically after `saveAutoManageThresholds()`
completes). Used on `AdminView.swift`'s two live fields and `SetupView.swift`'s wizard-step
equivalents — 4 call sites, one shared component. All three repos rebuilt clean.

**Mode selector redesigned as a real either/or knob, controls scoped to only the active mode, all**
**7 places (2026-08-28).** User: the button-pair (Manually/Automatically, both always visible)
"is more like seeing options" than conveying an either/or setting, and wanted "a knob that they
either turn toward Manually or toward Automatically" — plus, once a mode is picked, only the
controls for *that* mode should render at all, not the other mode's controls faded/disabled
underneath. Replaced the two-button row with each surface's own existing single-switch component
(reused, not reinvented) on every surface: render/LAN `admin.html`'s `.toggle-track`/`.lan-toggle`
(already used for the Stripe/Bartender/Accepting-requests toggles elsewhere on the same card),
iOS's `Toggle` (`AdminView.swift` + `SetupView.swift`'s wizard step), Android's `Switch`
(`AdminScreen.kt` + `AutoManageStep.kt`) — the switch's own label text flips between "Manually"/
"Automatically" as it's dragged. Below it, `if (autoManage) { auto-only controls } else {
Accepting-requests toggle + its "Start/Stop on the Admin screens" note }` — the inactive mode's
block doesn't render in the DOM/tree at all on any surface, not just `display:none`/`.disabled`.
The wizard step (`AutoManageStep.kt`/`SetupView.swift`'s `autoManageStep`) already conditionally
showed only the relevant controls before this pass (it never had an Accepting-requests toggle to
begin with) — only needed the same knob-visual swap for consistency with the other 5 surfaces,
no structural change there. Dead `.mode-switch`/`.mode-btn` CSS removed from all three
`admin.html` copies. All three repos rebuilt clean.

**Knob redesigned again, same day: a plain on/off switch still implied "off" meant "disabled,"**
**even after the button-pair fix above.** User: "when it is on Manually, the knob infers that I
should turn it on TO BE manually" — a real, distinct critique from the earlier one: a segmented
button-pair reads as "here are your options" (fixed by the previous redesign), but a boolean
switch/toggle carries its *own* baked-in semantic of "on = enabled, off = disabled" regardless of
what label sits next to it, which doesn't fit two equally-valid named positions where neither is
inherently the "off" one. Proposed fix, followed exactly: show both labels ("Manually" /
"Automatically") above a single wide, fat slide control, with the control itself conveying
"wherever you turn it, will be the setting" rather than "off vs on." Replaced the native
`Toggle`/`Switch` on every surface with a custom two-position slide knob: a wide track (`height:
34px` HTML, matching on both platforms) whose thumb fills exactly half the track and sits on
whichever side (left/right) is currently active — position, not color-as-enabled, carries the
meaning. New shared components, one per platform, used at all 4 native/wizard call sites:
`JukeBar/ModeKnob.swift` (SwiftUI) and `ui/ModeKnob.kt` (Compose, `Modifier.fillMaxWidth(0.5f)` +
`Alignment.CenterStart`/`CenterEnd`). HTML surfaces reuse the identical `.am-knob-track`/
`.am-knob-thumb`/`.am-knob-labels` CSS pattern (absolutely-positioned thumb, `transform:
translateX(100%)` when "on") on all three `admin.html` copies — dead `.mode-row` CSS removed
where it became unused. All three repos rebuilt clean.

**iOS bug, found and fixed same day: the thumb was always full-width solid orange, no movement**
**at all.** User caught it live on-device. Root cause: `ModeKnob.swift`'s first cut used a plain
`HStack(spacing: 0) { if isAutomatic { Spacer() }; RoundedRectangle()...; if !isAutomatic {
Spacer() } }` to try to get a "half-width" thumb — but a bare `Shape` (like `RoundedRectangle`)
has no intrinsic size and expands to fill all available space in a stack, exactly like `Color`
does; the `Spacer()` trick doesn't actually constrain it to half, so the rectangle just filled the
entire track every time regardless of state — solid orange, no visible left/right position ever.
Fixed by switching to an explicit `GeometryReader`-computed width and `.offset(x:)` (`thumbWidth =
(geo.size.width - inset*2) / 2`, offset left or right depending on `isAutomatic`) — deterministic,
not dependent on stack-layout flex-sizing ambiguity. Android's `Modifier.fillMaxWidth(0.5f)` and
the HTML surfaces' static `calc(50% - 3px)` were never affected — Compose's fraction-based
`fillMaxWidth` and plain CSS `width` are unambiguous in a way SwiftUI's bare-`Shape`-in-`HStack`
isn't, so this was an iOS-only fix. Lesson: a Shape's default sizing behavior in a flex container
is a known SwiftUI gotcha — always give it an explicit `.frame(width:)` or size it via
`GeometryReader`, never rely on sibling `Spacer()`s to imply a fraction.

**Render `static/admin.html`: all settings controls made optimistic, mode knob got its missing**
**"···updating" feedback (2026-08-28), render only.** User: the new mode knob had no pending-state
indicator at all — clicking it gave no visible sign anything was happening, so they kept
re-clicking while waiting on the relay's next host-sync cycle (up to 5s). Investigating surfaced
a broader, pre-existing gap the knob had just inherited: every settings control on this page
(`togglePayment()` for Stripe/Bartender/Accepting, `setAutoManageMode()`, `saveAutoManage()`'s
number fields) locked into `···updating`/disabled state on click, but **froze showing the OLD
value** the whole time — `S.stripeEnabled`/etc. were never touched until the next `poll()`
received the host's real echo, so the UI looked like nothing had registered for several seconds
even for successful changes. User's proposed fix, followed exactly: flip to the *desired* value
immediately, then lock with `···updating`, then unlock (staying at that value) once confirmed.
Fixed by setting the optimistic value (`S.stripeEnabled = newVal`, etc.) before marking the field
pending, in all four functions — `poll()`'s unconditional resync already overwrites it with the
host's authoritative value every 5s regardless, so a successful change is invisible (no flicker)
and a failed POST reverts the saved-off previous value in the `catch` branch. `saveAutoManage()`
needed the same fix for a subtler reason: `updateAutoManageUI()` re-syncs the number inputs from
`S.autoManageMax`/`Restart` whenever they're not focused, which they no longer are the instant
Save is clicked — without the optimistic set, the just-typed digits would visibly snap back to
the old numbers the moment `···updating` appeared. New `#am-knob-updating` element (reuses the
`.pay-row.pending .pay-label::after` idea, but as its own element since the knob has no single
`.pay-label` to attach a `::after` to) shows/hides with `modePending`, mirroring the pay-row
toggles' existing pattern. **Scoped to render only** — checked both LAN `admin.html` copies first:
`setAutoManageMode()` there already sets the optimistic value before its `fetch()` (was already
correct), and `toggleLanPayment()`'s wait-for-response-before-flipping behavior is much less
visible in practice since LAN applies synchronously with no multi-second host-sync cycle to wait
through — the specific "hitting it like crazy" problem this fixes is a render/relay-latency issue,
not present the same way on LAN.

**Follow-up bug, same day: the optimistic values from the fix above still flipped back-then-**
**forward during "···updating."** User: "Pay to bartender" (and others) visibly jumped back to the
old value, then forward to the new one, instead of moving once and staying put. Root cause:
`poll()` runs every 5s and unconditionally overwrote `S.stripeEnabled`/etc. with the relay's raw
stored value on every tick — but `bar.field` on the relay only updates from the *host's own sync
echo*, never from the admin's POST directly (per this file's `desired_settings` design), so it
kept reporting the OLD value for as long as confirmation was still pending. That stomped the
just-set optimistic value on the very next poll tick; the real confirmation then arrived a tick or
two later and flipped it forward again — two visible transitions instead of one. Fixed by gating
each field's overwrite on the server's own freshly-fetched `settings_pending` list: skip applying
`d.stripe_enabled` etc. entirely while the server still calls that field pending, leaving the
optimistic value untouched; apply it only once, on the first poll where the server agrees it's
confirmed (at which point it's a no-op — the values already match, so nothing visibly moves).
Verified directly against a live local relay, not just reasoned about: toggled a setting, polled
`/requests` twice before simulating a host sync (raw value + `settings_pending` both stayed
unchanged across both polls, exactly the condition the fix depends on), then simulated the host's
sync confirming it.


---

### 2026-09-30 — CLAUDE.md split: historical decision narrative moved here, condensed summary left behind

**User's request:** CLAUDE.md had grown to ~207k chars, over Claude Code's 150k-char instruction-file
limit. Asked what to do about it — summarize, or move things to a different file.

**What was done:** Recommended and (on confirmation) executed a split rather than a lossy trim.
Moved the full verbatim text of two sections out of CLAUDE.md into this file (see "Archived from
CLAUDE.md (2026-09-30)" above): the long-form narrative behind the host-is-source-of-truth /
settings-propagation architecture, and the entire dated "Key decisions" changelog (2026-07-22
through 2026-08-28). CLAUDE.md now carries only a condensed, current-state summary of the same
material (organized by topic — transport/Stripe, requests/payments, bartender security, kiosk
lock-down, reports, misc) with explicit pointers back to this archive for full context. Nothing
was deleted, only relocated — the archived text is byte-for-byte what CLAUDE.md used to contain.
CLAUDE.md dropped from ~207k to ~22k chars. `## UI surface matrix` and `## Planned next` were left
untouched (already compact, high-value, not narrative). Committed but not pushed (doc-only change
to jukebarweb, per the standing push policy — a push here would restart the live relay for no
benefit).

**Lesson for future sessions:** CLAUDE.md had been growing at roughly this rate (~150k chars in
~6 weeks) because every dated fix/feature got a full narrative entry appended directly to it. Going
forward, prefer appending detailed narrative to this file (DECISIONS.md) and keeping CLAUDE.md
entries to a short, current-state summary from the start, rather than writing the long version into
CLAUDE.md and splitting it out later.

---

### 2026-10-11 — Found and fixed: LAN customer page's Up Next badge was always empty — both platforms, no relay involvement

**User's report, from live testing**: iOS host and Android-over-LAN both had a customer submit 3
songs paid by credit card. On the Android LAN customer view, the 3 songs never appeared in Up
Next; "on the iOS host they are visible" (the iOS kiosk's own on-screen display). My first-pass
diagnosis was wrong — I assumed Stripe/CC payment was relay-only (based on this file's own "the
relay is simply the only thing Stripe can talk to" framing, which turns out to describe only
render's situation, not a system-wide truth) and spent a round chasing a transport-mismatch
explanation. User corrected this directly: both `LocalServer.swift` and `LocalServer.kt` have
their own fully independent Stripe integration (`handleCreatePaymentIntent`/`handlePaymentConfirmed`,
calling `api.stripe.com` directly with the stored secret key) — Stripe payment over LAN, with no
relay involved at all, has existed since early in both platforms' history. **Lesson: a sentence in
this file describing one surface's architecture is not evidence about every surface — verify
against the actual code for the surface actually being asked about, not a related one.**

**Real root cause, found by reading the actual display pipeline rather than re-guessing**: both
platforms' `customer.html` (`WebApps/customer.html` on iOS, `assets/customer.html` on Android)
poll `GET /api/requests` with no token at all to build the Up Next badge/overlay. That endpoint
requires an admin or bartender token on both platforms — Android's gained
`isValidActionToken(...)` on **2026-08-02** (commit `11b04414`, a broad auth-hardening pass;
confirmed via `git log -p` that the handler was ungated before that commit and `fetchUpNext()`
never sent a token either before or after). iOS's equivalent gate is in its current code too
(`isValidAdminToken || isValidBartenderToken`); iOS's git history for this file is one squashed
"initial push" commit so the exact date it broke there can't be dated the same way, but the
current code is broken identically. Every poll has 401'd silently (`if (!res.ok) return`) — Up
Next has shown nothing on either platform's LAN customer page, **for every payment method**, not
just Stripe — the user's test happened to use CC-paid songs, that's not what triggered it. "On the
iOS host they are visible" was almost certainly the iOS kiosk's own native on-screen Up Next strip
(`KioskView.swift`, reads `AppState`/`PlaybackCoordinator` in-process, never touches this HTTP
endpoint) — a completely separate, unaffected code path from iOS's own LAN `customer.html`.

**Fix, both platforms, mirrors the relay's own existing pattern**: the relay's public
`/api/bar/{id}/display` (`main.py`'s `bar_display()`) already solves exactly this — embeds a
filtered, minimal `requests` array (approved/`approved_jump` only; `song_ids`/`requester_name`/
`approved_at`/`created_at`/`paid` — deliberately **not** `price`/`payment_method`/`customer_id`,
the same fields the admin/bartender-only list exposes) directly into the public now-playing poll,
no token needed. Both LAN hosts' `/api/nowplaying` handler now does the same:
`handleNowPlaying()` (Android) and the `/api/nowplaying` closure (iOS, via `storage.loadRequests
(sessionId:)`) each gained a `requests` field with that same minimal shape. Both `customer.html`
files dropped their separate `fetchUpNext()`/10s-interval entirely — `processUpNext(d)` now runs
inline from inside `fetchNowPlaying()`'s existing success handler (already polled every 5s), one
fewer request, no separate token-less call left to 401.

**Not a relay bug — `main.py`'s `bar_display()` already had this right from the start**,
confirmed by reading it directly; no jukebarweb code change needed. This entry exists purely to
record the cross-repo diagnosis and point at the two real fixes, per the standing decisions-log
policy.

Both host repos build-verified (`xcodebuild ... build` for iOS/simulator, `:app:compileDebugKotlin`
for Android) and committed + pushed immediately (real code, not docs) — `JukeBar@684da3f`,
`spotonjukebar@0f4b08c`. This jukebarweb entry is doc-only; held per the standing push policy.

**Test-plan note**: `docs/full_system_test_plan.md`'s scenario A3 ("Stripe payment on Render
customer reaches the kiosk queue...") only exercises the **render** customer path end to end — it
never had an LAN-transport equivalent checking the LAN customer page's own Up Next badge, which is
exactly the gap that let this regression sit unnoticed since 2026-08-02. Worth adding a LAN-specific
Up Next regression check (request approved/paid by any method → appears in the LAN customer page's
badge within one poll, not just on the host's own kiosk screen) the next time A-series scenarios
are revisited — not added in this pass since the immediate ask was diagnosis + fix, not test-plan
authoring.


---

## 2026-10-11 — Auto-manage watermarks count songs in Up Next, not requests

**User report** (iOS host, LAN): "even though I have the auto request set to stop at 5 and resume
at 2, I am free to request more, up to 7 songs already". Not a malfunction — the evaluator on both
hosts counted approved **requests**, and a request holds up to 3 songs, so 7 songs was ~3 requests,
under the limit. User's decision when asked: "let's switch to how many songs are in the Up Next;
guest can overshoot if they request multiple, but that only ever results in max + 2 songs."

**Change (all three repos):**
- iOS `AppState.evaluateAutoManageRequests()` now compares `MusicService.shared.upNextSongIds.count`;
  Android `MainActivity.evaluateAutoManage()` compares the new `PlaybackCoordinator.upNextSongs.size`
  (one shared definition, replacing three copies of the same queue filter in `KioskView.kt`/
  `RelayService.kt`). Both are the live queue, so a played song of a still-approved multi-song
  request stops counting as soon as it starts. Pending requests are still excluded (not in Up Next).
- "Currently N" on every admin surface now shows the host's own number instead of recounting
  approved requests client-side: new `up_next_count` in the relay sync payload (stored on
  `BarSession`, returned by `/api/bar/{id}/requests`; falls back to `len(up_next)` for older host
  builds) and in both LAN hosts' `GET /api/requests`. It can't be derived from `up_next` on the
  relay because Android caps that list at 4 rows. iOS caches the count under `nowPlayingLock`
  (refreshed by the kiosk's 2s ticker) since the queue arrays are main-thread state. Android's
  kiosk Admin screen gained the "Currently N" readout it previously lacked.
- Captions reworded on all admin surfaces and both setup wizards to say songs in Up Next and to
  state the up-to-2-song overshoot.

**Known, unchanged timing:** the evaluator runs on a tick (iOS 2s, Android 5s) and internet
customers see the result one 5s sync later, so requests landing inside that window can add to the
overshoot; a bartender approving a backlog of pending requests can also exceed max. Not addressed.

Build-verified (`xcodebuild` simulator build, `:app:compileDebugKotlin`), relay smoke-tested with
`TestClient`. Not yet exercised on real devices.

## 2026-10-11 — CARTO map tiles need an API key (`CARTO_API_KEY`)

User: the /discover map "now complains about lack of API key" and they obtained one. Confirmed by
fetching tiles directly: keyless requests return a ~2 KB placeholder tile, keyed requests return
real tiles — including for the existing `light_all` style and `@2x`, so the map style is unchanged.
`discover()` now injects the `CARTO_API_KEY` env var into `discover.html` (placeholder
`__CARTO_API_KEY__`); declared in `render.yaml` with `sync: false`. The key is visible to every
browser in the tile URLs, so this is hygiene/rotation, not secrecy; the key as issued is not
referrer-restricted (worked with an arbitrary Referer).

**Device test results, 2026-10-11 (same day):** user confirmed the song-count limit on both hosts.
iOS host: LAN (Android client) + render — requests close at the limit, Request button disappears
on clients and on the host's own kiosk, reappears when the count allows, and the Up Next counter
drops per song rather than per request. Android host: Local + Remote mode with hotspot and render
clients — "the feature all works". Test plan A10 Part 1 / section 16 steps ticked accordingly
(`docs/full_system_test_plan.md`, per-platform notes inline). The iOS LAN customer Up Next fix
(`JukeBar@684da3f`) was also confirmed working on device the same day; a LAN regression step for it
was added under A3.


---

## 2026-10-11 — Android: previous session's requests reappeared on render after a session reset

**User report** (Android host): internet session → reset → hotspot session → reset → internet
again, "and to my surprise, the request on render were still around for me to see on my page...
If I stop a session on the kiosk, the session on render should also die."

**Diagnosis — the relay session did die; the host re-sent the old requests.** `restartSession()`/
`resetSetup()` call `relayService.stop()`, which unregisters and the relay deletes the
`BarSession`; a new session id always gets a fresh `BarSession`. But Android's
`LocalRequestManager.reset()` was only ever called from `startLocalServer()` (wifi/hotspot), so an
**internet** session started with whatever the previous session left in memory. Pending/approved
requests survive the session-end report by design, so the new session's first `host_sync()`
`requests` echo upserted them into the new relay session. In the reported sequence the leftovers
were most likely the *hotspot* session's (the hotspot start had already cleared the first internet
session's). The same gap carried over bartender sessions and admin tokens host-side.

**Fix** (`spotonjukebar@MainActivity.startQueue()`): `localRequestManager.reset(sessionId)` now runs
right where the new session id is generated, on every transport. `startQueue()` is also what Admin's
"Refresh catalog" calls — that already minted a new session id, rebuilt the queue and (on LAN)
reset the store, so internet now simply matches LAN there. iOS is not affected: its request files
live in a per-session directory keyed by session id. No relay change.

Compile-verified only; not yet re-tested on device.


---

## 2026-10-11 — End Session destroys all session state immediately (both hosts)

**User:** "when I end session on the kiosk (or on the admin client UI), do we destroy EVERYTHING
that belonged to that session (request queues, up next queues, etc)? Since the server can start up
with an entirely new configuration and mode after resetting the session, I am thinking this would
be in order." Audit answer: effectively yes, but lazily — Android cleared its request store at the
*next* session's start (and, before the same-day fix above, only for LAN sessions); iOS left the
old session directory on disk until the next `startNewSession()`; the relay's `BarSession` is
deleted on unregister, but that call was sent once with no retry. The only prior note in the area
is the report design's "pending+approved get a snapshot, never deleted", written for mid-session
"Generate report" — nothing ever said session data should outlive End Session. User: "yes, go ahead
and fix that on all platforms and modes".

**Change:**
- iOS: `LocalStorage.endCurrentSession()` (archive report → remove session directory → clear
  `currentSessionId`), called from `AppState.resetSetup()`. `BarConfig` lives outside the session
  directory, so wizard pre-fill is unaffected.
- Android: `MainActivity.clearSessionState()` after `stopLocalServer()` (which writes the report) in
  both `restartSession()` and `resetSetup()` — `LocalRequestManager.reset("")` +
  `PlaybackCoordinator.clearRequestedSongs()`.
- Both: relay unregister retried up to 4 times, 3s apart.
- Relay: no change needed.

**Related Android defect found while tracing a throttle report** (user, Android host + render
client: after 3 pending songs got a 4th blocked — correct — "after all songs have been played and
non-requested songs started playing, I still was blocked from entering new requests"). The relay,
Android-LAN and iOS-LAN throttle code all read correctly for that sequence (only `pending`,
non-Stripe songs count), so the block's cause is **not yet identified** — open questions put to the
user: which message was shown (the "already have requests waiting" pop-up vs. the Request button
gone), and whether any request was still listed under Requests on an admin page. What was found
and fixed along the way: `PlaybackCoordinator.requestedSongIds` was never pruned after a song
played, so at each queue-exhaustion reshuffle every song ever requested was treated as still owed —
front of the queue, shown in Up Next, and (since the same-day switch to song counting) counted
toward the auto-manage limit, which can close requests with nothing genuinely waiting. Fixed with
`forgetRequested()` in `advance()`. Also still unverified: whether the relay sees every internet
guest as the same source IP behind Render's proxy (`request.client.host`, no X-Forwarded-For
handling), which would make the throttle's IP half shared across all internet guests of a bar.

Both apps compile-verified only.

**Resolved same day — not a bug.** User: "that was my fault; there was still a pending non-approved
request from me for the admin, and that is why I could not request anymore.. once I approved that,
I could request again." The throttle behaved as designed (Android host, render client). The
`requestedSongIds` pruning fix above stands on its own as a real defect; the shared-source-IP
question on render remains unverified.

**Device test results, 2026-10-11:** per-requester throttle confirmed by the user on both hosts and
both connection types — Android host (hotspot + render clients) and iOS host (WiFi + render
clients). Test plan A10 Part 2's blocked-4th-submission step ticked. Not yet run: a second device on
a different connection through render (the shared-source-IP question).


---

## 2026-10-11 — Known issue, deliberately NOT fixed: Up Next lags per request on LAN/admin pages

**User observation** (iOS host, WiFi): kiosk Up Next went 4 → 3 after a skip while the WiFi
**customer** page stayed at 4; the next skip took both to 2. Also confirmed: pending requests never
affect the Up Next count on either host.

**Cause (read from code, not reproduced):** the kiosk reads the live queue per song; the LAN
customer badge (`/api/nowplaying`'s `requests`) and the admin/bartender Up Next lists (all six
pages, LAN + render) are rebuilt from approved *requests*, and a multi-song request only flips to
played when its LAST song starts. So an earlier song of a multi-song request keeps being listed
until the whole request finishes, then the page catches up at once. The customer page's
now-playing filter should have hidden the playing song (showing 3, not 4) — that it didn't
suggests the artist/title match between `/api/nowplaying` and the catalog missed for that song;
not investigated. Display-only: the auto-manage limit uses the host's live song count.

**Decision:** user — "I am hesitant to let you fix anything, as now, things seem to be working
right." No code change. Proposed fix if revisited: serve only the still-waiting songs per request
on every page (and lift Android's 4-row cap on the relay `up_next`).

**Partly reversed the same day — LAN customer badge fixed.** User, on being told the page rebuilds
Up Next from approved requests: "I do not believe so; what it SHOULD do is to listen to the host
messages arriving about how many songs are left, and what those are", then "go ahead and fix it".
Both LAN hosts' `/api/nowplaying` now emit one entry per song from the live queue (iOS: the
`_upNextSongIds` cache the kiosk ticker refreshes; Android: `coordinator.upNextSongs`), each
carrying its request's requester/paid/approved_at. No `customer.html` change. The admin/bartender
Up Next lists (six pages) are still per request — unchanged, still a known issue. Compile-verified
only.

**Device test results, 2026-10-12:** user confirmed the per-song LAN customer Up Next fix on both
hosts (iOS and Android, customer page over LAN), reported the bartender page tested as well, and
confirmed the map tiles work with `CARTO_API_KEY` set on Render (live page verified serving the
key after the redeploy).

---

## 2026-11-26 — Android: "Temporarily Unavailable" ↔ "App is pinned" loop on Spotify outage recovery (diagnosed, not fixed)

**User report** (Android host, Internet transport, Local + Remote mode, playing, bartender paired):
"was looking for the end session button on the remote admin page over render but I did not find
it ... when I got back to the host machine, it says Temporarily Unavailable, Staff - I entered the
pin; got to the public screen, got a warning about App is Pinned, and the screen got back to
Temporarily Unavailable; this happened several times in a loop. Finally it started playing."

**End Session on render:** not a regression — removed on purpose 2026-08-01 (`9aa44fb`, "remove
remote Stop/End Session capability entirely"): End Session is kiosk-native admin only, on both
platforms. Render/LAN admin keep Pause.

**Loop cause (read from code, no device logs):** "Temporarily Unavailable" is
`SpotifyOutageScreen` (two consecutive Spotify failures). The Staff PIN calls
`PlaybackCoordinator.reconnectSpotify()`, which wakes Spotify by `startActivity()`-ing the Spotify
app. In Local + Remote mode the kiosk is Screen Pinned (`startLockTask()`), and Android refuses to
start another app from a pinned task — that refusal is the "App is pinned" message. Spotify is
never woken, the retried `play()` fails, and since `reconnectSpotify()` deliberately keeps
`consecutiveSpotifyFailures` at 2, that one failure re-trips the outage at once. It broke out only
when a retry happened to reach Spotify on its own. Remote Only mode (no pinning) wouldn't loop.
What tripped the outage while the user was away is unknown (no logs).

**Open — fix not yet chosen.** Launching Spotify while pinned needs an un-pin around the nudge,
and that collides with Device Protection (`onStop()` → `lockNow()` locks the device the moment
Spotify takes the foreground), so it needs a suppression window too; alternatively wake Spotify
without bringing its UI forward.

**Fixed same day (Android only, compile-verified).** User: "if we could output something onto the
locked screen, like an error message, like 'try restarting spotify in the background' or similar,
depending on what caused the locking screen, that would be great.. If we can somehow try to wake
it, that is also good; but Spotify error; pls restart is also fine (trying to keep the requests,
as before)". Changes in `PlaybackCoordinator.kt` / `KioskView.kt`:
- New `SpotifyFailureReason` (`NO_DEVICE`, `UNREACHABLE`, `WRONG_TRACK`, `STUCK_PAUSED`), passed
  from each of the five `handleSpotifyFailure()` call sites; the reason that trips the outage is
  kept in `spotifyOutageReason`.
- `SpotifyOutageScreen` shows the problem and a staff fix under "Please ask staff". It adds a
  how-to-unpin hint only while the kiosk is actually pinned, adds "Reconnecting didn't fix it." when
  the outage comes back right after a Staff reconnect (`spotifyOutageAfterReconnect`), and notes
  that queued requests are kept.
- `reconnectSpotify()` no longer launches the Spotify app while pinned (`isScreenPinned()`, via
  `lockTaskModeState`), which removes the "App is pinned" message. It nudges Spotify through the Web
  API (`getActiveDeviceId()` + `transferPlayback(play=false)`) instead. When not pinned (Remote Only),
  it launches Spotify as before.
- Request handling unchanged: only a paid song that actually failed is marked unfulfilled.
Not done: the reason is not sent to LAN/render admin pages (they still only see the outage flag),
and iOS has no equivalent screen (no Spotify).

## 2026-12-03 — Android: first song didn't auto-start after setup (diagnosed, not fixed)

User: "while I started up the android app, connecting to Spotify had some issues, but I followed
procedure to reattach to it. It worked, and I could continue with the app setup and startup;
however, when I got to the final admin screen, instead of playing the song, I got the Re-attach to
spotify green button. I reattached, and the song started playing off of it" … "look into why the
first song didn't auto-start; I just updated the spotify app on the device."

(Side question answered: the green "Re-attach to Spotify" button on `AdminScreen.kt` is always
shown by design; only the yellow "⚠ Spotify disconnected" line above it depends on
`spotifyOutageActive`.)

**Likely cause (from the code; no logcat, the device wasn't connected).** The wizard's
`SpotifyDeviceStep` checks only that Spotify shows up in `/me/player/devices` *at that moment*.
The operator then works through the rest of the wizard while Spotify sits paused in the
background. `startQueue()` → `play()` → `playSpotify()` then relies purely on the Web API: fetch
the device, `playTrack`, re-fetch, `transferPlayback(play=false)`, `playTrack`. It never nudges
the Spotify app the way `reconnectSpotify()` does (launch intent when not pinned). A backgrounded,
paused Spotify that was just updated (so its process was killed and only briefly reopened) drops
out of Spotify Connect, which `reconnectSpotify()`'s own comment already describes from production.
So the first play finds no device, or a stale one, and fails. The manual Re-attach worked because
it launches the Spotify app, and the kiosk isn't pinned yet at the summary/admin stage
(`isSetupComplete` is still false).
Secondary: `getActiveDevice()` falls back to the *first* unrestricted device when none is active,
which can be a different device on the account (e.g. a laptop). The wizard's "Spotify is ready"
check uses the same fallback, so it can pass on the wrong device.

**Unconfirmed.** Next time, run `adb logcat -s PlaybackCoordinator SpotifyApiClient` during
startup to see whether it's no device at all, the wrong device, or a 404/202 from `playTrack`.

**Proposed fix (not implemented):** before the first `play()` in `startQueue()`, do the same
Spotify wake `reconnectSpotify()` does (launch Spotify when not pinned, or Web API
`transferPlayback` when pinned, wait ~2 s), and/or have the first startup failure fall back to
that wake instead of counting toward `consecutiveSpotifyFailures`. Optionally, prefer this
phone's own device (type `Smartphone`) over "first in list" in `getActiveDevice()`.

## 2026-12-03 — Android: wizard forgot the Manual/Auto "stop accepting requests" setting (fixed)

User: "the wizard does not seem to remember the last chosen option on manual/auto stop accepting
request setting.."

**Cause.** `BarDetails.autoManageRequests`/`autoManageMax`/`autoManageRestart` (added 2026-08-28)
were never added to Android's SharedPreferences persistence. `MainActivity.savePartialState()` and
`persistSetupState()` wrote every other bar field but not these three, and the restore block didn't
read them. Every app restart or End Session → wizard pre-fill therefore fell back to the
`BarDetails` defaults (Manual, 10, 5). In-memory changes worked until the next restart. iOS was
unaffected: its saved config is Codable, and `SetupView.swift` already pre-fills from
`saved.autoManageRequests`/`autoManageMax`/`autoManageRestart`.

**Fix (Android `MainActivity.kt`; device-tested 2026-12-03, setting kept after a session restart).** Write
`bar_auto_manage_requests` (Boolean), `bar_auto_manage_max` and `bar_auto_manage_restart` (Int) in
both save functions, and read them back with the same defaults (false/10/5) in restore. Every
change path (wizard step, kiosk admin, LAN `/api/admin/settings`, relay `desired_settings`)
already calls `savePartialState()`, so all of them now persist. Existing installs pick up defaults
once and then remember from the next change. `acceptingRequests` itself is still not persisted
(unchanged; each launch starts accepting).

## 2026-12-03 — Android: wizard couldn't find Spotify after End Session — stale access token (fixed)

User: "right now I restarted the session (having an updates Spotify app in the background), and
opened Spotify to connect to it; started playing a song on Spotify, got back to the app, but it
still did not connect to Spotify.. Maybe bc of the update? pls check logs"

**Cause (confirmed from logcat over USB).** It wasn't the Spotify update. After End Session
(11:56:29), every `GET /me/player/devices` from the wizard returned **401 "Missing/invalid/expired
access token"**, so the Spotify Device step showed "No active Spotify device found" no matter what
Spotify was doing. `MainActivity.authState` held the access token from app launch (11:48). The
in-session proactive refresh (11:50:02) stored a new token in `SpotifyAuthManager` and gave it to
the coordinator, but never updated `authState`. `restartSession()` only touched `authState` when
`authManager.isLoggedIn` was false, and it was true (the new token was valid), so the wizard kept
using the launch-time token, which had expired by then. `startQueue(token)` received that same
stale token from the wizard.

**This very likely also explains the earlier "first song didn't auto-start" entry today**, and
supersedes that entry's Spotify Connect / backgrounded-app theory. `startQueue()` handed the
coordinator a client with the expired token, so `playTrack` failed. The restarted refresh job
(30 s minimum delay once past expiry) then handed the coordinator a fresh client, which is why
Re-attach worked moments later. Not proven for that run (its log had rotated out), but it fits
every observed detail.

**Fix (Android, pushed `a66b5e6`; device-tested 2026-12-03: after End Session Spotify was found and
the first song auto-started ✓. The wizard-open-past-an-hour and fresh-launch-after-an-hour cases are
not yet tested).**
- `restartSession()` sets `authState` to the current token when it's still valid.
- The proactive refresh also updates `authState`.
- New `freshSpotifyToken()` refreshes an expired token and syncs `authState`. It's called by
  `startQueue()` (which now uses its result, not the token captured by the caller) and on entering
  the wizard's SPOTIFY_DEVICE/SPOTIFY_PLAYLIST steps (no refresh job runs between sessions, so the
  token can expire while the wizard is open).
- `SpotifyDeviceStep`'s check is keyed on the token, so a check that raced a refresh re-runs.
- Security, found in the same log: `SpotifyAuthManager` logged the whole token response (access
  and refresh tokens) on success. It now logs only the HTTP code on success, and the body only on
  failure.
iOS: not checked for an equivalent (Apple Music auth is a different mechanism).

**Follow-up same day: token check moved to one place (Android `fac9ed3`).** User: "wouldnt it make sense
to check the token validity when we connect to the spotify as part of the setup, and if we find a
stale expired token, then we renew it? Shojuld not be end session;s job, as this could be present
during startup of a brand new app too, no?" Agreed. End Session's own token handling was removed.
`freshSpotifyToken()` on entering the wizard's Spotify steps is now the single check-and-renew
point, covering a fresh app launch and End Session alike (plus `startQueue()` just before playback;
the in-session proactive refresh still keeps `authState` current). This also fixed a launch-time
gap: an expired token at app start used to drop straight to the manual Spotify login even with a
refresh token stored, and now refreshes silently. While refreshing, the auth screen shows its
spinner (`AuthState.Connecting`), not the Connect button.

## 2026-12-03 — Android: Screen Pinning vs Device Protection wording (option 1, done)

User asked whether Device Protection is the same as the pinned app: they turned Device Protection
off in the wizard, yet Android asked to pin the app when the session started. They are separate.
Screen Pinning (`startLockTask()`) is automatic in localOnly/localAndRemote, and Android shows
its confirmation each time. Device Protection (`lockNow()` from `onStop()`) is the opt-in backup.
Of two options (clarify the wording / add a real pinning on/off setting), the user chose wording
only. Android `40c5cce`: the Display Mode step says JukeBar pins itself at session start and Android
will ask to confirm; the Device Protection wizard step and admin card say pinning is separate and
automatic in the Local modes. iOS unaffected (no programmatic pinning).

## 2026-12-03 — Render admin said "Incorrect PIN" for a link from an ended session (fixed)

User: "is it possible that the render admin login screen from the last session says incorrect pin
bc there is already a new session present? and if I QR code the new session, then I could log in?
It incorrectly says Incorrect pin, whereas the problem is that the login to the old session does
not work?"

**Cause:** exactly that. After End Session the host re-registers the same `jukebar_id` with a new
`session`. An old admin/bartender link still carries the old `?s=`, so `bar_authenticate()` →
`_customer_bar()` → `_validate_session()` raised **403 "Invalid session"**. `admin.html` and
`bartender.html` treat every 403 from that call as a wrong PIN. Scanning the new QR works.
**Fix (`main.py`):** `bar_authenticate()` now checks the session itself and returns **404**
"This session has ended — scan the current QR code", which both pages already show as "Session
ended or bar offline". Wrong-session attempts also no longer count toward the per-IP PIN lockout
(they never did; they were rejected before that check). Verified locally with TestClient: old
`s` → 404, new `s` + wrong PIN → 403, new `s` + right PIN → 200. Other endpoints'
`_validate_session()` 403 left unchanged (their clients already treat 403 as "session
expired"). LAN surfaces have no `?s=` session code in the link, so they aren't affected.
Device-tested 2026-12-03 after deploy: an old admin link now shows "Session ended" ✓; on the new
session a wrong PIN still says "Incorrect PIN" ✓, the right PIN logs in ✓, and logging in via the new
QR code works ✓. The old bartender page already showed "session expired" on its own (before this fix
too), since a page left open polls the relay and gets told the session is gone.

## 2026-12-03 — iOS lost the bartender PIN after End Session (fixed)

User: "when on IOS I started up the app, I gave a pin for bartender access; the QR code appeared
upon saving. However, after restarting the session, the bartender option was not there - have to
set it again.. I believe session restart shoujld save the preferences.."

**Cause:** `AppState.beginSetup()` (run by the setup wizard at every session start) builds a fresh
`BarConfig` from the wizard's fields and saves it over `config.json`. The bartender PIN is set from
the Admin panel, not the wizard, so `bartenderPinHash` was left out and became nil, which turns
bartender access off. Android was already correct: its wizard keeps the stored
`bar_bartender_pin_hash`.
**Fix (iOS `274e8ff`, build-verified, needs a device test):** `beginSetup()` carries
`bartenderPinHash` over from the saved config. `acceptingRequests` is still reset to on at a new
session on purpose, matching Android (neither platform keeps it).
Device-tested 2026-12-04: the PIN is kept after End Session (internet and WiFi) ✓ and after a
force-quit and relaunch ✓. The old bartender session is wiped in both cases, as intended; the
bartender logs in again with the kept PIN via the new QR code.

## 2026-12-04 — iOS setup wizard had no Back from the playlist picker (fixed)

User: "on ios host admin wizard, there is no back button on the picking playlist page; later back
buttons only go back to this page"

**Cause:** iOS runs the wizard as three views: `DisplayModeGateView` (kiosk mode) →
`NetworkGateView` (transport, has Back) → `SetupView`. `SetupView.previousStep` returned nil
for its first screen (Apple Music access / playlist picker), and `SetupView` had no way to
hand control back to the transport picker. Android's single wizard already has Back on every step.
**Fix (iOS `530dc04`, build-verified, needs a device test):** `SetupView` takes an `onBack`
closure. Its first screen shows Back, which returns to `NetworkGateView`.
Device-tested 2026-12-04: the playlist picker shows Back and it returns to the transport picker ✓.
Also recorded 2026-12-04, iOS host: internet → wifi session reset ✓, and the bartender PIN is kept
after End Session ✓ (fix `274e8ff` confirmed on device).

## 2026-12-04 — iOS LAN bartender page: "Unexpected end of JSON input" on a wrong PIN (fixed)

User: "on the ios host wifi mode bartender page when I enter - intentionally the wrong - pin for a
bartender, I got an "unexpected end of json input" error' on second try , also 'failed to execute
json on Response', plus the previous error; when entering right pin, it works"

**Cause:** iOS `LocalServer.swift`'s `/api/bartender/pair` answered a wrong PIN with a bare
`.forbidden` (403, empty body). `bartender.html` calls `r.json()` before checking the status, so the
parse failed and its message replaced "Incorrect PIN.". Android already replies
`{"error":"Incorrect PIN"}`, and render's page checks the status first, so only iOS was affected.
The iOS admin login (`/api/admin/auth`) already replies with JSON and was fine.
**Fix (iOS `52d4d5d`, build-verified, needs a device test):** the wrong-PIN reply is a JSON 403
like Android's. Both LAN `bartender.html` pages (iOS `52d4d5d`, Android `7986417`) now treat an
unreadable body as empty, so a reply without JSON shows the proper message.

## 2026-12-04 — End Session report keeps unplayed requests (bug B8)
**User:** "I agree: end session should write up into the reports the current state, so that
pendings, paid, etc is reflected (so bartender can act upon that and return money)".
**Found by:** Claude driving the iPhone (WebDriverAgent) in the "End Session destroys the session
everywhere" test: an approved, bartender-paid, unplayed request vanished with no report, because
the report's no-op gate (nothing played/denied since the last report) also applied at End Session.
**Decision/fix:** at session end the report is written whenever anything is left to record
(iOS `LocalStorage.archiveSession(sessionEnd:)` 3ae206d; Android `ReportManager.generateReport(
sessionEnd)` 3eb271e — End Session, setup reset, swipe-away, finishing Activity). Manual and remote
Generate Report keep the no-op gate. iOS reports now also use Android's labelled Snapshot section.
Verified on both devices.

## 2026-12-04 — iOS LAN: every bartender with the right PIN is approved (bug B9)
**Found by:** Claude, in the lockout-expiry test (user: "automatically proceed to test what is
left"): the right PIN after the lockout paired as `"status":"pending"`, while Android answered
`approved`. iOS approved only the first bartender of a session (code from the initial commit); later
ones sat on "Waiting for admin approval…" forever because nothing calls `/api/bartender/approve`.
**Fix (d1e5ffa):** approve on the right PIN, matching Android and the relay; the PIN is the only
gate, as CLAUDE.md describes. Not changed: the unused, unauthenticated iOS `/api/bartender/approve`
and `/deny` endpoints are still there (a cleanup candidate).

## 2026-12-04 — Cancel vs shared songs; cancelled songs re-requestable; unknown song ids (bugs B10–B12)
**User:** "yes; automatically proceed to test what is left" (found by Claude driving both devices
during the §6 Cancel tests).
**B10 (both):** cancelling a request removed songs by id, so another live request for the same song
(possibly paid) lost it too. iOS `MusicService.cancelRequest` now removes one copy per cancelled
song (pending copy first, then one already handed to the player → skipped, else skip if playing);
Android cancel paths (LAN deny, relay deny action) leave ids another approved request still owns
(`LocalRequestManager.liveApprovedSongIds()`), since `injectSongs` keeps one slot per song id.
**B11 (Android):** LAN auto-accept/approve/Stripe paths looked songs up in the live queue, which a
cancel physically shrinks, so a later request for a cancelled song queued nothing while showing
approved; now `coordinator.fullCatalog` (as the relay path already did).
**B12 (both LAN):** `/api/request` accepted ids not in the catalog; now 400 "Unknown song". The relay
still accepts them — left for a relay push when nobody is live-testing. iOS paid-cancel now 403
(was 400) to match the relay/Android. Commits: JukeBar 4ddd96c, spotonjukebar 7663786. Verified on
both devices.

## 2026-12-04 — WiFi QR escaping and open networks (bug B13)
**User:** "wifi QR code shojld also carry the password - does this mean that this will be pre-filled on
the scanning device?" then "yes fix both, and fill in the tablet password".
**Fix:** the kiosk CONNECT QR now backslash-escapes `; , : \ "` in network name/password and uses
`T:nopass` when there is no password (was always `T:WPA2`, empty `P:`). Android `wifiQrContent()`
(KioskView.kt, 5092965), iOS `AppState.wifiQR` (edf2bc3). The tablet's empty password was its own
wizard field being blank — filled in on the device. Verified on both devices.

## 2026-12-04 — LAN Generate Report 500 on Android (bug B14); report lists by time
**User:** "go" (continuing the automated test run). **Found by:** Claude in §11 "Generate twice":
Android `LocalServer.handleGenerateReport()` built `JSONArray(<JSONArray>)`, which throws, so every
LAN Generate Report answered 500 although the file was written (spotonjukebar f140ae3). Report lists
on both hosts now sort newest-first by file time instead of filename (a report from an earlier bar
name sorted above today's): Android `ReportManager.listReportFiles`, iOS `LocalStorage.listReports`
(JukeBar 85c936d). Also recorded, not changed: cancelling a multi-song request mid-way labels every
song denied (incl. the one already playing) and skips the playing song — left for the user to decide.

## 2026-12-04 — Android playback queue grew at every reshuffle (bug B15)
**User:** "go" (automated run). **Found by:** Claude in §7 "Force a queue reshuffle": `injectSongs()`
strips only upcoming copies of a requested song, so re-requesting an already-played song left its
played copy in the queue history, and `advance()` put every copy back as filler at each wrap (8-song
playlist grew to 10). Fix 29e7999: filler is `distinctBy { it.id }` before shuffling. The accepted
overlap between kept Up Next requests and the new filler (CLAUDE.md) is unchanged. Also confirmed:
§7 item 13 (request still waiting when the queue runs out) cannot happen on Android — requests are
inserted after the current song and always play first.

## 2026-12-04 — Decision: cancelling a multi-song request part-way stays as is
**User:** "on cancelling midway, it is OK as it is today: mark all songs as cancelled, and immediately
stop playing the song". Both platforms already do this (whole request denied, every CSV row denied,
the playing song skipped) — no change.

## 2026-12-04 — Auto-manage "last call": Stop at ≤ Resume at stops requests and stays closed
**User:** "a 3-10 means take up to 10 song requests, then stop until there are 3 songs in the queue
… what would happen if I set the 10 value to 0 or 1 (basically, less than the restart value)? This
could mean, play out whatever requests you have so far … but stop taking any new requests" — then
"yes include equal too; 0/0 is just one case of the same rule; yes, this practically equals Manual
and Off - document it next to the setting!" and "next day, just reset the 1 to 10".
**Why:** an equal or inverted pair made the host close and reopen every 5 s (seen on the tablet with
1/1), and 0/0 ("inert") left an auto-closed bar closed with no way back but Manual.
**Decision/fix:** host evaluation (Android `MainActivity.evaluateAutoManage`, iOS
`AppState.evaluateAutoManageRequests`): if max ≤ restart → stop accepting and return, never
reopen. All 7 places with the controls (render + both LAN admin.html, both kiosk admins, both
wizard steps) show "Last call: no new requests until "Stop accepting at" is raised above "Resume
at". Up Next plays out — the same as Manual with accepting requests turned off." following the
typed values. **B16 (Android):** a numbers-only change (LAN or relay path) only applied on the next
5 s tick — now evaluated immediately like a mode change. Relay ships the render hint plus the B12
relay part (unknown song ids refused in `bar_request()`/`bar_create_payment_intent()`).
Verified on both devices (1/3 closes, stays closed after Up Next drains, 2/2 no flapping, 0/0
closed, 10/5 reopens at once).

## 2026-12-04 — A deny within ~5 s of an internet request now reaches the host (bug B17)
Found during automated report testing on both hosts: a request denied on the relay before the
host's next sync was missing from the kiosk report — `new_requests` only carries pending
requests and a deny for an unknown id is a host no-op. Relay-only fix (`BarSession.unconfirmed_denies`):
a relay-denied request keeps riding `new_requests` until the host's echo contains it; both hosts
adopt before applying actions, so the deny applies in the same pass. No host change needed.
Verified on both devices; relay test added.

## 2026-12-04 — Report uploads carry the file's own time (bug B18)
Found during automated Internet-transport testing: after a real relay restart (and a new session)
both hosts backfilled every report, but without `created_at`, so the relay stamped them all with
the upload moment and render's newest-first Reports list came back in random order. Both hosts
now send `created_at` = the report file's time (Android `lastModified`, iOS `creationDate`) on
every upload. Verified on both devices (new-session backfill listed newest first).

## 2026-12-04 — Accepting requests off: the kiosk QR stays up on purpose; caption fixed
**User:** "the QR code is displayed I believe so people can follow what is playing remotely, and
browse the playlist - but not request, if requesting is turned off - I believe this was the
motivation". Confirmed against the code: with accepting off, customer.html hides Request/Pay and
shows "Not accepting requests right now"; now playing + browsing keep working. Both kiosk admin
captions wrongly said "…and QR codes are hidden on every customer screen"; now: "Request/Pay
buttons are hidden on every customer screen. The QR code stays up so people can still see what's
playing and browse the playlist. Admin and bartender keep working." (iOS `AdminView.swift`,
Android `AdminScreen.kt`; the caption exists nowhere else.)

## 2026-12-04 — Customers are told why requests are closed (all 5 customer surfaces)
**User:** "Scan to request can stay; next page we can explain, requesting is temporarily off, try
later or ask bartender when it will be back (or in case of auto option, we can even tell: once the
outstanding songs drop below X, requesting should resume" — then "all surfaces please".
**Design:** one rule everywhere — `closed_reason` = "" (open) | "paused" | "last_call" (Auto with
Stop at ≤ Resume at) | "auto" (closed by the watermarks) | "manual" — sent with `resume_at`
(= auto_manage_restart; hosts reopen at Up Next ≤ it) and `up_next_count` next to every
customer-facing `accepting_requests` (relay `bar_catalog()`/`bar_display()` via
`BarSession.closed_info()`; Android LAN `/api/nowplaying` + `/api/init`; iOS LAN
`/api/nowplaying` only — its `/api/init` bytes are cached, and the page polls nowplaying at once).
Same wording in all three customer.html (`closedReasonText()`, replacing the plain "Not accepting
requests right now" when the fields are present) and on both kiosks where the Request button
would be (Android `model/RequestsClosed.kt`, iOS `Models.swift`):
paused "The music is paused — requests open again once it's playing." · last call "Last call — no
new requests for now. The songs already in Up Next will play out." · auto "Up Next is full —
requests reopen once it's down to X songs (now N). Try again in a few minutes." · manual
"Requests are off for now — try again later, or ask the bartender when they'll be back."
"SCAN TO REQUEST" stays. **Also fixed:** relay `bar_display()` (customer.html's live poll) sent
the raw `accepting_requests`, so the internet Request button came back while paused and the submit
then 403'd — now effective, like `bar_catalog()`.

## 2026-12-04 — iOS LAN bartender list no longer leaks login tokens (bug B19)
Found running the master plan §15 token regression on the iPhone: `GET /api/bartender/list` needed
no PIN or token and returned every paired bartender's `bartender_id`, which is that bartender's
login token (the first one of a session is admin-capable) — anyone on the bar WiFi could take over
a bartender session. `POST /api/bartender/approve`/`deny` were unauthenticated too. None of the
three was called by any page (B9 made every correct-PIN pairing approved at once). Fix: `list`
returns `{"bartenders": []}` exactly like Android's stub; approve/deny removed (404). Verified on
the iPhone; pairing, `/api/bartender/status` and the admin-only Sessions tab are unaffected.

## 2026-12-04 — iOS Bartender Sessions list keeps sign-in order within one second (bug B20)
Found by the master plan §15 order check: bartenders who signed in within the same second came
back shuffled, because `pairedAt` is stored to the whole second and the bartender files are read
from an unordered directory listing. `LocalStorage.loadBartenders()` now returns files
oldest-created first (file times have sub-second precision); the Sessions endpoint keeps that order
for `pairedAt` ties. Android (append-ordered list) and the relay were already right.

## 2026-12-04 — First WiFi bartender limited to the three toggles (bug B21)
Found running master plan A10's "server-side enforcement" check on WiFi: the first-paired bartender
(`is_admin`, allowed to flip Stripe / Pay-to-bartender / Accepting requests from bartender.html)
could send any field to LAN `/api/admin/settings` — including a new bartender PIN, which would lock
every other bartender out, and the auto-manage numbers. The relay already answered 403 for those.
Both hosts now answer 403 when a non-admin token sends anything beyond those three fields;
bartender.html only ever sends one of the three, so nothing on screen changes.

## 2026-12-04 — Per-guest request limit holds under parallel submissions (bug B22)
Found by the master plan §14 concurrency check: 12 simultaneous LAN submissions from one IP got 9
accepted on Android and 4 on iOS, past the 3-pending-songs limit, because the handler counted
pending songs and stored the new request as separate steps while serving connections in
parallel. Both now do the count and the save under one lock (Android `requestThrottleLock`,
iOS `LocalServer.requestThrottleLock`). The relay needs nothing: its handler has no `await`
between the two and runs on a single event loop.

## 2026-12-04 — Admin pages show which bar you are logged into
User: "the admin should actually also display the name of the bar logged into". The three admin
web pages (render, iOS LAN, Android LAN) only said "JukeBar Admin Dashboard"; the header is now
"JukeBar Admin · <bar name>" (bar name in the accent colour), mirroring bartender.html, which
already showed it. Kiosk-native Admin already shows the bar name in its top bar on both platforms.

## 2026-12-04 — render settings controls ignore polls that predate their own POST (bug B23)
Found running master plan A10 on render admin: after Save on Max/Restart 3/1 the fields showed
the old 10/5 for ~5 s before 3/1. A poll sent just before the settings POST reached the relay came
back with the old values and an empty `settings_pending`; the page trusted it, then the next poll
locked the fields on the old values. render admin.html's `postSetting()` (used by every settings
control there) and bartender.html's toggle now record when each settings POST returns; a poll sent
before then keeps that field pending and leaves its value alone. The relay and host protocol are
unchanged. The WiFi admin pages don't use the pending lock (the host applies settings directly),
so they don't have this lock-on-old-value problem.

## 2026-12-05 — render bartender toggles are optimistic too (parity with render admin)

Found while re-checking B23 on the iPhone host: with a toggle locked, render bartender.html kept
showing the OLD value until the host's echo came back (~8–13 s on Internet transport), while render
admin.html has shown the new value from the click since 2026-08-28 — that change was scoped to
render admin only. Same fix ported: toggleBtPayment() sets the new value at click time (reverts if
the POST fails), and poll() leaves a field alone while it is pending (server settings_pending or
this page's own not-yet-seen POST, B23). LAN bartender pages are unaffected (synchronous apply).
Verified by loading the patched functions into the live page with the B23 race forced: the toggle
showed the new value at once, stayed locked, unlocked at 10.3 s, no flip.

## 2026-12-05 — render admin returns to the PIN screen when its token stops working (bug B24)

Found during the relay-restart test with the iPhone host: the restart wiped the admin token, the
iPhone re-registered within ~2 s (so the page never saw a 404), and render admin.html's poll()
treated the 401 like any other error and returned silently — the page froze on stale data
("Updated 07:39"), still listing bartender sessions/lockouts that no longer existed, and every
action would fail. Render bartender.html and both LAN admin pages already handled 401. Added
adminKicked() (logout + the LAN pages' wording, "Your session ended (the app or session restarted)
— enter the PIN again to continue.") on 401 from poll(), loadBartenderSessions(), loadKioskReports()
and postSetting(). startMain() also stops when that first poll was kicked out — on a reload with a dead cached
token it used to show the main screen anyway and start the 5 s timer, whose every tick would have
cleared the PIN field mid-typing. The page now lands straight on the PIN screen.

## 2026-12-05 — bartender "kicked out" message no longer blames the admin

User accepted the proposal. After a relay restart (a push) the render bartender page said "Your
access was ended by the admin" though nobody had ended it — the page can't tell a Kill from a
restart (both are a 401). The two LAN pages also disagreed (iOS "pair again", Android "enter the
PIN again"). All three now say: "Your access ended (the admin ended it, or the session restarted)
— enter the PIN again to continue."

## 2026-12-05 — relay lockout message in minutes

User request (after seeing "Too many attempts — try again in 895s" on render admin): the relay now
says "Too many attempts — try again in N min." (rounded up), the wording both LAN bartender pages
already used. Render admin and render bartender show the relay's text as-is, so all four lockout
messages now read the same. `retry_after_sec` on the LAN hosts is unchanged.

## 2026-12-05 — relay PIN lockout also counts per IPv6 /64 (user decision)

Found while testing render lockouts from the Mac: its IPv6 privacy addresses rotate (macOS: a new
one every 24 h, old ones valid 7 days, several live at once), and Chrome and curl were on
different ones, so 3 wrong PINs locked nothing. Discussed with the user: a device can switch to a
fresh address inside its /64 at will, so the per-address count alone can be dodged on purpose;
on mobile data a phone usually owns its own /64, on bar WiFi all guests share the bar's /64.
A login token isn't tied to the address, so address changes never log anyone out — only lockout
counting looks at the address. User chose: keep 3 per address, add 10 per /64 (within a 15-min
window) on IPv6, leave IPv4 alone. Implemented in bar_authenticate() as _network_lockouts,
per (bar, /64, role); a correct PIN doesn't reset it (a legitimate login on the same network
shouldn't wipe an attacker's count), the window does. Sessions tab: a locked /64 is its own
"Waiting to Retry" row; Let Retry Now on an address also lifts its /64. LAN hosts unchanged
(per-address only — LAN guests are normally on the bar's own network anyway).
Tests: test_ipv6_network_lockout_catches_address_rotation and 3 more in tests/test_auth.py.

## 2026-12-05 — WiFi admin pages read Stripe from the live catalog (bug B26)

Found on the iPhone's WiFi admin page: Stripe turned on from the kiosk never showed there, while
Bartender pay and Accepting did. loadActions() took Stripe from barConfig (saved at login, only
touched by the page's own toggle). Both LAN admin.html copies (iOS, Android) now use
`cat.stripe_enabled` (raw on both hosts) and update barConfig with it. Render admin was already
right (reads the relay's echo every poll).

## 2026-12-05 — Tablet WiFi pass (B26 checked on both platforms)

New Android build (91c2250) on the tablet over Bar WiFi: B26 fix seen on screen (Stripe from a
second admin followed on the open WiFi admin page), Kill + new bartender message, Sessions list/QR
card self-refresh, pause gating, End Session → open admin tab drops to the PIN screen. One
unexplained observation left for the user: in one run the Android WiFi admin's Accepting toggle
didn't follow an off/on (and once flashed ON for 0.2 s); not reproducible in 6 more changes with
every write traced — only loadActions writes it.

## 2026-12-05 — WiFi admin/bartender pages use render's centered 640px column

User noticed the WiFi (LAN) admin pages stretch to the full browser width while render's are a
centered column, and asked whether to match them. Decision: match render. Phones (< 640px) look
the same either way; on a tablet/laptop the stretched layout put toggles far from their labels.
Both LAN admin.html copies: `#dashboard { max-width: 640px; margin: 0 auto; }`. Both LAN
bartender.html copies: `header, #main-view` get the same column (their request list already had
it). CSS only; render unchanged. (`#controls-bar` in the LAN bartender CSS is unused markup-wise.)

## 2026-12-05 — Spotify failure marking: B27 + B28 (Android)

Tablet Spotify run with the user (force-stop Spotify for no-device failures, a held media Pause key
for "stuck paused"). Two fixes in `PlaybackCoordinator.handleSpotifyFailure()` /
`LocalRequestManager.markUnfulfilled()`:
- B27: the failure that trips the outage no longer marks the paid request "Couldn't play" — the
  outage keeps and later plays that song (matches the CLAUDE.md 2-strike rule: 1st marks + skips,
  2nd only stops).
- B28: mid-song failures on a paid song were never marked — the request flips to PLAYED and drops
  out of `requestedSongPaid` when its song starts. `markUnfulfilled()` now owns the paid check and
  falls back to the paid request that song just marked PLAYED (< 20 min ago, so an older play of
  the same song as filler isn't touched).
Noted, not changed: a request whose song becomes current reads "played" even while the kiosk is in
an outage on it; the test tablet needs the "Pin this app?" tap to re-pin (no Device Protection).

## 2026-12-05 — Setup wizard: system Back on Android; empty-playlist guard on iOS (B29)

User: "the back button on kiosk setups should go back to the previous screen, on all screens; try
giffy2 - it should be empty playlist".
- Android `SetupWizardScreen`: a `BackHandler` sends the system Back key to the same step each
  step's on-screen "← Back" uses (Summary → Pricing); the first step keeps the normal Back (leaves
  the app). Checked on the tablet on all 12 steps; choices survive. iOS has no system Back key
  (on-screen Back only), nothing to change there.
- giffy2 turned out to be an Apple Music playlist, so the empty-playlist case was run on iOS and
  found B29 (no guard at all); fixed by loading the songs before finishing setup.

## 2026-12-05 — Local Only scenarios (A4/A6) on both hosts; B30, B31

User: "Can you work on the android bugs we found?" (after the Local Only runs).
- B30 (Android): the kiosk request sheet let taps through to the hidden kiosk (Up Next popup,
  staff long-press) — its root now consumes stray touches. The "confirmation shows up late"
  note was a misread of a truncated screen dump, not a bug.
- B31 (render): `/api/map/register` no longer records artist-less playlists and drops stored
  ones, so a blocked/empty setup can't leave an empty playlist on /discover or evict a real one
  from the 3 kept per bar.
- Not a bug: iOS wizard — going Back to the display-mode step reloads saved settings, so an
  in-wizard toggle made before switching mode is dropped (Stripe had to be saved by a finished
  session first to test Local Only + Stripe ON).

## 2026-12-05 — Android-only batch: Remote Only, A2, LAN security, reports, map, re-pin; B32, B33

User: "Anything else we can do on the android host?" → "Go!".
- Passed on Android: Remote Only (no Request button, QR only, unpinned), A2 (kiosk request
  cancelled from render admin never plays, gone everywhere in 7.4 s), LAN player/report auth gate
  (no/bad/bartender token → 401; admin works), LAN bartender session ids (not usable as tokens,
  Kill hits only the intended bartender), report retention (20 kept), map on WiFi, re-pinning.
- B32 (both platforms): same-minute reports overwrote each other and lost rows → unique `_2`, `_3`
  suffixes. B33 (Android): the map opt-out never unregistered → unregister at session start.
- Re-pinning on this tablet takes effect at the first touch after Done/resume (no dialog) —
  Android's behaviour for a non-device-owner app, accepted.

## 2026-12-05 — More Android/render checks: map rules, pause gate, End Session, Local Only Stripe

User: "Anything else you can test on android or render?"
- Map registration rules covered by new relay tests (refresh, append, evict, formats, lat/lng,
  `is_live`) instead of putting fake bars on the public map — ticked.
- Android host: pause blocks new requests everywhere and Play reopens them in 0.2 s; the admin's
  own Accepting value is never changed by pausing; End Session after it clears render and LAN and
  keeps the unplayed requests in the report; kiosk admin shows Stripe ON but locked in Local Only.
- No new bugs.

## 2026-12-05 — Public pages, wizard copy, reports on Android; B34, B35 (render map)

User: "Anything else you can run?"
- Public pages (`/`, `/discover`, `/ios`, `/android`, Apple Pay file) load cleanly.
- B34: `/discover` went blank at zoom 19 (CARTO stops at 18) → draw 18's tiles enlarged; also hide
  empty playlists saved before B31 when answering `/api/map`.
- B35: the map's genre chart/colours used every playlist ever profiled for a bar → only the ones it
  lists now (fixed on the relay read side; the profile server on MacLord still keeps old entries,
  harmless now — MacLord wasn't reachable from this network to change it).
- Android: background/foreground, cold launch → wizard, wizard captions, auto-manage step, Device
  Protection skip, empty-session report no-op, kiosk report delete reaching render — all pass.

## 2026-12-05 — iPhone back: iOS halves of today's items; B32 verified on iOS; B36

User: "I connected the iphone back so you can continue".
- iOS passed: B32 (same-minute reports), A2, pause gate, Remote Only, Local Only on WiFi (A4 WiFi
  branch: customer lockout, LAN admin + bartender), Local Only Stripe ON-but-locked on kiosk admin,
  A6 switch to L+R, LAN security, background/foreground, map switch off/on, auto-manage wizard
  position, report no-op and kiosk delete reaching render.
- B36 (iOS): after a Remote Only session, a WiFi kiosk stayed behind "Starting up…" for good →
  setup now runs the server-ready check itself.

## 2026-12-06 — WiFi admin pages and the request knob on both platforms

User: "let's proceed; wifi admin page perhaps?", then "ok; I am back with the ios connected".
- WiFi admin page, Local Only: Stripe shows ON but locked with the Local Only caption, on both
  platforms (item ticked).
- Request knob: two-position knob with both labels on both WiFi admin pages, both wizards and both
  kiosk admins; fields bordered, value selected on focus; a change applies on the host at once.
  Both LAN pages confirmed for the "applies immediately" item (ticked). Render's copy not looked
  at this round.
- Open for the user: the plan says the inactive mode's controls should not be in the page at all;
  all three web admin pages hide them with `display:none` (iOS/Android native screens leave them
  out). Accept the wording change, or change the pages.
- Cosmetic, not a bug entry: the iOS wizard on a small iPhone scrolls a focused number/price field
  flush against the Back/Next bar, clipping its bottom border line.

## 2026-12-06 — iOS Forgot PIN; knob wording; B37 (small-iPhone keyboard layout)

User: "if the functionality is fine (no confusion possible for the users to enter stuff into fields
that do not apply) then we can change the wording on the test documentation. I can help you with the
forgot pin - just instruct me what to do when for testing this; and also schedule the fix for the
iphone wizard layout".
- Knob item reworded: the inactive mode's controls must be hidden or left out, not just faded.
  Hidden (`display:none`, web) and left out (native) look and behave the same to users, and every
  surface does one or the other.
- iOS Forgot PIN, with the user doing Face ID: prompt comes first; cancelling it changes nothing;
  form pauses music and beeps; Set PIN gating; reset → admin opens, old PIN rejected (kiosk + LAN),
  settings untouched; Cancel on the form resumes music. PIN put back to the usual one. No reset
  path on any web admin page (kiosk-only item ticked). Android half still to do.
- One-off: the very first Forgot PIN (with iOS's "Allow JukeBar to use Face ID?" prompt) closed the
  Admin sheet instead of showing the form; not seen again in 5 later tries.
- B37 fixed in `7db5fc5` (JukeBar): Forgot-PIN form keyboard Done + ScrollView; wizard fields stop
  clear of the Back/Next bar.

## 2026-12-06 — Android Forgot PIN; B38 (PIN reset didn't reach jukebars.com)

User: "let's go over the android half now".
- Tablet had dropped to the Spotify outage screen while idle; recovered the operator's way (unpin,
  play a song in Spotify, back, Staff → PIN).
- Android Forgot PIN (user entered the device PIN / cancelled when asked): device check first,
  cancel changes nothing, form pauses music, Set PIN gating, reset → admin opens, old PIN rejected,
  settings untouched. Ticked the items now done on both platforms; Android's Cancel-on-the-form
  round and an ear-check of the tablet tone remain.
- B38: render only learned the admin PIN at register, so after a kiosk reset jukebars.com kept the
  OLD PIN (and its admin sessions) until End Session. Fixed in all three repos: hosts echo
  `pin_hash` every sync; render adopts a changed one and drops admin-role tokens. Host-only, no
  client path to set it. Verified on the tablet; iOS has the same echo, not run on Internet.

## 2026-12-06 — Forgot PIN closed on both platforms; B38 verified on iOS; B37 follow-up

User: "let's go with your suggestions!" (tablet form-Cancel + beep; B38 on the iPhone over Internet).
- Tablet: Cancel on the reset form resumes music, PIN unchanged; user heard the tone. All Forgot-PIN
  items now done on both platforms.
- iPhone on Internet: B38 confirmed (new PIN on jukebars.com within ~16 s, old rejected, old admin
  session 401); PIN reset back to the usual one.
- My B37 ScrollView version broke the iPhone form: Confirm sat behind the keyboard's Done bar and a
  shared focus Bool kept focus on the first field. Replaced with a compact layout while typing and
  per-field focus; verified on the phone. Lesson: re-run the whole flow on the device after a
  layout fix, not just the screen that was broken.

## 2026-12-06 — Request knob on jukebars.com admin

User picked "1" (render knob check) and logged in.
- Render admin (tablet's bar): knob, hide/show, bordered fields with select-on-focus all ✓ — those
  items now pass on all 7 places and are ticked. Knob changes are instant with no flip-back, show
  "updating" until the host's sync confirms, and reach the tablet. Saving new numbers and a forced
  failed save are still open. Tablet left on Manual with accepting on.

## 2026-12-06 — Device Protection on the tablet

User: "go!" — approved Android's "Activate device admin app" and unlocked the tablet when asked.
- Wizard step, system consent, On without refresh, live card, Turn Off, Remote Only, pinning
  independence and the lock → unlock → re-pin loop all pass (ticked).
- Open for the user: after Home → lock → unlock the tablet shows the home screen, not the kiosk
  (Home brought the launcher forward before the lock). Secure; the plan's "landing back in the
  still-live kiosk" wording only fits exits that don't open another app.
- Finding, not fixed: a Spotify Web API 503 while loading the playlist made the wizard say
  "The playlist "Fun" has no songs" — wrong cause. Refresh Catalog recovered it (7 songs).
- No-lock-screen-credential case not run (would mean removing the tablet's PIN).
- Tablet restored: L+R Internet, pinned, Device Protection Off (as before).

## 2026-12-06 — Device Protection wording; B39 (Spotify unreachable message)

User: "1. change the wording; 2. the proper message pls - SPotify could not be reached".
- Device Protection Home item reworded and ticked: the device locks; after unlocking you land
  wherever the exit took you, not necessarily the kiosk.
- B39: Android wizard now tells "Spotify could not be reached …" (with Refresh Catalog advice)
  when the playlist's songs failed to load, instead of "has no songs". Commit `0b18e43`; verified on
  the tablet with Wi-Fi turned off during setup (user: "go ahead with the wifi test").

## 2026-12-06 — Render knob numbers; B40

User: "I am here to assist" (logged in to jukebars.com admin twice; the B40 deploy logged them out).
- B40: typing a Stop number then clicking into Resume reset Stop to the saved value on all three
  admin web pages (render, iOS LAN, Android LAN), so Save sent the old number. Fixed with
  `syncAmInput()` in all three; verified on render and on both devices' Wi-Fi admin pages
  (user: "we can do whichever; I can make modifications to the devices if necessary" — moved the
  iPhone to Vodafone-jbwf so the Mac could reach it).
- Render "save new numbers" (no flicker) and the forced failed save (reverts, shows the error)
  pass. Failure was forced by making only the settings POST reject in the page, not by breaking
  the login.
- Tablet left on Manually, Accepting on; Auto numbers now 10/4.

## 2026-12-06 — Device Protection with no device screen lock

User: "go ahead, I'll remove the tablet PIN". With no screen lock set, the Admin card shows the
"⚠ This device has no lock screen PIN or pattern" warning; exiting still blanks the screen but
waking needs no code (expected). Device Protection turned Off again; tablet PIN to be restored by
the user. All Device Protection items now ticked.

## 2026-12-06 — A1 WiFi branch (bartender page included); B41

User: "let's proceed to the next testing item". A1's WiFi branch now covered on both platforms
with the bartender page (user paired). B41: both LAN bartender pages hardcoded "$" for prices;
now use the bar's currency from `/api/catalog`, like the admin pages. Verified on Android; iOS
pending a rebuild. A false alarm along the way (my own double click re-enabled Stripe) — not a bug;
the kiosk's "Both off…" line is shown unconditionally by design.

## 2026-12-06 — A3 Stripe end-to-end (Android host); MacLord / storage check

User paid twice (test cards) on the render customer page against the tablet: both requests arrived
paid+approved, played through, pruned within one sync everywhere, and show in history at HUF 350.
Android notes only — A3 still needs its iOS pass.

User asked about MacLord's Last.fm profiling and storage. Confirmed: profile_daemon.py on MacLord,
band_cache.json + map/{bar}/profile.json + map_entries.json in GCS bucket `jukebar-data` (live,
written today). No-data bands are never retried today. User: "keep it for the separate efficiency
task" — retry, name matching and a possible move to the Neon Postgres band table (as
concertsnearby did, with a 30-day not-found retry) are deferred to that task. The bucket sits in
the `grapefruitplayer` Google Cloud project — keep that project/billing alive until it's moved.

## 2026-12-06 — A8 reworded: profiling on any transport

User: "Wi-Fi-only bars show no genre colours until they go on Internet - this was never the
intention ... if they sign up, even if they are on hotspot, if they have internet connection, the
playlist info will be profiled". Verified on the tablet (Bar WiFi, a never-profiled playlist
coloured ~5 min later); A8 reworded and the community-extra status noted in CLAUDE.md.

## 2026-12-06 — B42: /discover band popup closes on click-away

User: "if I click on a band bubble ... if I click away, the pop up does not disappear; it only
disappears when I click its X". Fixed (outside click + Escape), deployed, verified on jukebars.com.
Tablet restored to Internet + "Fun" (needed a Retry after Spotify failed to list playlists once).

## 2026-12-06 — /discover profile bar: genre shown in a floating overlay

User: "upon mouseover, display the genre in an overlay area (the current text gets lost, if someone
does not pay attention to it". The genre under the pointer now floats over the profile bar in the
band-popup style (centred on the pointer, kept inside the bar), instead of a label beside
"Profile:". Mouse: hidden on leaving the bar; touch: stays after lifting until a tap elsewhere.
Commit `59470d9`; checked on jukebars.com with the mouse (metal / rock / other at the right edge,
gone on leaving). Touch not tried on a phone.

## 2026-12-07 — Music rights: paid requests only for owned/licensed music; Spotify & Apple Music free-only

Trigger: Spotify Web API quota exhausted (2-s polling, ~20k calls on Dec 6), which led to reading
Spotify's Developer Policy/terms. User: "looks like we can only allow our app to use Spotify for
personal use"; "We allow the bar to make money on the music they have the right to play, and their
service is to let users pick and chose the music from the available tracks they declare they own
or have the rights to play." Decisions: Spotify = personal use, free mode only; iOS playlists with
Apple Music subscription songs get a host warning and free mode only ("either use a playlist with
your own mp3 files ... OR use jukebar in free mode - or approve mode, but no prices listed ... or
auto approve but for free, with the upper and lower bound checks"); an early wizard page with a
rights declaration + acceptance checkbox. JukeBar's own revenue: one-time purchase. Researched
paid-request engines: Soundtrack API (`soundZoneQueueTracks` exists, but "Licensing restrictions
currently don't allow visitors to control playback"; user argues staff approval may satisfy this —
needs Soundtrack's written view), Rockbot Engage API (per-venue key; requests by artist only),
Apple Music for Business (discontinued). B43 (Spotify quota fix) still wanted for the personal mode.

## 2026-12-07 — Free mode built, then superseded by modes of operation (Personal / Licensed / Commercial)

Built and pushed first (iOS `ef0a2fc`, Android `dd45489`, relay `e9dc4fb`): a Music rights first
wizard page on both hosts; `free_only` host-only echo; Stripe refused (409) by relay + both LAN
servers + hosts; every admin surface greys Stripe out and says "Bartender approval (free)"; iOS
playlist picker counts Apple Music vs own songs and offered "my own N songs — paid OK / all songs —
free mode"; Android Spotify playlist ⇒ free mode. Tested on the iPhone (own-songs: 62 songs, Stripe
on; all songs: 236, Stripe off, request price 0) and the tablet (declaration page, local-folder path
keeps payments). 69 relay tests pass.

Then the user's plan: "The existing Spotify and Apple music apps will stay for personal uses- no
restrictions on their content ... BUT no payments available (either autoapprove by daddy, OR
approve requests manually)", and "another version ... use your own set of MP3 files that you
declare you own, and have licenses to, including public performance licenses ... also with online
stripe payment ... a mode of operation could be picked, and the mode of operation would determine
the available options during play", plus a third Soundtrack mode (bartender approval, tips; ask
Soundtrack whether staff-approved requests, tips and owner-pre-approved paid requests are allowed).
Agreed design: one app per platform, mode picked on the wizard's first screen, changed only via End
Session. Personal = today's free mode for everything (iOS own-songs dialog dropped); Licensed =
Android local folder only / iOS own songs only, full payments after a public-performance
declaration; Commercial waits for Soundtrack. Tip advice: keep tips independent of requests (no
per-request "tipped" badge), or ask Soundtrack. User: "at each step ... plan the testing and
documentation steps out" — test plan §17 added; the four paid-Spotify "Couldn't play" items retired
(unreachable now), A7 reworded.

## 2026-12-07 — Soundtrack inquiry sent; Soundtrack = third mode

User asked where to send the inquiry and whether Soundtrack belongs under Licensed music or as a
third option. Address: api.support@soundtrack.io (Soundtrack's API terms name it for API access;
partner form at soundtrack.io/partner as the alternative). Recommended a separate **Commercial
(Soundtrack)** mode: the music plays on the venue's Soundtrack player (JukeBar only queues), the
rights come from the venue's business subscription rather than the owner's declaration, and the
payment/approval rules (tips, staff approval, maybe no auto) differ from Licensed. Added to the
mode picker only after Soundtrack answers. User: "ok; sent off the email; let's see if they
respond.." — sent 2026-12-07.

## 2026-12-07 — Personal mode is never on the community map

User: "for personal mode, there is no reason to publish to jukebars.com - this would only be
available to licensed music options" — clarified: "I meant the community aspect, being on the map
and listing out the playlist!". Built (iOS `d1d5359`, Android `5e3f1d7`, relay `5adfdcc`): Personal
mode's name step replaces the map toggle with a note, `listOnMap` is forced off (so the host's
existing unregister call removes any entry), and the relay refuses `/api/map/register` for a
free_only bar (body flag, or the live session's echo for older clients) and drops its entry.
Internet transport itself stays available in Personal mode. Verified on both devices: the iPhone
and tablet entries left the live map when their Personal sessions started.

## 2026-12-07 — B43: Spotify polling fixed; quota recovered

User earlier: "We should also try looking at our app, and not the web API for determining when the
song is ending" and "once we complete our code to use less of the APi...". Done with polling
rather than the App Remote SDK (smaller change, measurable at once): one check 3 s in, then sleep
until ~2.5 s before the reported end (max 60 s), 2 s only while recovering — 7 calls in 6 minutes
on the tablet instead of ~180. After any 429 a shared OkHttp interceptor sends nothing to Spotify
until Retry-After (10 min default for a spent quota), playing songs advance on their known length,
and a song that can't start fails with a new `QUOTA_EXCEEDED` outage reason ("restarting Spotify
won't help"). Found on the way: a 429 body was parsed as a paused player. The quota had recovered
by 14:04 (spent ~06:10). App Remote stays in reserve. The 429 path itself is untested until a real
429 happens (or a test Client ID is made).

## 2026-12-07 — No genre profiling for Personal-mode JukeBars

User: "naturally, no genre profiling either for private jukebars". Profiling was already map-only
(`profile_daemon.py` works from `map_entries.json`), so a Personal bar is never profiled. Added
(`main.py`): leaving the map — `/api/map/unregister`, or the Personal-mode 409 on register — also
deletes `map/{id}/profile.json` from GCS and the cached profile, so an earlier profile isn't kept.
Both test devices' old profiles go on their next Personal session start. pytest 72.

## 2026-12-07 — Each bar brings its own Spotify Client ID (required, no fallback)

User: "I would ask for the bar's own client ID, as I do not want to maintain my own client ID for
potentially hundreds of clients". Spotify's Development Mode limits (quota, 5 users, Premium owner)
are per app, and Extended Quota is organisations-only. Android `459a3d4`: `SpotifyConfig.CLIENT_ID`
removed; the Connect Spotify screen lists the three steps (dashboard → create app with Redirect URI
`spotonjukebar://callback` → copy Client ID), links to the new `jukebars.com/spotify-setup` page
(`7fe1168`), and enables Connect only for a 32-hex ID. `SpotifyAuthManager` stores the ID; a new
ID clears the old tokens; tokens without a stored ID (the old shared app) are ignored, so existing
installs connect once more. Added a "Came back without connecting? Try again" link — backing out
of Spotify's page (e.g. INVALID_CLIENT) used to leave the spinner forever. No fallback to a shared
ID, by design. Tested on the tablet up to Spotify's consent page (the user grants it).

Follow-up, same day: tested end to end on the tablet with the user agreeing on Spotify's page (own
app → playlists → Spotify song plays; End Session keeps the login). Gap found: once logged in the
Connect screen never shows, so the ID couldn't be changed — added "Use a different Spotify app
(Client ID)" on the Spotify Device step (Android `e8e32c2`; logs out, keeps the ID pre-filled).
Spotify's page for a wrong ID says "client_id: Invalid"; the how-to now uses that wording (`ed9c272`).

## 2026-12-07 — B46: Spotify drops an idle tablet from its device list

The first Spotify song of a session failed into the outage screen twice today although the wizard
had just said "Spotify is ready" — an idle background Spotify drops off `/me/player/devices`. Tried
first (reverted): binding to Spotify's media-browser service started its process but didn't
register the device. Offered App Remote SDK (automatic, but every bar would register JukeBar's
package name + signing fingerprint) vs. a check before start; **user chose the check**. Android
`startQueue()` now holds playback behind a "Start Spotify first" dialog (Open Spotify / Check again)
when the device is missing — before Launch Kiosk, so nothing is pinned yet. Mid-session long pauses
still use the existing outage screen.

## 2026-12-07 — Spotify failures skip to local songs (Personal mode)

Testing §8 showed that with back-to-back Spotify songs one blip tripped the outage within 0.3 s.
Asked whether to wait/re-check before the 2nd attempt; user: "We can skip on Spotify as these are
personal playlist not paid ones that we need to honor". Android `PlaybackCoordinator`: when the
queue has local songs, every Spotify failure skips ahead to the next local song and Spotify is
retried after it; Reconnect clears the skip. The outage stays for an all-Spotify queue. Verified
on the tablet (3 failures in a row, no outage; Spotify back → plays again unaided).

## 2026-12-07 — "Spotify isn't responding" warning on every screen

User: "The Spotify down condition should come up as a warning to the player kiosk, and to the admin
screens (and all screens)". Android `PlaybackCoordinator.spotifyUnavailable` (set when a failure
skips to local songs, cleared by the next successful Spotify play or a new queue) → kiosk pill, kiosk
Admin, LAN `/api/nowplaying` (admin/bartender/customer pages) and the relay now-playing push (also
sent on change) → relay `BarSession.spotify_unavailable` on `/nowplaying` (admin, bartender) and
`/display` (customer). Staff wording explains the fix; customers are told Spotify songs may be skipped.
iOS has no Spotify, so iOS pages don't carry it.

## 2026-12-07 — Tablet-only outage testing batch (iPhone away): B47–B51

User: "can you proceed with testing on the android tablet still?" and "I would like to ask you not
to stop to get inputs from me, but go as far as you can with your testing; if you get stuck, get on
a different issue". Ran the §8 Spotify-outage items on a Spotify-only queue. Fixed: B47 skipped
requested songs left "approved" (now "Couldn't play" for a free request's last song), B48 Next/Prev
live during the outage (now 409 + dimmed everywhere, coordinator ignores), B49 offline shown as
"Spotify isn't running" (new OFFLINE reason), B50 Remote Only reconnect (wait up to 10 s for the
device, no Device Protection lock during the staff-authorised Spotify launch, hint to switch back —
JukeBar can't bring itself back: Android blocks background activity starts). Also the wizard's
playlist step no longer mentions local tracks when no folder was picked. Logged open: B51 (a
requested song current < 2 s never marked played). Mac↔tablet LAN traffic was blocked by the router
mid-batch; LAN calls went through `adb forward` instead.

## 2026-12-08 — Tablet batch continued: B51 fixed, long pause, staff outage guide

B51 (request current < 2 s never marked played) fixed: requests are marked played from
`PlaybackCoordinator.onSongStarted`, not the 2 s polls; B47's "Couldn't play" for a free request now
also catches a song that failed within 15 s of starting. Verified on the tablet, plus: 35-min pause
(Up Next, session and QR unchanged; new requests 403 until Play), wrong/empty kiosk PIN rejected,
kiosk portrait "No music to play" (code). Wrote the CLAUDE.md TODO staff guide
`docs/admin_guide_spotify_outage.md` with fresh tablet screenshots.

### 2026-12-08 — Android tablet batch: B52, Summary settings, pinning, admin-PIN wizard
User: "go as far as you can with your testing; if you get stuck, get on a different issue" (iPhone away).
- Bartender PIN set from the kiosk ~27 s after Launch Kiosk: pairing + `/bartender` 200 on the first
  check, 3 of 3 runs.
- App swipe-off: an old LAN admin token gets 401, a fresh login works.
- **B52 (fixed, spotonjukebar `ae283bf`):** the wizard's Summary screen reuses `AdminScreen` but never
  passed `onToggleAcceptingRequests`, so the switch did nothing. Wired to the same save + propagate
  path. iOS isn't affected (its Summary uses the live `AdminView`). Other Summary settings
  (approval, bartender off / new PIN) reached LAN within 4 s.
- Pinning: Back/Recents/Home/swipe-up all stay pinned; End Session unpins cleanly. This Samsung
  shows the "App is pinned" box at every launch.
- Admin PIN via wizard: blank keeps the old PIN; a new PIN (2468) took effect on kiosk, LAN and
  render, and the old one was refused everywhere; set back to 2222 the same way.
- Later the same night (Licensed music mode, since the Spotify login was lost; see below):
  "Currently N" on Android Bar WiFi matched everywhere (3). Free auto-accept played requests in
  order. Pay to bartender: pending → the bartender's Approve sets `approved`/`bartender`/paid; the
  price stays fixed. §6 by origin on Android: kiosk-native, LAN-web and render-born requests
  reviewed from the WiFi admin and render admin API all ended correctly, both in Up Next and in the
  reports. The Android kiosk admin has no request list, by design.
- **Spotify login lost on the tablet (test-script fault, not an app bug):** the helper script ran
  its kiosk End Session taps on a mid-wizard screen and hit "Use a different Spotify app (Client
  ID)", which clears the stored login. Re-connecting shows Spotify's consent page, which is left
  for the user. The script now only runs those taps when the kiosk is showing.

### 2026-12-08 (midday) — both devices back: iOS halves, Local Only, PIN rotation
User: "I reconnected both devies; pls try to continue with them the test plan".
- iPhone rebuilt from `main` (B41 now on the phone: its WiFi bartender page formats with the bar's
  currency; on-screen view needs the user's pairing).
- §6 by origin on iOS (WiFi and render) — kiosk, LAN-web and render-born requests all end correctly
  in Up Next and the reports. Parity note, not changed: the report's `device_id_prefix` is `HOST` /
  `internet` on Android but the requester's name for iOS internet requests.
- Local Only on both platforms: render customer page + the 4 customer-only endpoints 404 over the
  internet; Stripe left on underneath → free auto-accept, Request button shown, caption in Summary
  and live admin; back to Local + Remote restores Stripe. Local Only / Local And Remote ticked.
- Bartender PIN rotation keeps the same bartender QR, new PIN works and the old one is refused (both).
  Relay: Pay-to-bartender toggles work with the bartender PIN unset. Android first-bartender admin flow ✓.
- Blocked: the tablet's Device Protection locks it whenever JukeBar leaves the foreground, so the
  Spotify-based (Personal) runs weren't attempted; iOS 35-min pause inconclusive (another app came
  to the front on the phone).

### 2026-12-08 (afternoon) — iOS long pause ✓, empty catalog live, B53
User: "device protection is off right now on Android; ios has the jukebar up front - pls continue".
- iOS 36-min pause passed (session/QR/Up Next kept, "paused" reason, Play reopens).
- Android empty-catalog-while-running checked live (one-track test folder, deleted, Refresh
  Catalog → "No music to play" portrait + landscape); "—" between songs confirmed.
- **B53** fixed on all three customer pages + iOS status code: a request refused because the bar
  just closed now shows the closed state (basket kept), not "session expired"/"Link expired".
  Judged a bug without asking — the old message told guests to rescan a QR that was still valid.
- Spotify 429 left open: forcing it means deliberately burning the bar's Spotify quota.

### 2026-12-08 (late afternoon) — tablet only: B54, report cleanup, LAN pause
User: "continue testing on the android tablet" (iPhone disconnected).
- **B54** (Android): report rows for a cancelled/denied song had no band/album and showed the
  song's id — `ReportManager` looked songs up only in the live queue, which cancel/deny prunes.
  Now uses `fullCatalog` first (`7b21eec`). iOS uses the saved session catalog (unaffected).
  Side note, not changed: cancelling also removes that song's *filler* copy from the shuffle until
  the next reshuffle.
- Render download → kiosk-side report deleted too (Android ✓); WiFi customer page hides Request on
  pause (Android ✓); render's live "Download CSV" data untouched by report generate/download ✓.

### 2026-12-08 (evening) — render on-screen checks with the user's logins; B55
User: "let me log in; pls open the tabs" / "done".
- Render admin + bartender, both hosts: bartender name in the header (survives reload), "Updated"
  time in the pane, Sessions list auto-refresh both ways, Past Requests badges/status, toggle
  dimming (iOS host). LAN pages not reachable this round (iPhone on another WiFi).
- **B55** (iOS): a request for the currently playing song never flipped to played — fixed.
- Seen, not changed: approving (via API) a request the page already shows as auto-approved
  re-labels it `payment_method: "bartender"`; the page never offers Approve for such a request.

### 2026-12-08 (night) — render PIN round-trip, Android WiFi admin/bartender on screen
User: "pls continue" / "entered it" (signed in on the tablet's WiFi admin and bartender pages).
- Render bartender-PIN round-trip passed on both hosts.
- Android WiFi pages: token survives reload (admin + bartender), bartender name "andy lan – fe",
  Sessions auto-refresh (pair/kill by script), "Currently 3" = kiosk badge 3, Past Requests
  Played/Denied badges match render, Actions tab followed 8 scripted Accepting/mode changes in
  1–6 s with no flicker (the unexplained 2026-12-05 miss did not recur). Ticked those that now
  pass everywhere.
- WiFi admin toggles have no dimmed phase — by design, LAN applies settings synchronously and the
  switch flips when the POST returns (~0.1–0.2 s). Logged as the LAN answer for the dimming item.
- iOS WiFi checks still parked: the iPhone is on a different WiFi network than the Mac.
- Later the same night (user: "phone … is back on the original one" / "phone is connected over USB"):
  iPhone moved to a Bar WiFi session (Licensed, Local + Remote) and the user signed in on its WiFi
  pages → bartender name + reload, Past Requests (💵 HUF400 Played/Denied) and switch behaviour all
  match Android; ticked the bartender-name, Played/Denied and dimming items.

### 2026-12-08 (late night, unattended) — tablet-only bartender-PIN and leftover checks
User: "for now I will disconnect the iphone for the night; if you can do something on the android,
pls proceed, but I wont be able to assist you".
- Android bartender PIN from unset: kiosk Admin clear → no Bartender URL QR, WiFi admin "Off…",
  LAN `/bartender` 404 / pairing 503, the open bartender page says access ended; kiosk Admin set
  3333 → QR back at once (decodes to the LAN bartender URL); the WiFi admin's own settings call
  off/on → page status and the still-open kiosk Admin QR both followed. Plan's old claim that LAN
  admin.html never shows a QR image corrected (its Sessions tab has one since 2026-08-17).
- Ticked: bartender-PIN hashing (code read, all three), render admin/bartender + kiosk-local items
  under the internet-transport section, WiFi `LocalServer` parent item.
- Old End Session routes answer 404 on a live Android LAN session.
- Genre colouring needs List on JukeBar Map (genre poll runs only then) → parked with the map items.
- Not done without the user: a true fresh install (would wipe the tablet's setup).

### 2026-12-09 — with the user: Forgot-PIN, Stripe, map + genres, iPhone bartender PIN; B56, B57
User: "I just reconnected the devices and I am here to assist in proceeding" — picked all four
blocked groups (Stripe test payments, kiosk Forgot-PIN, map listing + genre colours with
permission to list and then unlist, iPhone bartender-PIN round).
- Forgot-PIN, both hosts (user did the device check / Face ID): new PIN works on kiosk, LAN and
  render (render within ~3 s); admin tokens from before the reset → 401 on LAN and render; the open
  WiFi admin page dropped to "Your session ended…". Ticked.
- Stripe, both hosts (user paid on render with the Stripe test card in Link; Claude never typed card
  data): auto-approved/paid with no approve tap, deny/cancel 403, kiosk strip, played, report rows;
  a payment completed after the bar paused still went through. 💳 badge seen on render admin.
- iPhone bartender-PIN round + old End Session routes 404 — same results as the tablet.
- **B56** (relay): profiles were re-read from GCS only inside `/api/map`, so `/genres` never saw a
  new profile unless someone opened /discover. Found because MacLord's daemon (checked by the
  user: running) had written the profile 36 s after listing. Fixed; judged a bug without asking.
- **B57** (Android + relay): a local-folder bar has no playlist name — map entry "", genre poll
  never started, relay session carried a stale Spotify name. One `mapPlaylistName()` ("Playlist"
  default) on Android; relay `/genres` defaults to "Playlist".
- Both bars unlisted again afterwards (switch off in each setup → unregister), as agreed.
- Seen, not changed: unpinning the tablet kiosk by adb locks it (Android's own "PIN before
  unpinning"), so my End-Session script no longer unpins first; MacLord is reachable from the dev
  Mac at 10.171.38.139, not 192.168.0.108.

### 2026-12-09 — Stripe on the WiFi pages moves to jukebars.com/pay
User, on Apple Pay needing the domain registered: "what about the wifi modes??", then "I would
involve our jukebars.com site for https payments - through an api perhaps?" and "yup! I guess this
is a major catch..". Then: "so basically, we just need to instruct the owners how to do this so
they can accept Apple Pay options over their network into their stripe, through our site."
- Problem: the LAN customer pages are `http://192.168…` — Apple Pay/Google Pay never show there,
  and Stripe expects HTTPS with live keys (test keys only warn, which is why tests passed).
- Built `/pay` on render: a static page; the LAN page passes the bar's pk, PaymentIntent client
  secret, bar name and return URL in the `#fragment` (never reaches the server). Hosts unchanged —
  they still create and verify the payment with the bar's own key. Return URL limited to
  private-network http; amount shown from Stripe. Accepted risk noted in CLAUDE.md (a stranger's
  /pay link can only charge into their own Stripe account).
- Rejected: turning Stripe off on WiFi (loses the feature); routing WiFi bars through the relay
  (WiFi mode has no relay session); HTTPS on the LAN (no trusted cert for a local IP).
- Owner step (Apple Pay only): add `jukebars.com` under Stripe Dashboard → Settings → Payments → Payment
  method domains — in both wizards' Stripe step and the ios/android doc pages.
- Verified on both hosts with the user paying; Apple Pay itself still untested (needs the domain
  added in the test Stripe account).
- Later the same day: the user paid with **Apple Pay** on the iPhone (Safari, scanning the tablet
  host's QR on Bar WiFi) — offered on jukebars.com/pay, request added paid on the tablet. The test
  Stripe account already had jukebars.com registered (since 2026-06-14). User pointed out the
  iPhone can't be both host and payer (can't scan its own QR; the app is suspended in the
  background), so the tablet hosted.
- **Google Pay** paid too (user, Chrome on the Mac, tablet host on Bar WiFi). Not offered in
  iPhone Chrome (Apple's engine → Apple Pay only) and hidden while the browser was logged in to
  Link (Stripe shows Link's one-click view instead) — Stripe behaviour, left as is.

### 2026-12-09 — Spotify: B43 tested without spending quota; B58 light fix
User: "push the docs and lets tackle spotify"; after the B58 diagnosis: "I found the error
condition, I unpinned the app, went to spotify started playing a song, then back to our app, and it
continued playing spotify - isnt this our steps for healing the situation?" → "go with the light
option".
- A debug-build-only switch (`adb shell setprop debug.jukebar.fake429 rate:60:1|quota:N:x`) fakes
  one Spotify 429 on the device, so B43 could be verified without burning the quota. All of B43
  passed (silence for Retry-After, advance on known length, quota outage text).
- B58: Android 14+ won't let a background Spotify restart its foreground service when told to play
  remotely — silent, then gone from Connect. Likely root cause of the 2026-12-07 outages too.
  Light fix: session start requires Spotify actually playing; long-pause (>~10 min, measured) and
  quota recoveries are the documented manual step. Rejected for now: Spotify App Remote SDK
  (bigger change; Spotify is Personal mode only), JukeBar sending a media Play key (tested: Spotify
  got audio focus but stayed paused and off Connect).
- Also answered (no code): paying Artisjus/EJI doesn't permit Spotify/Apple Music/YouTube Music in
  a venue — their consumer terms forbid it; CDs and owned files are fine; iTunes purchases are
  "personal use" under Apple's terms (offered to reword the iOS Licensed-mode text — pending).

### 2026-12-09 — A7 re-run with free requests; B59, B60
User: "start a fresh session and do A7".
- A7 passed with free requests (Personal mode). The outage was made with the debug 429 switch +
  render Next instead of force-stopping Spotify, so recovery needed no device PIN.
- B59 (all three backends): approval = payment, even at price 0 → approved free requests became
  "paid" and couldn't be cancelled. Judged a bug without asking (CLAUDE.md: Cancel exists for free
  requests; nothing was paid). Fix: mark paid only when price > 0.
- B60 (Android): `isPlaying` set after starting the song overwrote a synchronous outage trip →
  requests accepted during a rate-limit outage. Fixed by setting it before.
- B59 verified on the iPhone the same day (user: "do the B59"): Personal-mode sessions on Internet
  (render approve → host) and Bar WiFi (LAN approve) — approved free requests stay free and Cancel works.

### 2026-12-09 — unattended batch: §6/§7/§11 closed, Stripe minimum enforced, B61
User: "pls" (go through the open items unattended).
- §6/§7/§11 and End Session/pause (iOS) closed with today's runs; Past Requests (B55) and render's
  "No report created" feedback confirmed.
- STRIPE_MINIMUMS: decided without asking (a price Stripe can't charge is never useful) — both
  wizards now refuse it while Stripe is on. Found and fixed with it: iOS keyboard Done vanished once
  the currency row scrolled off, so the price fields' number pad couldn't be closed.
- B61: manual Accepting toggle on the bartender pages in Auto mode stuck pending and closed requests
  every sync — now refused in Auto (409) everywhere, toggle greyed out; WiFi bartender pages read
  settings from /api/catalog instead of the customer-facing /api/nowplaying.
- Parked for the user: iOS Apple Music offline test (§8, needs the phone's network switched off);
  A8/§13 iOS on WiFi (phone unplugged); a few looks on screen.

### 2026-12-09 — iPhone back: B61 on iOS, A8 on WiFi, B62
User: "ok; phone is connected again; pls continue".
- B61 verified on the iPhone's WiFi server (409 in Auto, Manual + off in one call applies).
- A8 iOS on Bar WiFi: listed and coloured. The first read showed it "live" from a stale relay
  session (phone unplugged mid Internet session → app restarted into the wizard, no End Session).
- B62 (relay), fixed without asking — the docstring already says live means "polled within 5
  minutes" by the host: `/display` polls (every open customer page, every 5 s), customer calls and
  PIN logins refreshed `last_seen`, so a dead host stayed live and escaped the 2 h cleanup while a
  customer tab was open. Now only host sync / now-playing push count.
- Not changed, for the user to decide: an orphaned relay session (host killed without End
  Session) still accepts customer requests, Stripe included, until the cleanup sweep 2 h after the
  host's last sync. Option: refuse new requests (and Stripe) once the host hasn't synced for
  `BAR_TIMEOUT_SECONDS` (5 min).

### 2026-12-09 — §8 iOS offline test
User: "ok; turn it off" (the iPhone's network). Personal mode, Favorite Songs, Airplane Mode for
16 min: everything kept playing, including Apple Music songs (downloaded to the phone). A
non-downloaded stream offline wasn't reached; left open, no code change. Network restored.

### 2026-12-09 — End Session lockouts (B63), map pie (B64), no-uplink map registration
User: "go, and 6 too" (items 1–4 + the no-internet map test).
- §15 LAN End Session: both hosts drop logins; iOS kept bartender PIN lockouts into the next
  session (B63) — fixed to match Android/relay without asking (the plan item expects a clear).
- iOS wizard PIN: blank keeps it, mismatch blocked, change works; set back to 2222.
- Map pie (B64): genres past the top 10 now go to "other", so the pie is a full circle. The home
  server's profile_daemon needs a pull + restart to use it for new per-playlist pies.
- No-uplink map registration (tablet has no hotspot hardware: WiFi off + "Use Android Hotspot"):
  fails quietly, everything else works; no retry until the next session — left as is.
- §13 "genre colour only on Internet" closed as outdated (A8 rewording).

### 2026-12-10 — Silent host closes its relay session to new requests (B65)
User: "yes, build the stale-session block". After 5 min (`BAR_TIMEOUT_SECONDS`) without a host
sync/now-playing push, the relay refuses new requests and payment intents (403 "Not accepting",
`closed_reason: "offline"`, customer.html explains). A payment that already succeeded is still
recorded, like the paused rule. Raw `accepting_requests` (admin toggle) untouched; a sync reopens.
Relay-only: a LAN host is never silent to itself, so the LAN pages and kiosks need nothing.
- Follow-up (user, 2026-12-10: "If the customer page knows the bar is offline … we should hide
  the currently playing song, since nothing is playing"): `/display` sends `now_playing: null`
  while the host is silent. Up Next is left as is (the host's queue, back when it returns).

### 2026-12-10 — Report pickup from another network; View deletes too
User (after downloading on the iPhone over mobile data): "report disappears from list (even though
on the popup I selected View and not download) … this could be documented: do not just view, but
also download for your records". Any fetch of a render report is the one-time pickup (relay copy
deleted, `delete_report` queued for the kiosk), so View leaves no copy. Render admin's Kiosk
Reports caption now says to save the file (Download, not View). Behaviour unchanged.

### 2026-12-10 — iOS kiosk without WiFi at session start (B66)
User: "should be fixed" (about the stuck "Starting up…" cover). First attempt only changed the cover's
text to "Waiting for the network…"; replaced by the real fix: a Bar WiFi session started without a
network runs the kiosk without QR (like a fresh launch) and the server starts when the WiFi returns.

### 2026-12-10 — §10 look and feel pass
Screenshots of all 13 surfaces (both hosts; web pages all in iPhone Safari). Fixed without asking
(standing rules): Android WiFi bartender header all caps → mixed case like iOS/render (user: "prefer
mixed case, not all caps"); "Both off" payments note always visible on the 4 WiFi pages (CLAUDE.md
rule; they still hid it reactively). Left for the user: render vs WiFi customer main screen, admin
Now Playing card, Reports tab layout, Turn Off Bartender Access colour, render admin header wrap.

### 2026-12-10 — Spotify Developer Terms (8 Dec 2026) review
User pasted the new terms and asked whether they make development harder or easier. New or sharper
points: personal use only (III.1, already our Personal-mode rule); no Spotify Content (track names,
cover art, playlists) into AI coding tools (IV.4), so Claude no longer reads Spotify screens/logs;
TLS for content in transit and tokens encrypted at rest (Annex II); easy disconnect + delete within
5 days (V.8); end-user agreement + privacy policy (V.11–12); "one Security Code per SDA" (VI.1.2)
makes the per-bar Client ID a grey area. User: "Remember that bars would never use spotify - only
personal setting. And for this hotspot and internet are fine. We could even drop the wifi option."
So Spotify (Personal mode) on hotspot (the device's own WPA2 network, not a shared bar network) and
internet (HTTPS) is accepted; dropping the WiFi transport for Personal/Spotify is under consideration.

### 2026-12-10 — Personal mode: no Bar WiFi on Android, no reports anywhere
User: "Drop wifi on android only for personal use. Also no reports are needed for personal use on
any platform." Android wizard's network step hides the Bar WiFi card in Personal mode with a note
(hotspot = the device's own network, internet = HTTPS; see the Spotify terms entry above). Reports:
one gate per platform in the generation function (Android `ReportManager.generateReport`, iOS
`LocalStorage.archiveSession`) so every trigger — button, session end, render's generate_report —
makes nothing; relay refuses `reports/generate` with 409 `free_only`
(`test_free_only_makes_no_reports`); kiosk Admin Reports section and the Reports tab on render +
both WiFi admin pages are hidden. Report files left from an earlier Licensed session stay on the
device and show again in the next Licensed session.

### 2026-12-11 — Leftover session archived under its own mode (iOS)
Found while testing "no reports in Personal mode": iOS `AppState` saved the new session's config
before `LocalStorage.startNewSession()` archived a session left over from an app restart, and
`archiveSession()` reads the saved config — so that Licensed session's report was silently skipped
when the new session was Personal (and would have carried the new bar name). Swapped the order
(JukeBar `b58b366`); verified live. Android has no leftover-archive path (a restarted app resumes
its session).

### 2026-12-11 — Spotify login encrypted at rest (Android)
User: "pls do" (token encryption from the Spotify terms review). `SpotifyAuthManager` now uses
`EncryptedSharedPreferences` ("spotify_auth_secure", same scheme as `setup_secrets`); an existing
plain "spotify_auth" login is moved over once and the plain file deleted — verified on the tablet:
"Moved Spotify login to encrypted storage", the wizard still went to the Spotify device step (no
Connect screen) before and after a force-stop. Both encrypted files are now excluded from Auto
Backup and device transfer: their Keystore key never travels, so a restored copy couldn't be
opened (the Stripe secret file had the same latent risk); an unreadable Spotify file is recreated
empty (connect again) instead of crashing. spotonjukebar `32acbbf`.

### 2026-12-11 — Render admin/bartender header no longer grows while scrolling
User: "pls do" (§10 item 5). The bar name was sized `clamp(…, 3.2dvh, …)`; `dvh` tracks the
visible viewport, which grows as iPhone Safari's toolbar collapses on scroll, so the title grew and
wrapped. Now width-based like the WiFi pages (admin `clamp(14px, 3.5vw, 19px)`, bartender
`clamp(15px, 4vw, 21px)`). Customer pages keep `dvh` — full-screen layouts, same as the WiFi pages.

### 2026-12-11 — Disconnect Spotify (Android); cleared playlist deleted
User: "next task pls" (from the Spotify-terms follow-ups: an easy disconnect with the data
deleted, Developer Terms V.8). The wizard's Spotify device step gets "Disconnect Spotify" (red,
confirm dialog): `SpotifyAuthManager.disconnect()` clears the whole encrypted file (tokens, PKCE
verifier, Client ID), the chosen playlist is dropped, and the dialog points to
spotify.com/account/apps for removing access on Spotify's side. Found on the way: a cleared
playlist (Skip Spotify, picking Licensed, now Disconnect) was only cleared in memory and came back
from `setup_state` on every launch — verified on the tablet (restored "set" after a session that
skipped Spotify). Not played: the app always restarts at the wizard, whose every path clears or
shows it. Now removed on save; verified (relaunch → empty). Disconnect itself not tapped on the
tablet (it would drop the user's real login; reconnecting needs the Client ID + Spotify login).
spotonjukebar `f088cac`.

### 2026-12-11 — "Disconnect Spotify" renamed
User: "why would I need to ever log out of spotify on the device that I have jukebar installed
on? The owner can independently have spotify and use it..?" — right: the button only removes
JukeBar's own permission (token + Client ID + playlist), never the Spotify app's login. Renamed to
"Remove JukeBar's Spotify access"; the dialog starts "Your Spotify app stays logged in." User:
"yes pls". Checked on the tablet (dialog opened and cancelled). spotonjukebar commit after f088cac.

### 2026-12-11 — Staff text look: DM Sans, bigger and brighter (all admin/bartender/wizard surfaces)
User: "on the admin surfaces ... the fonts for the descriptive text are quite small and unreadable"
and "I would refer to YOUR Claude on iphone look ... closer to that". Built a comparison page
(claude.ai artifact "JukeBar admin text options"), iterated with the user to: **DM Sans** (option F
— "go with F ... this is a nice readable font"; "good! we have our text look!"); section headers
light capitals in grapefruit yellow `#ffd47a` (user: capitals, non-bold, "more yellowish
grapefruit", "leaner but a bit bigger" → 22px weight 300); setting titles bold JukeBar orange
`#fda185` 21px; descriptions regular 20.5px near-white (90%) — sized after comparing screenshots
with the Claude app at the user's own (enlarged) iPhone text size. Warnings stay yellow.
Applied: render `static/jb-type.css` + `static/fonts/` (admin.html, bartender.html); the four WiFi
pages embed the font as base64 (no internet on hotspot); Android `ui/theme/StaffType.kt` (bundled
TTFs, Admin + `StaffText` wrapper scaling the wizard's text 1.3×); iOS `DMSansFont.swift`
(embedded like Bubblegum Sans, sizes from iOS defaults via Dynamic Type `relativeTo:` — fixed
sizes came out far too large at the user's accessibility text size). Customer screens untouched.
Inconsistencies decided one by one during the work (user picked the recommendation each time):
1. Render bartender Actions now match admin: cards, "PAYMENTS" header (was "Payment Mode"),
   admin's "Both off: all requests auto-accepted for free" in yellow (was red, other wording) —
   also on both WiFi bartender pages.
2. WiFi admin Actions cards get PAYMENTS / REQUESTS / BARTENDER ACCESS headers like render.
3. Kiosk Admin section headers drop their emoji (💳 🚫 🍸 🔒) to match the web pages.
Commits: jukebarweb 2ccc22d + bartender follow-up; JukeBar WiFi pages + f32cc31; spotonjukebar
f73a762, 7e55aa8.

### 2026-12-11 — Render bandwidth: album art out of the polls
Render warned the workspace passed 70% of the Hobby plan's 5 GB (4.25 GB by Dec 11; 3.79 GB HTTP
responses). Dashboard: jukebarweb is essentially all of it (concertsnearby/philbook ~0), hourly
spikes of 100–300 MB on test days, 143k requests/week. Cause: both hosts embed the current cover as
`artwork_data_url` (~25 KB) in now_playing, and `/display`, `/nowplaying` and `/requests` re-sent it
every 5 s to every open page (~40 MB/h per admin page, ~20 MB/h per customer page). User: "yes pls"
to fixing. The relay now strips it into `BarSession.artwork` (current + previous song) and puts
`art_url` → `GET /api/bar/{id}/art/{hash}` (cached a day, immutable) in now_playing; the three
pages prefer `art_url`. Verified on production with a throwaway host: /display 371 bytes (was
~31 KB), picture served once. No app change needed (the LAN servers already had
`/api/nowplaying/artwork`). Also: I close jukebars.com tabs when not testing. Commit 7d4b9ad.
Follow-up the same day (user: "is there any more opp to minimize the poll size further? … This will
add up if there are many users"): measured a busy bar locally — /display ~360 B (~250 B gzipped),
/requests ~1 KB (~520 B gzipped); Cloudflare already gzips, and ~600 B of response headers per
call now outweigh the JSON, so trimming field names isn't worth it. What helped instead: the staff
pages' second 5 s poll (/nowplaying) is folded into /requests (halves their calls), and all three
pages poll once a minute while hidden, at once when shown again (commit bce47d6). iOS Admin and
wizard on/off switches made coral too ("yes, have the buttons the same color - coral", b0d2bab).

### 2026-12-11 — Fingerprint + long poll; hidden tabs stop
User proposed per-bar incrementing version IDs so unchanged polls get no data. Agreed in principle
("Fingerprint I agree"), built as a hash of the answer instead of a counter (no path can forget a
bump; restarts can't confuse it), plus long polling (user: "build both"): `/display` and
`/requests` with `?v=…&wait=1` hold up to 25 s and answer 204 when nothing changed; host
sync/now-playing, register/unregister and any POST under `/api/bar/{id}/` wake them. Hidden tabs
send nothing (user: "stop polling completely when hidden"). Verified locally in the browser
(customer + admin update instantly, idle hold ends 204 at 25 s) and on production (204 at 25.2 s).
Commits 279ea0d, b10f692. Scale estimate given to the user: ~0.55 KB relay memory per catalog
song (measured), ~1,000 live internet-mode bars fit the 512 MB Starter plan; beyond a few thousand
the single-process in-memory relay needs sharding (see the reply on multiple servers).

### 2026-12-11 — Map live dot: session start → End Session, every transport
User: "do it now; we should let bars on wifi/hotspot put themselves on the map too" (after
"for a crashed kiosk, we can assume it to remain live… Map only hears of starting sessions and
ending sessions"). Before, `is_live` came from relay syncs, so WiFi/hotspot bars were never live.
Now `MapEntry.live` (persisted) is set by map register (both apps call it at every session start)
and cleared by `POST /api/map/session_end` (new; iOS `resetSetup()`, Android `restartSession()`/
`resetSetup()` → `endMapSession()`, only when listed, 3 tries) or host unregister. No bandwidth
change (liveness was in-memory before too). Relay c969ad8, Android 2f25551, iOS fe85081.
Tested on the iPhone the same day (user asked): Licensed mode, Bar WiFi, playlist M.J., "List on
JukeBar map" on → jukebars.com/api/map showed "Iosbp" LIVE right after setup; kiosk Admin → End
Session → offline within seconds, still listed (last seen 15:30). Android not run on the device.

### 2026-12-11 — Commercial (Soundtrack) mode: start building
User signed up for Soundtrack (trial, account "jukebars.com") for development and wants the
bartender-approved flow built and ready, without waiting for Soundtrack's email answer. Queueing
and "play songs in any order" come with Soundtrack **Unlimited** (EUR 26/zone/month), not
Essential (checkout page, not changed). Decisions (user): customers browse **the bar's chosen
Soundtrack playlist(s)**, not all of Soundtrack; **iOS and Android together** with all web surfaces.
API facts (developer.soundtrack.io, read 2026-12-11): GraphQL `https://api.soundtrack.io/v2`,
`Authorization: Basic <token>` (token from app Settings → API, must stay secret — so it lives on
the host device, never in web pages); `soundZoneQueueTracks(input: {soundZone, tracks, immediate,
clearQueuedTracks})`; `nowPlaying(soundZone)` / `nowPlayingUpdate` subscription; `Playlist.tracks`;
`SoundZone.playback.upcoming` (experimental); rate limit 200 burst then 30/s. Docs: staff may
change a zone's music, visitors may not control playback, showing what's playing is fine.
Terms (13 Sep 2024): no separate charge for Soundtrack content (→ no paid requests; tips stay
separate), cache metadata/cover art only as needed, link metadata back to Soundtrack and carry a
Soundtrack trademark, register the app via api.support@soundtrack.io, users must be able to
disconnect their Soundtrack account. Open: whether a visitor request form feeding staff approval
is OK (asked in the 2026-12-07 email).

### 2026-12-11 — Two store apps: JukeBar and JukeBar Venue
User: "yes, two apps; keep local files in personal too; as the app does not have its payment
service in the app, but through render, I would question whether this is considered in-app".
Reasons given: personal-only music services vs venue features in one listing, different prices,
clearer listings, smaller review surface. Payments: no card payment happens in either app (Stripe
on jukebars.com in the customer's browser; kiosk only "pay the bartender"), so not IAP — the
customer isn't the app's user and the service is consumed at the venue. Built: Android flavors
(0ccb3a0), iOS Venue configurations (see JukeBar repo log). All four builds checked for id/name.

### 2026-12-11 — Personal / Venue mode shape (decided, not built yet)
User: Personal is a home / private get-together setting, never a business. "I do not see any issues
with personal usage letting their users on through wifi - that means giving them the pwd to their
own wifi." Decided:
- **Personal (JukeBar app):** Apple Music (iOS), Spotify (Android) and own music files, all free;
  no Stripe, no map, no reports; approval stays available but done by the admin (kiosk or WiFi
  admin page) — **no bartender page**; **no internet transport** (user doesn't want personal users
  on the render deployment); transports = the owner's own password-protected WiFi or hotspot.
  WiFi comes back on Android Personal. Spotify's Annex II literally asks for TLS 1.2+ for Spotify
  Content in transit, and its definition of Spotify Content includes metadata and cover art
  obtained through the Spotify Platform, even if the same facts are public elsewhere — so plain
  http on a private WPA2 network (WiFi or hotspot alike) is a small, accepted gap from the letter;
  per-device https certificates (Plex-style, `<id>.local.jukebars.com`) would close it later.
- **Venue (JukeBar Venue app), two modes:** **Licensed** = own MP3s only, card / bartender / free
  payments, optional map (today's mode). **Commercial** = Soundtrack + own MP3s mixed (like Android
  Personal mixes Spotify + own files), bartender approval + voluntary tips, no song payments;
  map listing optional. Own files in Commercial still need the venue's own performance licence
  (declaration step), since Soundtrack's licence covers only its catalogue.
- Addendum (user, same day): Personal keeps **auto-accept** as well as admin approval, and the
  auto-manage Stop at / Resume at limits apply there too. Venue keeps admin **and** bartender
  pages, and keeps WiFi/hotspot (e.g. a cellar party with no internet: own MP3s free or pay the
  bartender; card payments need internet). Soundtrack dev token goes in
  `~/.config/jukebar/soundtrack_token` (chmod 600, outside every repo), never in chat or git.

### 2026-12-11 — Soundtrack API first contact (dev account)
User: "yes, go ahead with both" (read a playlist, queue one song). The API credential works alone
as `Authorization: Basic <token>` (username not needed). Account giffyworks (HU), one paired zone
on the web player, playing "Happy Hour Hits" (shuffle). Read the playlist's tracks (id, title,
artists, album, durationMs, explicit, 300×300 art URL on i.soundcdn.com; `market` required for
`trackStatistics`). `soundZoneQueueTracks(immediate:false)` with one track → `status: ok`.
`nowPlaying` returned null track/startedAt for the web player even while playing — to check
(another player type, or the `nowPlayingUpdate` subscription) before relying on it.
- Follow-up (same day, user shared developer.soundtrack.io): `nowPlaying` and `playbackHistory`
  both empty for the web-player zone while it reports "playing" — undocumented; check with the
  phone/desktop player. Live updates: `nowPlayingUpdate` subscription over
  `wss://api.soundtrack.io/v2/graphql-transport-ws` (token in `connection_init`), re-query on
  reconnect. No documented way to read the upcoming queue. Queueing needs Unlimited Music
  Control. Brand rules that shape the Commercial UI: Soundtrack full logo on now-playing screens,
  the Soundtrack symbol on each Soundtrack song in a mixed list (our own-MP3 mix), artwork shown
  untouched (4 px corners on phones/tablets, no crop/tint/overlay), "song" not "track", E badge for explicit,
  no "Soundtrack" in our app name, no "Powered by Soundtrack". Docs say "don't let visitors
  control the music directly" — staff approval still to be confirmed by Soundtrack (inquiry of
  2026-12-07 pending).
- **Verified end to end (same day, user's browser player playing "Favorite Songs"):**
  `nowPlaying` works once the player is actually playing (title, artists, startedAt; the earlier
  nulls were a silent leftover web player). Queued "Brasileirinho" (Nilze Carvalho) with
  `immediate:false` at 18:28:06Z; it started at 18:30:18Z right after the current song ended, as
  reported by `nowPlaying`. Playlist read (20 songs) worked too. The core Commercial flow
  (list bar playlist → staff approve → queue next → see it playing) works with the API.
- **Queue reordering verified (same day):** `soundZoneQueueTracks` with `clearQueuedTracks:true`
  and the full ordered list puts a new song first without interrupting the current one (user saw
  Broncho, then The Bug Club, at the top of Upcoming). Design: JukeBar keeps Up Next as truth and
  re-sends the whole ordered list to Soundtrack whenever it changes; `immediate:true` (cut the
  current song) not used.

### 2026-12-11 — Commercial: own files keep payments and auto-accept
User: "there should be auto-accept and card payments for own files; so when they use only uploaded
music (and no soundtrack - as is the option with Spotify right now), then they can auto-accept CC
paid requests". Rules now per song source: Soundtrack songs = staff approval, free; own files = all
Licensed options; a request containing any Soundtrack song follows the Soundtrack rules. Proposed
to the user: one Venue mode with Soundtrack as an optional add-on (like Spotify in Android Personal)
instead of separate Licensed/Commercial modes. `docs/commercial_mode_design.md` updated.
- Superseded the same day. User: "I think it is rather silly to have some songs paid, while others
  free, depending on where they come from" → **two Venue modes**: Commercial = Soundtrack +
  optional own files, all requests free and staff-approved (tips the only money); Licensed = own
  files only, no restriction on payments or auto-accept. Design doc updated back to two modes.
- Same day, user: "the kiosk plays the music in all cases"; card tips through the app (jukebars.com)
  and cash through the bar, "tip the bar" on every Venue surface in both Venue modes, never in the
  Personal app; zone/playlist choice should work like picking a playlist. Clarified to the user: a
  zone is a player location, not a playlist — the wizard auto-picks the zone and lets the owner
  pick a library playlist, which JukeBar sets on the zone; the kiosk device must also run a
  Soundtrack player (their app) because the API only controls a player, it can't stream audio.
- Same day, user: zones are a new concept — a company may have several and we must be able to
  pick one (wizard lists all, auto-picks only one; playlists come from the company library and
  any zone plays any of them). New feature for every mode: **staff add songs** into the mix
  (straight to Up Next, approved, free). User is not concerned about Soundtrack's visitor-control
  rule: staff approval/ordering + playlist shuffle + owner-added songs is not guests directly
  controlling playback — build goes ahead without waiting for Soundtrack's reply.
- Same day, user: "bartenders too; end by default with play next option" — Add songs on admin and
  bartender surfaces; end of Up Next by default, Play next as an option.

### 2026-12-11 — Staff "Add songs" built (all modes, 8 staff surfaces)
User: "yes, go with this; even less direct customer control of the playlist, and also a way to
re-play a song that someone is complaining was cut off, etc, without them having to refund or
re-request". Reuses the customer pages: Add songs on render/Wi-Fi admin + bartender opens the
customer page in staff mode in the same tab (token from sessionStorage); kiosk Admin (iOS
AdminView, Android AdminScreen) opens the existing song browser in staff mode. Staff orders are
free, approved at once, outside the guest gates; Play next = jump. Relay `_staff_request()` +
`staff` on `new_requests`; Android `handleStaffRequest`/RelayService adoption; iOS LocalServer +
`processIncomingRequests`. Tests: `tests/test_staff_requests.py` (6), suite 97 passed. Local
browser test on the render pages passed (bartender → Add songs → Play next → back, still signed
in; relay recorded Barbara, free, approved, jump). Both apps build; device tests pending (iPhone:
WDA timed out enabling automation — needs the phone unlocked). Commits: jukebarweb 0bf6fbc,
Android 57dceb4, iOS ee1e70f (pushed).

### 2026-12-14 — Personal mode: WiFi + hotspot only, no bartender role (built)
Build-order step 1 of the 2026-12-11 Personal/Venue shape. User: "I do not want to support personal
users on the render deployment"; "I do not see any issues with personal usage letting their users
on through wifi".
- Network step (Android `NetworkModeStep.kt`, iOS `NetworkGateView.swift`): Personal shows Bar
  WiFi + Hotspot, no Internet / Relay card. Android's WiFi card is back (removed 2026-12-10). A
  saved Internet choice becomes hotspot (Android `withMusicRights`) / unset (iOS `AppState.init`).
- Relay `host_register()` refuses `free_only` (409); the free_only sync/Stripe/report guards stay
  as defence in depth.
- No bartender role: `withMusicRights` (Android) / `startSession` (iOS) clear the bartender PIN;
  kiosk Admin's Bartender Access section and the WiFi admin page's Bartender Access + Active
  Bartender Sessions cards are hidden; both LAN servers refuse `bartender_pin` with 409
  `free_only`. The approval toggle reads "Approve each request (free)" everywhere; the admin
  approves on the WiFi admin page (the kiosk-native Admin has no approve list on either platform —
  noted, not built).
- Relay tests: 98 pass (new `test_personal_register_is_refused`).

### 2026-12-14 — Edition logos and info pages
User: "On the current logo, I would like to have in the middle a double music note in dark red for
the commercial edition, and a single music note in black for the personal edition", then after
previews: bigger notes over the slices (not on white), a bit smaller but fatter, Venue note nudged
left, Personal note the same dark red and slightly narrower — "these are the winners". Then:
"propagate them to all surfaces, and info pages (… explain in detail what each version is capable
of, listing their typical use cases)".
- Geometry lives once in `docs/brand/notes.py`; generators write every platform's assets (see
  CLAUDE.md "Edition logos"). iOS Venue configs now use `AppIcon-Venue`; Android flavors override
  the launcher foreground and legacy mipmaps.
- In-app logos overlay a non-spinning note on the spinning grapefruit (iOS `GrapefruitLogoView`,
  Android `GrapefruitLogo`); web pages get the same via a small generated script (render pages
  double — Personal never uses the relay; WiFi customer/admin read `free_only` from the host).
- `jukebars.com/favicon.svg` and the home page keep the plain grapefruit (the site covers both
  apps); `static/index.html` has the user's own uncommitted edits, so no links were added there.
- New info pages `/personal` and `/venue`; the iOS and Android guides link to them.

### 2026-12-14 — Soundtrack web player in Chrome on the kiosk tablet (test)
User: "which one is simpler … their own soundtrack downloaded and logged in, or through chrome?"
Tested on the Galaxy Tab (Android), zone giffyworks switched to the tablet's Chrome ("This
browser", user OK'd disconnecting the Mac's web player — players belong on the device hosts only),
all control over the API:
- Works with JukeBar in front: queue (`soundZoneQueueTracks`) + skip played the queued song from
  the background tab; continuous play kept going for 8 min across 3 songs; `nowPlaying` followed.
- `skipTrack` answers "Resource unavailable" but **does skip** — confirm via `nowPlaying`, never
  retry (also first seen with Chrome in front).
- **Pause works in the background, play does not**: Chrome stayed PAUSED on two `play` calls with
  JukeBar in front, and resumed at once on the same call with Chrome in front (browser media rules).
  The website's own song previews aren't the zone's player (API sees nothing).
- Conclusion: the web player can't serve Commercial mode on the kiosk — mixing own files needs
  pause → kiosk plays → **play**, and staff Pause/Play needs it too. Next: the Soundtrack Android
  app, then the iPhone (app; Safari expected to be worse).

### 2026-12-14 — Soundtrack Android app on the kiosk tablet (test) → the app is the kiosk player
Zone switched to the Soundtrack app ("Yes, take over playback"; device "Laszlo's Tab A9+"). With
JukeBar in front, all over the API: pause → play ✓ (twice, incl. after 30 s), queue + skip played
the queued song ✓ (no false "unavailable" from the app), and the own-file mix ✓ — API pause →
another app plays a local song (takes audio focus; simulated with Chrome since the tablet still
had the old JukeBar build) → stopped → API play with JukeBar in front → the Soundtrack app resumed
the same song. Decision: Commercial mode needs the Soundtrack app on the kiosk; the wizard should
say so (install, sign in, connect the zone, "take over playback"). Still to test: the real JukeBar
own-file player, Screen Pinning, the iPhone app.

### 2026-12-14 — Commercial mode (Soundtrack) built: relay + Android venue, first tablet tests
User: "go!" (build Commercial after the Personal fixes). Built: relay `music_mode` (Stripe and
auto-accept refused 409 `commercial`, prices 0, `tests/test_commercial.py`); Android venue third
mode "Soundtrack + own music" (declaration, Soundtrack step: paste credential → company, zone,
playlist; credential in the encrypted `setup_secrets` prefs, already excluded from backups;
Disconnect button), own files optional, no approval/pricing steps (approval always on, free).
Playback: the zone plays its playlist as filler; JukeBar's queue is [now playing] + requested songs;
every Up Next change re-sends the Soundtrack songs up to the next own file
(`soundZoneQueueTracks`, clear, never immediate), one send at a time. Now playing is **polled**
(`nowPlaying` every ≤5 s, every 1 s near a song's end) instead of the `nowPlayingUpdate`
subscription — simpler, well under the rate limit; the subscription stays an option. Own file next:
pause the zone when its next song starts, play the file, then queue + skip + play. User pasted the
credential on the tablet themselves (a real API credential is never typed by Claude).
Tablet results (WiFi): order, move-up, cancel, own-file mix (~2.4 s of the zone's next song heard),
pause/play, End Session all pass — see test plan §18. Found B67: playlists contain songs not
licensed in the company's country (33/206 in HU) which Soundtrack accepts into the queue but never
plays → catalog filtered by `isAvailable(market)`.

## 2026-12-14 — Edition split, phase 1 (Android)

User: "also worth thinking of - if not already - to separate common, personal, venue artifacts so
that future builds, testing, and working on issues is easier, and we can easily deploy an update
to the product after fixes" — then chose "after Commercial screens" for the timing, and "go".

- Found: both apps were built from `app/src/main` only (flavors held just the icons), 15 files
  checked the edition at run time, both apps were version 1.0 (build 1), no release signing.
- Done (spotonjukebar `6fd4af1`): Soundtrack code + wizard step + logo drawables moved to
  `app/src/venue`; shared code uses `playback/MusicZone` + `EditionFeatures` (Personal's returns
  null / draws nothing). Verified: Personal APK has no `SoundtrackClient`/`ZoneEvents` classes;
  Venue Commercial session on the tablet works (173 songs, subscription, logo); Personal app opens
  at its declaration screen; both unit-test suites pass.
- `versions.properties` (per-edition versionCode/versionName), optional upload-key signing read
  from `~/.gradle/gradle.properties`, `RELEASE.md` (which edition a fix affects, release steps).
- Test plan sections tagged by edition; tracker gained an edition filter.
- Phase 2 left for later, with its own test pass: Spotify → personal, Stripe → venue — both run
  through PlaybackCoordinator, LocalServer and the relay client, so moving them is a real
  refactor, not a file move.

## 2026-12-14 — Edition split, phase 2 (Android), before going live

User asked whether the earlier suggestion meant going live with the mixed codebase and cleaning
up in a later update. I recommended doing phase 2 first (Spotify code in the business app is hard
to explain to Spotify or a store reviewer; testing the final code once is cheaper). User: "I agree;
separate out, then continue with full test."

- spotonjukebar `0f99de8`: `streaming/Streaming` + `NoStreaming` (shared); Spotify client, login,
  Connect/Device/Playlist screens, the two Spotify SDK AARs (`personalImplementation`) and the
  `spotonjukebar://callback` intent filter + Spotify `LoginActivity` (`src/personal/AndroidManifest.xml`)
  → Personal only. `payments/CardPayments` + `NoCardPayments` (shared); `StripePayments` (the
  exact create/verify calls from LocalServer, same error codes) and `PricingStep` → Venue only.
- Found while smoke-testing: kiosk Admin showed "Re-attach to Spotify" in every non-Soundtrack
  session, incl. Venue Licensed music — now only when the session has Spotify songs
  (`PlaybackCoordinator.usesSpotify`).
- Tests: plan §19 X1–X7. Open: a real Stripe payment (user enters the test keys), a Spotify
  session (user), and whether Personal should hide its disabled Stripe row.

## 2026-12-14 — Personal mode: no Stripe row

User: "yes, hide the option (in parenthesis, you could leave that in the venue version, accepting
CC payments for own licensed music is possible (upsell opp..)". Personal mode (= the Personal app)
now hides the Stripe row on the kiosk wizard, kiosk Admin and WiFi admin page, iOS and Android
(spotonjukebar `6a13c39`, JukeBar `9cd59cf`); Venue unchanged. With one switch left, the
auto-accept note says "Approval off" instead of "Both off". Bartender pages untouched (Personal has
no bartender role); render never runs Personal.

## 2026-12-14 — Unattended Android test round (B70, B71)

User: "pls go as far as you can go unassisted!"

- §18 F2 (kiosk offline, WiFi toggling approved earlier): found **B70** — offline, an approved own
  file never played (JukeBar only hands over when it sees the zone change songs). Fixed with
  transient audio focus once the zone's known song has run out: Android pauses the Soundtrack
  player locally and resumes it afterwards. Chosen over an API pause because the API is exactly
  what's unreachable; online behaviour unchanged.
- **B71** — Back on an unpinned kiosk could close the activity and so end the session (when JukeBar
  wasn't opened from the home screen). Back now always backgrounds JukeBar.
- E5 on the WiFi customer page ✓; E7 wording ✓ (folder counts now "songs"); §15 bartender QR
  on/off on the kiosk ✓; §16 defaults relay test added (it had been logged as existing but wasn't
  in the suite).
- Parked for the user: iPhone locked (WebDriverAgent can't start), all signed-in web pages,
  Stripe test keys, Spotify session, fresh installs (Android media-permission prompt).


## 2026-12-15 — Assisted Android round: B72 everywhere, Soundtrack symbol on request rows, B73

User: "sure; lets show it" (Soundtrack symbol on admin/bartender request rows). Done on all four
web staff pages; relay `song_details` now include `source`. B72 (Commercial Payments text) checked
on all four pages. B73 found when the user "stayed signed in … without re-login" after a new
session: the WiFi admin page (both platforms) stored the PIN in sessionStorage and re-signed in
silently. Now it keeps only the token, like the render page; End Session/app restart signs it out.

## 2026-12-15 — X4 Stripe payment passed; B74

The user entered Stripe test keys on the tablet and paid with a test card from their phone over
Bar WiFi (jukebars.com/pay and back): request stored as stripe/paid/approved, queued without review.
B74: the first attempt finished setup with Stripe on but no secret key; both wizards now require it.
Open product question raised: should a Commercial End Session pause the Soundtrack player?

## 2026-12-15 — Commercial: End Session stops the Soundtrack music

User: "In the product, a playlist ever-rotates, until the session ends; so it should randomly keep
playing its songs until stopped." Android: `stopCommercial()` now clears the zone queue and pauses
the zone (it used to leave it playing); `startCommercial()` plays it. Verified on the tablet.

## 2026-12-15 — Spotify recovery: "leave it playing"; Re-attach doesn't interrupt an own song (B75)

User found the setup said "play a song, then stop" while the session start needs Spotify playing,
and Re-attach after a stopped Spotify flashed a Spotify song then restarted the own song. All
recovery texts now say "leave it playing". User: "wait till currently playing song finishes, and
then resume earlier playlist and next spotify song" — Re-attach during an own song now only
reconnects (pausing Spotify), and the playlist moves on to Spotify after that song.

User (same day): "if Spot disconnects, switch to playing local music (if any); around the reattach
button, advise in text to first stop the playing of Jukebar; then a brief any song play on
Spotify, and then back to Jukebar taking control over. This way, no two songs playing … this is a
personal setting here, not paid customers." Implemented: Re-attach with an own song current pauses
Spotify and resumes JukeBar's song; texts on all surfaces + staff guide.

## 2026-12-17 — Soundtrack: no test for unplayable songs (F4 dropped)
User: "I believe this should be up to Soundtrack to identify their own songs that can not be
played by the account; I dont believe we should spend time on this; they already take out songs
from an imported playlist, presumably for this reason." F4 is dropped from the test plan. JukeBar
keeps its catalog filter and the "Couldn't play" fallback (code-reviewed only); no further work.

## 2026-12-17 — Commercial mode built on iOS (JukeBar Venue)
User: "Build Commercial mode on iOS, then move the Soundtrack zone to the iPhone" (option 1).
Built as a port of Android's (iOS commit 800daaa): Soundtrack client + live zone subscription,
`CommercialPlayer` (zone queue in Up Next order, own songs through Apple's player with the zone
paused, staff controls, "Couldn't play" via a new `.unfulfilled` status, B77 play-when-online,
End Session clear + pause), a source-neutral `NowTrack` for every screen and wire, the wizard's
"Soundtrack + own music" mode with a Soundtrack step (own songs optional), `music_mode`/
`music_warning`/`source`/`explicit` on the wire, 409 `commercial` on the LAN settings endpoint,
and the Soundtrack marks/warnings on the kiosk, kiosk Admin and the three WiFi pages. Two iOS
differences from Android: the wizard can't compare the zone's player with this device's name (iOS
hides it), so it warns when the zone is offline or its player isn't iOS; Soundtrack's logos are
in `Venue.xcassets`, excluded from the Personal build (checked: Personal app has no logos and no
Soundtrack client). Compiles in both apps; not run yet — needs the Venue app installed (bundle id
`giffy.JukeBar.venue` registration awaits the user's OK) and the zone moved to the iPhone.

## 2026-12-17 — iOS Commercial: silence the zone instead of pausing it (B78)
User: "we can keep the volume and switch betw 0 and minimum till queried again.. Let's try it"
(after: "anything on forums on this out there?"), then by ear: "complete silence at step 2 and
everything resumed as you described!"
- On the iPhone a paused Soundtrack app is suspended by iOS and an API play can't wake it (Apple
  developer forums describe the same rule; nothing Soundtrack-specific found). So during an iOS
  Commercial session JukeBar never pauses the zone: staff Pause and own songs set its volume to 0
  and back. The volume is read from Soundtrack before each mute and saved per zone, so the bar's
  own setting is what returns; a run that ended while muted restores it at the next session start.
- Own songs play inside JukeBar (AVPlayer, mixing with the silent Soundtrack app); the song that
  ran silently is skipped on return. End Session still really pauses — the next session then needs
  the Soundtrack app opened; a zone found paused shows "open the Soundtrack app, press play".
- Android unchanged (no such limit there). Worth asking Soundtrack whether their iOS app can be
  woken remotely.
- Also B79: a playlist can list a song twice — crashed iOS at session start; both apps now list
  each song once.

## 2026-12-17 — iOS Commercial: phone calls, hand-back, End Session volume (B80–B82)
User: "a phone call interrupted the audio playing on the phone; now silence", "while Bloodshot
Bill has been playing ... the next song ... showed up for a second as the album cover", "after
this is concluding try to go onto next devs and testings on this platform".
- B80: own songs resume after any audio interruption (call), with a 5 s safety net.
- B81: while an own song plays, the silenced zone's request queue is emptied (re-sent on return)
  and the own song stays on screen until the zone's real song is known.
- B82: End Session pauses for real and puts a 0 volume back.
- Observed: a Soundtrack app paused ~3 min could still be started remotely; the freeze seems to
  come later. Silencing during a session stays the approach; a long pause before a session is
  still to be checked.

## 2026-12-18 — "Like JukeBar?" support link
User: "This should be brought together with supporting the community features (map, genres) that are not
a part of the app ... and also an info about concertsnearby.com - our other effort, which is completely free."
Built `static/jb-support.js`: "♥ Like JukeBar?" at the bottom of /help, /personal, /venue, the internet guest
page, and as a pill on /discover; pop-up explains the map/genre profiles are a free community extra kept as
long as possible, and concertsnearby.com. Support and store-rating buttons stay hidden until their URLs are
set. Kept off the apps, WiFi pages and kiosk (App Store/Play rules), off Soundtrack songs (no answer from
Soundtrack yet). Called "support", not "donation" (not a charity; taxable income for the maker).

## 2026-12-21 — Card tips by the bar's Stripe Payment Link (all modes), tip pop-ups in a row
User (Local Only kiosk showed no card tip): "local-only should have the settings in admin to display a QR
code for tipping ... the text (Tip the Bar Online + QR code + or directly the bartender should be there".
Asked whether Stripe itself offers a QR link: yes — Payment Links ("Customers choose what to pay"). User:
"yes, go with payment link everywhere with notifications read out not 10 but 20 seconds; if multiple,
display them in a row on the kiosk (with some graphical animations randomly - if not too much effort and
not too heavy for the host)". Also confirmed: Render traffic from tips was tiny anyway (≈5 requests per
tip vs. thousands of polls per hour); the Stripe reads go kiosk ↔ Stripe, never via Render.
- `tip_link` replaces `tip_amounts` on all 3 backends + 13 surfaces; `tips_card` needs only the link
  (409 `tip_link`); keys optional (secret key = notifications). Card tips now work in Local Only.
- Retired: relay `tip-intent`/`tip-confirmed`/`new_tips`, LAN `/api/tip/*`, the guest tip sheet's amounts.
- iOS `TipWatcher.swift`, Android `TipWatcher.kt` + Venue `StripePayments.linkTips`: every 20 s, the link's
  completed Checkout Sessions since session start; name from the link's "Name" text field only.
- Kiosk wording: "TIP THE BAR ONLINE" + QR + "or tip your bartender directly"; pop-ups side by side (≤4,
  "+N more") with one of 4 random light animations. Design: `docs/tips_design.md`.

## 2026-12-22 — Soundtrack round on the iPhone: layouts, "Couldn't play", tip watcher, pop-up timing
User: "let's try to finish all soundtrack-related work overall so the free trial does not affect us
anymore w development". All Soundtrack kiosk layouts checked on the iPhone (Bar WiFi / Internet / Local
Only × portrait / landscape); two close tips paid in Stripe test mode.
- Own songs that can't play now count as "Couldn't play" on both platforms (iOS waits for the item's
  status before counting a start; Android `onPlayerError` skips on).
- Wizard: step header pinned on the Kiosk mode / Connection pages; the mode page scrolls to the
  pre-selected card; the Guided Access pop-up waits until the post-setup Admin screen is closed.
- Internet portrait (iPhone): Up Next was pushed off-screen — Now Playing no longer takes a fixed 20%.
- Local Only portrait (phone): album | tip QR side by side, Now Playing below (the stacked tip QR was
  a stamp behind the Request button); iPad/tablet keep the stacked layout.
- Bug (iOS): the Stripe tip watcher only started on an Admin setting change, so a fresh session never
  showed tips — now started when setup finishes. Android was fine (starts at launch).
- Tip pop-ups: user "they stayed on the screen for too short to read them; perhaps leave them up for
  5 secs? They can stagger and overlap each other (if there is a barrage), and it is OK if some dont
  display properly". Now each card arrives 1.2 s after the previous one, stays 5 s, fades on its own
  (both apps); card 95% opaque (the song title showed through). User: "long enough".
- The yellow "Soundtrack player is offline" bar covers the "TIP THE BAR" label on a phone — user:
  "leave the warning where it is".
- Also today: all PyCharm projects moved to ~/dev/code; grapefruitplayer renamed concertsnearby
  (old env-var / prefs names kept as fallbacks; launchd labels, MacLord folder, repo/bucket names kept).
- Tablet round (same day): tips, kiosk-native request with auto-manage and Soundtrack Disconnect
  all pass. Android setup reordered to the iOS order — user: "the flow should be similar on both
  devices (though there will be differences we need to keep), so wherever possible, stick to the
  same order as on ios (unless the ios order is wrong, and we better change it there)". iOS order
  kept (kiosk mode, connection, music mode, rights, …): the venue questions first, then the music
  choice right before its rights statement. Mode page got a Back.
- Seen: two kiosks on one Soundtrack zone both show its songs (each reads the zone from
  Soundtrack). No warning to be built — user: "staff can worry about two kiosks on the same zone -
  the zone will not play on two locations anyway, so they can figure".
- Overnight pause test runs on the tablet tonight (zone is there); the iPhone variant needs the
  zone moved back for another night.
- 2026-12-23: overnight pause on the tablet passed — after a night paused, the zone came back
  during setup and played by itself, no offline warning (user: "it connected during the wizard,
  and now plays the music"). iOS variant still to do.
- Test tracker count fixed: "Verified" notes wrapped onto a second line weren't counted (showed
  40 of 91 verified; really 85). User asked whether 51 bugs were still open — none are; all 91
  have a fix, 6 lack a recorded device check (B47–B50 Spotify, B67, B68).
