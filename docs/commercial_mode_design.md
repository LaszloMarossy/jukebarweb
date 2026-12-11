# Commercial mode (Soundtrack) — design draft and test plan

Status: **draft for the user's OK** (2026-12-11). Nothing here is built yet.
Venue app only (`JukeBar Venue`, Android flavor `venue`, iOS configurations `*-Venue`).

## 1. What it is

A bar that already pays for **Soundtrack Unlimited Music Control** plays its music through a
Soundtrack player (their app, box or web player). JukeBar adds guest requests on top:

- Guests browse the bar's chosen Soundtrack playlist(s) **plus** the bar's own music files.
- Rules depend on **where the song comes from** (user, 2026-12-11):
  - **Soundtrack songs:** always **staff approval** (bartender or admin), free — no auto-accept, no
    card payments (Soundtrack's rules: visitors may not control playback directly).
  - **Own music files:** everything Licensed mode has — card payments, pay the bartender, free,
    auto-accept or approval.
  - A request that contains any Soundtrack song follows the Soundtrack rules (one request can hold
    up to 3 songs).
- Guests can leave a **voluntary tip**, independent of any request.
- Optional listing on the community map.

**Proposed (needs the user's OK): one Venue mode with Soundtrack as an optional add-on**, the way
Spotify is optional in Android Personal mode today. Without Soundtrack connected the session is
exactly today's Licensed mode; connecting Soundtrack adds its songs under the rules above. The
Venue app keeps a single mode, so the wizard keeps skipping the mode picker.

Already verified against the live API on 2026-12-11 (account giffyworks, browser player):
reading a playlist, queueing a song next, re-ordering the queue so a new song goes first without
cutting the current one, and reading the song playing now. See `DECISIONS.md`.

## 2. How the music flows

```
 guest phone / kiosk ──request──▶ JukeBar host (kiosk device) ──▶ staff approve
                                         │
                     Soundtrack song?    │    own music file?
              ┌──────────────────────────┴───────────────────────┐
              ▼                                                   ▼
  Soundtrack API: queue list in order                kiosk plays the file itself
  (soundZoneQueueTracks, clear + full list)          (Soundtrack zone paused meanwhile)
              │
              ▼
  Soundtrack player (bar's speakers) ──nowPlayingUpdate──▶ JukeBar host ──▶ every screen
```

- **JukeBar's Up Next is the truth.** Soundtrack can't report its queue back, so whenever Up Next
  changes (approve, jump, cancel, song started) the host re-sends the **whole** ordered list of
  Soundtrack songs up to the next own-music file, with `clearQueuedTracks: true`. Never
  `immediate: true` (it cuts the current song).
- **When nothing is requested** the zone simply plays the bar's playlist on its own.
- **Now playing** comes from the `nowPlayingUpdate` subscription
  (`wss://api.soundtrack.io/v2/graphql-transport-ws`, token in `connection_init`), plus one
  `nowPlaying` query at start and after every reconnect. The host turns it into the normal
  `now_playing` it already sends to the relay and LAN pages — no new wire for the web pages.
- When a requested Soundtrack song starts, the host marks it played and drops it from the list it
  re-sends (same bookkeeping as `forgetRequested` / `injectedRequestIds` today).

### Mixing in own music files

When the next item in Up Next is an own file:
1. The host waits for the current song to end (`startedAt + durationMs`, confirmed by the
   `nowPlayingUpdate` that the next song started) and immediately sends `pause` to the zone.
   The first second or so of the zone's next song may be heard — to measure in testing.
2. The kiosk plays the file(s).
3. Then `play` on the zone (it continues the paused song) and the host re-sends the remaining
   Soundtrack requests.

**This needs the kiosk's audio on the same speakers as the Soundtrack player** (e.g. both into
the bar's mixer, or the Soundtrack app running on the kiosk device itself). Open question 1.

### Staff controls

Staff are allowed to control playback. Admin Play/Pause/Next map to the zone's `play`/`pause`/
`skipTrack` while a Soundtrack song plays, and to the kiosk player while an own file plays.
`skipTrack` is never retried blindly (Soundtrack warns a retry can skip two songs) — re-read
`nowPlaying` first.

## 3. Setup wizard (Commercial)

1. **Mode** — Licensed music / Commercial (Soundtrack).
2. **Declaration** (required checkbox, never pre-ticked): the bar has Soundtrack Unlimited Music
   Control for this zone; own music files need the bar's own public-performance licence
   (Soundtrack's covers only its catalogue); guest requests always need staff approval.
3. **Connect Soundtrack** — explains Settings → API in Soundtrack, a paste field for the API
   credential, checked live (`me`). Stored only on the device (Android `EncryptedSharedPreferences`,
   iOS Keychain), excluded from backups, **never sent to the relay or any web page**.
   A **Disconnect Soundtrack** button deletes it (Soundtrack requires an easy disconnect).
4. **Choose the zone** (from the company's locations / zones; shows online/offline). Refuse a zone
   whose plan can't queue (detect on a test call; explain "needs Unlimited Music Control").
5. **Choose the playlist(s) guests can browse** — from the company's music library or the zone's
   current source. Option (default on): also set it as the zone's background music (`setPlayFrom`).
6. **Own music files** (optional) — same folder/playlist picker as Licensed.
7. Network, kiosk display mode, bartender PIN, map listing — as today. The payments step is
   replaced by **Approval & tips** (approval always on, shown not switchable; tips on/off).

## 4. Rules per mode (wire and enforcement)

New host-only flag on register + every sync echo: `music_mode: "commercial"` (like `free_only`,
no `desired_settings` slot). While set, at every layer (relay, both LAN servers, both hosts):

| Thing | Soundtrack songs | Own music files |
|---|---|---|
| Stripe | refused (409 `soundtrack`) | as Licensed |
| Auto-accept | refused — the request waits for staff even in auto mode | as Licensed |
| Pay to bartender | off (free) | as Licensed |
| Tips | allowed, separate from requests (open question 2) | same |

The relay and LAN servers need each catalog song's source (`source: "soundtrack"`) so a request's
price, payment method and approval are decided per song when the request is created (then frozen,
as today).
| Auto-manage Stop at / Resume at | works as today |
| Reports | yes (venue) |
| Map listing + genre profile | optional, profile built from the playlist's artists |

## 5. Screens (all 13 surfaces) and Soundtrack's brand rules

- Now playing (kiosk, customer, admin, bartender): song title, artist, artwork exactly as
  Soundtrack gives them, plus the **full Soundtrack logo** on now-playing screens and the small
  symbol in compact bars. Artwork untouched: no crop/tint/blur/text over it, 4 px corners on phones
  and tablets (our current rounding must be checked).
- Song lists: each Soundtrack song gets the Soundtrack **symbol** (own files don't); explicit songs
  get an **E** badge. Playlist names and descriptions never shortened or rewritten.
- Wording: "song", not "track"; "connect", not "pair"; "company", not "account"; never "Powered by
  Soundtrack", no "Soundtrack" in our app or store name.
- Artwork loads from Soundtrack's own image server (`i.soundcdn.com`) by URL — the relay's
  once-per-song art endpoint isn't needed for these songs.
- Up Next shows the approved requests in order, then "then the bar's playlist" (Soundtrack can't
  tell us its own upcoming songs).
- Tip button on the customer pages and kiosk (if tips are on).
- Warnings, like Spotify's today: **"Soundtrack player is offline"** (zone `online: false` or no
  now-playing updates), **"Soundtrack isn't reachable"** (API down/no internet) — Soundtrack songs
  greyed out for requests, own-file requests keep working, the zone keeps playing on its own.

## 6. Failure handling

| Situation | Behaviour |
|---|---|
| Kiosk loses internet | Zone keeps playing (Soundtrack caches); Soundtrack requests paused with a warning; own files still requestable; on return: re-query now playing, re-send list |
| Player offline / closed | Warning on every screen; approved Soundtrack requests wait |
| Credential revoked (401) | Staff alert "Reconnect Soundtrack" on kiosk/admin; requests for Soundtrack songs paused |
| Rate limit (429) | Back off per Retry-After; subscriptions don't count; normal use is far below 30/s |
| Song no longer available | Request becomes "Couldn't play" (as B47), next one goes |
| End Session | `soundZoneClearQueuedTracks` first (no leftover requests play after the session), then the usual teardown; zone keeps playing its playlist |

## 7. Build order

1. Relay: `music_mode` echo + refusals + tests (pytest).
2. Android venue: Soundtrack client (GraphQL over OkHttp + websocket), wizard steps, catalog
   merge, queue sync, now-playing feed, own-file handoff, warnings, tips.
3. iOS venue: the same (URLSession + `URLSessionWebSocketTask`).
4. Web surfaces: badges/logo/E, tip button, warnings, "then the bar's playlist" (render + 4 LAN).
5. Docs: CLAUDE.md, architecture.html, specs, store copy.

## 8. Test plan

Test account: giffyworks, zone "giffyworks" (browser player in the user's Chrome, playlist
"Favorite Songs"). Credential from `~/.config/jukebar/soundtrack_token`, never printed. Each test
records pass/fail in `docs/full_system_test_plan.md` (new section) and the tracker.

**A. Relay (automated, pytest)**
1. Commercial register: `music_mode` stored, echoed, survives sync.
2. Stripe enable / payment intent refused (409 `commercial`).
3. Auto-accept refused; every new request arrives pending.
4. Map register allowed; reports allowed.
5. Credential never appears in any relay payload (register, sync, display, requests).

**B. API contract (scripts, before app work)** — done: read playlist, queue next, reorder, now
playing. Still to do: `nowPlayingUpdate` subscription for 2 song changes; `pause`/`play` resume
position; `skipTrack`; `soundZoneClearQueuedTracks`; `setPlayFrom`; 401 with a wrong credential;
behaviour with the player closed (online flag, queue accepted?).

**C. Wizard (Android venue + iOS venue)**
1. Mode picker shows Licensed + Commercial only.
2. Declaration checkbox required, not pre-ticked.
3. Wrong credential → clear error; right one → zone list.
4. Zone choice; playlist choice; background set on the zone (user hears the change).
5. Disconnect deletes the credential (wizard asks again; nothing left in prefs/keychain).
6. Credential not in Auto Backup / iCloud backup; not in logs.

**D. Requests and queue (each host, each transport: WiFi, hotspot, internet)**
1. Guest requests a Soundtrack song → pending → bartender approves → plays after the current song.
2. Three approvals → play in approval order.
3. Jump (move up) → new order heard; current song not cut.
4. Cancel an approved song → it doesn't play.
5. Request on kiosk-native, LAN page and render page — all land in the same Up Next.
6. Auto-manage Stop at / Resume at counts Soundtrack songs.
7. Stripe and auto-accept impossible on all admin surfaces (hidden or disabled with a caption).
8. Mixed: Soundtrack, own file, Soundtrack → zone pauses, kiosk plays the file, zone resumes;
   measure the gap and how much of the interrupted song was heard.
9. End Session with approved songs waiting → none of them plays afterwards.

**E. Now playing and screens (13 surfaces)**
1. Song change shows on kiosk, customer (3), admin (5), bartender (3) within a few seconds.
2. Soundtrack logo/symbol, E badge, artwork rules, wording — screenshot each surface.
3. Own-file songs show without the Soundtrack symbol.
4. Up Next "then the bar's playlist" line.

**F. Failures**
1. Close the browser player → "player offline" warning; reopen → clears, queue re-sent.
2. Kiosk internet off → warning, own files still work, zone keeps playing; back on → recovers.
3. Revoke the credential in Soundtrack → reconnect alert.
4. Song that's not available → "Couldn't play", next one plays.

**G. Tips** (after open question 2 is answered).

**H. Map**: Commercial bar listed when opted in, live dot on session start/End Session, genre
profile from the playlist's artists.

## 9. Open questions for the user

1. **Speakers:** where does the Soundtrack player run — on the kiosk device itself (Soundtrack app
   in the background) or a separate player/box? Own-file mixing needs both on the same speakers.
   If a bar can't, should Commercial allow "Soundtrack only" (no own files)?
2. **Tips:** cash to the bartender only, or also card tips through jukebars.com (Stripe, the bar's
   own account), given "no card payments for songs" in this mode?
3. ~~Own-file requests~~ — decided: own files keep every Licensed option (card, bartender, free,
   auto-accept). **New: one Venue mode with optional Soundtrack (recommended) or two modes?**
4. **Background playlist:** should JukeBar set the zone's playlist at session start (default on),
   or leave whatever the bar's Soundtrack schedule plays?

Waiting on Soundtrack (email of 2026-12-07): written OK for staff-approved guest requests and tips;
app registration via api.support@soundtrack.io.
