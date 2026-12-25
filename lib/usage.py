#!/usr/bin/env python3
"""Count Claude Code token use from local transcripts.

Reads every *.jsonl under --source (default ~/.claude/projects), counts each
model response once (streamed copies share a message id), and keeps only
responses inside the last --days days. Prints the aggregate as JSON, or writes
an interactive HTML page when --out is given.

Nothing leaves the machine: the page is a local file with the data inlined.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

FAMILIES = ("fable", "opus", "sonnet", "haiku")
MAX_TURNS = 600


def family(model):
    m = (model or "").lower()
    for f in FAMILIES:
        if f in m:
            return f
    return "other"


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def first_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                return block.get("text", "")
    return ""


NOT_A_PROMPT = ("<", "Caveat:", "Base directory for this skill", "Another Claude session sent a message",
                "[Request interrupted", "This session is being continued")


def clean_title(text):
    text = " ".join((text or "").split())
    if not text or text.startswith(NOT_A_PROMPT):
        return ""
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text).strip(" -:")
    return text[:90]


def collect(source, days):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    oldest_mtime = time.time() - (days + 1) * 86400
    seen = set()
    sessions = {}
    rows = {}
    totals = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}

    for root, _dirs, files in os.walk(source):
        for name in files:
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(root, name)
            try:
                if os.path.getmtime(path) < oldest_mtime:
                    continue
                fh = open(path, encoding="utf-8", errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    is_usage = '"usage"' in line
                    if not is_usage and '"type":"user"' not in line and '"type": "user"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    sid = rec.get("sessionId")
                    ts = parse_ts(rec.get("timestamp"))
                    if not sid or ts is None or ts < since:
                        continue
                    s = sessions.setdefault(sid, {
                        "id": sid, "project": os.path.basename(rec.get("cwd") or "") or "unknown",
                        "title": "", "first": ts, "last": ts, "models": {}, "turns": [],
                        "input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "responses": 0,
                    })
                    s["first"], s["last"] = min(s["first"], ts), max(s["last"], ts)
                    msg = rec.get("message") or {}
                    if not isinstance(msg, dict):
                        continue
                    if rec.get("type") == "user" and not s["title"] and not rec.get("isSidechain"):
                        raw = first_text(msg.get("content"))
                        s["title"] = clean_title(raw)
                        skill = re.match(r"Base directory for this skill: \S*/skills/([\w:-]+)", raw or "")
                        if skill and not s.get("fallback"):
                            s["fallback"] = "/" + skill.group(1)
                    usage = msg.get("usage") if is_usage else None
                    if not isinstance(usage, dict):
                        continue
                    key = msg.get("id") or rec.get("requestId")
                    if not key or key in seen:
                        continue
                    seen.add(key)
                    t = {
                        "input": int(usage.get("input_tokens") or 0),
                        "cache_write": int(usage.get("cache_creation_input_tokens") or 0),
                        "cache_read": int(usage.get("cache_read_input_tokens") or 0),
                        "output": int(usage.get("output_tokens") or 0),
                    }
                    fam = family(msg.get("model"))
                    total = sum(t.values())
                    for k, v in t.items():
                        s[k] += v
                        totals[k] += v
                    s["responses"] += 1
                    s["models"][fam] = s["models"].get(fam, 0) + total
                    day = ts.astimezone().strftime("%Y-%m-%d")
                    r = rows.setdefault((day, s["project"], fam), [0, 0, 0, 0])
                    for i, k in enumerate(("input", "cache_write", "cache_read", "output")):
                        r[i] += t[k]
                    if not rec.get("isSidechain"):
                        context = t["input"] + t["cache_write"] + t["cache_read"]
                        s["turns"].append([ts.isoformat(), context, t["output"], fam])

    out_sessions = []
    for s in sessions.values():
        if not s["responses"]:
            continue
        s["turns"].sort(key=lambda x: x[0])
        if len(s["turns"]) > MAX_TURNS:
            step = len(s["turns"]) / MAX_TURNS
            s["turns"] = [s["turns"][int(i * step)] for i in range(MAX_TURNS)]
        s["first"], s["last"] = s["first"].isoformat(), s["last"].isoformat()
        s["title"] = s["title"] or s.pop("fallback", "") or "(untitled session)"
        s.pop("fallback", None)
        out_sessions.append(s)
    out_sessions.sort(key=lambda s: s["last"], reverse=True)
    totals = dict(totals)
    return {
        "generated": now.isoformat(), "days": days, "totals": totals,
        "families": list(FAMILIES) + ["other"],
        "rows": [[d, p, f] + v for (d, p, f), v in sorted(rows.items())],
        "sessions": out_sessions,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--template")
    ap.add_argument("--brand-css")
    a = ap.parse_args()
    if a.days < 1:
        sys.exit("--days must be 1 or more")
    data = collect(a.source, a.days)
    if a.json or not a.out:
        json.dump(data, sys.stdout)
        return
    page = open(a.template, encoding="utf-8").read()
    brand = open(a.brand_css, encoding="utf-8").read()
    payload = json.dumps(data).replace("</", "<\\/")
    page = page.replace("/*BRAND_CSS*/", brand).replace("__USAGE_DATA__", payload)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    t = data["totals"]
    print(f"✓ {len(data['sessions'])} sessions, {sum(t.values()):,} tokens in {a.days} days → {a.out}")


if __name__ == "__main__":
    main()
