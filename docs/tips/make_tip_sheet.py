"""Writes the tip snippets into every page that shows them, between marker comments, so they
stay identical everywhere. Run after editing tip_sheet.html or tips_staff.html.

- tip_sheet.html  → the three customer pages (render, iOS WiFi, Android WiFi)
- tips_staff.html → the six admin + bartender pages (same three places)"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE.parents[1] / "static"
IOS = pathlib.Path.home() / "dev/giffy/JukeBar/JukeBar/WebApps"
AND = pathlib.Path.home() / "dev/giffy/spotonjukebar/app/src/main/assets"


def inject(pages, snip, tag):
    pat = re.compile(rf"<!--{tag}-->.*?<!--/{tag}-->", re.S)
    for p in pages:
        s = p.read_text()
        if pat.search(s):
            s = pat.sub(lambda _: snip, s)
        elif "</body>" in s:
            s = s.replace("</body>", snip + "\n</body>", 1)
        else:
            sys.exit(f"no </body> in {p}")
        p.write_text(s)
        print("wrote", p)


inject([d / "customer.html" for d in (WEB, IOS, AND)],
       (HERE / "tip_sheet.html").read_text().strip(), "TIP_SHEET")
inject([d / f for d in (WEB, IOS, AND) for f in ("admin.html", "bartender.html")],
       (HERE / "tips_staff.html").read_text().strip(), "TIPS_STAFF")
