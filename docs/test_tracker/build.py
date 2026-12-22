#!/usr/bin/env python3
"""Build the JukeBar test tracker page from docs/full_system_test_plan.md.

The master plan stays the single source of truth: checkbox state, the italic result notes under
each item, and "Appendix B — Bugs found during testing". This script turns them into one HTML
page (docs/test_tracker/index.html), which is published as a claude.ai artifact.

    python3 docs/test_tracker/build.py

Each bug in Appendix B is shown under the test named in its "Found during:" line (matched as a
substring of the test's text), and the test named in its "Regression test:" line is badged.
"""
import datetime
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
PLAN = HERE.parent / "full_system_test_plan.md"
TEMPLATE = HERE / "template.html"
OUT = HERE / "index.html"

CHECK = re.compile(r"^(\s*)- \[([^\]]{1,3})\]\s?(.*)$")
BUG_HEAD = re.compile(r"^### (B\d+) · ([0-9-]+) · ([^·]+?) · (.+)$")
FIELD = re.compile(r"^- \*\*([^*]+?):\*\*\s*(.*)$")


def is_done(mark):
    return mark.strip().lower() in ("x", "ok")


def title_of(text):
    """Split an item's text into (tags, title, body). Leading **(…)** / `[Both]` become tags."""
    tags, t = [], text.strip()
    while True:
        m = re.match(r"^\*\*\(([^)]*)\)\s*(.*?)\*\*\s*", t) or re.match(r"^`\[([^\]]+)\]`\s*", t)
        if not m:
            break
        tags.append(m.group(1))
        rest = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
        t = (f"**{rest}** " if rest else "") + t[m.end():]
    m = re.match(r"^\*\*(.+?)\*\*", t)
    if m:
        return tags, m.group(1).rstrip(":").strip(), t[m.end():].lstrip(" :—-").strip()
    m = re.match(r"^(.{12,150}?)(?::\s|\.\s|\s—\s)", t)
    if m:
        return tags, m.group(1).strip(), t[m.end():].strip()
    if len(t) <= 150:
        return tags, t, ""
    cut = t.rfind(" ", 0, 140)
    return tags, t[:cut] + "…", t


def parse(md):
    sections, bugs = [], []
    lines = md.splitlines()
    cur_sec = cur_item = cur_target = None
    note_open = False
    in_appendix = False
    bug = None
    for raw in lines:
        if raw.startswith("## Appendix B"):
            in_appendix = True
            continue
        if in_appendix:
            m = BUG_HEAD.match(raw)
            if m:
                bug = {"id": m.group(1), "date": m.group(2), "platform": m.group(3).strip(),
                       "title": m.group(4).strip(), "fields": {}}
                bugs.append(bug)
                last_field = None
                continue
            if bug is None:
                continue
            f = FIELD.match(raw)
            if f:
                rest = f.group(2)
                # "Fix: … · **Verified:** …" carries two fields on one line
                parts = re.split(r"\s*·\s*\*\*([^*]+?):\*\*\s*", rest)
                bug["fields"][f.group(1)] = parts[0].strip()
                last_field = f.group(1)
                for i in range(1, len(parts) - 1, 2):
                    bug["fields"][parts[i]] = parts[i + 1].strip()
                    last_field = parts[i]
            elif raw.startswith("  ") and raw.strip() and last_field:
                bug["fields"][last_field] += " " + raw.strip()
            continue
        if raw.startswith("## ") or raw.startswith("### "):
            level = 2 if raw.startswith("## ") else 3
            title = raw.lstrip("#").strip()
            # Edition tag at the end of a heading: {Common} / {Personal} / {Venue} (2026-12-14,
            # edition split). A ### section inherits its ## parent's tag unless it has its own.
            em = re.search(r"\s*\{(Common|Personal|Venue)\}\s*$", title)
            parent_ed = next((x["edition"] for x in reversed(sections) if x["level"] == 2), "Common")
            edition = em.group(1) if em else ("Common" if level == 2 else parent_ed)
            title = title[:em.start()].rstrip() if em else title
            cur_sec = {"id": f"s{len(sections) + 1}", "level": level, "edition": edition,
                       "title": title, "items": []}
            sections.append(cur_sec)
            cur_item = cur_target = None
            continue
        m = CHECK.match(raw)
        if m and cur_sec is not None:
            indent, mark, text = len(m.group(1)), m.group(2), m.group(3)
            target = {"done": is_done(mark), "text": text, "notes": []}
            if indent == 0 or cur_item is None:
                target.update(id=f"t{sum(len(s['items']) for s in sections) + 1}", subs=[])
                cur_sec["items"].append(target)
                cur_item = target
            else:
                cur_item["subs"].append(target)
            cur_target, note_open = target, False
            continue
        if cur_target is not None and raw.startswith((" ", "\t")) and raw.strip():
            t = raw.strip()
            if note_open:
                cur_target["notes"][-1] += " " + t
            elif t.startswith("_"):
                cur_target["notes"].append(t)
            else:
                cur_target["text"] += " " + t
            last = cur_target["notes"][-1] if cur_target["notes"] else ""
            note_open = bool(cur_target["notes"]) and (note_open or t.startswith("_")) \
                and not (last.endswith("_") and len(last) > 1)
            continue
        if not raw.strip():
            continue
        cur_item = cur_target = None
    # A "· **Verified:** …" that wrapped onto a continuation line was glued into the field
    # above it; split it out now so every bug's fields are complete.
    for b in bugs:
        for key, val in list(b["fields"].items()):
            parts = re.split(r"\s*·\s*\*\*([^*]+?):\*\*\s*", val)
            if len(parts) > 1:
                b["fields"][key] = parts[0].strip()
                for i in range(1, len(parts) - 1, 2):
                    b["fields"][parts[i]] = parts[i + 1].strip()
    for s in sections:
        for it in s["items"]:
            it["tags"], it["title"], it["body"] = title_of(it["text"])
            m = re.match(r"^`\[([^\]]+)\]`\s*", it["title"])
            if m:
                it["tags"].append(m.group(1))
                it["title"] = it["title"][m.end():]
            for t in [it] + it["subs"]:
                t["notes"] = [n.strip("_ ").strip() for n in t["notes"]]
    return [s for s in sections if s["items"] or s["level"] == 2], bugs


def link_bugs(sections, bugs):
    items = [it for s in sections for it in s["items"]]
    for b in bugs:
        for key, attr in (("Found during", "found_in"), ("Regression test", "regression")):
            needle = re.sub(r"^§\S+\s*", "", b["fields"].get(key, "")).strip('" ')
            needle = needle.strip("“”\"")
            hit = next((it for it in items if needle and needle.lower() in it["text"].lower()), None)
            # Else a quoted phrase from the line ("…" = the test's own words), never looser.
            for q in ([] if hit else re.findall(r'["“]\**([^"”*]{6,})\**["”]', b["fields"].get(key, ""))):
                hit = next((it for it in items if q.lower() in it["text"].lower()), None)
                if hit:
                    break
            b[attr] = hit["id"] if hit else None
            if hit is not None:
                hit.setdefault("bugs" if attr == "found_in" else "regression_for", []).append(b["id"])


def main():
    md = PLAN.read_text()
    sections, bugs = parse(md)
    link_bugs(sections, bugs)
    try:
        rev = subprocess.run(["git", "-C", str(HERE), "log", "-1", "--format=%h %cd",
                              "--date=format:%Y-%m-%d %H:%M", "--", str(PLAN)],
                             capture_output=True, text=True).stdout.strip()
    except OSError:
        rev = ""
    data = {"built": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "plan_rev": rev,
            "sections": sections, "bugs": bugs}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    OUT.write_text(TEMPLATE.read_text().replace("/*DATA*/null", blob))
    n = sum(len(s["items"]) for s in sections)
    unlinked = [b["id"] for b in bugs if not b["found_in"]]
    print(f"{OUT}: {len(sections)} sections, {n} tests, {len(bugs)} bugs"
          + (f" — UNLINKED: {unlinked}" if unlinked else ""))


if __name__ == "__main__":
    main()
