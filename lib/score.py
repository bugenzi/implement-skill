#!/usr/bin/env python3
"""Score a workflow run from the records Claude Code already keeps. Reads files only.

  score.py [RUN] [--json] [--escaped N] [--save FILE]
  score.py --history FILE      the saved runs, oldest first, and what keeps going wrong
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
TEST_CMD = re.compile(r"\b(test|tests|pytest|jest|vitest|unittest|just t)\b")
FAILS = re.compile(r"(?:#|ℹ) fail (\d+)|(\d+) (?:failed|failing)\b|\b(BUILD FAILED)\b")
MISSING = re.compile(r"ERR_MODULE_NOT_FOUND|Cannot find module|ModuleNotFoundError|cannot find symbol")
PASSES = re.compile(r"(?:#|ℹ) pass (\d+)|(\d+) (?:passed|passing)\b|\b(BUILD SUCCESSFUL)\b")
NAME = r"[\w./~${}@-]+\.(?:js|jsx|ts|tsx|mjs|cjs|py|java|sh|css|html|sql|tf)\b"
REDIRECT = re.compile(rf"(?:>>?|\btee(?:\s+-a)?\s)\s*[\"']?({NAME})")
IN_PLACE = re.compile(r"\b(?:sed\s+(?:-\w+\s+)*-i|perl\s+(?:-\w+\s+)*-\w*i)[^\n;|]*")
SCRIPT_WRITE = re.compile(r"\bwrite_text\(|\bwriteFileSync\(|\bopen\([^)\n]*,\s*[\"'][wa]")
SCRIPT_FILE = re.compile(rf"(?:Path|open|writeFileSync)\(\s*[\"']({NAME})[\"']")
CODE = re.compile(r"\.(js|jsx|ts|tsx|mjs|cjs|py|java|sh)$")
SCRATCH = re.compile(r"^/(private/)?(tmp|var)/(?!.*/\.worktrees/)")
IS_TEST = re.compile(r"(^|/)(tests?|__tests__|spec)/|[._-](test|spec)\.|(^|/)test_|Test\.java$|Tests?\.java$")


# Steps that only look, plan or run commands. Everything else may write code.
READ_ONLY_STEP = re.compile(r"^(atlas|answer|check|scout|plan|worktrees|read|baseline|guard|repro-check|test-check|rethink|review|review-gate|walk)(:|$)")


def records(path):
    try:
        with open(path) as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def when(record):
    try:
        return datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def writes(name, inp, cwd):
    """[(path, content)] for each file a tool call writes, in order, and how many shell edits name no file we can place."""
    if name in ("Write", "Edit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path")
        return ([(path, str(inp.get("content") or inp.get("new_string") or ""))] if path else []), 0
    if name != "Bash":
        return [], 0
    cmd = str(inp.get("command") or "")
    marks = [(m.start(1), m.end(), m.group(1)) for m in REDIRECT.finditer(cmd)]
    edits = 0
    for m in IN_PLACE.finditer(cmd):
        names = [(m.start() + f.start(), m.end(), f.group()) for f in re.finditer(rf"(?<=[\s\"']){NAME}(?=[\s\"']|$)", m.group())]
        marks += names
        edits += not names
    if SCRIPT_WRITE.search(cmd):
        names = [(m.start(1), m.end(), m.group(1)) for m in SCRIPT_FILE.finditer(cmd)]
        marks += names
        edits += not names
    marks.sort()
    found = []
    for i, (start, end, path) in enumerate(marks):
        path = resolve(path, cmd[:start], cwd)
        if path:
            found.append((path, cmd[end:marks[i + 1][0] if i + 1 < len(marks) else len(cmd)]))
        else:
            edits += 1
    return found, edits


def value_of(text, before):
    """Fill in shell variables that the same command set. None when one of them is not known."""
    for name in re.findall(r"\$\{?(\w+)\}?", text):
        set_to = re.findall(rf"""(?:^|[\s;&(]){name}=("[^"\n]*"|'[^'\n]*'|\$\([^)]*\)|[^\s;&|]+)""", before)
        if not set_to or name in set_to[-1]:
            return None
        value = "/tmp/made" if "mktemp" in set_to[-1] else value_of(set_to[-1].strip("\"'"), before)
        if value is None:
            return None
        text = re.sub(rf"\$\{{?{name}\b\}}?", lambda _: value, text)
    return text


def resolve(path, before, cwd):
    """The full path of a file, or None when the command does not say which folder it is in."""
    path = value_of(path, before)
    if path is None or path.startswith(("/", "~")):
        return path
    moves = re.findall(r"""\bcd\s+("[^"]+"|'[^']+'|[^\s;&|]+)""", before)
    folder = "/tmp/made" if moves and "mktemp" in moves[-1] else value_of(moves[-1].strip("\"'"), before) if moves else cwd
    if folder is None:
        return None
    if not folder.startswith(("/", "~")):
        folder = os.path.join(cwd or "", folder)
    return os.path.normpath(os.path.join(folder, path))


def count(pattern, text):
    total = 0
    for m in pattern.finditer(text):
        value = next(g for g in m.groups() if g)
        total += int(value) if value.isdigit() else 1
    return total


def score_agent(path):
    start = end = None
    answered, cwd = False, ""
    tokens, calls, pending = {}, 0, {}
    errors = red = weak = 0
    first_result = None
    written, tests, code = set(), [], {}
    unplaced = 0
    for r in records(path):
        if r.get("type") not in ("user", "assistant"):
            continue
        t = when(r)
        msg = r.get("message") or {}
        cwd = r.get("cwd") or cwd
        if t:
            # A transcript opens with a copy of the request that started the run, so the agent's own
            # start is the last thing it was told before it first answered.
            if start is None or (not answered and r.get("type") == "user"):
                start = t
            end = t
        answered = answered or r.get("type") == "assistant"
        if r.get("type") == "assistant" and msg.get("usage"):
            key = msg.get("id")
            tokens[key] = max(tokens.get(key, 0), msg["usage"].get("output_tokens") or 0)
        for c in msg.get("content") if isinstance(msg.get("content"), list) else []:
            if c.get("type") == "tool_use":
                calls += 1
                pending[c.get("id")] = (c.get("name"), c.get("input") if isinstance(c.get("input"), dict) else {})
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in pending:
                name, inp = pending.pop(c["tool_use_id"])
                out = text_of(c.get("content"))
                if name == "Bash" or not c.get("is_error"):
                    files, unknown = writes(name, inp, r.get("cwd") or cwd)
                    unplaced += unknown
                    for file, content in files:
                        if SCRATCH.search(file):
                            continue
                        written.add(file)
                        if IS_TEST.search(file):
                            tests.append((t or 0, f"{file}\n{content}"))
                        elif CODE.search(file) and file not in code:
                            code[file] = t or 0
                is_test = name == "Bash" and TEST_CMD.search(str(inp.get("command") or ""))
                failed, passed = (count(FAILS, out), count(PASSES, out)) if is_test else (0, 0)
                missing = bool(is_test and MISSING.search(out))
                if failed or missing:
                    red += 1
                    weak += missing
                elif c.get("is_error"):
                    errors += 1
                if tests and (failed or missing or passed):
                    first_result = first_result or ("red" if failed or missing else "green")
    return {
        "minutes": round((end - start) / 60, 1) if start else 0,
        "output_tokens": sum(tokens.values()),
        "calls": calls,
        "errors": errors,
        "red_runs": red,
        "weak_reds": weak,
        "unplaced_edits": unplaced,
        "red_before_green": None if first_result is None else first_result == "red",
        "_start": start, "_end": end, "_written": written, "_tests": tests, "_code": code,
    }


def findings(s, untested, strays):
    """What the numbers say, each with the evidence and the change to the skill it suggests."""
    out = []
    add = lambda id, says, evidence, change: out.append({"id": id, "says": says, "evidence": evidence, "change": change})
    agents, t = s["agents"], s["totals"]
    green = [a["label"] for a in agents if a["red_before_green"] is False]
    if green:
        add("green-first", "A builder's first test run already passed, so that test never showed it can fail.",
            ", ".join(green), "Builder prompt: run each new test before writing the code, and return its failing line.")
    if strays:
        add("reader-wrote", "A step that should only read or check wrote files.",
            "; ".join(f"{label}: {', '.join(Path(f).name for f in files[:4])}" for label, files in strays),
            "Tell that step it must not create or change files, and mark the goal it gets as the next agent's work.")
    reds, weak = sum(a["red_runs"] for a in agents), sum(a["weak_reds"] for a in agents)
    if weak and weak >= reds / 2:
        add("weak-red", "Most failing test runs failed on a missing module, not on behaviour.",
            f"{weak} of {reds} red runs", "Start a new file from an empty stub, and put missing installs in the profile, so a red test is about behaviour.")
    if untested:
        names = ", ".join(Path(f).name for f in untested[:8]) + (f" and {len(untested) - 8} more" if len(untested) > 8 else "")
        add("untested", "Code was written with no earlier test that names it.",
            f"{len(untested)} of {t['code_files']}: {names}", "Guard step: list changed files no test mentions, and have the builder test or justify each.")
    guard = s["guard_problems"]
    stuck = [f"{label}: {' then '.join(map(str, n))}" for label, n in guard.items() if len(n) > 1 and n[-1] and n[-1] >= n[-2]]
    if stuck:
        add("fix-did-not-help", "A guard found at least as many problems after a fix round as before it.",
            ", ".join(stuck), "After a fix that changes nothing, send the problem to the manager instead of trying the same way again.")
    for a in agents:
        if a["calls"] >= 10 and a["errors"] / a["calls"] > 0.15:
            add("many-failed-calls", "An agent spent much of its time on calls that failed.",
                f"{a['label']}: {a['errors']} of {a['calls']}", "Read its errors, and put the missing setup step in the profile or the lessons.")
    builders = [a for a in agents if a["label"].startswith("build") and a["state"] == "done"]
    if len(builders) > 1:
        slow, *rest = sorted(builders, key=lambda a: -a["minutes"])
        if slow["minutes"] >= 3 and slow["minutes"] > 2 * rest[0]["minutes"]:
            add("straggler", "The run waited for one builder.", f"{slow['label']} took {slow['minutes']} min, the next {rest[0]['minutes']}",
                "Planner: split a task that is more than twice as big as the others.")
    if s["shared_files"]:
        add("shared-files", "Two agents wrote the same file at the same time.", ", ".join(Path(f).name for f in s["shared_files"][:8]),
            "When tasks run in parallel, give each file one owner.")
    reviewed = any("review" in (a["label"] + a["phase"]).lower() for a in agents)
    if builders and guard and not reviewed and s["status"] not in ("blocked", "running"):
        add("no-review", "Code was built and guarded, but no reviewer looked at it in this run.", f"{len(builders)} build tasks",
            "Keep the review step even in a shortened run.")
    if s["blocked_because"]:
        add("blocked", "The run stopped before it was done.", s["blocked_because"], "Turn the reason into a lesson, or fix the gate if it stopped good work.")
    return out


def find_run(run):
    found = sorted(ROOT.glob("*/*/subagents/workflows/wf_*/journal.jsonl"), key=lambda p: p.stat().st_mtime)
    if run:
        found = [p for p in found if p.parent.name == run]
    return found[-1].parent if found else None


def open_problems(guard):
    """0 when the guard is green. A guard that is red without naming a problem still has one."""
    ran = guard.get("commands") or []
    passed = guard["passed"] or (ran and all(c.get("exit_code") == 0 for c in ran))
    return 0 if passed and guard.get("target_passed", True) else max(1, len(guard["problems"]))


def names_it(file, text):
    """True when a test's path or text mentions the file by name, such as OrderServiceTest for OrderService."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(Path(file).stem)}(?=Tests?\b|Spec\b|[^A-Za-z0-9]|$)", text)


def score_run(folder):
    order, agents, guard = [], {}, {}
    for r in records(folder / "journal.jsonl"):
        aid = r.get("agentId")
        if r.get("type") == "started" and aid:
            if aid not in agents:
                order.append(aid)
            agents[aid] = {"label": r.get("label") or aid, "phase": r.get("phase") or "", "state": "running"}
        elif r.get("type") == "result" and aid in agents:
            agents[aid]["state"] = "done"
            result = r.get("result")
            if isinstance(result, dict) and "passed" in result and isinstance(result.get("problems"), list) and not agents[aid]["label"].startswith("baseline"):
                guard.setdefault(agents[aid]["label"], []).append(open_problems(result))
    writers, rows, strays = defaultdict(list), [], []
    for aid in order:
        row = {**agents[aid], **score_agent(folder / f"agent-{aid}.jsonl")}
        files = sorted(row.pop("_written"))
        for file in files:
            writers[file].append((row["_start"] or 0, row["_end"] or 0))
        if files and READ_ONLY_STEP.search(row["label"]):
            strays.append((row["label"], files))
        rows.append(row)
    # One agent may write the test and another the code, so look at the whole run.
    tests = [test for row in rows for test in row.pop("_tests")]
    first = {}
    for row in rows:
        code = row.pop("_code")
        # The step that writes the test may add empty stubs so that the test loads.
        if row["label"].startswith("test:"):
            code = {}
        without = [f for f, at in code.items() if not any(seen <= at and names_it(f, text) for seen, text in tests)]
        row["test_first"] = {"files": len(code), "tested_first": len(code) - len(without)}
        for f, at in code.items():
            if f not in first or at < first[f][0]:
                first[f] = (at, f not in without)
    untested = [f for f, (_, tested) in first.items() if not tested]
    try:
        final = json.loads((folder.parents[2] / "workflows" / f"{folder.name}.json").read_text())
    except (OSError, ValueError):
        final = {}
    outcome = final.get("result") if isinstance(final.get("result"), dict) else {}
    starts = [r["_start"] for r in rows if r["_start"]]
    ends = [r["_end"] for r in rows if r["_end"]]
    for r in rows:
        del r["_start"], r["_end"]
    scored = {
        "run": folder.name,
        "name": final.get("workflowName") or "",
        "status": outcome.get("status") or final.get("status") or "running",
        "blocked_because": str(outcome.get("reason") or "")[:300],
        "totals": {
            "wall_min": round((max(ends) - min(starts)) / 60, 1) if starts else 0,
            "agent_min": round(sum(r["minutes"] for r in rows), 1),
            "output_tokens": sum(r["output_tokens"] for r in rows),
            "calls": sum(r["calls"] for r in rows),
            "errors": sum(r["errors"] for r in rows),
            "code_files": len(first),
            "tested_first": len(first) - len(untested),
            "unplaced_edits": sum(r["unplaced_edits"] for r in rows),
        },
        "guard_problems": guard,
        "shared_files": sorted(f for f, spans in writers.items() if any(
            a is not b and a[0] <= b[1] and b[0] <= a[1] for a in spans for b in spans)),
        "agents": rows,
    }
    scored["findings"] = findings(scored, sorted(untested), strays)
    return scored


def save(path, score, escaped):
    path = Path(path)
    try:
        rows = json.loads(path.read_text()) if path.exists() else []
    except ValueError:
        sys.exit(f"✗ {path} is not valid JSON. Fix it first, so its history is not lost.")
    old = next((r for r in rows if r.get("run") == score["run"]), {})
    row = {k: score[k] for k in ("run", "name", "status", "totals", "guard_problems")}
    row["findings"] = [f["id"] for f in score["findings"]]
    row["shared_files"] = len(score["shared_files"])
    row["escaped"] = escaped if escaped is not None else old.get("escaped")
    rows = [r for r in rows if r.get("run") != score["run"]] + [row]
    path.write_text(json.dumps(rows, indent=2) + "\n")


def show(s):
    t = s["totals"]
    print(f"{s['name'] or 'workflow'} {s['run']}: {s['status']}")
    if s["blocked_because"]:
        print(f"  blocked: {s['blocked_because']}")
    print(f"  {t['wall_min']} min on the clock, {t['agent_min']} min of agent work, {t['output_tokens'] // 1000}k tokens written")
    seen = f"{t['tested_first']} of {t['code_files']} code files had a test first" if t["code_files"] else "no code files seen"
    if t["unplaced_edits"]:
        seen += f" (plus {t['unplaced_edits']} shell edits that name no file, so they are not counted)"
    print(f"  {seen}, {t['errors']} failed calls in {t['calls']}")
    rounds = ", ".join(f"{label} {' then '.join(map(str, n))}" for label, n in s["guard_problems"].items())
    print(f"  problems per guard: {rounds or 'no guard result yet'}, files two agents wrote: {len(s['shared_files'])}")
    print(f"\n  {'agent':<22}{'state':<9}{'min':>6}{'tokens':>9}{'calls':>7}{'failed':>8}{'red first':>11}{'test first':>12}")
    for a in s["agents"]:
        red = {True: "yes", False: "no", None: "-"}[a["red_before_green"]]
        tf = a["test_first"]
        print(f"  {a['label'][:21]:<22}{a['state']:<9}{a['minutes']:>6}{a['output_tokens']:>9}{a['calls']:>7}{a['errors']:>8}{red:>11}{str(tf['tested_first']) + '/' + str(tf['files']):>12}")


    if s["findings"]:
        print("\n  Findings")
    for f in s["findings"]:
        print(f"  - {f['says']}\n      evidence: {f['evidence']}\n      change:   {f['change']}")


def history(path):
    try:
        rows = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"✗ cannot read {path}: {e}")
    if not rows:
        print("No runs saved yet.")
        return
    print(f"{'run':<18}{'status':<11}{'min':>6}{'tokens':>8}{'failed':>8}{'test first':>12}{'escaped':>9}  findings")
    for r in rows:
        t = r["totals"]
        escaped = "?" if r.get("escaped") is None else r["escaped"]
        print(f"{r['run'][:17]:<18}{r['status'][:10]:<11}{t['wall_min']:>6}{t['output_tokens'] // 1000:>7}k{t['errors']:>8}{str(t['tested_first']) + '/' + str(t['code_files']):>12}{escaped:>9}  {', '.join(r['findings'])}")
    done = [r for r in rows if r["status"] == "done"]
    known = [r["escaped"] for r in done if r.get("escaped") is not None]
    print(f"\n{len(done)} of {len(rows)} runs finished. Bugs that got past a finished run: {sum(known)}, counted for {len(known)} of {len(done)}.")
    again = [(name, n) for name, n in Counter(f for r in rows for f in set(r["findings"])).most_common() if n > 1]
    if again:
        print("Keeps coming back, so fix this first: " + ", ".join(f"{name} ({n} runs)" for name, n in again))


def main():
    p = argparse.ArgumentParser(prog="implement score")
    p.add_argument("run", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--escaped", type=int, help="bugs found after the run said it was done")
    p.add_argument("--save", metavar="FILE")
    p.add_argument("--history", metavar="FILE")
    a = p.parse_args()
    if a.history:
        history(a.history)
        return
    if a.escaped is not None and not a.save:
        p.error("--escaped needs --save FILE, or the number goes nowhere")
    folder = find_run(a.run)
    if not folder:
        sys.exit(f"✗ no workflow run {a.run or 'found'}")
    result = score_run(folder)
    if a.save:
        save(a.save, result, a.escaped)
    print(json.dumps(result, indent=2)) if a.json else show(result)


if __name__ == "__main__":
    main()
