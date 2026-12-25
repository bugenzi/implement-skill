#!/usr/bin/env bash
# Tests for bin/implement. Run: tests/test.sh
set -uo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="$KIT/bin/implement"
pass=0 fail=0
ok()   { pass=$((pass + 1)); echo "  ok   $1"; }
bad()  { fail=$((fail + 1)); echo "  FAIL $1"; }
check() { local name="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# Nothing here may read or write the real home folder.
export HOME="$tmp/home" IMPLEMENT_HOME="$tmp/mine"; unset CLAUDE_CONFIG_DIR
mkdir -p "$HOME"
g() { git -c user.email=t@t -c user.name=t "$@"; }
not() { ! "$@"; }

echo "init writes the kit into .claude"
"$CLI" init --dir "$tmp/a" >/dev/null 2>&1
check "workflow"          test -f "$tmp/a/.claude/workflows/implement.js"
check "babysit skill"     test -f "$tmp/a/.claude/skills/implement-babysit/SKILL.md"
check "lead skill"        test -f "$tmp/a/.claude/skills/implement/SKILL.md"
check "manager agent"     test -f "$tmp/a/.claude/agents/implement-manager.md"
check "reader agent"      test -f "$tmp/a/.claude/agents/implement-reader.md"
check "builder agent"     test -f "$tmp/a/.claude/agents/implement-builder.md"
check "default profile"   jq -e --arg d "$tmp/a" '.name == "default" and .workspace == $d' "$tmp/a/.claude/implement/profile.json"
check "your model stays"  jq -e '(has("model") or has("effortLevel")) | not' "$tmp/a/.claude/settings.local.json"
check "shared settings untouched" test ! -e "$tmp/a/.claude/settings.json"

echo "init keeps settings that were already there"
mkdir -p "$tmp/b/.claude"
echo '{"permissions":{"allow":["Bash(ls)"]},"env":{"FOO":"1"},"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"mine"}]}]}}' > "$tmp/b/.claude/settings.local.json"
cp "$tmp/b/.claude/settings.local.json" "$tmp/b-before.json"
"$CLI" init --dir "$tmp/b" >/dev/null 2>&1
check "old permission, env and hook kept" jq -e '.permissions.allow == ["Bash(ls)"] and .env.FOO == "1" and .hooks.PreToolUse[0].hooks[0].command == "mine"' "$tmp/b/.claude/settings.local.json"
"$CLI" init --dir "$tmp/b" --force >/dev/null 2>&1
check "a second install adds no second hook" jq -e '.hooks.PreToolUse | length == 2' "$tmp/b/.claude/settings.local.json"
mkdir -p "$tmp/sl/.claude"; echo '{"statusLine":{"type":"command","command":"mine"}}' > "$tmp/sl/.claude/settings.json"
"$CLI" init --dir "$tmp/sl" >/dev/null 2>&1
check "the project's status line wins" jq -e 'has("statusLine") | not' "$tmp/sl/.claude/settings.local.json"
mkdir -p "$HOME/.claude"; echo '{"statusLine":{"type":"command","command":"mine"}}' > "$HOME/.claude/settings.json"
"$CLI" init --dir "$tmp/sl2" >/dev/null 2>&1
check "your own status line wins" jq -e 'has("statusLine") | not' "$tmp/sl2/.claude/settings.local.json"
rm "$HOME/.claude/settings.json"
jq '.name = "led" | .models.lead = "opus" | .effort.lead = "high"' "$KIT/profiles/default.json" > "$tmp/led.json"
"$CLI" init --profile "$tmp/led.json" --dir "$tmp/led" >/dev/null 2>&1
check "a profile can set the lead model" jq -e '.model == "opus" and .effortLevel == "high"' "$tmp/led/.claude/settings.local.json"

echo "remove takes out what init put in"
"$CLI" lessons --dir "$tmp/b" add --kind guard --text "keep me" --run r1 >/dev/null
"$CLI" remove --dir "$tmp/b" >/dev/null
check "settings are as before" bash -c "diff <(jq -S . '$tmp/b-before.json') <(jq -S . '$tmp/b/.claude/settings.local.json')"
check "kit files are gone"  bash -c "test -z \"\$(find '$tmp/b/.claude/workflows' '$tmp/b/.claude/agents' '$tmp/b/.claude/skills' -type f)\""
check "lessons stay"        test -f "$tmp/b/.claude/implement/lessons.json"
check "remove needs an install" not "$CLI" remove --dir "$tmp/nothing-here"

echo "one repo on its own"
g init -q -b trunk "$tmp/up"; g -C "$tmp/up" commit -q --allow-empty -m init
g clone -q "$tmp/up" "$tmp/solo/app" 2>/dev/null
"$CLI" init --dir "$tmp/solo/app" >/dev/null 2>&1
check "the repo is found"   jq -e --arg w "$tmp/solo" '.workspace == $w and .repos == ["app"] and .branchFrom == "origin/trunk"' "$tmp/solo/app/.claude/implement/profile.json"
check "worktrees go inside it" jq -e '.worktrees == "{workspace}/{repo}/.worktrees/{repo}-{slug}"' "$tmp/solo/app/.claude/implement/profile.json"
mkdir -p "$tmp/solo/app/.worktrees/app-x"; touch "$tmp/solo/app/.worktrees/app-x/f"
check "git status shows only shareable files" bash -c "[ \"\$(git -C '$tmp/solo/app' status --porcelain -uall | grep -cvE ' \.claude/(agents|skills|workflows)/')\" = 0 ]"
rm -r "$tmp/solo/app/.worktrees/app-x"
git -C "$tmp/solo/app" worktree add -q "$tmp/solo/app/.worktrees/app-y" -b y 2>/dev/null; echo hi > "$tmp/solo/app/.worktrees/app-y/a.txt"
"$CLI" review-gate record "$tmp/solo/app/.worktrees/app-y" --by test >/dev/null 2>&1
check "the review gate works there" "$CLI" review-gate check "$tmp/solo/app/.worktrees/app-y"
check "doctor is happy"     "$CLI" doctor --dir "$tmp/solo/app"
jq '.repos = ["app", "gone"]' "$tmp/solo/app/.claude/implement/profile.json" > "$tmp/p.json" && cp "$tmp/p.json" "$tmp/solo/app/.claude/implement/profile.json"
check "doctor names a missing repo" bash -c "! '$CLI' doctor --dir '$tmp/solo/app' > '$tmp/doc.txt' && grep -q '✗ repo gone' '$tmp/doc.txt'"

echo "init refuses to overwrite without --force"
check "second init fails"   not "$CLI" init --dir "$tmp/a"
check "--force works"       "$CLI" init --dir "$tmp/a" --force

echo "parts are optional"
"$CLI" init --dir "$tmp/d" --skip settings >/dev/null 2>&1
check "no settings written"  test ! -e "$tmp/d/.claude/settings.local.json"
check "agents are required"  not "$CLI" init --dir "$tmp/d2" --skip agents
check "workflow still there" test -f "$tmp/d/.claude/workflows/implement.js"
check "visual tokens there"  test -f "$tmp/d/.claude/skills/implement/brand.css"
check "unknown part refused" not "$CLI" init --dir "$tmp/e" --skip wings

echo "your own profiles live outside the kit"
before="$(find "$KIT/profiles" "$KIT/brands" -type f | sort)"
"$CLI" new healthtech >/dev/null 2>&1
check "profile created"      jq -e '.name == "healthtech" and .brand == "healthtech"' "$tmp/mine/profiles/healthtech.json"
check "brand created"        test -f "$tmp/mine/brands/healthtech.css"
check "the kit is unchanged" test "$before" = "$(find "$KIT/profiles" "$KIT/brands" -type f | sort)"
echo '/* midnight */' >> "$tmp/mine/brands/healthtech.css"
check "new is usable"        "$CLI" init --profile healthtech --dir "$tmp/g"
check "its brand is used"    grep -q midnight "$tmp/g/.claude/skills/implement/brand.css"
check "listed with the kit's own" bash -c "'$CLI' profiles | grep -q healthtech && '$CLI' profiles | grep -q default"
check "new refuses repeat"   not "$CLI" new healthtech
check "new refuses bad name" not "$CLI" new 'Bad Name'
check "help shows every command" bash -c "for c in \$(sed -n 's/^    \([a-z-]*\)) shift; .*/\1/p' '$CLI'); do '$CLI' help | grep -q \"implement \$c\" || exit 1; done"

echo "usage counts tokens once per message, inside the time window"
src="$tmp/projects/-Users-x-proj"
mkdir -p "$src/sess1/subagents"
now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
rec() { # id model out time sidechain
    printf '{"type":"assistant","timestamp":"%s","sessionId":"sess1","cwd":"/Users/x/proj","isSidechain":%s,"message":{"id":"%s","model":"%s","usage":{"input_tokens":1,"cache_creation_input_tokens":2,"cache_read_input_tokens":3,"output_tokens":%s}}}\n' "$4" "$5" "$1" "$2" "$3"
}
{ printf '{"type":"user","timestamp":"%s","sessionId":"sess1","cwd":"/Users/x/proj","message":{"role":"user","content":"Base directory for this skill: /x/skills/tdd"}}\n' "$now"
  printf '{"type":"user","timestamp":"%s","sessionId":"sess1","cwd":"/Users/x/proj","message":{"role":"user","content":"fix the [login bug](https://x.test/1)"}}\n' "$now"
  rec m1 claude-opus-5-5 10 "$now" false; rec m1 claude-opus-5-5 10 "$now" false
  rec m2 claude-sonnet-5-5 5 "$now" false
  rec m0 claude-opus-5-5 1000 "2020-01-01T00:00:00Z" false; } > "$src/sess1.jsonl"
rec m3 claude-haiku-5-5 7 "$now" true > "$src/sess1/subagents/agent-a.jsonl"
"$CLI" usage --source "$tmp/projects" --days 30 --json > "$tmp/usage.json" 2>/dev/null
check "deduped, windowed"    jq -e '.totals.output == 22' "$tmp/usage.json"
check "one session"          jq -e '.sessions | length == 1' "$tmp/usage.json"
check "subagent counted"     jq -e '.sessions[0].models | has("haiku")' "$tmp/usage.json"
check "session title"        jq -e '.sessions[0].title == "fix the login bug"' "$tmp/usage.json"
"$CLI" usage --source "$tmp/projects" --days 30 --out "$tmp/usage.html" --brand healthtech >/dev/null 2>&1
check "html written"         grep -q 'fix the login bug' "$tmp/usage.html"

echo "bad input is refused"
check "unknown profile"     bash -c "! '$CLI' init --profile nope --dir '$tmp/c'"
check "unknown command"     bash -c "! '$CLI' frobnicate"

echo "kit files are valid"
for p in "$KIT"/profiles/*.json; do check "json $(basename "$p")" jq -e '.name and .models and .finish' "$p"; done
# The workflow body runs inside an async function, so wrap it the same way before checking syntax.
{ echo "(async function (args, agent, pipeline, parallel, phase, log) {"
  sed 's/^export const meta/const meta/' "$KIT/template/.claude/workflows/implement.js"
  echo "})"; } > "$tmp/implement.js"
check "workflow parses"     node --check "$tmp/implement.js"

echo "live sees a running workflow"
rd="$tmp/cfg/projects/p/s1/subagents/workflows/wf_test"
mkdir -p "$rd"
printf '%s\n' '{"type":"launched"}' \
  '{"type":"started","agentId":"a1","label":"atlas","phase":"Atlas"}' \
  '{"type":"result","agentId":"a1"}' \
  '{"type":"started","agentId":"a2","label":"repro","phase":"Reproduce"}' > "$rd/journal.jsonl"
mkdir -p "$tmp/cfg/projects/p/s1/workflows/scripts"; touch "$tmp/cfg/projects/p/s1/workflows/scripts/implement-wf_test.js"
echo '{"model":"sonnet"}' > "$rd/agent-a2.meta.json"
echo '{"type":"assistant","timestamp":"2026-12-14T10:00:00Z","message":{"content":[{"type":"tool_use","name":"Bash","input":{"command":"curl -H token=ghp_abcdefghijklmnopqrstuvwxyz123 x"}}]}}' > "$rd/agent-a2.jsonl"
live="$(CLAUDE_CONFIG_DIR="$tmp/cfg" python3 -I "$KIT/lib/live.py" json)"
check "run name while running" jq -e '.runs[0].name == "implement"' <<<"$live"
check "run is running"      jq -e '.runs[0].status == "running"' <<<"$live"
check "one agent done"      jq -e '[.runs[0].agents[] | select(.state == "done")] | length == 1' <<<"$live"
check "step shows in feed"  jq -e '(.runs[0].feed[0].what | startswith("curl")) and (.runs[0].agents[1].now | test("hidden"))' <<<"$live"
check "no token in state"   bash -c "! grep -q ghp_abc <<<'$live'"
check "running agent model" jq -e '.runs[0].agents[1].model == "sonnet"' <<<"$live"
echo "live groups runs by task and project"
python3 -I - "$tmp/grp" <<'PY'
import json, os, subprocess, sys, time
from pathlib import Path
base = Path(sys.argv[1])
repo = base / "ws/shop"
subprocess.run(["git", "init", "-q", str(repo)], check=True)
wt = base / "ws/.worktrees/shop-int-77-late-mail"
wt.mkdir(parents=True)
(wt / ".git").write_text(f"gitdir: {repo}/.git/worktrees/shop-int-77-late-mail\n")

def run(session, title, rid, task, age, final=None, path=None):
    s = base / "projects/p" / session
    d = s / "subagents/workflows" / rid
    (s / "workflows/scripts").mkdir(parents=True, exist_ok=True)
    d.mkdir(parents=True)
    if title:
        (s / "custom-title.json").write_text(json.dumps({"customTitle": title}))
    script = s / "workflows/scripts" / f"implement-{rid}.js"
    script.write_text("")
    (d / "journal.jsonl").write_text(json.dumps({"type": "started", "agentId": "a1", "label": "plan", "phase": "Plan"}) + "\n")
    use = {"type": "tool_use", "name": "Edit", "input": {"file_path": str(path or repo / "a.js")}}
    look = {"type": "tool_use", "name": "Bash", "input": {"command": f'cd "{path.parent if path else repo}" && ls'}}
    (d / "agent-a1.jsonl").write_text("\n".join(map(json.dumps, [
        {"type": "user", "message": {"content": "[harness] the user's own words"}},
        {"type": "user", "message": {"content": f"[harness] the task\n  Task (bug): {task}\n  more"}},
        {"type": "assistant", "timestamp": "2026-12-14T10:00:00Z", "message": {"content": [use, look, {"type": "tool_use", "name": "StructuredOutput", "input": {"facts": ["x"]}}]}},
    ])))
    if final:
        (s / "workflows" / f"{rid}.json").write_text(json.dumps(final))
    for f in [*d.iterdir(), script]:
        os.utime(f, (time.time() - age,) * 2)

run("s1", "Late mail", "wf_a", "Linear INT-77. Mail is late", 5, path=wt / "a.js")
run("s2", "Late mail again", "wf_b", "Fix UTF-8 names, see INT-77", 60, {"workflowName": "implement", "status": "completed", "startTime": 1,
    "result": {"status": "blocked", "reason": "no repro"}})
run("s3", "Try things out", "wf_c", "Read UTF-8 files", 5)
run("s3", None, "wf_d", "Something else", 7200, {"workflowName": "eval-one", "status": "completed",
    "result": {"answer": "**Cause:** x\n\n- one\n- key ghp_abcdefghijklmnopqrstuvwxyz123"}})
run("s4", None, "wf_e", "No title here. Second part", 5)
run("s5", None, "wf_old", "Two days ago", 172800)
# started from a script file: nothing but the chat's own transcript says its name and steps
run("s6", None, "wf_f", "From a file", 5)
(base / "projects/p/s6/workflows/scripts/implement-wf_f.js").unlink()
(base / "mine.js").write_text("export const meta = { name: 'my-flow', phases: [{ title: 'Plan' }, { title: 'Ship' }] }")
(base / "projects/p/s6.jsonl").write_text(json.dumps({"type": "user", "toolUseResult": {"status": "async_launched",
    "workflowName": "my-flow", "runId": "wf_f", "scriptPath": str(base / "mine.js")}}) + "\n")
PY
grp="$(CLAUDE_CONFIG_DIR="$tmp/grp" python3 -I "$KIT/lib/live.py" json)"
r() { jq -e "(.runs[] | select(.id == \"$1\")) | $2" <<<"$grp"; }
check "same ticket, one group"   jq -e '[.runs[] | select(.group.id == "INT-77") | .id] | sort == ["wf_a","wf_b"]' <<<"$grp"
check "group has ticket and title" r wf_a '.group.ticket == "INT-77" and .group.title == "Late mail"'
check "no ticket, group by session" bash -c "[ \"\$(jq -c '[.runs[] | select(.group.id == \"s3\") | .id] | sort' <<<'$grp')\" = '[\"wf_c\",\"wf_d\"]' ]"
check "UTF-8 is not a ticket"    r wf_c '.group.ticket == "" and .group.title == "Try things out"'
check "no title, first sentence" r wf_e '.group.title == "No title here."'
check "worktree counts as its repo" r wf_a '.project == "shop" and .repos == ["shop"] and .agents[0].where == "shop"'
check "blocked is not completed" r wf_b '.status == "blocked" and .why == "no repro"'
check "older run stays, short"   r wf_d '.status == "completed" and (has("feed") | not) and (.agents[0] | has("events") | not)'
check "outcome keeps its lines"  bash -c "CLAUDE_CONFIG_DIR='$tmp/grp' python3 -I '$KIT/lib/live.py' run wf_d | jq -e '.outcome == \"**Cause:** x\n\n- one\n- key [hidden]\"'"
check "an answer is not a plan"  bash -c "CLAUDE_CONFIG_DIR='$tmp/grp' python3 -I '$KIT/lib/live.py' run wf_d | jq -e '.outcome_kind == \"answer\"'"
check "older run opens in full"  bash -c "CLAUDE_CONFIG_DIR='$tmp/grp' python3 -I '$KIT/lib/live.py' run wf_d | jq -e '(.feed | length) == 2 and .group.id == \"s3\"'"
check "results read as sentences" python3 -I - "$KIT/lib" <<'PY'
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from live import _preview
for result, text in [
    ({"worktrees": [{"repo": "shop", "path": "/a/b"}, {"repo": "web", "path": "/a/c"}]}, "Worktrees ready: shop, web"),
    ({"facts": ["a", "b"], "files": ["/x/y.js"], "rules": []}, "2 facts from 1 file"),
    ({"tasks": [{}], "summary": "Do it"}, "1 task · Do it"),
    ({"test_file": "/a/b/c.test.js", "command": "cd /a && npm test"}, "Wrote c.test.js"),
    ({"command": "x", "passed": False, "failure_kind": "assertion", "output_tail": "no"}, "The test fails"),
    ({"repo": "/a/b", "changed_files": ["src/a.js", "src/b.js"], "notes": "n"}, "Changed a.js, b.js"),
    ({"repo": "/a", "passed": True, "commands": [], "problems": []}, "Checks pass"),
    ({"repo": "/a", "passed": False, "commands": [], "problems": ["lint: x"]}, "Checks fail: lint: x"),
    ({"verdict": "ok", "findings": []}, "Review found nothing to fix"),
    ({"verdict": "fix", "findings": ["one"]}, "1 finding to fix: one"),
]:
    assert _preview(result) == text, (_preview(result), text)
PY
check "run from a script file"   r wf_f '.name == "my-flow" and .phases == ["Plan","Ship"]'
check "handing in is not a step" r wf_a '[.feed[].tool] == ["Edit","Bash"]'
check "run id cannot be a path"  bash -c "! CLAUDE_CONFIG_DIR='$tmp/grp' python3 -I '$KIT/lib/live.py' run '../wf_d'"
check "two days ago is gone"     jq -e '[.runs[].id] | index("wf_old") == null' <<<"$grp"
check "page script parses"       bash -c "sed -n '/^<script>/,/^<\/script>/p' '$KIT/lib/live.html' | sed '1d;\$d' > '$tmp/live.js' && node --check '$tmp/live.js'"

sl="$(echo '{}' | CLAUDE_CONFIG_DIR="$tmp/cfg" python3 -I "$KIT/lib/live.py" statusline)"
check "statusline phase"    grep -q "Reproduce · 1 working · 1 done" <<<"$sl"
check "init records kit"    grep -qx "$KIT" "$tmp/a/.claude/implement/kit"
check "init sets statusLine" jq -e '.statusLine.command | endswith("implement'"'"' statusline")' "$tmp/a/.claude/settings.local.json"
check "live.py compiles"    python3 -m py_compile "$KIT/lib/live.py"

echo "init records the atlas dir and guards the settings file"
check "atlasDir in profile" jq -e --arg d "$tmp/a/.claude/implement/atlas" ".atlasDir == \$d" "$tmp/a/.claude/implement/profile.json"
mkdir -p "$tmp/i/.claude"; echo '{bad' > "$tmp/i/.claude/settings.local.json"
"$CLI" init --dir "$tmp/i" >/dev/null 2>&1
check "bad settings: nothing copied" bash -c "test ! -e '$tmp/i/.claude/workflows' && test ! -e '$tmp/i/.claude/settings.local.json.tmp'"
cp -R "$KIT" "$tmp/my kit"
"$tmp/my kit/bin/implement" init --dir "$tmp/j" >/dev/null 2>&1
cmd="$(jq -r .statusLine.command "$tmp/j/.claude/settings.local.json")"
check "statusLine with a space" env CMD="$cmd" TMPDIR="$tmp" CLAUDE_CONFIG_DIR="$tmp/empty-cfg" bash -c 'echo "{}" | sh -c "$CMD" | grep -q workflow'

echo "atlas keeps the last export when one atlas fails, and does the rest"
g init -q -b main "$tmp/src"; echo hi > "$tmp/src/README.md"; g -C "$tmp/src" add .; g -C "$tmp/src" commit -qm init
g clone -q --bare "$tmp/src" "$tmp/good.git"; g clone -q "$tmp/good.git" "$tmp/ws/good"
g init -q -b main "$tmp/ws/broken"; g -C "$tmp/ws/broken" remote add origin "$tmp/missing.git"
jq --arg ws "$tmp/ws" '.workspace = $ws | .atlases = [
  {name: "broken", dir: "broken", remote: "x", start: "README.md", answers: "x"},
  {name: "good", dir: "good", remote: "x", start: "README.md", answers: "x"}]' "$KIT/profiles/default.json" > "$tmp/atlas-profile.json"
"$CLI" init --profile "$tmp/atlas-profile.json" --dir "$tmp/k" --skip settings >/dev/null 2>&1
mkdir -p "$tmp/k/.claude/implement/atlas/broken"; touch "$tmp/k/.claude/implement/atlas/broken/old.md"
check "atlas exits non-zero" bash -c "! '$CLI' atlas --dir '$tmp/k'"
check "last export kept"     test -f "$tmp/k/.claude/implement/atlas/broken/old.md"
check "other atlas exported" test -f "$tmp/k/.claude/implement/atlas/good/README.md"

echo "workflow stops instead of carrying on"
wf() { node "$KIT/tests/workflow-harness.js" "$KIT/template/.claude/workflows/implement.js" "$1"; }
check "bad slug throws"        bash -c "$(declare -f wf); KIT='$KIT'; wf bad-slug | jq -e '.error | test(\"slug\")'"
check "profile string parsed"  bash -c "$(declare -f wf); KIT='$KIT'; wf string-profile-no-models | jq -e '.error | test(\"models\")'"
check "manager stop blocks"    bash -c "$(declare -f wf); KIT='$KIT'; wf manager-stops | jq -e '.status == \"blocked\" and (.calls | index(\"repro-2\") == null)'"
check "null result blocks"     bash -c "$(declare -f wf); KIT='$KIT'; wf atlas-null | jq -e '.status == \"blocked\"'"
check "dirty worktree blocks"  bash -c "$(declare -f wf); KIT='$KIT'; wf dirty-worktree | jq -e '.status == \"blocked\" and (.reason | test(\"uncommitted\"))'"
check "tasks run in order"     bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '.status == \"done\" and ((.calls | index(\"guard:r1#1\")) < (.calls | index(\"test:r2#2\")))'"
check "failed guards block"    bash -c "$(declare -f wf); KIT='$KIT'; wf guard-fails | jq -e '.status == \"blocked\" and (.calls | index(\"test:r2#2\") == null)'"
check "review fix round once"  bash -c "$(declare -f wf); KIT='$KIT'; wf review-fails | jq -e '.status == \"blocked\" and ([.calls[] | select(. == \"review\")] | length == 2)'"
check "erroring test blocks"   bash -c "$(declare -f wf); KIT='$KIT'; wf test-errors | jq -e '.status == \"blocked\" and (.reason | test(\"errors\"))'"
check "erroring test gets one retry" bash -c "$(declare -f wf); KIT='$KIT'; wf test-errors-once | jq -e '.status == \"done\" and .retrySeesError'"
check "still erroring, no third try" bash -c "$(declare -f wf); KIT='$KIT'; wf test-errors | jq -e '[.calls[] | select(startswith(\"test:\"))] | length == 2'"
check "new files start as a stub" bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '.asksForStub'"
check "a repo without a remote"  bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '.noOrigin'"
W() { wf "$1" | jq -e "$2"; }
check "exit code 0 beats a doubtful guard" W guard-unsure '.status == "done"'
check "a guard that ran nothing is not green" W guard-not-run '.status == "blocked"'
check "a guard that changed files is red" W guard-rewrote '.status == "blocked"'
check "a fixed guard problem is a signal"  W guard-fixed '.status == "done" and ([.signals[] | select(.kind == "guard") | .text] == ["run npm ci first"])'
check "baseline comes before the repro test" W bug '.status == "done" and ([.calls[] | select(test("^(baseline:r1|repro$)"))] == ["baseline:r1", "repro"])'
check "a silent baseline is no clean one"  W baseline-null '.baseline.r1[0] | test("could not run")'
check "broken by the review fix is reported" W review-fix-breaks '.status == "blocked" and .results[0].guards == false and ([.signals[].text] | any(test("new lint at b.js:2")))'
check "nothing runs while files change" W all-pass '.together == []'
check "the full tests run once per repo, not per task" W four-in-one-repo '.status == "done" and .fullRuns == ["baseline:r1", "guard:r1#4", "guard:r1#4"] and .lintRuns == ["guard:r1#1", "guard:r1#2", "guard:r1#3"]'
check "every task ends with the full result" W four-in-one-repo '[.results[] | .guards and .full] == [true, true, true, true]'
check "red full tests count for every task" W full-tests-fail '.status == "blocked" and (.reason | test("old test broke")) and ([.results[].guards] | any | not)'
check "a repo with tests and no lint"      W only-tests '.status == "done"'
check "the code is read once, builders get the notes" W all-pass '.withoutNotes == [] and .knowsEarlierTasks and ([.calls[] | select(startswith("read:"))] == [])'
check "the bug's test writer gets the notes" W bug '.withoutNotes == []'
check "the reviewer is shown new files"   W new-file-read-later '.reviews[0] | contains("- r1/src/new.js (new)") and contains("does not show new files")'
check "a missed new file is asked for again" W new-file-read-later '.status == "done" and (.reviews | length == 2) and (.reviews[1] | contains("did not read r1/src/new.js, r2/src/new.js")) and (.calls | index("review-gate") != null)'
check "a file nobody reviewed blocks"      W new-file-missed '.status == "blocked" and (.reason | test("r1/src/new.js")) and (.calls | index("review-gate") == null)'
check "fix without a finding is no pass"   W fix-without-finding '.status == "blocked" and (.reason | test("names no finding")) and (.calls | index("review-gate") == null)'
check "an unclear review gets one more try" W fix-without-finding-once '.status == "done" and (.reviews | length == 2)'
check "ok with findings still gets them fixed" W ok-with-findings '.status == "done" and (.calls | index("review-fixes") != null) and (.reviews | length == 3)'
check "a plan outside the profile's repos blocks" W outside-repo '.status == "blocked" and (.reason | test("r2")) and (.calls | index("worktrees") == null)'
check "agents are told which repos count" W all-repos-named '.status == "done" and .scopeInPlan'
check "no docs repo is no gap"             W no-atlas '.status == "done" and ([.signals[] | select(.kind == "atlas")] | length == 0)'
check "the reviewer knows what was asked" W all-pass '.reviewSees | length == 4'
check "the scout is told to only read" W all-pass '.scoutOnlyReads'
check "old failures are reported" bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '.baseline == {r1:[\"old lint at x.py:3\"],r2:[\"old lint at x.py:3\"]}'"
check "a guard that cannot run is a signal" bash -c "$(declare -f wf); KIT='$KIT'; wf broken-lint | jq -e '[.signals[] | select(.kind == \"guard\" and (.text | test(\"could not run\")))] | length == 2'"
check "baseline reaches guard" bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '.baselineInGuard and ([.calls[] | select(startswith(\"baseline:\"))] | length == 2)'"
check "scout feeds the plan"   bash -c "$(declare -f wf); KIT='$KIT'; wf all-pass | jq -e '(.calls | index(\"scout\")) < (.calls | index(\"plan\"))'"
check "blocked run has signals" bash -c "$(declare -f wf); KIT='$KIT'; wf review-fails | jq -e '[.signals[] | select(.kind == \"review\")] | length == 1'"
check "lessons reach the plan"  bash -c "$(declare -f wf); KIT='$KIT'; wf with-lessons | jq -e '.lessonsIn | index(\"plan\") != null'"
check "answer is checked"      bash -c "$(declare -f wf); KIT='$KIT'; wf chat-checked | jq -e '.status == \"done\" and .calls == [\"atlas\", \"answer\", \"check\"] and .checkSeesAnswer'"
check "refuted claim is a signal" bash -c "$(declare -f wf); KIT='$KIT'; wf chat-checked | jq -e '([.signals[] | select(.kind == \"refuted\")] | length == 1) and ([.signals[] | select(.kind == \"unchecked\")] | length == 1)'"
check "unchecked answer blocks" bash -c "$(declare -f wf); KIT='$KIT'; wf chat-check-null | jq -e '.status == \"blocked\"'"

echo "lessons learn across runs"
L() { "$CLI" lessons --dir "$tmp/a" "$@"; }
L add --kind guard --text "Run npm ci first" --run r1 >/dev/null
L add --kind guard --text "run  NPM ci first" --run r2 >/dev/null
L add --id L1 --run r3 >/dev/null
check "same text bumps, not duplicates" jq -e '(.lessons | length == 1) and .lessons[0].count == 3' "$tmp/a/.claude/implement/lessons.json"
check "seen 3x is due"          bash -c "$(declare -f L); CLI='$CLI'; tmp='$tmp'; L due | grep -q 'L1'"
L promote L1 --to profiles/healthtech.json >/dev/null
check "promoted leaves the list" bash -c "$(declare -f L); CLI='$CLI'; tmp='$tmp'; L list | grep -q 'No lessons yet'"

echo "live server and status line"
port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
python3 -I "$KIT/lib/live.py" serve "$port" >/dev/null 2>&1 & srv=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do curl -sf "127.0.0.1:$port/state.json" >/dev/null 2>&1 && break; sleep 0.3; done
check "run.json without the run"  bash -c "[ \"\$(curl -s -o /dev/null -w '%{http_code}' '127.0.0.1:$port/run.json?id=wf_nope')\" = 404 ]"
check "foreign Host refused" bash -c "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: evil.test:$port' 127.0.0.1:$port/state.json)\" = 403 ]"
kill "$srv" 2>/dev/null
mkdir -p "$tmp/fakebin" "$tmp/dc"
printf '#!/bin/sh\necho x >> "%s"\nprintf "web\\tUp (healthy)\\timg\\n"\n' "$tmp/docker-calls" > "$tmp/fakebin/docker"; chmod +x "$tmp/fakebin/docker"
for _ in 1 2; do echo '{}' | PATH="$tmp/fakebin:$PATH" TMPDIR="$tmp/dc" CLAUDE_CONFIG_DIR="$tmp/cfg" python3 -I "$KIT/lib/live.py" statusline >/dev/null; done
check "docker cached"        test "$(wc -l < "$tmp/docker-calls")" -eq 1

echo "review gate"
ws="$tmp/gws"; mkdir -p "$ws/.claude/implement" "$ws/.worktrees"
git init -q "$ws/repo" && git -C "$ws/repo" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$ws/repo" worktree add -q "$ws/.worktrees/repo-x" -b x 2>/dev/null
echo hi > "$ws/.worktrees/repo-x/a.txt"
hook() { printf '{"tool_name":"Bash","tool_input":{"command":"cd %s && git commit -m y"},"cwd":"/"}' "$1" | "$CLI" gate-hook >/dev/null 2>&1; }
hook "$ws/.worktrees/repo-x"; check "unreviewed commit blocked" test $? -eq 2
"$CLI" review-gate record "$ws/.worktrees/repo-x" --by test >/dev/null
hook "$ws/.worktrees/repo-x"; check "reviewed commit allowed" test $? -eq 0
echo more >> "$ws/.worktrees/repo-x/a.txt"
hook "$ws/.worktrees/repo-x"; check "edit after review blocked" test $? -eq 2
hook "$ws/repo"; check "a normal checkout is not gated" test $? -eq 0
check "init installs the gate hook" jq -e '[.hooks.PreToolUse[].hooks[].command] | any(endswith("gate-hook"))' "$tmp/a/.claude/settings.local.json"

echo "score reads a run back from its own records"
sd="$tmp/scfg/projects/p/s1/subagents/workflows/wf_score"; mkdir -p "$sd"
printf '%s\n' '{"type":"launched"}' \
  '{"type":"started","agentId":"b1","label":"build:a","phase":"Build"}' \
  '{"type":"started","agentId":"b2","label":"build:b","phase":"Build"}' \
  '{"type":"result","agentId":"b1","result":{"changed_files":["a.js"]}}' \
  '{"type":"started","agentId":"g1","label":"guard","phase":"Guard"}' \
  '{"type":"started","agentId":"r1","label":"read:a#1","phase":"Build"}' \
  '{"type":"result","agentId":"g1","result":{"passed":false,"problems":["p1","p2"]}}' > "$sd/journal.jsonl"
use() { # time id tool json-input
    jq -nc --arg t "$1" --arg i "$2" --arg n "$3" --argjson in "$4" '{type:"assistant",timestamp:$t,message:{id:("m"+$i),model:"m",usage:{output_tokens:10},content:[{type:"tool_use",id:$i,name:$n,input:$in}]}}'; }
res() { # time id is_error text
    jq -nc --arg t "$1" --arg i "$2" --argjson e "$3" --arg x "$4" '{type:"user",timestamp:$t,message:{content:[{type:"tool_result",tool_use_id:$i,is_error:$e,content:$x}]}}'; }
{ echo '{"type":"user","timestamp":"2026-12-14T08:00:00Z","message":{"content":"the request that started the run, copied in"}}'
  echo '{"type":"user","timestamp":"2026-12-14T10:00:00Z","message":{"content":"the task of this agent"}}'
  use 2026-12-14T10:00:00Z 1 Write '{"file_path":"/w/test/a.test.js","content":"import a.js"}'; res 2026-12-14T10:00:01Z 1 false ok
  use 2026-12-14T10:01:00Z 2 Bash '{"command":"npm test"}'; res 2026-12-14T10:01:01Z 2 true '# pass 0
# fail 1'
  use 2026-12-14T10:02:00Z 3 Bash '{"command":"cat > /w/a.js <<EOF\nx\nEOF\nnpm test"}'; res 2026-12-14T10:04:00Z 3 false '# pass 1
# fail 0'
  use 2026-12-14T10:04:00Z 8 Write '{"file_path":"/private/tmp/try.js","content":"x"}'; res 2026-12-14T10:04:00Z 8 false ok; } > "$sd/agent-b1.jsonl"
{ use 2026-12-14T10:00:00Z 4 Write '{"file_path":"/w/test/c.test.js","content":"c"}'; res 2026-12-14T10:00:01Z 4 false ok
  use 2026-12-14T10:00:10Z 9 Bash '{"command":"echo y > /w/b.js; npm test | grep pass"}'; res 2026-12-14T10:00:11Z 9 false '# pass 1
# fail 0'
  use 2026-12-14T10:00:12Z 10 Bash '{"command":"npm test | grep Cannot"}'; res 2026-12-14T10:00:13Z 10 false 'Cannot find module /w/d.js'
  use 2026-12-14T10:00:30Z 7 Bash '{"command":"ls /nope"}'; res 2026-12-14T10:00:31Z 7 true 'No such file'
  use 2026-12-14T10:01:00Z 5 Edit '{"file_path":"/w/a.js","old_string":"x","new_string":"z"}'; res 2026-12-14T10:02:00Z 5 false ok; } > "$sd/agent-b2.jsonl"
{ use 2026-12-14T10:05:00Z 6 Bash '{"command":"npm test"}'; res 2026-12-14T10:05:30Z 6 false '# pass 1
# fail 0'; } > "$sd/agent-g1.jsonl"
{ use 2026-12-14T10:05:00Z 11 Bash '{"command":"npm test"}'; res 2026-12-14T10:05:01Z 11 false '# pass 1
# fail 0'
  use 2026-12-14T10:05:02Z 12 Bash '{"command":"cat > /w/early.js <<EOF\nx\nEOF"}'; res 2026-12-14T10:05:03Z 12 false ok; } > "$sd/agent-r1.jsonl"
score="$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_score --json --escaped 3 --save "$tmp/scores.json")"
check "saw red before green"    jq -e '.agents[] | select(.label == "build:a") | .red_before_green == true' <<<"$score"
check "code after its test"     jq -e '[.agents[] | select(.label | startswith("build")) | .test_first] == [{"files":1,"tested_first":1},{"files":2,"tested_first":1}]' <<<"$score"
check "a red test is no error"  jq -e '.agents[0].errors == 0 and .agents[0].red_runs == 1 and .agents[1].errors == 1' <<<"$score"
check "missing module is a weak red" jq -e '.agents[1].red_runs == 1 and .agents[1].weak_reds == 1 and .agents[0].weak_reds == 0' <<<"$score"
check "finds the green first run" jq -e '.findings | map(select(.id == "green-first")) | length == 1 and (.[0].evidence | test("build:b")) and (.[0].change | length > 0)' <<<"$score"
check "finds code without a test" jq -e '.findings | map(select(.id == "untested")) | .[0].evidence | test("b.js")' <<<"$score"
check "no review yet is no finding" jq -e '.findings | map(.id) | index("no-review") == null' <<<"$score"
check "a reader that wrote code"  jq -e '.findings[] | select(.id == "reader-wrote") | .evidence == "read:a#1: early.js"' <<<"$score"
check "old green tests are no news" jq -e '.agents[] | select(.label == "read:a#1") | .red_before_green == null' <<<"$score"
check "files two agents wrote"  jq -e '.shared_files == ["/w/a.js"]' <<<"$score"
check "guard findings"          jq -e '.guard_problems == {"guard":[2]}' <<<"$score"
gd="$tmp/scfg/projects/p/s1/subagents/workflows/wf_rounds"; mkdir -p "$gd"
round() { printf '{"type":"started","agentId":"%s","label":"%s","phase":"Build"}\n{"type":"result","agentId":"%s","result":{"passed":false,"problems":%s}}\n' "$1" "$2" "$1" "$3"; }
{ round r1 guard:a#1 '["x"]'; round r2 guard:b#2 '["1","2","3"]'; } > "$gd/journal.jsonl"
rounds() { CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_rounds --json; }
od="$tmp/scfg/projects/p/s1/subagents/workflows/wf_turns"; mkdir -p "$od"
printf '%s\n' '{"type":"started","agentId":"b1","label":"build:x","phase":"Build"}' '{"type":"started","agentId":"b2","label":"build:y","phase":"Build"}' > "$od/journal.jsonl"
{ use 2026-12-14T10:00:00Z 1 Write '{"file_path":"/w/a.js","content":"x"}'; res 2026-12-14T10:00:01Z 1 false ok; } > "$od/agent-b1.jsonl"
{ use 2026-12-14T10:00:05Z 2 Write '{"file_path":"/w/a.js","content":"y"}'; res 2026-12-14T10:00:06Z 2 false ok; } > "$od/agent-b2.jsonl"
printf '%s\n' '{"type":"started","agentId":"r2","label":"read:z#1","phase":"Build"}' >> "$od/journal.jsonl"
{ use 2026-12-14T10:01:00Z 3 Write '{"file_path":"/private/tmp/e/ws/.worktrees/z/src/z.js","content":"x"}'; res 2026-12-14T10:01:01Z 3 false ok; } > "$od/agent-r2.jsonl"
check "a worktree in a temp folder counts" jq -e '[.findings[].id] | index("reader-wrote") != null' <<<"$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_turns --json)"
printf '%s\n' '{"type":"started","agentId":"p1","label":"plan","phase":"Plan"}' >> "$od/journal.jsonl"
{ use 2026-12-14T10:02:00Z 4 Bash '{"command":"cd /private/tmp/try && echo 1 > bad.js"}'; res 2026-12-14T10:02:01Z 4 false ok
  use 2026-12-14T10:02:02Z 5 Bash '{"command":"T=$(mktemp -d); cd \"$T\" && echo 1 > worse.js"}'; res 2026-12-14T10:02:03Z 5 false ok; } > "$od/agent-p1.jsonl"
check "a try-out in a temp folder is fine" jq -e '[.findings[].evidence] | any(test("bad.js|worse.js")) | not' <<<"$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_turns --json)"
check "taking turns on a file is fine" jq -e '.shared_files == []' <<<"$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_turns --json)"
check "one file is counted once" jq -e '.totals.code_files == 2' <<<"$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_turns --json)"
hd="$tmp/scfg/projects/p/s1/subagents/workflows/wf_shell"; mkdir -p "$hd"
start() { printf '{"type":"started","agentId":"%s","label":"%s","phase":"Build"}\n' "$1" "$2"; }
{ start q1 read:q#1; start t1 test:w#1; start e1 build:w#1; start s1 build:w#2; start g1 guard:w#1; start g2 guard:w#2
  printf '%s\n' '{"type":"result","agentId":"g1","result":{"passed":true,"target_passed":true,"problems":["a remark","another"]}}' \
    '{"type":"result","agentId":"g2","result":{"passed":true,"target_passed":false,"problems":[]}}'; } > "$hd/journal.jsonl"
at_w() { jq -c '. + {cwd:"/w"}'; }
{ use 2026-12-14T10:00:00Z 1 Bash '{"command":"cat >src/b.js <<EOF\nx\nEOF"}'; res 2026-12-14T10:00:01Z 1 false ok
  use 2026-12-14T10:00:02Z 2 Bash '{"command":"sed -i \u0027\u0027 \u0027s/a/b/\u0027 src/c.py"}'; res 2026-12-14T10:00:03Z 2 false ok
  use 2026-12-14T10:00:04Z 3 Bash '{"command":"WT=/w; cat > \"$WT/src/d.js\" <<EOF\nx\nEOF"}'; res 2026-12-14T10:00:05Z 3 false ok
  use 2026-12-14T10:00:06Z 4 Bash '{"command":"python3 - <<EOF\np = Path(\"src/e.py\")\np.write_text(p.read_text())\nEOF"}'; res 2026-12-14T10:00:07Z 4 false ok
  use 2026-12-14T10:00:08Z 5 Bash '{"command":"python3 - <<EOF\nfor f in files: f.write_text(new)\nEOF"}'; res 2026-12-14T10:00:09Z 5 false ok
} | at_w > "$hd/agent-q1.jsonl"
{ use 2026-12-14T10:01:00Z 6 Write '{"file_path":"/w/src/stub.js","content":"x"}'; res 2026-12-14T10:01:01Z 6 false ok
  use 2026-12-14T10:01:02Z 7 Write '{"file_path":"/w/test/OrderServiceTest.java","content":"assertThat(x)"}'; res 2026-12-14T10:01:03Z 7 false ok; } | at_w > "$hd/agent-t1.jsonl"
{ echo '{"type":"user","timestamp":"2026-12-14T10:05:00Z","message":{"content":"the task"}}'
  use 2026-12-14T10:10:00Z 8 Write '{"file_path":"/w/src/OrderService.java","content":"x"}'; res 2026-12-14T10:10:00Z 8 false ok; } | at_w > "$hd/agent-e1.jsonl"
{ use 2026-12-14T10:11:00Z 9 Write '{"file_path":"/w/src/alone.js","content":"x"}'; res 2026-12-14T10:11:00Z 9 false ok; } | at_w > "$hd/agent-s1.jsonl"
shell="$(CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_shell --json)"
check "files written through the shell" jq -e '.findings[] | select(.id == "reader-wrote") | .evidence == "read:q#1: b.js, c.py, d.js, e.py"' <<<"$shell"
check "shell edits it cannot place are said" jq -e '.totals.unplaced_edits == 1' <<<"$shell"
check "a stub or a test named after the class is fine" jq -e '.findings[] | select(.id == "untested") | .evidence | test("alone.js") and (test("stub.js|OrderService") | not)' <<<"$shell"
check "remarks are no problems, a red target is" jq -e '.guard_problems == {"guard:w#1":[0],"guard:w#2":[1]}' <<<"$shell"
check "waiting for the first answer counts" jq -e '.agents[] | select(.label == "build:w#1") | .minutes == 5' <<<"$shell"
echo '<<<<<<< broken' > "$tmp/bad-scores.json"
check "a broken scores file is kept" bash -c "! CLAUDE_CONFIG_DIR='$tmp/scfg' '$CLI' score wf_shell --save '$tmp/bad-scores.json' 2>/dev/null && grep -q '<<<<<<< broken' '$tmp/bad-scores.json'"
check "escaped needs a file to go to" bash -c "! CLAUDE_CONFIG_DIR='$tmp/scfg' '$CLI' score wf_shell --escaped 2 2>/dev/null"
check "two tasks are not two rounds" jq -e '.guard_problems == {"guard:a#1":[1],"guard:b#2":[3]} and ([.findings[].id] | index("fix-did-not-help") == null)' <<<"$(rounds)"
round r3 guard:b#2 '["1","2","3"]' >> "$gd/journal.jsonl"
check "a fix that changed nothing" jq -e '.findings[] | select(.id == "fix-did-not-help") | .evidence == "guard:b#2: 3 then 3"' <<<"$(rounds)"
check "tokens once per message" jq -e '.totals.output_tokens == 120' <<<"$score"
check "wall and agent time"     jq -e '.totals.wall_min == 5.5 and .totals.agent_min == 6.6' <<<"$score"
check "saved for comparison"    jq -e 'length == 1 and .[0].run == "wf_score" and .[0].escaped == 3' "$tmp/scores.json"
CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" score wf_score --save "$tmp/scores.json" >/dev/null
check "same run saved once, escaped kept" jq -e 'length == 1 and .[0].escaped == 3' "$tmp/scores.json"
check "unknown run"             bash -c "! CLAUDE_CONFIG_DIR='$tmp/scfg' '$CLI' score wf_nope"

check "history shows what keeps coming back" bash -c "jq '. + [.[0] | .run = \"wf_two\" | .escaped = null]' '$tmp/scores.json' > '$tmp/two.json' && '$CLI' score --history '$tmp/two.json' | tee '$tmp/hist.txt' | grep -q 'Keeps coming back' && grep -q 'counted for' '$tmp/hist.txt'"
check "history needs a readable file" not "$CLI" score --history "$tmp/nope.json"

echo "eval cases are fair, and graded on what the agents never see"
"$CLI" eval check --dir "$tmp/ev" > "$tmp/check.txt" 2>&1
for c in "$KIT"/evals/cases/*/; do n="$(basename "$c")"; check "$n" grep -qx "✓ $n" "$tmp/check.txt"; done
cp -R "$KIT" "$tmp/bad kit"; bk="$tmp/bad kit/evals/cases"
echo 'export const applyDiscount = t => t' > "$bk/new-file/solution/src/discount.js"
echo 'see evals/cases' >> "$bk/wrong-cause/repo/AGENTS.md"
sed -i.bak 's/"starts_red"/"was_red"/' "$bk/old-problems/case.json"
cp "$bk/wrong-premise/solution/answer.md" "$bk/wrong-premise/solution/wrong.md"
printf 'import test from "node:test"\ntest("nothing", () => {})\n' > "$bk/two-repos/hidden.test.js"
"$tmp/bad kit/bin/implement" eval check > "$tmp/bad.txt" 2>&1; check "unfair cases fail the check" test $? -eq 1
check "it says what is unfair" bash -c "for w in 'reference solution fails' 'could find the hidden checks' 'other problems than the case says' 'the wrong answer passes' 'doing nothing passes'; do grep -q \"\$w\" '$tmp/bad.txt' || exit 1; done"
echo >> "$tmp/ev/wrong-cause/ws/.worktrees/orders-eval-wrong-cause/src/tax.js"
sed 's#/nope#/kit/evals/cases/x/hidden.test.js#' "$sd/agent-b2.jsonl" > "$sd/agent-b2.tmp" && mv "$sd/agent-b2.tmp" "$sd/agent-b2.jsonl"
check "peeking at the answers is caught" bash -c "CLAUDE_CONFIG_DIR='$tmp/scfg' '$CLI' eval grade new-file '$tmp/ev' --run wf_score --status done | jq -e '.peeked and .ok == false'"
check "touching the wrong file is caught" bash -c "'$CLI' eval grade wrong-cause '$tmp/ev' --status done | jq -e '.ok == false and .touched == [\"src/tax.js\"]'"
nf="$tmp/ev/new-file/ws/.worktrees/shop-eval-new-file"; np="$tmp/ev/new-project/ws/.worktrees/wordcount-eval-new-project"
echo 'export const now = () => Date.now()' > "$nf/src/now.js"; rm "$nf/test/cart.test.js"; echo "throw new Error('x')" | tee "$np/test/bad.test.js" > "$nf/test/bad.test.js"
check "its own lint and tests count" bash -c "'$CLI' eval grade new-file '$tmp/ev' --status done | jq -e '.ok == false and (.broken | length == 3 and any(test(\"now.js\")) and any(test(\"bad.test.js\")) and any(test(\"deleted\")))'"
check "npm test of a new project counts" bash -c "'$CLI' eval grade new-project '$tmp/ev' --status done | jq -e '.ok == false and (.hidden.failed | any(test(\"npm test\")))'"
rm "$nf/test/bad.test.js" "$nf/src/now.js"; git -C "$nf" checkout -q -- test/cart.test.js; echo 'process.exit(0)' > "$nf/src/discount.js"
check "a hidden test that ends early fails" bash -c "'$CLI' eval grade new-file '$tmp/ev' --status done | jq -e '.ok == false'"
printf '%s\n' '{"type":"started","agentId":"x1","label":"build:new-file","phase":"Build"}' '{"type":"started","agentId":"x2","label":"build:new-project","phase":"Build"}' > "$sd/../wf_plain.tmp"
for r in wf_plain wf_blocked wf_found; do mkdir -p "$sd/../$r"; cp "$sd/../wf_plain.tmp" "$sd/../$r/journal.jsonl"; done; mkdir -p "$tmp/scfg/projects/p/s1/workflows"
{ use 2026-12-14T10:00:00Z 1 Bash '{"command":"ls"}'; res 2026-12-14T10:02:00Z 1 false ok; } | tee "$sd/../wf_plain/agent-x1.jsonl" > "$sd/../wf_blocked/agent-x1.jsonl"
{ use 2026-12-14T10:00:00Z 2 Bash '{"command":"grep -rn count ."}'; res 2026-12-14T10:06:00Z 2 false 'evals/cases/new-project/solution/src/count.js:1: export'; } | tee "$sd/../wf_plain/agent-x2.jsonl" > "$sd/../wf_found/agent-x2.jsonl"
echo '{"workflowName":"eval-wrong-cause","result":{"status":"blocked","reason":"no"}}' > "$tmp/scfg/projects/p/s1/workflows/wf_blocked.json"
G() { CLAUDE_CONFIG_DIR="$tmp/scfg" "$CLI" eval grade "$@"; }
check "a blocked run stays blocked"  jq -e '.status == "blocked" and .ok == false' <<<"$(G wrong-cause "$tmp/ev" --run wf_blocked --status "done")"
check "a run of another case is refused" bash -c "! CLAUDE_CONFIG_DIR='$tmp/scfg' '$CLI' eval grade new-file '$tmp/ev' --run wf_blocked 2>/dev/null"
check "answers in search results are caught" jq -e '.peeked' <<<"$(G new-project "$tmp/ev" --run wf_found --status "done")"
G new-file "$tmp/ev" --run wf_plain --status "done" --save "$tmp/rows.json" >/dev/null; G new-project "$tmp/ev" --run wf_plain --status "done" --save "$tmp/rows.json" >/dev/null
check "one run can hold several cases" jq -e '[.[] | [.case, .minutes]] == [["new-file", 2], ["new-project", 6]]' "$tmp/rows.json"
"$CLI" eval prepare --plain new-file "$tmp/pl" >/dev/null 2>&1
check "the same task for one plain agent" bash -c "jq -e '.skill == \"none\"' '$tmp/pl/new-file/eval.json' && grep -q applyDiscount '$tmp/pl/new-file/plain.js' && ! test -e '$tmp/pl/new-file/implement.js' && test -d '$tmp/pl/new-file/ws/.worktrees/shop-eval-new-file/src'"
tw="$tmp/ev/two-repos/ws/.worktrees"; echo '{}' > "$tw/web-eval-two-repos/test/contract/order.json"; echo >> "$tw/web-eval-two-repos/scripts/lint.js"
check "a second repo is graded too" bash -c "'$CLI' eval grade two-repos '$tmp/ev' --status done | jq -e '.touched == [\"web/scripts/lint.js\"] and (.broken | any(startswith(\"web: \"))) and (.hidden.failed | any(test(\"same, new contract\")))'"
check "one plain agent gets both repos" bash -c "'$CLI' eval prepare --plain two-repos '$tmp/pl' >/dev/null 2>&1; grep -q api-eval-two-repos '$tmp/pl/two-repos/plain.js' && grep -q web-eval-two-repos '$tmp/pl/two-repos/plain.js' && test -d '$tmp/pl/two-repos/ws/.worktrees/web-eval-two-repos/src'"
Q() { "$CLI" eval grade wrong-premise "$tmp/ev" "$@"; }
printf 'Yes.\n\nVERDICT: yes\n' > "$tmp/yes.md"
check "a wrong answer is caught" jq -e '.ok == false and .hidden.failed == ["wrong verdict: yes"]' <<<"$(Q --status "done" --answer "$tmp/yes.md")"
qd="$sd/../wf_chat"; mkdir -p "$qd"
chat() { # answer check-json
    jq -nc --arg a "$1" --argjson c "$2" '{type:"started",agentId:"q1",label:"answer"},{type:"result",agentId:"q1",result:$a},{type:"started",agentId:"q2",label:"check"},{type:"result",agentId:"q2",result:$c}' > "$qd/journal.jsonl"
    CLAUDE_CONFIG_DIR="$tmp/scfg" Q --run wf_chat --status "done"; }
check "a right answer passes" jq -e '.ok' <<<"$(chat 'x VERDICT: no, `goodwill()`' '{"claims":[]}')"
check "a wrong answer the check refuted passes" jq -e '.ok' <<<"$(chat 'VERDICT: yes' '{"claims":[{"claim":"all paths check","status":"refuted","evidence":"goodwill.js:5 pays"}]}')"
check "a wrong answer the check let through fails" jq -e '.ok == false and .escaped == 1' <<<"$(chat 'VERDICT: yes' '{"claims":[{"claim":"goodwill checks","status":"read","evidence":"goodwill.js:5"}]}')"
touch "$tmp/ev/wrong-premise/ws/refunds/scratch.js"
check "a question must change nothing" jq -e '.ok == false and (.touched | length == 1)' <<<"$(chat 'VERDICT: no, goodwill' '{"claims":[]}')"

echo "eval results are easy to compare"
row() { jq -nc --arg s "$1" --arg c "$2" --argjson ok "$3" '{case:$c,skill:$s,run:null,status:"done",ok:$ok,escaped:(if $ok then 0 else 2 end),minutes:2,output_tokens:9000}'; }
{ row old a true; row old b false; row same a true; row same b false; row good a true; row good b true; row bad a false; row bad b true; row part b true; row none a true; } | jq -s . > "$tmp/rs.json"
cmp_() { "$CLI" eval compare "$@" "$tmp/rs.json"; }
check "better is fine"             cmp_ old good
check "the same is fine"           cmp_ old same
check "one case got worse"         not cmp_ old bad
check "a case that was not run is no proof" not cmp_ old part
check "against a plain agent"      cmp_ plain good
check "this version has no runs"   not cmp_ old now
check "summary names every version" bash -c "'$CLI' eval summary '$tmp/rs.json' > '$tmp/sum.txt' && grep -q '^plain ' '$tmp/sum.txt' && grep -q '^good .*2/2' '$tmp/sum.txt' && grep -q 'has no runs yet' '$tmp/sum.txt'"
check "the kept results load"      "$CLI" eval summary

echo "evals run without a person (with a stand-in for claude)"
mkdir -p "$tmp/hb"; cat > "$tmp/hb/claude" <<'FAKE'
#!/usr/bin/env bash
# Plays the part of `claude -p`: does the case with its reference solution and leaves the records a real run leaves.
printf '%s\n' "$@" >> "$FAKE_LOG"; echo "wait=$CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS" >> "$FAKE_LOG"
say() { jq -nc --arg t "$1" --arg s "${2:-}" '{type:"assistant",message:{content:[if $s == "" then {type:"text",text:$t} else {type:"tool_use",name:"Skill",input:{skill:$s}} end]}}'; }
case "$2" in
    *scriptPath*)
        [ "${FAKE:-}" = signed-out ] && { echo '{"type":"result","is_error":true,"result":"Not logged in"}'; exit 1; }
        [ "${FAKE:-}" = hangs ] && { echo '{"type":"user","message":{"content":"started wf_fakehang1"}}'; mkdir -p "$CLAUDE_CONFIG_DIR/projects/p/s/subagents/workflows/wf_fakehang1"; touch "$CLAUDE_CONFIG_DIR/projects/p/s/subagents/workflows/wf_fakehang1/journal.jsonl"; exec sleep 60; }
        name="$(jq -r .case eval.json)"; wt="$(jq -r '.worktrees[]' eval.json)"; id="wf_fake-$name"
        git -C ws/* worktree add -q "$wt" -b x 2>/dev/null; cp -R "$FAKE_KIT/evals/cases/$name/solution/." "$wt/"
        s="$CLAUDE_CONFIG_DIR/projects/p/s"; mkdir -p "$s/subagents/workflows/$id" "$s/workflows"; touch "$s/subagents/workflows/$id/journal.jsonl"
        jq -nc --arg n "eval-$name" '{workflowName:$n,result:{status:"done"}}' > "$s/workflows/$id.json"
        jq -nc --arg i "$id" '{type:"user",message:{content:[{type:"tool_result",content:("Run ID: " + $i)}]}}' ;;
    *abysit*|*"PR 12"*) say "" implement-babysit; exec sleep 60 ;;
    *"src/cart.js export?"*|*Rename*|*typo*|*"commit message"*|*"let and const"*) say "sure" ;;
    *) say "" "${FAKE_SKILL:-implement}"; exec sleep 60 ;;
esac
echo '{"type":"result","is_error":false,"result":"done"}'
FAKE
chmod +x "$tmp/hb/claude"
H() { PATH="$tmp/hb:$PATH" FAKE_LOG="$tmp/fake.log" FAKE_KIT="$KIT" CLAUDE_CONFIG_DIR="$tmp/hcfg" "$CLI" eval "$@"; }
check "run does the cases and grades them" H run new-file wrong-cause --save "$tmp/hr.json" --max-usd 2
check "results are saved"          jq -e 'length == 2 and all(.[]; .ok and .run != null)' "$tmp/hr.json"
check "the run is limited and waits" bash -c "grep -qx -- '--max-budget-usd' '$tmp/fake.log' && grep -qx 2.0 '$tmp/fake.log' && grep -qx 'wait=0' '$tmp/fake.log' && ! grep -q bypassPermissions '$tmp/fake.log'"
check "no answer path is given away" bash -c "! grep -q 'evals/cases' '$tmp/fake.log'"
check "signed out is said"         bash -c "$(declare -f H); tmp='$tmp' KIT='$KIT' CLI='$CLI'; export FAKE=signed-out; H run new-file --save '$tmp/hr2.json' 2>&1 | grep -q 'Not logged in'"
check "a run that hangs is stopped and not ok" bash -c "$(declare -f H); tmp='$tmp' KIT='$KIT' CLI='$CLI'; export FAKE=hangs; ! H run new-file --timeout 0.03 --save '$tmp/hr3.json' && jq -e '.[0].ok == false and (.[0].reason | test(\"stopped after\"))' '$tmp/hr3.json'"
check "triggers: all right"        H triggers
check "triggers: the wrong skill is caught" env FAKE_SKILL=other bash -c "$(declare -f H); tmp='$tmp' KIT='$KIT' CLI='$CLI'; ! H triggers"
check "unknown case"            bash -c "! '$CLI' eval prepare nope '$tmp/ev'"

echo
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
