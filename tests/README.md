# Relay tests

Fast, in-process tests of `main.py` (no network, no Render, no devices): `FakeHost` in
`conftest.py` plays the iOS/Android host over the real host protocol (register, 5 s sync,
unregister), and the browser helpers call the same endpoints the customer/admin/bartender pages do.

    .venv/bin/python -m pytest          # whole suite, well under a second

| File | Covers (master plan) |
|---|---|
| `test_session_lifecycle.py` | §2 session leftovers, End Session everywhere, bug B3 |
| `test_auth.py` | §15 PINs, lockouts, tokens, Bartender Sessions |
| `test_settings.py` | §5 desired_settings single-slot propagation |
| `test_requests.py` | §4/§6 request lifecycle, pricing, cancel rules, §16 throttle |

`FakeHost` is a model of the apps, not the apps themselves: when the host protocol changes in
`AppState.swift` / `RelayService.kt`, update it in the same change.
