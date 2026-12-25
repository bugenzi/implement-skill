#!/usr/bin/env python3
"""Review gate: code in a task worktree reaches a commit or a PR only after a passing review.

A passing review records a fingerprint of the worktree's full content (committed, staged,
unstaged and untracked files). The gate compares the current content with it, so any edit
after the review needs a new review. Committing does not change the content, so a review
recorded before the commit still covers the PR.

  gate.py record DIR [--by WHO] [--note TEXT]   record a passing review of DIR as it is now
  gate.py check DIR                             exit 0 if DIR is reviewed as it is now, else 1
  gate.py hook                                  Claude Code PreToolUse hook (reads JSON on stdin);
                                                exit 2 blocks git commit / gh pr create in an
                                                unreviewed task worktree
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

GATED = re.compile(r"\bgit\b(?:\s+-C\s+\S+)?\s+commit\b|\bgh\s+pr\s+create\b")


def git(dir_, *args, env=None):
    return subprocess.run(["git", "-C", str(dir_), *args], capture_output=True, text=True, env=env)


def toplevel(dir_):
    r = git(dir_, "rev-parse", "--show-toplevel")
    return Path(r.stdout.strip()) if r.returncode == 0 else None


def workspace_of(top):
    """<workspace>/.worktrees/<name> -> <workspace>; anything else is not a task worktree."""
    return top.parent.parent if top.parent.name == ".worktrees" else None


def fingerprint(top):
    """Tree hash of the worktree's full content, built in a throwaway index so nothing is staged."""
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        for args in (("read-tree", "HEAD"), ("add", "-A"), ("write-tree",)):
            r = git(top, *args, env=env)
            if r.returncode != 0:
                sys.exit(f"gate: git {' '.join(args)} failed in {top}: {r.stderr.strip()[:200]}")
        return r.stdout.strip()


def marker(ws, top):
    key = hashlib.sha1(str(top).encode()).hexdigest()[:12]
    return ws / ".claude" / "implement" / "reviews" / f"{top.name}-{key}.json"


def resolve(dir_):
    top = toplevel(dir_)
    if not top:
        sys.exit(f"gate: {dir_} is not in a git repo")
    ws = workspace_of(top)
    if not ws:
        sys.exit(f"gate: {top} is not a task worktree (<workspace>/.worktrees/<name>)")
    return top, ws


def cmd_record(a):
    top, ws = resolve(a.dir)
    m = marker(ws, top)
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text(json.dumps({
        "worktree": str(top), "tree": fingerprint(top), "by": a.by, "note": a.note,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2) + "\n")
    print(f"review recorded for {top.name}")


def check(top, ws):
    m = marker(ws, top)
    try:
        rec = json.loads(m.read_text())
    except (OSError, ValueError):
        return False, f"{top.name} has no passing review."
    if rec.get("tree") != fingerprint(top):
        return False, f"{top.name} changed after its review ({rec.get('at')}, by {rec.get('by')})."
    return True, f"{top.name} reviewed {rec.get('at')} by {rec.get('by')}."


def cmd_check(a):
    top, ws = resolve(a.dir)
    ok, msg = check(top, ws)
    print(msg)
    return 0 if ok else 1


def target_dir(cmd, cwd):
    m = re.match(r"\s*cd\s+(\"[^\"]+\"|'[^']+'|\S+)\s*(?:&&|;)", cmd)
    if m:
        return Path(os.path.expanduser(m.group(1).strip("'\""))).resolve() if not m.group(1).startswith("$") else Path(cwd)
    m = re.search(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)", cmd)
    if m:
        return Path(os.path.expanduser(m.group(1).strip("'\"")))
    return Path(cwd)


def cmd_hook(_a):
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not GATED.search(cmd):
        return 0
    top = toplevel(target_dir(cmd, data.get("cwd") or os.getcwd()))
    ws = workspace_of(top) if top else None
    if not ws:
        return 0
    ok, msg = check(top, ws)
    if ok:
        return 0
    kit = Path(__file__).resolve().parent.parent
    print(
        f"Review gate: {msg} Code in a task worktree is committed or opened as a PR only after a passing review.\n"
        f"Run the review (spawn the implement-manager agent on {top} with the plan summary), fix what it finds, "
        f"and when it passes record it: \"{kit}/bin/implement\" review-gate record {top} --by <reviewer>",
        file=sys.stderr,
    )
    return 2


def main(argv):
    p = argparse.ArgumentParser(prog="gate", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("record")
    s.add_argument("dir")
    s.add_argument("--by", default="reviewer")
    s.add_argument("--note", default="")
    s = sub.add_parser("check")
    s.add_argument("dir")
    sub.add_parser("hook")
    a = p.parse_args(argv[1:])
    return {"record": cmd_record, "check": cmd_check, "hook": cmd_hook}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
