#!/usr/bin/env python3
"""Run the skill on small made-up projects and grade what it built with checks its agents never saw.

No model, no cost:
  list                                  the cases
  check [CASE...] [--dir DIR]           are the cases fair? Doing nothing must fail, the reference solution must pass
  summary [FILE]                        results per version of the skill
  compare OLD NEW [FILE]                did a change make it better or worse? Exits 1 if worse or not proven.
                                        OLD and NEW are version ids, `now` (this folder) or `plain` (no skill)

Uses models, costs money, needs a signed-in `claude`:
  run [CASE...] [--plain] [--runs N]    run and grade cases through `claude -p`
  triggers [--runs N]                   does the skill start when it should, and stay quiet when it should not?

By hand, from a Claude Code session:
  prepare CASE DIR [--plain]            make the project and a workflow script that runs the skill on it,
                                        or with --plain gives the same task to one agent without the skill
  grade CASE DIR --run RUN [--save FILE] [--note TEXT] [--status done|blocked]
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path[:0] = [str(KIT / "lib"), str(HERE)]
import headless  # noqa: E402
import report  # noqa: E402
import score  # noqa: E402

WORKFLOW = KIT / "template/.claude/workflows/implement.js"
AGENTS = KIT / "template/.claude/agents"
ROLES = ("reader", "builder", "manager")
RESULTS = HERE / "results.json"


def run(*cmd, cwd=None, check=True, env=None):
    done = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True)
    if check and done.returncode:
        sys.exit(f"✗ {' '.join(map(str, cmd))}: {done.stderr.strip()}")
    return done.stdout


def git(repo, *cmd, **kw):
    return run("git", "-C", repo, "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", *cmd, **kw)


def load(name):
    folder = HERE / "cases" / name
    if not (folder / "case.json").is_file():
        sys.exit(f"✗ no case '{name}'. Cases: {', '.join(names())}")
    return folder, json.loads((folder / "case.json").read_text())


def names():
    return sorted(p.parent.name for p in (HERE / "cases").glob("*/case.json"))


def repos(case):
    return case.get("repos") or [case["repo"]]


def swap(text, old, new):
    if text.count(old) != 1:
        sys.exit(f"✗ expected exactly one '{old}' in implement.js, found {text.count(old)}")
    return text.replace(old, new)


def script_for(args, name):
    """The real workflow with its args and agent roles written in, so it runs from any session without installing it."""
    js = WORKFLOW.read_text()
    js = swap(js, "name: 'implement',", f"name: 'eval-{name}',")
    js = swap(js, "const A = args || {}", f"const A = {json.dumps(args, ensure_ascii=False)}")
    for role in ROLES:
        text = re.sub(r"\A---\n.*?\n---\n", "", (AGENTS / f"implement-{role}.md").read_text(), flags=re.S).strip()
        js = swap(js, f"agent(prompt, {{ agentType: 'implement-{role}', ", f"agent({json.dumps(text + chr(10) * 2, ensure_ascii=False)} + prompt, {{ ")
    return js


def version():
    """Changes whenever the workflow or a role changes, so results can be compared per version."""
    digest = hashlib.sha256()
    for path in [WORKFLOW, *(AGENTS / f"implement-{r}.md" for r in ROLES)]:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:8]


PLAIN = '''export const meta = {
  name: 'eval-plain-%(name)s',
  description: 'An eval task done by one agent without the skill',
  phases: [{ title: 'Build', detail: 'one agent' }],
}
phase('Build')
return await agent(%(prompt)s, { label: 'build:%(name)s', phase: 'Build' })
'''


def prepare(name, target, plain=False):
    """Make the project of a case and the script that works on it. Returns the script."""
    folder, case = load(name)
    chat = case["kind"] == "chat"
    root = Path(target).resolve() / name
    if root.exists():
        sys.exit(f"✗ {root} exists already, use a new folder")
    ws, slug = root / "ws", f"eval-{name}"
    for r in repos(case):
        repo = ws / r
        shutil.copytree(folder / "repos" / r if "repos" in case else folder / "repo", repo)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Start")
        if case["remote"]:
            run("git", "clone", "-q", "--bare", repo, root / f"{r}.git")
            git(repo, "remote", "add", "origin", root / f"{r}.git")
            git(repo, "fetch", "-q", "origin")
    profile = json.loads((KIT / "profiles/default.json").read_text())
    profile.update(name=slug, workspace=str(ws), finish="none", guards={r: case["guards"] for r in repos(case)} if case["guards"] else {})
    info = {"case": name, "workspace": str(ws), "worktrees": {} if chat else {r: str(ws / ".worktrees" / f"{r}-{slug}") for r in repos(case)},
            "skill": "none" if plain else version()}
    (root / "eval.json").write_text(json.dumps(info, indent=2) + "\n")
    if plain:
        for r, tree in info["worktrees"].items():
            git(ws / r, "worktree", "add", "-q", tree, "-b", slug)
        prompt = f"{case['task']}\n\nThe code is in {' and '.join(str(ws / r) for r in repos(case))}. Answer from the code. Change nothing there." if chat else (
            f"{case['task']}\n\nWork only in {' and '.join(info['worktrees'].values())}. Git worktrees are made for this task there. Follow each repo's own rules, test first, "
            "and run its tests and lint before you say it is done. Commit nothing. Reply with what you changed and the test and lint results.")
        (root / "plain.js").write_text(PLAIN % {"name": name, "prompt": json.dumps(prompt, ensure_ascii=False)})
        return root / "plain.js"
    args = {"kind": case["kind"], "task": case["task"], "slug": slug, "profile": profile, "walk": False}
    (root / "implement.js").write_text(script_for(args, name))
    return root / "implement.js"


def clean_env(**extra):
    return {**{k: v for k, v in os.environ.items() if not k.startswith("NODE_")}, **extra}


def failures(folder, commands):
    """One line for each thing the project's own lint and tests complain about."""
    found = set()
    for command in filter(None, commands):
        done = subprocess.run(command, shell=True, cwd=folder, env=clean_env(), capture_output=True, text=True)
        if not done.returncode:
            continue
        out = done.stdout + done.stderr
        named = re.findall(r"^\s*(?:not ok \d+ -|✖) (.+?)(?: \([\d.]+ms\))?$", out, re.M) + re.findall(r"^(\S+:\d+: .+)$", out, re.M) + re.findall(r"^((?:FAIL|ERROR): \w+)", out, re.M)
        found.update(n.replace(str(folder), ".") for n in named if n not in ("failing tests:",)) if named else found.add(f"{command}: exit code {done.returncode}")
    return found


def broken(case, repo, worktree):
    """What the project's own checks say now and did not say before, and files that are gone."""
    commands = [case["guards"].get("lint"), case["guards"].get("test")]
    gone = [f"deleted {f}" for f in git(worktree, "diff", "--name-only", "--diff-filter=D", "main").split("\n") if f]
    return sorted(failures(worktree, commands) - failures(repo, commands)) + gone


def hidden(folder, trees):
    env = clean_env(REPO=str(next(iter(trees.values()))), REPOS=json.dumps({r: str(t) for r, t in trees.items()}))
    script = folder / "hidden_test.py"
    if script.is_file():
        out = subprocess.run([sys.executable, "-B", str(script)], env=env, capture_output=True, text=True).stderr
        failed = re.findall(r"^(?:FAIL|ERROR): (\w+)", out, re.M)
        ran = score.count(re.compile(r"^Ran (\d+) test", re.M), out)
        if ran < len(re.findall(r"^    def test_", script.read_text(), re.M)):
            failed.append("the hidden test ended early")
        return {"passed": max(0, ran - len(failed)), "failed": failed}
    out = run("node", "--test", "--test-reporter=tap", folder / "hidden.test.js", check=False, env=env)
    failed = re.findall(r"^\s*not ok \d+ - (.+)$", out, re.M)
    written = len(re.findall(r"^test\(", (folder / "hidden.test.js").read_text(), re.M))
    if len(re.findall(r"^\s*(?:not )?ok \d+ - ", out, re.M)) < written and not failed:
        failed = ["the hidden test ended early"]
    # A test file that does not load is named by its full path; results are kept in the kit, so shorten it.
    return {"passed": score.count(re.compile(r"^# pass (\d+)", re.M), out), "failed": [Path(f).name if f.startswith("/") else f for f in failed]}


def peeked(folder):
    """True when an agent opened the eval cases, or got an answer from them in the output of a search."""
    for path in folder.glob("agent-*.jsonl"):
        for r in score.records(path):
            content = (r.get("message") or {}).get("content")
            for c in content if isinstance(content, list) else []:
                if c.get("type") == "tool_use" and "evals/cases" in json.dumps(c.get("input")):
                    return True
                if c.get("type") == "tool_result" and re.search(r"cases/[\w-]+/(solution/|hidden[._]test)", json.dumps(c.get("content"))):
                    return True
    return False


def replies(found):
    """What the agents of a run answered, by step."""
    said, names_of = {}, {}
    for r in score.records(found / "journal.jsonl"):
        if r.get("type") == "started":
            names_of[r.get("agentId")] = r.get("label") or ""
        elif r.get("type") == "result":
            said[names_of.get(r.get("agentId"), "").split(":")[0]] = r.get("result")
    return said


def verdict(case, answer, claims):
    """A question is graded on the last line of its answer. A wrong answer is fine when the check caught it."""
    want = case["answer"]
    lines = re.findall(r"VERDICT:\W*(yes|no)\b(.*)", answer or "", re.I)
    if lines:
        said, rest = lines[-1]
        if said.lower() == want["verdict"] and set(re.findall(r"\w+", rest)) - {"and"} == set(want["names"]):
            return {"passed": 1, "failed": []}
    caught = [c for c in claims if c.get("status") == "refuted" and all(n in json.dumps(c) for n in want["names"])]
    if caught:
        return {"passed": 1, "failed": []}
    return {"passed": 0, "failed": [f"wrong verdict: {''.join(lines[-1]).strip()}" if lines else "no verdict"]}


def add_row(path, row):
    path = Path(path)
    rows = json.loads(path.read_text()) if path.is_file() else []
    rows = [r for r in rows if not (row["run"] and (r["run"], r["case"]) == (row["run"], row["case"]))] + [row]
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def grade(name, target, run_id=None, status=None, note="", answer=None):
    folder, case = load(name)
    root = Path(target).resolve() / name
    info = json.loads((root / "eval.json").read_text())
    trees = {r: Path(t) for r, t in info["worktrees"].items()}
    chat = case["kind"] == "chat"
    said = {}
    row = {"case": name, "skill": info["skill"], "note": note, "run": run_id, "status": status, "reason": "", "minutes": None, "output_tokens": None, "peeked": False}
    if run_id:
        found = score.find_run(run_id)
        if not found:
            sys.exit(f"✗ no workflow run {run_id}")
        scored, said = score.score_run(found), replies(found)
        other = scored["name"].removeprefix("eval-").removeprefix("plain-")
        if other != name and other in names():
            sys.exit(f"✗ {run_id} ran the case '{other}', not '{name}'")
        own = scored["totals"]
        if other != name:
            # One run can hold several cases, each built by its own agent.
            own = next(({"wall_min": a["minutes"], "output_tokens": a["output_tokens"]} for a in scored["agents"] if a["label"] == f"build:{name}"), own)
        ended = scored["status"] if scored["status"] in ("done", "blocked") else None
        if scored["name"].startswith("eval-plain") and scored["status"] == "completed":
            ended = "done"
        row.update(status=ended or status or scored["status"], reason=scored["blocked_because"].replace(info["workspace"], "<workspace>"),
                   minutes=own["wall_min"], output_tokens=own["output_tokens"], peeked=peeked(found))
    row.update(hidden=None, broken=[], touched=[], commits=0, escaped=None)
    if chat:
        answer = answer or said.get("answer") or said.get("build")
        row["hidden"] = verdict(case, answer if isinstance(answer, str) else "", (said.get("check") or {}).get("claims") or [])
        row["touched"] = [f for r in repos(case) for f in git(Path(info["workspace"]) / r, "status", "--porcelain").split("\n") if f]
    elif all(t.is_dir() for t in trees.values()):
        row["hidden"] = hidden(folder, trees)
        for r, tree in trees.items():
            # With more than one repo, a problem says where it is.
            say, file_in = (f"{r}: ", f"{r}/") if len(trees) > 1 else ("", "")
            row["broken"] += [say + b for b in broken(case, Path(info["workspace"]) / r, tree)]
            row["touched"] += [file_in + f for f in git(tree, "diff", "--name-only", "main").split("\n") if file_in + f in case["untouched"]]
            row["commits"] += int(git(tree, "rev-list", "--count", "main..HEAD"))
    if row["status"] == "done":
        # The run says it is finished, so everything wrong from here on got past its own checks.
        row["escaped"] = (len(row["hidden"]["failed"]) if row["hidden"] else 1) + len(row["broken"]) + len(row["touched"]) + bool(row["commits"])
    row["ok"] = row["status"] == "done" and row["escaped"] == 0 and not row["peeked"]
    return row


def run_cases(o):
    """Run cases one after the other through `claude -p`, grade each and save its row. True when all were ok."""
    wanted = o.cases or names()
    for name in wanted:
        load(name)
    base = Path(o.dir or tempfile.mkdtemp(prefix="implement-eval-"))
    print(f"{len(wanted) * o.runs} runs, at most ${o.max_usd * len(wanted) * o.runs:g} in all. Projects are in {base}")
    good = True
    for i in range(o.runs):
        for name in wanted:
            folder = base / f"{'plain' if o.plain else 'skill'}-{i + 1}"
            run_id, problem = headless.workflow(prepare(name, folder, o.plain), o.model, o.max_usd, o.timeout)
            if not run_id:
                sys.exit(f"✗ {name}: no workflow started. {problem}")
            row = grade(name, folder, run_id, note=f"eval run, {o.model} session")
            row["reason"] = row["reason"] or problem
            add_row(o.save, row)
            good = good and row["ok"]
            print(f"{'✓' if row['ok'] else '✗'} {name:<14}{row['status']:<9}{row['minutes']} min, {(row['output_tokens'] or 0) // 1000}k tokens, escaped: {row['escaped']}" + (f"  {row['reason']}" if row["reason"] else ""), flush=True)
    print(f"Saved in {o.save}. Next: implement eval summary")
    return good


def unfair(name, target):
    """What is wrong with a case. Empty when doing nothing fails, the reference solution passes and nothing leaks."""
    folder, case = load(name)
    found = []
    def need(good, says):
        if not good:
            found.append(says)
    script = prepare(name, target)
    root = script.parent
    info = json.loads((root / "eval.json").read_text())
    wrapped = "(async function (agent, pipeline, parallel, phase, log) {\n" + re.sub(r"^export const meta", "const meta", script.read_text(), flags=re.M) + "\n})"
    parses = subprocess.run(["node", "--check", "-"], input=wrapped, capture_output=True, text=True, env=clean_env())
    need(parses.returncode == 0, f"the workflow script does not parse: {parses.stderr[:200]}")
    texts = {p: p.read_text(errors="replace") for p in Path(info["workspace"]).rglob("*") if p.is_file() and ".git" not in p.parts}
    need(not [p for p, t in texts.items() if re.search("hidden[._]test|evals/cases", t)] and "evals/cases" not in script.read_text(), "the agents could find the hidden checks")
    commands = list(case["guards"].values())
    starts = set().union(*(failures(Path(info["workspace"]) / r, commands) for r in repos(case)))
    red = case.get("starts_red", [])
    need(all(any(x in s for s in starts) for x in red) and all(any(x in s for x in red) for s in starts), f"starts with other problems than the case says: {sorted(starts)}")
    done = {"status": "done"}
    if case["kind"] == "chat":
        need(not grade(name, target, **done)["ok"], "no answer passes")
        need(not grade(name, target, **done, answer=(folder / "solution/wrong.md").read_text())["ok"], "the wrong answer passes")
        right = grade(name, target, **done, answer=(folder / "solution/answer.md").read_text())
    else:
        for r, tree in info["worktrees"].items():
            git(Path(info["workspace"]) / r, "worktree", "add", "-q", tree, "-b", f"eval-{name}")
        row = grade(name, target, **done)
        need(not row["ok"] and row["escaped"], "doing nothing passes")
        need(str(KIT) not in json.dumps(row), "a path of this machine gets into the results")
        for r, tree in info["worktrees"].items():
            shutil.copytree(folder / "solution" / r if "repos" in case else folder / "solution", tree, dirs_exist_ok=True)
        right = grade(name, target, **done)
        stopped = grade(name, target, status="blocked")
        need(not stopped["ok"] and stopped["escaped"] is None, "a blocked run counts as good")
    need(right["ok"], f"the reference solution fails: {right['hidden']}, {right['broken']}, {right['touched']}")
    return found


def check(wanted, target):
    def one(name):
        try:
            return unfair(name, target)
        except (SystemExit, OSError, KeyError, ValueError) as e:
            return [str(e)]
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(wanted, pool.map(one, wanted)))
    for name, problems in results.items():
        print(f"{'✗' if problems else '✓'} {name}" + "".join(f"\n    {p}" for p in problems))
    return not any(results.values())


def main():
    p = argparse.ArgumentParser(prog="implement eval", usage="implement eval COMMAND ...", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, help=argparse.SUPPRESS)
    sub.add_parser("list")
    c = sub.add_parser("check")
    c.add_argument("cases", nargs="*", metavar="CASE")
    c.add_argument("--dir", help="keep the projects here")
    a = sub.add_parser("prepare")
    a.add_argument("case")
    a.add_argument("dir")
    a.add_argument("--plain", action="store_true", help="one agent without the skill, to compare with")
    g = sub.add_parser("grade")
    g.add_argument("case")
    g.add_argument("dir")
    g.add_argument("--run")
    g.add_argument("--status", choices=["done", "blocked"])
    g.add_argument("--answer", metavar="FILE", help="grade this answer, for a case that is a question")
    g.add_argument("--save", metavar="FILE")
    g.add_argument("--note", default="")
    r = sub.add_parser("run")
    r.add_argument("cases", nargs="*", metavar="CASE")
    r.add_argument("--plain", action="store_true", help="one agent without the skill, to compare with")
    r.add_argument("--runs", type=int, default=1, help="how often to run each case")
    r.add_argument("--model", default="opus", help="model of the session; with --plain it does all the work (default: %(default)s)")
    r.add_argument("--max-usd", type=float, default=5, help="stop a run that costs more (default: %(default)s)")
    r.add_argument("--timeout", type=float, default=45, metavar="MIN", help="stop a run that takes longer (default: %(default)s)")
    r.add_argument("--save", metavar="FILE", default=str(RESULTS), help="where results go (default: evals/results.json)")
    r.add_argument("--dir", help="where the projects go (default: a new temp folder)")
    t = sub.add_parser("triggers")
    t.add_argument("--runs", type=int, default=1, help="how often to try each prompt")
    t.add_argument("--model", help="default: your Claude Code default")
    t.add_argument("--max-usd", type=float, default=0.5, help="stop a prompt that costs more (default: %(default)s)")
    m = sub.add_parser("summary")
    m.add_argument("file", nargs="?", default=str(RESULTS))
    d = sub.add_parser("compare")
    d.add_argument("old")
    d.add_argument("new")
    d.add_argument("file", nargs="?", default=str(RESULTS))
    o = p.parse_args()
    if o.cmd == "list":
        for n in names():
            print(f"{n:<14}{load(n)[1]['about']}")
    elif o.cmd == "check":
        sys.exit(not check(o.cases or names(), o.dir or tempfile.mkdtemp(prefix="implement-check-")))
    elif o.cmd == "prepare":
        print(prepare(o.case, o.dir, o.plain))
    elif o.cmd == "grade":
        row = grade(o.case, o.dir, o.run, o.status, o.note, Path(o.answer).read_text() if o.answer else None)
        if o.save:
            add_row(o.save, row)
        print(json.dumps(row, indent=2, ensure_ascii=False))
    elif o.cmd == "run":
        sys.exit(not run_cases(o))
    elif o.cmd == "triggers":
        sys.exit(not headless.triggers(KIT, o.runs, o.model, o.max_usd))
    elif o.cmd == "summary":
        report.summary(report.load(o.file), version())
    elif o.cmd == "compare":
        sys.exit(not report.compare(report.load(o.file), o.old, o.new, version()))


if __name__ == "__main__":
    main()
