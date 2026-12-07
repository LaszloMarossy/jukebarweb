# Inquiry to Soundtrack — sent by the user 2026-12-07 to api.support@soundtrack.io (awaiting reply)

To: api.support@soundtrack.io (named in Soundtrack's API terms of use as the address for API access)
Alternative: the partner form at https://www.soundtrack.io/partner/
Subject: API use case check — staff-approved guest song requests in venues

Hello,

I'm the developer of JukeBar, a song-request app for bars and venues (one-time purchase, no ads).
I'd like to build a version that works on top of a venue's own Soundtrack account through your
API, and want to make sure the use case fits your licensing rules before building it.

How it would work:
- The venue creates its own API token in its Soundtrack account and enters it in JukeBar.
- Guests browse the venue's chosen Soundtrack playlist on their phone and send a **request** for a
  song from it.
- Requests go to a review list. **A member of staff (bartender or owner) decides** which requests,
  if any, are played, and approves them one by one — like a DJ taking requests. Only an approved
  request is queued on the venue's sound zone (`soundZoneQueueTracks`). Guests never control
  playback directly.

Questions:
1. Is staff-approved requesting, as described above, acceptable under your API terms and music
   licences? We read "licensing restrictions currently don't allow visitors to control playback"
   as excluding direct guest control, and believe a staff approval step keeps the venue in control.
2. May guests leave a voluntary tip to the venue (for the music and atmosphere) through our web
   page — paid straight to the venue's own Stripe account and not linked to any request?
3. Could the owner pre-approve a limited number of requests (for example paid requests, within
   limits the owner sets), or must every request be approved individually by staff?

Happy to share screenshots or a demo. Thank you,

<name>
JukeBar — jukebars.com
