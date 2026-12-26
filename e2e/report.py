"""Collects checks + screenshots of a run into out/<run>/report.html."""
import html, os, re, time

_SECRET = re.compile(r"(sk|pk|rk)_(test|live)_[A-Za-z0-9]+|buy\.stripe\.com/[A-Za-z0-9_]+")


def mask(text: str) -> str:
    """Never let a Stripe key or Payment Link reach a report or the console."""
    return _SECRET.sub(lambda m: m.group(0).split("_")[0] + "_•••" if not m.group(0).startswith("buy")
                       else "buy.stripe.com/•••", text or "")


class Report:
    def __init__(self, root: str, name: str):
        self.dir = os.path.join(root, "out", time.strftime("%Y%m%d-%H%M%S") + "-" + name)
        os.makedirs(self.dir, exist_ok=True)
        self.rows, self.n = [], 0

    def path(self, label: str) -> str:
        self.n += 1
        safe = "".join(c if c.isalnum() else "_" for c in label)[:40]
        return os.path.join(self.dir, f"{self.n:03d}-{safe}.png")

    def check(self, label: str, ok: bool, detail: str = "", shot: str | None = None) -> bool:
        label, detail = mask(label), mask(detail)
        self.rows.append((label, ok, detail, shot))
        print(f"  {'✓' if ok else '✗'} {label}{' — ' + detail if detail else ''}", flush=True)
        self.write()
        return ok

    def note(self, label: str, shot: str | None = None, detail: str = ""):
        label, detail = mask(label), mask(detail)
        self.rows.append((label, None, detail, shot)); self.write()

    @property
    def failed(self) -> int:
        return sum(1 for r in self.rows if r[1] is False)

    def write(self):
        out = ["<!doctype html><meta charset=utf-8><title>JukeBar run</title><style>"
               "body{font:15px system-ui;background:#111;color:#eee;margin:24px}"
               ".r{display:flex;gap:16px;align-items:flex-start;border-bottom:1px solid #333;padding:10px 0}"
               ".ok{color:#6c6}.bad{color:#f66}.note{color:#aaa}img{max-height:420px;border:1px solid #444}"
               "</style>",
               f"<h1>{html.escape(os.path.basename(self.dir))}</h1>",
               f"<p>{sum(1 for r in self.rows if r[1])} passed · {self.failed} failed</p>"]
        for label, ok, detail, shot in self.rows:
            cls, mark = ("ok", "✓") if ok else ("note", "·") if ok is None else ("bad", "✗")
            img = f'<a href="{html.escape(os.path.basename(shot))}"><img src="{html.escape(os.path.basename(shot))}"></a>' if shot else ""
            out.append(f'<div class=r><div style="min-width:420px"><b class={cls}>{mark}</b> '
                       f'{html.escape(label)}<br><small>{html.escape(detail)}</small></div>{img}</div>')
        open(os.path.join(self.dir, "report.html"), "w").write("\n".join(out))
