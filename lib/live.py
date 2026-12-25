#!/usr/bin/env python3
"""Live view of workflow runs and Docker containers.

Reads Claude Code's own run files, never the network:
  ~/.claude/projects/*/<session>/subagents/workflows/<runId>/journal.jsonl   (written while a run moves)
  ~/.claude/projects/*/<session>/workflows/<runId>.json                     (written when a run ends)

  live.py json          print the state as JSON
  live.py run <runId>   print one run in full, also when it is no longer recent
  live.py statusline    one line for Claude Code's statusLine (reads its JSON on stdin)
  live.py serve [port]  serve live.html and /state.json on 127.0.0.1 (default 7357)
"""
import json
import re
from datetime import datetime
import os
import subprocess
import sys
import tempfile
import time
from glob import glob
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
HERE = Path(__file__).resolve().parent
RECENT_S = 15 * 60      # runs that moved in the last 15 minutes come with every step
HISTORY_S = 24 * 3600   # older ones, up to a day, come as one short record
STALE_S = 10 * 60       # a run with no journal write for this long is not "running"
SPIN = "◐◓◑◒"
DOCKER_CACHE_S = 10    # the status line refreshes often; docker ps is slow


def _read_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def _journal(p):
    out = []
    try:
        with open(p) as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out

# What each agent did, read from its own transcript. Everything shown is cut short and
# scrubbed of anything that looks like a credential before it leaves this module.
SECRET = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}"
    r"|xox[abpr]-[A-Za-z0-9-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
SECRET_KV = re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)(\s*[=:]\s*|\s+bearer\s+)(\S+)")
HOME = str(Path.home())
_cache = {}


def _scrub(text):
    text = SECRET.sub("[hidden]", str(text))
    return SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + "[hidden]", text)


def _cut(text, n):
    return text if len(text) <= n else text[: n - 1] + "…"


def _clean(text, n=160):
    return _cut(" ".join(_scrub(text).split()), n)


def _clean_lines(text, n):
    """Like _clean, but keeps line breaks, so a long answer stays readable."""
    lines = "\n".join(" ".join(line.split()) for line in _scrub(text).splitlines())
    return _cut(re.sub(r"\n{3,}", "\n\n", lines).strip(), n)


def _ts(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


_roots = {}


def _repo(raw):
    """(name, is a worktree) of the git repo a path is in, or None. A worktree counts as its repo."""
    p = Path(raw)
    for d in [p, *p.parents][:8]:
        if str(d) in _roots:
            return _roots[str(d)]
        git = d / ".git"
        if git.exists():
            name, tree = d.name, False
            if git.is_file():
                try:
                    m = re.match(r"gitdir:\s*(.+)/\.git/worktrees/", git.read_text())
                except OSError:
                    m = None
                name, tree = (Path(m.group(1)).name, True) if m else (name, tree)
            _roots[str(d)] = (name, tree)
            return name, tree
    if "/.worktrees/" in raw:   # the worktree is already removed: cut the ticket and slug off its name
        name = raw.split("/.worktrees/", 1)[1].split("/", 1)[0]
        return re.sub(r"-[a-z]+-\d+(-.*)?$", "", name), True
    return None


def _short_path(raw):
    """The git repo a path is in, else the last parts of the path."""
    repo = _repo(raw)
    if repo:
        return repo[0]
    parts = [x for x in raw.replace(HOME, "~").split("/") if x]
    return "/".join(parts[-2:])


def _describe(tool, inp):
    inp = inp if isinstance(inp, dict) else {}
    where = inp.get("file_path") or inp.get("path") or inp.get("notebook_path") or ""
    if tool == "Bash":
        cmd = str(inp.get("command") or "")
        m = re.match(r"\s*cd\s+(\S+)\s*(?:&&|;)\s*(.*)", cmd, re.S)
        if m:
            where, cmd = m.group(1).strip("'\""), m.group(2)
        what = inp.get("description") or cmd
    elif tool in ("Read", "Edit", "Write", "NotebookEdit"):
        what = Path(str(where)).name
    elif tool in ("Grep", "Glob"):
        what = inp.get("pattern") or ""
    elif tool == "Skill":
        what = inp.get("skill") or ""
    else:
        what = next((v for v in inp.values() if isinstance(v, str)), "")
    return _clean(what, 140), os.path.expanduser(str(where))


def _agent_detail(path):
    try:
        st = path.stat()
    except OSError:
        return {"events": [], "prompt": "", "tools": 0, "first": None, "repos": {}}
    key = (str(path), st.st_mtime, st.st_size)
    if key in _cache:
        return _cache[key]
    events, prompt, tools, first, repos = [], "", 0, None, {}
    for e in _journal(path):
        msg = e.get("message") or {}
        content = msg.get("content")
        if e.get("type") == "user" and not first and isinstance(content, str):
            prompt += content + "\n"   # everything the agent was told before its first answer
        if e.get("type") != "assistant" or not isinstance(content, list):
            continue
        ts = _ts(e.get("timestamp"))
        first = first or ts
        for c in content:
            if c.get("type") == "tool_use":
                tools += 1
                if c.get("name") in ("StructuredOutput", "SubagentHandback"):
                    continue   # the agent handing in its result, which is shown as the result
                what, path_used = _describe(c.get("name"), c.get("input"))
                repo = _repo(path_used) if path_used else None
                if repo:
                    # a repo the run changes says more about its project than one it only reads
                    weight = 2 if repo[1] else 1 if c.get("name") in ("Edit", "Write", "NotebookEdit") else 0
                    old = repos.get(repo[0], (0, 0))
                    repos[repo[0]] = (max(old[0], weight), old[1] + 1)
                events.append({"ts": ts, "kind": "tool", "tool": c.get("name") or "", "what": what,
                               "where": _short_path(path_used) if path_used else ""})
            elif c.get("type") == "text" and c.get("text", "").strip():
                events.append({"ts": ts, "kind": "say", "tool": "", "what": _clean(c["text"], 220), "where": ""})
    out = {"events": events[-12:], "prompt": prompt, "tools": tools, "first": first, "repos": repos}
    _cache.clear() if len(_cache) > 200 else None
    _cache[key] = out
    return out


def _many(items, word):
    return f"{len(items)} {word}{'' if len(items) == 1 else 's'}"


def _names(paths):
    names = [Path(str(p)).name for p in paths]
    return ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")


def _workflow_result(r):
    """One sentence for each result the implement workflow asks its agents for, or ""."""
    lists = {k for k, v in r.items() if isinstance(v, list)}
    if "worktrees" in lists:
        return "Worktrees ready: " + ", ".join(str(w.get("repo")) for w in r["worktrees"] if isinstance(w, dict))
    if {"facts", "files"} <= lists:
        return f"{_many(r['facts'], 'fact')} from {_many(r['files'], 'file')}"
    if "tasks" in lists:
        return f"{_many(r['tasks'], 'task')} · {r.get('summary') or ''}"
    if "changed_files" in lists:
        return "Changed " + (_names(r["changed_files"]) or "nothing")
    if "problems" in lists and "passed" in r:
        return "Checks pass" if r["passed"] else "Checks fail" + (f": {r['problems'][0]}" if r["problems"] else "")
    if "failure_kind" in r and "passed" in r:
        return "The test passes" if r["passed"] else "The test fails"
    if "reproduced" in r:
        return f"Reproduced by {_names([r.get('test_file') or 'a failing test'])}" if r["reproduced"] else f"Not reproduced: {r.get('failure') or 'no failing test'}"
    if "test_file" in r:
        return "Wrote " + _names([r["test_file"]])
    if "findings" in lists and r.get("verdict") in ("ok", "fix"):
        return f"{_many(r['findings'], 'finding')} to fix: " + "; ".join(map(str, r["findings"][:2])) if r["findings"] else "Review found nothing to fix"
    return ""


def _preview(result, n=300):
    if result is None:
        return ""
    if isinstance(result, str):
        return _clean(result, n)
    if isinstance(result, dict) and "facts" in result and "pages" in result:
        return _clean(f"{len(result['pages'])} pages, {len(result['facts'])} facts · repos: {', '.join(map(str, result.get('repos') or []))}", n)
    if isinstance(result, dict):
        known = _workflow_result(result)
        if known:
            return _clean(known, n)
        for k in ("reason", "summary", "answer", "verdict", "failure", "hypothesis"):
            if result.get(k):
                v = result[k]
                extra = ""
                if k == "verdict" and result.get("findings"):
                    extra = f" · {len(result['findings'])} findings: " + "; ".join(map(str, result["findings"][:2]))
                return _clean(f"{k}: {v}{extra}", n)
        flat = lambda v: "; ".join(map(str, v[:2])) if isinstance(v, list) else v
        return _clean(", ".join(f"{k}: {flat(v)}" for k, v in list(result.items())[:4]), n)
    return _clean(json.dumps(result), n)


def _task_from_prompt(prompt):
    m = re.search(r"Task \((\w+)\): (.+)", prompt or "")
    return (m.group(1), m.group(2).split("\n")[0]) if m else ("", "")


def _why(status, final, mtime):
    res = final.get("result") if isinstance(final.get("result"), dict) else {}
    if res.get("reason"):
        return res["reason"]
    if status == "killed":
        return "Stopped before it finished: someone stopped it, or the session that started it ended."
    if status == "stalled":
        return f"No activity since {time.strftime('%H:%M', time.localtime(mtime))}. The session that started it may be gone."
    if status == "failed":
        return final.get("error") or "The workflow script failed."
    return ""


def _title(session):
    """The chat's title: the one the desktop app saved, else the last one in the transcript."""
    saved = (_read_json(session / "custom-title.json") or {}).get("customTitle")
    if saved:
        return _clean(saved, 90)
    try:
        with open(session.with_suffix(".jsonl"), "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 200_000))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    found = re.findall(r'"(?:customTitle|aiTitle)":("(?:[^"\\]|\\.)*")', tail)
    try:
        return _clean(json.loads(found[-1]), 90) if found else ""
    except ValueError:
        return ""


TICKET = re.compile(r"\b(?!(?:UTF|SHA|ISO|RFC|HTTP|TLS|AES|FR)-)([A-Z][A-Z0-9]{1,9}-\d{2,6})\b")
SENTRY = re.compile(r"\b[Ss]entry\b.{0,20}?\b([A-Z][A-Z0-9-]*-(?=[A-Z]*\d)[0-9A-Z]{2,5})\b")


def _group(task, slug, session):
    """What a run belongs to: its ticket, else the chat that started it.

    The ticket comes from the task text, which is there from the first second. The slug is only
    written when a run ends, so a run that relied on it would change groups at the end."""
    m = SENTRY.search(task) or TICKET.search(task) or TICKET.search(slug.upper())
    ticket = m.group(1) if m else ""
    first = re.match(r".+?[.?!](?=\s|$)", task)
    title = _title(session) or _clean(first.group(0) if first else task, 90) or "Other runs"
    return {"id": ticket or session.name, "ticket": ticket, "title": title}


_launches = {}


def _launch(session, run_id):
    """(name, script) from the chat's transcript, for a run started from a script file."""
    if run_id not in _launches:
        try:
            with open(session.with_suffix(".jsonl")) as f:
                line = next((x for x in f if f'"runId":"{run_id}"' in x.replace(": ", ":") and '"scriptPath"' in x), None)
            told = json.loads(line)["toolUseResult"] if line else {}
        except (OSError, ValueError, KeyError):
            told = {}
        if not isinstance(told, dict) or not told:
            return "", ""   # not cached: the line is written a moment after the run starts
        _launches[run_id] = (told.get("workflowName") or "", told.get("scriptPath") or "")
    return _launches[run_id]


def _run(rd, mtime, now, detail):
    run_id = rd.name
    final = _read_json(rd.parents[2] / "workflows" / f"{run_id}.json") or {}
    scripts = glob(str(rd.parents[2] / "workflows" / "scripts" / f"*-{run_id}.js"))
    guessed = Path(scripts[0]).name[: -len(f"-{run_id}.js")] if scripts else ""
    if not scripts and not final:
        guessed, script = _launch(rd.parents[2], run_id)
        scripts = [script] if script else []
    declared = []
    if scripts and not final.get("phases"):
        try:
            head = Path(scripts[0]).read_text()[:4000]
            block = re.search(r"phases\s*:\s*\[(.*?)\]", head, re.S)
            declared = re.findall(r"title\s*:\s*['\"]([^'\"]+)['\"]", block.group(1)) if block else []
        except OSError:
            pass
    agents, order = {}, []
    for e in _journal(rd / "journal.jsonl"):
        aid = e.get("agentId")
        if not aid:
            continue
        if aid not in agents:
            order.append(aid)
            agents[aid] = {"id": aid, "label": "", "phase": "", "state": "running"}
        if e.get("type") == "started":
            agents[aid].update(label=e.get("label") or "", phase=e.get("phase") or "")
        elif e.get("type") == "result":
            agents[aid]["state"] = "done"
            agents[aid]["result"] = _preview(e.get("result"))
    for aid in order:
        a = agents[aid]
        meta = _read_json(rd / f"agent-{aid}.meta.json") or {}
        a["model"] = meta.get("model") or ""
        a["phase"] = a["phase"] or meta.get("workflowPhase") or ""
        try:
            a["idle_s"] = int(now - (rd / f"agent-{aid}.jsonl").stat().st_mtime)
        except OSError:
            a["idle_s"] = None
    status = final.get("status") or ("running" if now - mtime < STALE_S else "stalled")
    if status == "completed" and isinstance(final.get("result"), dict) and final["result"].get("status") == "blocked":
        status = "blocked"
    if status == "running" and any(a["state"] == "done" for a in agents.values()) and not any(
        a["state"] == "running" for a in agents.values()
    ) and now - mtime > 60:
        status = "stalled"
    run = {
        "id": run_id,
        "name": final.get("workflowName") or guessed or "workflow",
        "status": status,
        "phases": [p.get("title") for p in final.get("phases") or []] or declared,
        "agents": [agents[a] for a in order],
        "tokens": final.get("totalTokens"),
        "duration_ms": final.get("durationMs"),
        "updated": int(mtime),
    }
    if detail:
        args = final.get("args") if isinstance(final.get("args"), dict) else {}
        kind, task = args.get("kind") or "", str(args.get("task") or "")
        feed, started, repos = [], [], {}
        for a in run["agents"]:
            d = _agent_detail(rd / f"agent-{a['id']}.jsonl")
            if not task:
                kind, task = _task_from_prompt(d["prompt"])
            started += [d["first"]] if d["first"] else []
            for name, (weight, uses) in d["repos"].items():
                old = repos.get(name, (0, 0))
                repos[name] = (max(old[0], weight), old[1] + uses)
            a["events"], a["tools"] = d["events"], d["tools"]
            last = next((ev for ev in reversed(d["events"]) if ev["kind"] == "tool"), None)
            a["now"] = last["what"] if last else ""
            a["where"] = next((ev["where"] for ev in reversed(d["events"]) if ev["where"]), "")
            feed += [dict(ev, agent=a["label"] or a["id"]) for ev in d["events"]]
        feed.sort(key=lambda ev: ev["ts"] or 0, reverse=True)
        res = final.get("result") if isinstance(final.get("result"), dict) else {}
        top = max((w for w, _ in repos.values()), default=0)
        used = sorted((n for n, (w, _) in repos.items() if w == top), key=lambda n: -repos[n][1])
        run.update(
            kind=kind,
            task=_clean(task, 1200),
            group=_group(_clean(task.strip().split("\n")[0], 400), str(args.get("slug") or ""), rd.parents[2]),
            repos=used[:4],
            project=used[0] if used else "",
            started=int((final.get("startTime") or 0) / 1000) or int(min(started, default=mtime)),
            why=_clean(_why(status, final, mtime), 400),
            outcome=_clean_lines(res.get("answer") or (res.get("plan") or {}).get("summary") or "", 2400) if status == "completed" else "",
            outcome_kind="answer" if res.get("answer") else "plan",
            logs=[_clean(x, 200) for x in (final.get("logs") or [])][-10:],
            feed=feed[:30],
        )
    return run


def _run_dirs():
    for jp in glob(str(ROOT / "*" / "*" / "subagents" / "workflows" / "wf_*" / "journal.jsonl")):
        rd = Path(jp).parent
        yield rd, max((f.stat().st_mtime for f in rd.iterdir()), default=0)


def runs(now=None, detail=False):
    now = now or time.time()
    found = [_run(rd, mtime, now, detail) for rd, mtime in _run_dirs() if now - mtime <= RECENT_S]
    found.sort(key=lambda r: r["updated"], reverse=True)
    return found


_past = {}


def history(now):
    """Runs of the last day that are no longer recent, without their steps."""
    found = []
    for rd, mtime in _run_dirs():
        if not RECENT_S < now - mtime <= HISTORY_S:
            continue
        key = (str(rd), mtime)
        if key not in _past:
            run = _run(rd, mtime, now, True)
            for k in ("feed", "logs", "outcome"):
                run.pop(k)
            run["agents"] = [{k: a[k] for k in ("id", "label", "phase", "state")} for a in run["agents"]]
            _past[key] = run
        found.append(_past[key])
    found.sort(key=lambda r: r["updated"], reverse=True)
    return found


def one_run(run_id):
    """One run in full, or None. The id is matched against the runs on disk, never used as a path."""
    return next((_run(rd, mtime, time.time(), True) for rd, mtime in _run_dirs() if rd.name == run_id), None)


def docker():
    try:
        out = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}\t{{.Status}}\t{{.Image}}"],
            capture_output=True, text=True, timeout=4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"ok": False, "containers": []}
    if out.returncode != 0:
        return {"ok": False, "containers": []}
    rows = []
    for line in out.stdout.splitlines():
        name, st, image = (line.split("\t") + ["", ""])[:3]
        health = "healthy" if "(healthy)" in st else "unhealthy" if "unhealthy" in st else "starting" if "starting" in st else "up"
        rows.append({"name": name, "status": st, "health": health, "image": image.split("/")[-1][:40]})
    return {"ok": True, "containers": rows}


def docker_cached():
    """docker() at most once per DOCKER_CACHE_S, shared across status line calls."""
    path = Path(tempfile.gettempdir()) / f"implement-docker-{os.getuid()}.json"
    try:
        st = path.stat()
        if st.st_uid == os.getuid() and time.time() - st.st_mtime < DOCKER_CACHE_S:
            cached = json.loads(path.read_text())
            if isinstance(cached, dict) and "ok" in cached:
                return cached
    except (OSError, ValueError):
        pass
    result = docker()
    tmp = path.with_name(f"{path.name}.{os.getpid()}")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(result, f)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
    return result


def state():
    now = time.time()
    return {"now": int(now), "runs": runs(now, detail=True) + history(now), "docker": docker_cached()}


def statusline(stdin_text=""):
    try:
        ctx = json.loads(stdin_text) if stdin_text.strip() else {}
    except ValueError:
        ctx = {}
    parts = []
    model = (ctx.get("model") or {}).get("display_name")
    if model:
        parts.append(model)
    live = [r for r in runs() if r["status"] == "running"]
    if live:
        r = live[0]
        moving = [a for a in r["agents"] if a["state"] == "running"]
        spin = SPIN[int(time.time()) % len(SPIN)]
        phase = moving[-1]["phase"] if moving else ""
        done = sum(a["state"] == "done" for a in r["agents"])
        parts.append(f"\033[1;34m{spin} {r['name']}\033[0m {phase} · {len(moving)} working · {done} done")
        if len(live) > 1:
            parts.append(f"+{len(live) - 1} more")
    else:
        parts.append("\033[2m○ no workflow running\033[0m")
    d = docker_cached()
    if d["ok"]:
        bad = sum(c["health"] == "unhealthy" for c in d["containers"])
        n = len(d["containers"])
        dot = "\033[31m●\033[0m" if bad else "\033[32m●\033[0m" if n else "\033[2m●\033[0m"
        parts.append(f"{dot} docker {n}" + (f" ({bad} unhealthy)" if bad else ""))
    return "  ".join(parts)


def host_allowed(host, port):
    """Only our own origin, so a DNS-rebound page cannot read the state."""
    return host in (f"127.0.0.1:{port}", f"localhost:{port}")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not host_allowed(self.headers.get("Host", ""), self.server.server_address[1]):
            self.send_error(403)
            return
        if self.path.startswith("/state.json"):
            body, ctype = json.dumps(state()).encode(), "application/json"
        elif self.path.startswith("/run.json?id="):
            run = one_run(self.path.split("=", 1)[1])
            if not run:
                self.send_error(404)
                return
            body, ctype = json.dumps(run).encode(), "application/json"
        elif self.path in ("/", "/index.html"):
            html = (HERE / "live.html").read_text()
            brand = os.environ.get("IMPLEMENT_BRAND_CSS", "")
            css = Path(brand).read_text() if brand and Path(brand).is_file() else ""
            body, ctype = html.replace("/*BRAND*/", css).encode(), "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "json"
    if cmd == "json":
        print(json.dumps(state(), indent=2))
    elif cmd == "run":
        run = one_run(argv[2] if len(argv) > 2 else "")
        if not run:
            print("no such run", file=sys.stderr)
            return 1
        print(json.dumps(run, indent=2))
    elif cmd == "statusline":
        print(statusline(sys.stdin.read() if not sys.stdin.isatty() else ""))
    elif cmd == "serve":
        port = int(argv[2]) if len(argv) > 2 else 7357
        print(f"live page on http://127.0.0.1:{port}  (Ctrl-C stops it)")
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
