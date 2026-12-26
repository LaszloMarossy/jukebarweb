# Scripted final round (e2e)

Drives both kiosk apps on the real devices — no new installs: the tablet through **adb**, the
iPhone through **WebDriverAgent** (start it and iproxy as in the test plan notes; phone unlocked).

```bash
cd ~/dev/code/jukebarweb
.venv/bin/python -m e2e.run round --device tablet                    # all of the below, fresh install first
python3 -m e2e.run wizard --device tablet --edition venue --fresh     # uninstall, install, wizard, kiosk
python3 -m e2e.run wizard --device iphone --edition venue --profile licensed-wifi-remote
python3 -m e2e.run requests --device tablet       # guest/admin/bartender API: approve, limit, Kill, report
.venv/bin/python -m e2e.run web --device tablet   # the WiFi pages in headless Chromium (Playwright)
python3 -m e2e.run texts  --device tablet                             # what's on screen
```

- `--fresh` uninstalls first: **wipes that app's setup** (saved keys, PINs, playlist choice).
- Profiles (`run.py`): kiosk mode × connection × music mode × payments.
- Secrets: copy `.env.example` to `.env.local` (gitignored) and fill in **test** values. The
  scripts read it when you start them; Claude never reads it, and runs Claude starts set `E2E_NO_SECRETS=1` so the scripts skip it too. With no `ADMIN_PIN`, each run makes
  a random test PIN and saves it as `out/<run>/test_pin.txt`.
- Steps only a person can do (Apple Pay, Face ID, a fingerprint) ping you with a Mac notification
  and wait.
- Each run writes `out/<run>/report.html` (gitignored): every check with a screenshot.
- Safety: before each step the run checks the app under test is in front; if another app is,
  it stops without reading or screenshotting anything.
