# Service switches: the internet relay and the community extras

*User decision, 2026-12-23.* jukebars.com does three different jobs. Two of them cost money to
run and may one day be closed to new kiosks, throttled, or put behind a subscription. The apps
have to keep working when that happens: Bar WiFi and Hotspot never depended on the server.

1. **Website**: information, documentation, `/pay`. Static and cheap. **Stays.**
2. **Internet relay**: kiosks reachable over the internet. Traffic-heavy, with every kiosk
   syncing every 5 s and every remote guest page polling. **Can be switched off.**
3. **Community extras**: the map and genre profiles. Light. **Can be switched off on its own.**

## How the switches work

Each kiosk asks `GET /api/service-status?jukebar_id=…` when the setup wizard reaches its
Connection step (and its Name step, for the map). The answer looks like this:

```json
{ "version": 1,
  "relay":     { "accepting": true, "access": "open",   "message": "" },
  "community": { "accepting": true, "access": "open",   "message": "" } }
```

- `access` is `open`, `full` or `closed`. **`account` is reserved** for a later subscription
  relay (see below). The apps treat every value but `open` as "not offered".
- `message` is shown in the wizard in place of the option. Leave it empty for the default text.
- **No answer means "not offered"**: no internet, a server outage, or the service gone. That is
  the same as having no internet.
- The server **enforces** it as well, for app versions that don't ask and for two kiosks
  starting at once:
  - `POST /api/host/register` refuses a new session with `503 {"error": "relay_closed" | "relay_full", "message": …}`.
  - `POST /api/map/register` refuses with `503 community_closed`.
  - `GET /api/map` lists nothing (`community_closed: true`, so `/discover` shows the message).
  - `GET /api/bar/{id}/genres` returns 404.
- **Kiosks already running carry on.** A session that is already registered keeps
  re-registering and syncing until its End Session. Only new sessions are refused. A Render
  restart wipes the relay's memory, so after one, running kiosks count as new.
- **Stored map listings are kept** while community is closed. They reappear when it reopens.
  The apps keep the owner's "List on map" choice and never unregister because of the switch.

### Render environment variables

Set them in the Render dashboard, under the service's Environment page. Saving restarts the
service, so avoid doing it during a live test. All are optional:

| Variable | Default | Meaning |
|---|---|---|
| `RELAY_ACCEPTING` | on | `0` / `false` / `off` closes the relay to new kiosks |
| `RELAY_MAX_BARS` | `0` | pilot throttle: at most this many bars on the relay at once (`0` = no cap). A bar already on it keeps its place when it starts a new session |
| `RELAY_MESSAGE` | (default text) | shown in the wizard when the relay is closed or full |
| `COMMUNITY_ACCEPTING` | on | `0` closes the map and genre profiles |
| `COMMUNITY_MESSAGE` | (default text) | shown in the wizard and on `/discover` |

### Operator page `/ops` (2026-12-24): change them without a restart

Changing an env var restarts Render, and a restart wipes the relay's list of running bars, so
running internet kiosks are refused when they reconnect (B97). The operator page changes the
switches **in the server's memory, at once, with no restart**:

- **Sign in** with `OPS_KEY` (a Render env var you set once; without it `/ops` is 404). Five
  wrong keys from one address lock it out for 15 minutes.
- **Gentle close:** untick "Accept new kiosks" (or set a cap) and Apply. Running relay bars carry
  on until their End Session; new ones are refused; a bar that ends can't come back.
- **Hard close:** with the relay closed, **Disconnect all relay bars** drops every running
  internet kiosk at once (their music, Bar WiFi / Hotspot guests and the map are untouched).
  A restart does the same.
- **Keep it after a restart:** memory is lost on restart, so the page lists each env var with
  what Render has and what to set it to ("delete it" where the default is wanted). In Render →
  Environment, change those and pick **"Save only"** — not "Save, rebuild and deploy" or "Save
  and deploy", which restart now. "Render has" shows the values of the last start, so a "Save
  only" change shows as matching only after the next restart.
- **Change the ops key:** new key in memory at once (old one refused), then set `OPS_KEY` to it
  in Render with "Save only". Lost key: set a new `OPS_KEY` in Render and let it restart (that
  disconnects the relay bars).
- Any restart during a gentle close — a push to `main`, a Render restart of its own — turns it
  into a hard one. Avoid pushes while winding down.

| Variable | Meaning |
|---|---|
| `OPS_KEY` | the operator page key (at least 12 characters); unset = no operator page |

### What the apps do

| | iOS | Android |
|---|---|---|
| Ask the server | `AppState.refreshServiceStatus()` | `relay/ServiceStatus.refresh()` |
| Connection step | `NetworkGateView`: the Internet / Relay card is replaced by a note | `NetworkModeStep`: same |
| Name step | `SetupView.nameStep`: the "List on JukeBar map" toggle is replaced by a note | `NameEntryStep`: same |
| Map + genres at session start | `registerOnMap` / `startGenrePoll` skip | `MainActivity` skips `registerMap` / `startGenrePoll` |
| Refused at register (closed or full since the wizard asked) | `relayRefusal`, an orange line under the kiosk title | `ServiceStatus.relayRefusal`, same |

A refused kiosk keeps retrying through its normal sync loop, so a "full" relay lets it in as
soon as a place frees up. The kiosk message tells staff to end the session and choose Bar WiFi
or Hotspot instead.

## Inventory: what depends on what

Checked by reading all three codebases, 2026-12-23.

### 1. Internet relay (goes off with `RELAY_ACCEPTING=0`)
- The **Internet / Relay** connection: the `jukebars.com/bar/{id}?s=…` request QR, and Remote
  Only over the internet.
- The internet guest page (`static/customer.html`): catalog, album art (`/api/bar/{id}/art`),
  requests, Now Playing, Up Next, the sorry pop-up.
- The remote **bartender and admin pages** (`/bartender/{id}`, `/admin/{id}`) and their PIN
  check, approve, deny, player control, settings, bartender sessions and Add songs.
- **Paid requests in internet mode**: the PaymentIntent is created through the relay
  (`/api/bar/{id}/create-payment-intent`, `payment-confirmed`).
- **Reports over the internet**: `/api/host/report_upload` and `/api/bar/{id}/reports`.

### 2. Community extras (go off with `COMMUNITY_ACCEPTING=0`)
- Being listed on the map: `/api/map/register`, `/unregister`, `/session_end`, and the
  wizard's "List on JukeBar map". This already works on every connection mode, independent of
  the relay.
- The `/discover` map page and `GET /api/map`.
- Genre profiles: the profiler (`profile_daemon.py`, Last.fm, GCS `map/{id}/profile.json`) and
  `/api/bar/{id}/genres`, which the kiosks and guest pages fetch for colours.
- The **recommended-playlist ("discovery") pipeline**: planned, not built
  (`docs/render_spec.md`). It would take a bar's artists, ask Last.fm for similar ones and
  build a playlist. It belongs here when built.

### 3. Website (stays)
- `/`, `/help`, `/ios`, `/android`, `/venue`, `/personal`, `/spotify-setup`, the documentation.
- **`/pay`**: every card payment on Bar WiFi / Hotspot is taken here, because Stripe needs HTTPS
  and the WiFi pages are plain http. The page is static: the payment details travel in the
  URL `#fragment`, which never reaches the server, and the kiosk creates and checks each
  payment with Stripe itself. **So card payments keep working with the relay off**, as long as
  this page is served.
- The Apple Pay domain file (`/.well-known/apple-developer-merchantid-domain-association`).

### 4. Never touches jukebars.com
- Bar WiFi and Hotspot: the guest, bartender and admin pages are served by the kiosk itself.
- Requests on the kiosk screen.
- **Tips**: the bar's own Stripe Payment Link. The kiosk reads completed tips straight from
  Stripe every 20 s (`TipWatcher`). Pop-up, Tips list and report all work with the relay off.
  There are no push notifications through the server anywhere.
- Soundtrack (token in the device keychain, API called directly), Spotify, local music files.
- Creating and checking Stripe payments on Bar WiFi / Hotspot (bar's own key).
- The Personal edition: never uses the relay, never on the map.

## Keep the domain

Both apps have `https://jukebars.com` built in. Even with everything but the website closed,
**keep renewing the domain**. If it lapsed, whoever bought it could answer `accepting: true` and
receive registrations (bar names, catalogs, PIN hashes, Stripe keys sent at register) from every
installed kiosk. A shut-down server should still answer `/api/service-status` with
`accepting: false`. A static JSON file is enough.

## Later: a subscription relay (idea, not built)

If demand is high enough to cover the costs, the relay and maybe the community extras could
continue as a paid service:

- The server answers `"access": "account"`. The wizard then asks for a sign-in (user ID +
  password) **or an access key** the bar was given (user, 2026-12-23), instead of hiding the
  Internet / Relay option. A valid one gets the kiosk a token that it sends with
  `host/register` and `map/register`, and the server checks it. A key is simpler for a pilot
  (one string to type or scan as a QR, revocable per bar); accounts fit a subscription.
- The free pilot can run alongside with `RELAY_MAX_BARS` as the throttle. Subscribers would
  not count against the cap.
- Store rules to check before building: a subscription that unlocks an app feature is normally
  an in-app purchase on both stores. A service sold to businesses outside the app is a separate
  question to settle first.
- Getting HTTPS on Bar WiFi without jukebars.com would need a trusted certificate for a local
  address, which is not practical. `/pay` already solves payments, so this isn't needed while
  the website stays.
