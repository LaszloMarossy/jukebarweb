# Setting up the Soundtrack player for JukeBar Venue (Commercial mode)

Draft, collected while moving the test zone from the Android tablet to the iPhone (2026-12-17).
To be turned into the owner-facing guide once every step is confirmed.

## What JukeBar needs
- A Soundtrack **zone** with an active subscription, and the **Soundtrack app on the same device
  as JukeBar Venue**, connected to that zone as its player (the music plays from this device).
- Your company's **API credential** (Soundtrack: Settings → API), pasted in JukeBar's setup.

## Connect this device as the zone's player (Soundtrack app)
1. Install the Soundtrack app and sign in.
2. Open **Locations**. Each zone card shows one of:
   - **Connect** — the zone has no player yet. Tap it to make this device the player.
   - **Control** — another device already plays the zone ("Playing from …"). Control is only a
     remote control; it can't move the music to this device. Disconnect the other device first
     (below), then the card shows Connect.
   - **No subscription** — the zone can't play until it has a subscription
     (app.soundtrack.io/account).
   Screenshot (iPhone): `soundtrack_setup_assets/ios_locations_control_vs_connect.png`.
3. Not this: **Play to Zone** (on a playlist) sends that playlist to zones you tick — it doesn't
   make this device a player. Its button reads "Play in 0 zones" until a zone is ticked.

## Moving a zone to a new device (one zone only)
1. On the device that plays the zone now (Soundtrack app, Android tablet confirmed): **Zone** tab
   (bottom right; the card says "PLAYING FROM THIS DEVICE") → **Want to manage other zones?** →
   **Manage player** → **Disconnect from zone**. (A device plays one zone at a time.) The music
   stops there; the zone, its playlist and the subscription stay.
   Screenshots: `soundtrack_setup_assets/android_1_zone_tab.png`, `android_2_manage_other_zones.png`,
   `android_3_disconnect_from_zone.png`.
2. On the new device (iPhone confirmed): Soundtrack → **Locations** → the zone's card now says
   "No device connected" → **Connect** → a "No player connected" sheet → **Connect** again.
   The **Zone** tab then shows "PLAYING FROM THIS DEVICE" (paused until something plays it —
   JukeBar's session start plays it). Screenshots: `soundtrack_setup_assets/ios_1_zone_connect.png`,
   `ios_2_no_player_connect.png`, `ios_3_playing_from_this_device.png`.
3. In JukeBar Venue's setup, the Soundtrack step shows the zone as Online with this device's player.

## Notes
- End the JukeBar session on the old device first: End Session pauses the zone and clears
  JukeBar's queued requests from it.

## JukeBar Venue setup (iPhone confirmed)
1. Connection screen: pick the kiosk display mode and transport (e.g. Local + Remote → Use Bar WiFi).
2. **How will you use JukeBar?** → **🎧 Soundtrack + own music** (`jukebar_ios_1_mode.png`).
3. Declaration: tick the box (Soundtrack plan lets other apps queue songs; staff approve every
   request; public-performance licence for own songs) → Next (`jukebar_ios_2_declaration.png`).
4. **Connect Soundtrack**: paste the API credential (Soundtrack → Settings → API) → Connect
   (`jukebar_ios_3_connect_soundtrack.png`). It's kept in the device's Keychain and survives
   reinstalling the app; **Disconnect Soundtrack** deletes it.
5. **Zone** and **Playlist** — both must be picked before Next works. The only online zone is
   picked for you, and the playlist defaults to what the zone plays now; a line above Next says
   what's still missing (`jukebar_ios_4_zone_playlist.png`).
6. **Access Apple Music** — optional, for your own songs next to Soundtrack's: Allow Access and pick
   a playlist (only your own songs are used, never Apple Music subscription songs), or Skip for
   Soundtrack only (`jukebar_ios_5_own_songs.png`).
7. **Bar name**, then the **admin PIN** (and optionally a bartender PIN — staff approve every
   request in this mode, so it's worth setting one), then **request limits** (Manual, or Auto with
   Stop at / Resume at, counted in songs waiting in Up Next).
8. **Guided Access** (iPhone/iPad) — iOS has no way for an app to lock itself on screen; turn on
   Guided Access in Settings → Accessibility and triple-click the side button once the kiosk is
   showing. Then **Finish**: JukeBar starts the session and plays the zone.

## While a session runs (iPhone)
- **Keep JukeBar on screen and the Soundtrack app running in the background.** iOS stops a
  background app once its music pauses, and nothing can restart it remotely, so JukeBar never
  pauses the zone during a session: staff **Pause** and your own songs turn the zone's volume to 0
  and back. Set the loudness you want in the Soundtrack app — JukeBar brings back that volume.
- **End Session** really pauses the zone. Before the next session, open the Soundtrack app and
  press play (JukeBar shows "Soundtrack is paused on this device — open the Soundtrack app, press
  play" if you forget).
