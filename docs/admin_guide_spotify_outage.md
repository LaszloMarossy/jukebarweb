# When Spotify stops — a guide for bar staff (Android)

_Screenshots: Android tablet, 2026-12-07/08. Spotify runs only in Personal mode, so this applies
to Personal-mode JukeBars._

JukeBar on Android plays Spotify songs through the **Spotify app on the same tablet**. Sometimes
Android puts Spotify to sleep, the tablet loses its internet connection, or Spotify simply stops
answering. This guide shows what you'll see and how to get the music going again.

Nothing you do here loses anyone's requests: **songs already in Up Next are kept**, and the song
that stopped plays again from the start once Spotify is back.

---

## 1. If the playlist also has your own music files

When the tablet has a music folder as well as a Spotify playlist, JukeBar **doesn't stop**: it
skips the Spotify songs and keeps playing your own files. Every screen shows a yellow warning
while this is happening:

| Where | What it says |
|---|---|
| The kiosk screen | ⚠ Spotify isn't responding — Spotify songs are skipped for now |
| Admin and bartender pages, the kiosk's own Admin screen | ⚠ Spotify isn't responding — Spotify songs are being skipped and only the kiosk's own music files play. To fix it: pause JukeBar, open Spotify on the kiosk device and play any song, then tap Re-attach to Spotify on the kiosk's Admin screen. |
| Customers' phones | Spotify songs can't play right now — a request for one may be skipped. |

![Kiosk with the Spotify warning](admin_guide_assets/spotify_warning_kiosk.png)

**To fix it:** pause JukeBar, open Spotify on the tablet and play any song (see "Opening Spotify
on a pinned tablet" below), come back to JukeBar and tap **Re-attach to Spotify** in the kiosk
Admin. JukeBar stops Spotify's song, carries on with its own song, and Spotify songs play again
from the next one. (Leaving it alone works too: JukeBar retries Spotify after each own song.) A requested Spotify song that got skipped meanwhile shows as
**⚠ Couldn't play** on the admin pages.

---

## 2. If the playlist is Spotify only: "Temporarily Unavailable"

With nothing else to play, JukeBar stops after two Spotify songs fail in a row and shows this
screen. Customers can't request anything until it's fixed; the admin pages show
"⚠ Spotify disconnected…" and their Play / Next / Previous buttons are greyed out (the kiosk has
to be fixed first).

![Temporarily Unavailable](admin_guide_assets/outage_screen_pinned.png)

The grey box says **why** and what to do:

| The box says | What to do |
|---|---|
| **Spotify isn't running on this device.** | Open Spotify, play any song and leave it playing, come back to JukeBar, tap **Staff**, enter the admin PIN. |
| **This device isn't connected to the internet.** | Fix the Wi-Fi (or mobile data) — Spotify itself is fine. Then tap **Staff** and enter the PIN. |
| **Spotify stopped responding.** | Check the internet connection, then restart Spotify: open it, play any song and leave it playing, come back, **Staff** + PIN. |
| **Spotify won't switch to the next song.** / **Spotify keeps pausing itself.** | Make sure no other phone or speaker is using the same Spotify account, then restart Spotify as above. |
| **Spotify has temporarily stopped accepting requests from JukeBar…** | Nothing to fix on the tablet — Spotify's limit for your Spotify app clears by itself, often within an hour or more. Wait, then **Staff** + PIN. If the screen then says Spotify isn't running, do the Spotify steps below (Spotify stops once the last song ends). |

### Opening Spotify on a pinned tablet (Local Only / Local + Remote)

In these modes the kiosk is **pinned** — the screen says so — and Spotify can't be opened until
you unpin it:

1. **Unpin:** hold **Back** and **Recents** (the ◁ and ||| buttons) together for a couple of
   seconds. On gesture navigation: swipe up from the bottom edge and hold.
2. Open **Spotify**, press play on any song.
3. Go back to **JukeBar** (Recents, or its icon). It pins itself again — if Android asks
   **"App is pinned"** / "Pin this app?", tap **Got it**.

   ![Pin prompt](admin_guide_assets/pin_prompt.png)

4. Tap **Staff** and enter the **admin PIN**.

   ![Staff PIN](admin_guide_assets/staff_pin.png)

Music starts again with the song that stopped, and the kiosk is back to normal.

![Back to normal](admin_guide_assets/recovered_kiosk.png)

### Remote Only (not pinned)

Just tap **Staff** and enter the PIN: JukeBar opens Spotify by itself and starts the song again
within about ten seconds. Spotify stays on the screen afterwards — **switch back to JukeBar**
(Recents, or its icon).

![Remote Only hint](admin_guide_assets/outage_screen_remote_only.png)

### "Reconnecting didn't fix it."

If you enter the PIN before the problem is fixed (Spotify still not playing, Wi-Fi still off),
the same screen comes back with **Reconnecting didn't fix it.** on top. Nothing is lost — follow
the steps in the box, then **Staff** + PIN again.

![Reconnecting didn't fix it](admin_guide_assets/outage_reconnect_failed.png)

---

## 3. "Re-attach to Spotify" (kiosk Admin)

After a long pause Spotify sometimes drops off without any warning yet. In the kiosk's Admin
screen (hold the JukeBar logo, admin PIN), **Re-attach to Spotify** does the same reconnect as
the Staff button. Pause JukeBar first, then open Spotify and play any song, so two songs never
play at once; Re-attach stops Spotify's song and JukeBar carries on.

![Kiosk Admin](admin_guide_assets/kiosk_admin_reattach.png)

---

### After a long pause

If the music has been **paused for more than about 10 minutes**, Spotify stops listening in the
background (measured on the tablet, 9 December 2026). Pressing Play then shows **Temporarily
Unavailable — Spotify isn't running** within a few seconds. That's expected: do the steps above
(open Spotify, play any song and leave it playing, come back, Staff + PIN). Pauses shorter than that resume normally.

## 4. Before the first song: "Start Spotify first"

When you finish the setup, JukeBar checks that Spotify is ready. If it isn't, it shows **Start
Spotify first** before anything plays: tap **Open Spotify ↗**, play any song and leave it playing, come back, tap
**Check again**.

Since 9 December 2026 it also appears when Spotify is open but **not playing** — for example if you
started a song in Spotify, then spent a few minutes in the setup. Spotify must be actually playing
when JukeBar takes over: a Spotify that sits idle in the background can't start playing again by
itself (Android doesn't let it), it would play silently for about two minutes and then drop off.
