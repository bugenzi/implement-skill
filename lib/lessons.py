#!/usr/bin/env python3
"""Lessons: what past runs learned, in a plain JSON file any agent can use.

  lessons.py FILE add --kind KIND --text TEXT [--run RUN] [--id ID]
      Record a lesson. --id bumps an existing lesson instead of adding a new one.
      Same text (case and spacing ignored) also bumps instead of duplicating.
  lessons.py FILE list [--top N]      Markdown list, most seen first, for prompts.
  lessons.py FILE due [--min N]       Lessons seen N+ times (default 3) and not promoted yet.
  lessons.py FILE promote ID --to WHERE
      Mark a lesson as turned into a permanent rule (WHERE: file it went into).
  lessons.py FILE json                Print the raw file.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

KINDS = ("atlas", "blocked", "review", "guard", "plan", "other")


def load(path):
    try:
        data = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {"lessons": []}
    except ValueError as e:
        sys.exit(f"lessons: {path} is not valid JSON ({e}); fix or remove it")
    data.setdefault("lessons", [])
    return data


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".lessons-")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def norm(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def cmd_add(path, a):
    text = " ".join((a.text or "").split())
    if not text and not a.id:
        sys.exit("lessons: give --text, or --id to bump an existing lesson")
    data = load(path)
    today = date.today().isoformat()
    hit = None
    for lesson in data["lessons"]:
        if (a.id and lesson["id"] == a.id) or (not a.id and norm(lesson["text"]) == norm(text)):
            hit = lesson
            break
    if a.id and not hit:
        sys.exit(f"lessons: no lesson {a.id}")
    if hit:
        hit["count"] += 1
        hit["last"] = today
        if a.run and a.run not in hit["runs"]:
            hit["runs"] = (hit["runs"] + [a.run])[-10:]
        print(f"{hit['id']} seen {hit['count']}x")
    else:
        n = max((int(l["id"][1:]) for l in data["lessons"]), default=0) + 1
        hit = {"id": f"L{n}", "kind": a.kind, "text": text, "count": 1,
               "first": today, "last": today, "runs": [a.run] if a.run else [], "promoted": None}
        data["lessons"].append(hit)
        print(f"{hit['id']} added")
    save(path, data)


def ranked(data):
    return sorted(data["lessons"], key=lambda l: (l["count"], l["last"]), reverse=True)


def cmd_list(path, a):
    live = [l for l in ranked(load(path)) if not l["promoted"]][: a.top]
    if not live:
        print("No lessons yet.")
        return
    for l in live:
        print(f"- [{l['id']}, {l['kind']}, seen {l['count']}x] {l['text']}")


def cmd_due(path, a):
    due = [l for l in ranked(load(path)) if not l["promoted"] and l["count"] >= a.min]
    for l in due:
        print(f"- [{l['id']}, {l['kind']}, seen {l['count']}x] {l['text']}")
    if not due:
        print("Nothing due.")


def cmd_promote(path, a):
    data = load(path)
    for l in data["lessons"]:
        if l["id"] == a.id:
            l["promoted"] = {"to": a.to, "on": date.today().isoformat()}
            save(path, data)
            print(f"{a.id} promoted to {a.to}")
            return
    sys.exit(f"lessons: no lesson {a.id}")


def main(argv):
    p = argparse.ArgumentParser(prog="lessons", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("--kind", choices=KINDS, default="other")
    s.add_argument("--text", default="")
    s.add_argument("--run", default="")
    s.add_argument("--id", default="")
    s = sub.add_parser("list")
    s.add_argument("--top", type=int, default=15)
    s = sub.add_parser("due")
    s.add_argument("--min", type=int, default=3)
    s = sub.add_parser("promote")
    s.add_argument("id")
    s.add_argument("--to", required=True)
    sub.add_parser("json")
    a = p.parse_args(argv[1:])
    if a.cmd == "add":
        cmd_add(a.file, a)
    elif a.cmd == "list":
        cmd_list(a.file, a)
    elif a.cmd == "due":
        cmd_due(a.file, a)
    elif a.cmd == "promote":
        cmd_promote(a.file, a)
    else:
        print(json.dumps(load(a.file), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv)
