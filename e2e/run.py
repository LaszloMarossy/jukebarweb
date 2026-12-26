"""Scripted final round — entry point.

    python3 -m e2e.run wizard --device tablet --edition venue --fresh
    python3 -m e2e.run texts  --device iphone --edition venue      # what's on screen now

Run from the jukebarweb folder. Reads e2e/devices.json and, if present, e2e/.env.local.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import env
from .drivers import IOS, Android, Driver
from .report import Report

PROFILES = {
    # Venue
    "licensed-wifi-remote": dict(kiosk="Remote Only", network="Bar WiFi", mode="Licensed music",
                                 bartender=True),
    "licensed-wifi-stripe": dict(kiosk="Remote Only", network="Bar WiFi", mode="Licensed music",
                                 stripe=True, bartender=True),
    "licensed-wifi-both":   dict(kiosk="Local + Remote", network="Bar WiFi", mode="Licensed music"),
    "licensed-local":       dict(kiosk="Local Only", network="Bar WiFi", mode="Licensed music"),
    "licensed-internet":    dict(kiosk="Remote Only", network="Internet", mode="Licensed music", bartender=True),
    # Personal
    "personal-wifi":        dict(kiosk="Remote Only", network="Local WiFi", mode="Personal",
                                 approval="Approve each request"),
}


def make_driver(device: str, edition: str) -> tuple[Driver, dict, dict]:
    dev = env.devices()[device]
    ed = dev["editions"][edition]
    if dev["platform"] == "android":
        return Android(dev["serial"], ed["package"]), dev, ed
    return IOS(dev["udid"], ed["bundle"]), dev, ed


def cmd_wizard(a) -> int:
    from .flows.wizard import Wizard
    d, dev, ed = make_driver(a.device, a.edition)
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"wizard-{a.device}-{a.edition}-{a.profile}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or env.test_pin()
    if not sec.get("ADMIN_PIN"):
        open(os.path.join(rep.dir, "test_pin.txt"), "w").write(pin + "\n")
    profile = dict(PROFILES[a.profile], bar_name=a.bar_name, pin=pin, port=ed["port"], fresh=a.fresh,
                   tip_link=sec.get("TIP_LINK"), stripe_sk=sec.get("STRIPE_SK_TEST"),
                   stripe_pk=sec.get("STRIPE_PK_TEST"))
    if profile.get("stripe") and not (profile["stripe_pk"] and profile["stripe_sk"]):
        sys.exit("profile needs STRIPE_PK_TEST and STRIPE_SK_TEST in e2e/.env.local")
    if a.fresh:
        build = os.path.expanduser(ed["build"])
        print(f"fresh install of {build}")
        d.fresh_install(build)
    d.launch()
    ok = Wizard(d, rep, profile, dev["platform"], dev).run()
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok and rep.failed == 0 else 1


def latest_test_pin(device: str, edition: str) -> str | None:
    import glob
    root = os.path.dirname(os.path.abspath(__file__))
    runs = sorted(glob.glob(os.path.join(root, "out", f"*-wizard-{device}-{edition}-*", "test_pin.txt")))
    return open(runs[-1]).read().strip() if runs else None


def cmd_requests(a) -> int:
    from .flows import requests as flow
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"requests-{a.device}-{a.edition}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not pin:
        sys.exit("no admin PIN: set ADMIN_PIN in e2e/.env.local or run the wizard first")
    bpin = sec.get("BARTENDER_PIN") or env.test_pin()
    ok = flow.run(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin, bpin)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_web(a) -> int:
    from .flows import web as flow
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"web-{a.device}-{a.edition}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not pin:
        sys.exit("no admin PIN: set ADMIN_PIN in e2e/.env.local or run the wizard first")
    ok = flow.run(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin,
                  sec.get("BARTENDER_PIN") or env.test_pin(), a.bar_name)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_round(a) -> int:
    """Fresh install → wizard → requests (API) → web pages, one report each."""
    results = []
    for name, fn, extra in (("wizard", cmd_wizard, dict(fresh=True, profile=a.profile)),
                            ("requests", cmd_requests, {}), ("web", cmd_web, {})):
        ns = argparse.Namespace(**vars(a), **{k: v for k, v in extra.items() if k not in vars(a)})
        for k, v in extra.items():
            setattr(ns, k, v)
        print(f"\n━━ {name} ━━")
        rc = fn(ns)
        results.append((name, rc))
        if name == "wizard" and rc:
            break
    print("\n" + "  ".join(f"{n} {'✓' if rc == 0 else '✗'}" for n, rc in results))
    return 0 if all(rc == 0 for _, rc in results) and len(results) == 3 else 1


def cmd_rules(a) -> int:
    from .flows import rules
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    if not d.wait_in_app():
        sys.exit("app under test not in front — stopped")
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"rules-{a.kind}-{a.device}-{a.edition}")
    pin = env.secrets().get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not pin:
        sys.exit("no admin PIN: set ADMIN_PIN in e2e/.env.local or run the wizard first")
    ok = getattr(rules, a.kind.replace("-", "_"))(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_endsession(a) -> int:
    from .flows import endsession
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"endsession-{a.device}-{a.edition}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not pin:
        sys.exit("no admin PIN: set ADMIN_PIN in e2e/.env.local or run the wizard first")
    base = f"http://{dev['lan_ip']}:{ed['port']}"
    ok = endsession.run(d, rep, base, pin, sec.get("BARTENDER_PIN") or env.test_pin(), a.bar_name)
    if ok and getattr(endsession.run, "old", None):
        from .flows.wizard import Wizard
        profile = dict(PROFILES[a.profile], bar_name=a.bar_name, pin=pin, port=ed["port"], fresh=False,
                       tip_link=sec.get("TIP_LINK"), stripe_sk=sec.get("STRIPE_SK_TEST"),
                       stripe_pk=sec.get("STRIPE_PK_TEST"))
        ok = Wizard(d, rep, profile, dev["platform"], dev).run() and endsession.check_old(rep, base, endsession.run.old)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_longpause(a) -> int:
    from .flows import longpause
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"longpause-{a.device}-{a.edition}")
    pin = env.secrets().get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    ok = longpause.run(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin, a.minutes)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_render(a) -> int:
    from .flows import render
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"render-{a.device}-{a.edition}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not pin:
        sys.exit("no admin PIN: set ADMIN_PIN in e2e/.env.local or run the wizard first")
    ok = render.run(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin,
                    sec.get("BARTENDER_PIN") or env.test_pin(), a.bar_name)
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_tips(a) -> int:
    from .flows import tips
    d, dev, ed = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    rep = Report(os.path.dirname(os.path.abspath(__file__)), f"tips-{a.device}-{a.edition}")
    sec = env.secrets()
    pin = sec.get("ADMIN_PIN") or latest_test_pin(a.device, a.edition)
    if not (pin and sec.get("TIP_LINK")):
        sys.exit("needs TIP_LINK in e2e/.env.local and a wizard run (with STRIPE_SK_TEST) first")
    ok = tips.run(d, rep, f"http://{dev['lan_ip']}:{ed['port']}", pin, sec["TIP_LINK"])
    print(f"\nreport: {rep.dir}/report.html")
    return 0 if ok else 1


def cmd_texts(a) -> int:
    d, _, _ = make_driver(a.device, a.edition)
    if isinstance(d, IOS):
        d.launch()
    for t in d.texts():
        print(t[:160])
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="e2e.run")
    sub = p.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("wizard"); w.set_defaults(f=cmd_wizard)
    t = sub.add_parser("texts"); t.set_defaults(f=cmd_texts)
    r = sub.add_parser("requests"); r.set_defaults(f=cmd_requests)
    wb = sub.add_parser("web"); wb.set_defaults(f=cmd_web)
    wb.add_argument("--bar-name", default="E2E Bar")
    ru = sub.add_parser("rules", help="pause / accepting / auto-manage, Local Only, Personal")
    ru.set_defaults(f=cmd_rules)
    ru.add_argument("--kind", default="venue", choices=["venue", "local-only", "personal"])
    es = sub.add_parser("endsession", help="End Session from the kiosk, old tokens refused")
    es.set_defaults(f=cmd_endsession)
    es.add_argument("--bar-name", default="E2E Bar")
    es.add_argument("--profile", default="licensed-wifi-remote", choices=sorted(PROFILES))
    lp = sub.add_parser("longpause", help="a long pause keeps Up Next (default 35 min)")
    lp.set_defaults(f=cmd_longpause)
    lp.add_argument("--minutes", type=int, default=35)
    rn = sub.add_parser("render", help="jukebars.com pages of an Internet session (wizard --profile licensed-internet)")
    rn.set_defaults(f=cmd_render)
    rn.add_argument("--bar-name", default="E2E Bar")
    tp = sub.add_parser("tips", help="tip with a Stripe test card; pop-up, Admin list (needs .env.local)")
    tp.set_defaults(f=cmd_tips)
    rd = sub.add_parser("round", help="fresh install, wizard, requests, web pages")
    rd.set_defaults(f=cmd_round)
    rd.add_argument("--profile", default="licensed-wifi-remote", choices=sorted(PROFILES))
    rd.add_argument("--bar-name", default="E2E Bar")
    for s in (w, t, r, wb, rd, ru, es, tp, rn, lp):
        s.add_argument("--device", required=True, choices=["tablet", "iphone"])
        s.add_argument("--edition", default="venue", choices=["venue", "personal"])
    w.add_argument("--profile", default="licensed-wifi-remote", choices=sorted(PROFILES))
    w.add_argument("--bar-name", default="E2E Bar")
    w.add_argument("--fresh", action="store_true", help="uninstall + install first (wipes the app's setup)")
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
