"""Run Claude Code without a person, through `claude -p`. This is the only part of the evals that costs money."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

RUN_ID = re.compile(r"\bwf_[a-z0-9-]{4,}[a-z0-9]\b")


def ask(prompt, cwd, flags, minutes, stop=lambda event: False):
    """Run one prompt. Returns (events, problem). Ends early when stop(event) is true or the time is up."""
    if not shutil.which("claude"):
        sys.exit("✗ claude is not on PATH")
    # Your own settings, plugins and MCP servers stay out, so results do not depend on whose machine this is.
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--setting-sources", "project", "--strict-mcp-config", *flags]
    # A workflow can outlive the last message, so wait for it. The timeout below still ends the run.
    env = {**{k: v for k, v in os.environ.items() if k != "CLAUDECODE"}, "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}
    late = threading.Event()
    with tempfile.TemporaryFile("w+") as errors:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True, start_new_session=True)

        def end():
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

        def too_late():
            late.set()
            end()

        timer = threading.Timer(minutes * 60, too_late)
        timer.start()
        events, stopped = [], False
        try:
            for line in proc.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                events.append(event)
                if stop(event):
                    stopped = True
                    end()
                    break
            proc.wait()
        finally:
            timer.cancel()
            end()
        errors.seek(0)
        said = errors.read().strip()[-300:]
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    if late.is_set():
        return events, f"stopped after {minutes:g} min"
    if stopped or (proc.returncode == 0 and not final.get("is_error")):
        return events, ""
    return events, f"claude said: {final.get('result') or final.get('subtype') or said or f'exit code {proc.returncode}'}"


def workflow(script, model, max_usd, minutes):
    """Run one workflow script. Returns (run id or None, what went wrong or "")."""
    prompt = (f'Call the Workflow tool once, with scriptPath "{script}" and no other input. Do nothing else yourself. '
              "When the workflow has finished, reply with its status in one word.")
    # auto: a classifier looks at each command, so nobody has to and nothing runs unchecked.
    events, problem = ask(prompt, Path(script).parent, ["--model", model, "--permission-mode", "auto", "--allowedTools", "Workflow", "--max-budget-usd", str(max_usd)], minutes)
    found = next((m.group() for e in events if e.get("type") == "user" for m in [RUN_ID.search(json.dumps(e))] if m), None)
    return found, problem


def skill_of(event):
    """The skill that an event starts, or None."""
    content = (event.get("message") or {}).get("content") if event.get("type") == "assistant" else None
    for c in content if isinstance(content, list) else []:
        if c.get("type") == "tool_use" and c.get("name") == "Skill":
            return str((c.get("input") or {}).get("skill") or "?")
    return None


def triggers(kit, runs, model, max_usd):
    """Give a fresh session each prompt and see which skill it starts. True when most tries of every prompt were right."""
    prompts = json.loads((kit / "evals/triggers.json").read_text())
    print(f"{len(prompts) * runs} short sessions, at most ${len(prompts) * runs * max_usd:g} in all")
    wrong = 0
    with tempfile.TemporaryDirectory(prefix="implement-triggers-") as tmp:
        repo = Path(tmp) / "shop"
        shutil.copytree(kit / "evals/cases/new-file/repo", repo)
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"], ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", "commit", "-q", "-m", "Start"],
                    [str(kit / "bin/implement"), "init", "--dir", str(repo), "--skip", "settings"]):
            subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
        # Only the choice of a skill matters here, so nothing can be written or run.
        flags = ["--disallowedTools", "Bash,Edit,Write,NotebookEdit,Workflow,Agent", "--max-budget-usd", str(max_usd), "--no-session-persistence", *(["--model", model] if model else [])]
        for p in prompts:
            started = []
            for _ in range(runs):
                events, problem = ask(p["prompt"], repo, flags, 5, stop=lambda e: skill_of(e) is not None)
                if problem and not any(e.get("type") == "assistant" for e in events):
                    sys.exit(f"✗ {problem}")
                started.append(next((s for s in map(skill_of, events) if s), None))
            right = sum(s == p["skill"] for s in started)
            good = right * 2 > runs
            wrong += not good
            got = "" if good else f"\n    wanted {p['skill'] or 'no skill'}, got {', '.join(sorted({s or 'no skill' for s in started}))}"
            print(f"{'✓' if good else '✗'} {right}/{runs}  {p['prompt'][:90]}{got}", flush=True)
    print(f"{len(prompts) - wrong} of {len(prompts)} prompts right")
    return not wrong
