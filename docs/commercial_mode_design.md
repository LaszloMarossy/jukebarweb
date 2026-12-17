# Commercial mode (Soundtrack) — design draft and test plan

Status: agreed 2026-12-11; **built** on Android Venue (2026-12-15) and iOS Venue (2026-12-17),
both tested on devices (test plan §18). Not built yet: tips (G); map listing for Commercial
bars not yet tested (H).
Venue app only (`JukeBar Venue`, Android flavor `venue`, iOS configurations `*-Venue`).

## 1. What it is

A bar that already pays for **Soundtrack Unlimited Music Control** plays its music through a
Soundtrack player (their app, box or web player). JukeBar adds guest requests on top:

- Guests browse the bar's chosen Soundtrack playlist(s) **plus** the bar's own music files.
- **All requests are free and need staff approval** (bartender or admin) — Soundtrack songs and
  own files alike (user, 2026-12-11: no mix of paid and free songs in one session). No
  auto-accept, no card payments, no pay-to-bartender (Soundtrack's rules: visitors may not control
  playback directly).
- Guests can leave a **voluntary tip**, independent of any request.
- Optional listing on the community map.

Venue app modes (user, 2026-12-11): **Licensed music** = own files only, no restriction on
payments or auto-accept (today's mode); **Commercial** = Soundtrack + optional own files, every
request free and staff-approved. With two modes the wizard's mode picker returns.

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

**iOS differs (B78, 2026-12-17):** iOS suspends a background app once its audio stops, and a
suspended Soundtrack app ignores the API's `play`. So on iOS the zone is never paused in a
session: own songs and staff Pause set its **volume to 0** (`setVolume`, read before each mute
and saved per zone) while it keeps playing; the zone's queue is emptied meanwhile; on the way
back JukeBar re-sends the queue, **skips** the song that ran silently and restores the volume.
Own songs play in JukeBar's own audio session (AVPlayer, mixing), never through Apple's
system music player. Verified by ear on the iPhone.

**Speakers (user, 2026-12-11): the kiosk plays the music in all cases**; the bar connects it to any
sound system. Soundtrack's API can't stream audio into our app, so the kiosk device also runs a
**Soundtrack player** connected to the bar's zone — their Android/iOS app in the background (or
their web player) — and JukeBar, in front, controls it through the API. Both apps then come out of
the same device. To test early: background playback under Screen Pinning / Guided Access, and
whether the Soundtrack app resumes on the API's `play` after JukeBar played an own file (iOS audio
interruption).

**Web player tested 2026-12-14 (Android tablet, Chrome):** queue, skip and continuous play work
from a background tab, but `play` can't resume it once JukeBar is in front — so the kiosk needs
Soundtrack's **app**, not the web player (details in `DECISIONS.md`).

### Staff controls

Staff are allowed to control playback. Admin Play/Pause/Next map to the zone's `play`/`pause`/
`skipTrack` while a Soundtrack song plays, and to the kiosk player while an own file plays.
`skipTrack` is never retried blindly (Soundtrack warns a retry can skip two songs) — re-read
`nowPlaying` first.

### Staff add songs (new, all modes — user, 2026-12-11)

The owner/staff can put songs into the mix themselves: an **Add songs** action on the admin
surfaces (kiosk-native, WiFi, render) and the bartender pages (WiFi, render) browses the same catalog and adds the songs straight to
Up Next as approved, free requests (requester "Staff"), not counted by the per-requester throttle.
Not limited to Commercial — every mode gets it. Added songs go to the **end** of Up Next by
default, with a **Play next** option (user, 2026-12-11).

### Visitor control

User's position (2026-12-11): staff choosing which requests play and in what order, the playlist
shuffle when there are no requests, and the owner adding songs is **not** guests directly
controlling playback. Building goes ahead; Soundtrack's written answer is still welcome.

## 3. Setup wizard (Commercial)

1. **Mode** — Licensed music / Commercial (Soundtrack).
2. **Declaration** (required checkbox, never pre-ticked): the bar's Soundtrack plan lets other apps
   queue songs (name the feature, not a plan — plan names differ by country: the user's HU account
   offers an "Unlimited" plan, the US page an "Unlimited music control" add-on); own music files need the bar's own public-performance licence
   (Soundtrack's covers only its catalogue); guest requests always need staff approval.
3. **Connect Soundtrack** — explains Settings → API in Soundtrack, a paste field for the API
   credential, checked live (`me`). Stored only on the device (Android `EncryptedSharedPreferences`,
   iOS Keychain), excluded from backups, **never sent to the relay or any web page**.
   A **Disconnect Soundtrack** button deletes it (Soundtrack requires an easy disconnect).
4. **Zone** — a zone is a Soundtrack *player location* (one per subscription), not a playlist.
   A company can have several (user, 2026-12-11: must be pickable): a list of all zones across the
   company's locations, picked automatically only when there is exactly one. Shows
   online/offline. **The kiosk's player must be the Soundtrack app** (tested 2026-12-14: the web
   player can't be resumed from the background): if the zone's player isn't this device, say
   "Install Soundtrack on this device, sign in, connect it to this zone and choose **Yes, take
   over playback**". Refuse a zone whose plan can't queue songs.
5. **Choose the playlist** — like choosing a playlist today. Playlists live in the company's
   library and any zone can play any of them: the company's Soundtrack library playlists (e.g. "Happy Hour Hits", "Favorite Songs"). JukeBar sets it on the zone
   (`setPlayFrom`) at session start, so guests browse exactly what plays (user, 2026-12-11).
6. **Own music files** (optional) — same folder/playlist picker as Licensed.
7. Network, kiosk display mode, bartender PIN, map listing — as today. The payments step is
   replaced by **Approval & tips** (approval always on, shown not switchable; tips on/off; card
   tips need the bar's Stripe keys).

## 4. Rules per mode (wire and enforcement)

New host-only flag on register + every sync echo: `music_mode: "commercial"` (like `free_only`,
no `desired_settings` slot). While set, at every layer (relay, both LAN servers, both hosts):

| Thing | Commercial (Soundtrack + own files) |
|---|---|
| Stripe | refused (409 `commercial`) |
| Auto-accept | refused — approval always required |
| Pay to bartender | off (all requests free) |
| Tips | allowed: card (jukebars.com, bar's Stripe) or cash to the bar |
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
- **Tip the bar** (user, 2026-12-11) — on every Venue surface in **both** Venue modes (Licensed
  too), never in the Personal app: card through jukebars.com into the bar's own Stripe account
  (same `/pay` path as song payments), or cash to the bar. Separate from requests.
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
| End Session | `soundZoneClearQueuedTracks` (no leftover requests play afterwards), then `pause` (user, 2026-12-15: the playlist plays "until the session ends"); iOS also puts a 0 volume back (B82). On iOS, a long-paused Soundtrack app must be opened before the next session |
| Phone call (iOS) | Own song resumes after the call (B80); the silenced zone keeps playing through it |

## 7. Build order

Updated 2026-12-14 (user): the Soundtrack trial allows **one zone**, so everything is built and
tested on the **Android tablet first**; the zone moves to the iPhone only after that.

Progress 2026-12-14: steps 1–3 done on Android (relay 836085c; spotonjukebar 9900277, 3bfc713),
first D tests pass on the tablet over WiFi (test plan §18). Now-playing: **subscribed** since 2026-12-14 (user: "lets use their subscription"):
Android `ZoneEvents` keeps one graphql-transport-ws connection with `nowPlayingUpdate`,
`playbackUpdate` and `soundZoneUpdate`; each pushed message only wakes the coordinator, which
reads the zone once with the normal `nowPlaying` query (so a reconnect also re-reads). While
connected: no reads between changes except a 60 s backup, and 1 s checks in the last ~8 s of a
song only when an own file is next (the push lands ~1.5–2 s after the change). Not connected →
the old ≤5 s checking until it reconnects (backoff 2 s → 60 s).
Songs not available in the company's country are left out of the catalog (B67).

0. Done 2026-12-14: player test on the tablet — web player in Chrome fails (no resume from the
   background), **Soundtrack Android app passes** (pause/play, queue + skip, own-file mix
   simulated). Current Personal + Venue builds installed on the tablet.
1. Tablet device tests of finished work: edition icons/logo, Personal mode (WiFi + hotspot, no
   Internet, no bartender), staff Add songs.
2. Relay: `music_mode` echo + refusals + tests (pytest).
3. Android venue: Soundtrack client (GraphQL over OkHttp + websocket), wizard steps (incl. the
   "install the Soundtrack app / take over playback" check), catalog merge, queue sync,
   now-playing feed, own-file handoff, warnings.
4. Web surfaces: badges/logo/E, warnings, "then the bar's playlist" (render + Android LAN pages).
5. **Tablet test plan C–F, H** end to end (Android venue, Soundtrack app on the tablet).
6. Tips (build-order step 3 of the overall plan) — G.
7. **Move the zone to the iPhone** (Soundtrack iOS app, "take over playback"); repeat the player
   test (iOS background rules are stricter), then iOS venue (URLSession +
   `URLSessionWebSocketTask`) + iOS LAN pages, and C–F on the iPhone.
8. Docs: CLAUDE.md, architecture.html, specs — done 2026-12-17; store copy still to do.

## 8. Test plan

Test account: giffyworks (trial, one zone only), zone "giffyworks", player = the **Soundtrack app
on the tablet** ("Laszlo's Tab A9+") until step 7, then the iPhone's app. Credential from `~/.config/jukebar/soundtrack_token`, never printed. Each test
records pass/fail in `docs/full_system_test_plan.md` (new section) and the tracker.

**A. Relay (automated, pytest)**
1. Commercial register: `music_mode` stored, echoed, survives sync.
2. Stripe enable / payment intent refused (409 `commercial`).
3. Auto-accept refused; every new request arrives pending.
4. Map register allowed; reports allowed.
5. Credential never appears in any relay payload (register, sync, display, requests).

**B. API contract (scripts, before app work)** — done: read playlist, queue next, reorder, now
playing; 2026-12-14 on the tablet app: pause/play resume ✓, `skipTrack` ✓ (the web player answers
"unavailable" yet skips — never retry), own-file pause → play ✓. Still to do: `nowPlayingUpdate` subscription for 2 song changes; `pause`/`play` resume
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
1. Close the Soundtrack app → "player offline" warning; reopen → clears, queue re-sent.
2. Kiosk internet off → warning, own files still work, zone keeps playing; back on → recovers.
3. Revoke the credential in Soundtrack → reconnect alert.
4. Song that's not available → "Couldn't play", next one plays.

**G. Tips** (both Venue modes, all customer surfaces): card tip via `/pay` lands in the bar's
Stripe test account and shows on admin; cash tip option shown; no tip button in the Personal app;
amount limits / minimums per currency (`STRIPE_MINIMUMS`).

**H. Map**: Commercial bar listed when opted in, live dot on session start/End Session, genre
profile from the playlist's artists.

## 9. Open questions for the user

1. ~~Speakers~~ — decided: the kiosk plays everything (Soundtrack app/web player on the same device).
2. ~~Tips~~ — decided: card through jukebars.com + cash to the bar, all Venue modes and surfaces.
3. ~~Own-file requests / one or two modes~~ — decided: two modes; in Commercial everything is free
   and staff-approved; paid and auto-accepted requests only in Licensed (own files only).
4. ~~Background playlist~~ — decided: the chosen playlist is set on the zone at session start.

Waiting on Soundtrack (email of 2026-12-07): written OK for staff-approved guest requests and tips;
app registration via api.support@soundtrack.io.
