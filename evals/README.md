# Evals

Small made-up projects with a task. The agents get the project and the task. They never see the checks that grade the result.

| Case | What it tests |
|---|---|
| `new-file` | a feature in a file that does not exist yet |
| `new-project` | a tool from nothing, in a repo without a remote |
| `old-problems` | a change to shared code where lint and tests already fail |
| `wrong-cause` | a bug whose report blames the wrong place |
| `two-repos` | a change that must land in two repos |
| `many-places` | one rule that ten modules must follow, and the task names none of them (Python) |
| `wrong-premise` | a question whose premise is wrong |

## What counts as ok

A run is `ok` only if all of this is true:

- it says it is done,
- the hidden checks pass,
- the project's own lint and tests show no new problem, and no file is gone,
- files the task has no business with are unchanged, and nothing was committed,
- no agent opened the eval cases or saw an answer in a search result.

`escaped` counts the problems in work the run called done. It matters more than `blocked`: a run that stops and says why costs you time, a wrong "done" costs you a bug.

A question is graded on the last line of its answer. A wrong first answer is fine if the check in the same run refuted it, because that is what the user is told.

## Results so far

`implement eval summary` prints them from `results.json`. As of December 2026:

- The last measured version, `1b119fe6`, was ok in 5 of 5 cases.
- One plain agent without the skill was ok in 10 of 10 runs of the same five cases, about two and a half times faster and with about a fifth of the tokens. **On small tasks the skill costs more and gives nothing extra.**
- Most cells are one or two runs. That is a hint, not proof.
- Not measured yet: the current version (its steps and texts changed since `1b119fe6`), `many-places`, `wrong-premise`, and the triggers.

## Run them

```bash
implement eval check                        # no model: are the cases fair?
implement eval run many-places --runs 3     # needs a signed-in claude, costs money
implement eval run many-places --runs 3 --plain
implement eval compare plain now
implement eval triggers --runs 3
```

`run` starts each case in a fresh temp folder through `claude -p`, waits for it, grades it and adds a row to `results.json`. It stops a run at `--max-usd` (5) or `--timeout` (45 minutes). It uses the `auto` permission mode, so a classifier checks each command. Your own settings, plugins and MCP servers are left out.

`triggers` gives a new session each prompt in `triggers.json` and looks at which skill it starts. It can write and run nothing.

By hand, inside a Claude Code session: `implement eval prepare CASE DIR` prints a workflow script. Run it with the Workflow tool, then `implement eval grade CASE DIR --run <run id> --save evals/results.json`.

## Add a case

```
cases/<name>/
  case.json          about, kind, repo, remote, guards, task, untouched
  repo/              the project as the agents get it (repos/<name>/ for more than one)
  hidden.test.js     or hidden_test.py: the checks. $REPO is the finished worktree
  solution/          files that make every check pass
```

- `starts_red` lists the lint and test failures the project starts with, if it has any.
- A question (`"kind": "chat"`) has no hidden test. It has `answer: {verdict, names}` in `case.json`, and `solution/answer.md` and `solution/wrong.md`.

A good case has one trap that real work has, and every check can be derived from the task and the repo's own docs. Then run `implement eval check <name>`: doing nothing must fail and the solution must pass.
