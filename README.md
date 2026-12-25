# implement

A skill for [Claude Code](https://claude.com/claude-code) that builds a change and proves each step. You type `/implement fix the rounding bug in the cart`. It plans, writes a test that fails, writes the code, runs your repo's own checks and reviews the result, in a git worktree next to your checkout. It stops and says why when a step can't be proven.

```
plan  →  failing test  →  code  →  your lint and tests  →  review  →  report
```

## When to use it

Use it for work that is too big for one agent to keep in view, for a bug whose cause nobody knows, and for claims about code that need checking.

**Don't use it for small changes.** In [our own evals](evals/README.md) one plain agent solved every small task just as well, about two and a half times faster and with about a fifth of the tokens. We have no numbers yet that show it wins on big work. Two larger cases are in the repo so you can measure it yourself.

## Quick start

You need Claude Code with the Workflow tool, plus `git`, `jq` and `python3`. The evals also need `node`.

```bash
git clone https://github.com/bugenzi/implement-skill.git ~/implement-skill
export PATH="$HOME/implement-skill/bin:$PATH"

cd ~/code/my-repo        # one git repo, or a folder that holds several
implement init
implement doctor         # every line should be ✓
```

Start a new Claude Code session in that folder:

```
/implement orders can have more than one delivery address
/implement fix: totals are sometimes one cent off, nobody knows why
/implement is it true that every refund over 100 € needs a second person?
```

To take it out again: `implement remove`.

### What `init` changes

- It writes a workflow, two skills and three agents into `.claude/`. Commit them if your team wants them.
- It writes `.claude/implement/` and a hook into `.claude/settings.local.json`. Those hold paths of your machine. In a single repo they are kept out of `git status` through `.git/info/exclude`.
- It adds a status line only if you have none. It never changes your model unless your profile asks for it.

`--skip settings` leaves the hook and the status line out.

## What happens in a run

| Kind | Steps |
|---|---|
| `bug` | map the code, name one cause, **reproduce it with a failing test or stop**, fix, checks, review |
| `feature` | map the code, split into tasks, then for each one: failing test, code, lint. Full tests per repo, then the review |
| `chat` | answer the question, then a second agent tries to refute each claim |

- **Checks compare with before.** Your lint and tests run before the first edit, so old failures are listed and only new ones count.
- **Full tests run once per repo, not once per task.** Before the first edit, after the repo's last task, and again if the review led to fixes. In between, each task runs its own test and the lint.
- **The review covers every changed file.** The list comes from git, new files included. A review that skipped a file, or says "fix" without saying what, is done again, and after that the run is `blocked`.
- **One fix round.** If the review still finds bugs after that, the run is `blocked`, not `done`.
- **Nothing is committed or pushed.** You get a worktree and a report. A hook stops `git commit` and `gh pr create` in that worktree until its exact content has a passing review.
- **It learns.** Each run is scored, and what would help the next one is kept in `.claude/implement/lessons.json`. A lesson seen three times is proposed as a permanent rule.

Three agents do the work, so the expensive model only plans and reviews:

| Agent | Default model | Job |
|---|---|---|
| `implement-manager` | Opus | plans, names the cause, reviews |
| `implement-reader` | Haiku | reads code and docs, runs the checks |
| `implement-builder` | Sonnet | writes the test, then the code |

The second skill, `implement-babysit`, takes an open pull request to merge-ready: conflicts, failing CI and review comments, one small commit at a time. It never merges.

## Profiles

The default profile works without editing: it reads each repo's own rules and finds the lint and test commands itself. Write your own to make runs faster and stricter.

```bash
implement new my-team                      # makes ~/.config/implement/profiles/my-team.json
implement init --profile my-team --dir ~/code --force
```

Your profiles stay in `~/.config/implement`, never in this repo. [profiles/example.json](profiles/example.json) is a filled-in one.

| Field | Meaning |
|---|---|
| `workspace` | Folder that holds the repos. Empty: the folder you install into |
| `repos` | Repos a run may touch. A plan that needs another one is blocked. Empty: all of them |
| `guards` | Lint and test command per repo, e.g. `{"api": {"lint": "make lint", "test": "make test"}}`. `lint` runs after every task, `test` once per repo. They run in a fresh worktree, so include the install step in both |
| `planRules` | Rules every plan must follow, one sentence each |
| `debug` | Where the evidence for a bug is, e.g. how to find an error in your error tracker |
| `atlases` | Docs repos ("atlases") to read first: `name`, `dir`, `remote`, `start` page and what it `answers`. `implement atlas` exports them fresh from `origin/main` |
| `models`, `effort` | Per role: `manager`, `reader`, `builder`. Add `lead` to also set the model of your session |
| `worktrees`, `branchFrom` | Where worktrees go and what they start from |
| `stack` | How to run a change locally: `dir`, `up`, `down`, `runCheckout` (`{repo}` and `{path}` are filled in), `needsHuman` |
| `finish` | `draft-pr`: offer a draft PR. `none`: stop at the report |
| `brand` | Colors of the local pages, from `~/.config/implement/brands/<name>.css` |

## See what it does

```bash
implement live                 # local page that shows every run while it moves
implement score                # the newest run: time, tokens, tests before code, findings
implement score --history .claude/implement/scores.json    # all scored runs, and what keeps going wrong
implement usage                # token use of the last 30 days, from local transcripts
```

Everything is read from files Claude Code already keeps. Nothing leaves your machine.

## Test and improve it

```bash
tests/test.sh                          # the kit itself, no model, under a minute
implement eval check                   # are the eval cases fair? no model
implement eval run --runs 3            # run the skill on all cases (costs money)
implement eval run --runs 3 --plain    # the same tasks for one agent without the skill
implement eval compare plain now       # is the skill worth it?
implement eval triggers                # does it start when it should? (costs money)
```

[evals/README.md](evals/README.md) explains the cases and the numbers. [CONTRIBUTING.md](CONTRIBUTING.md) has the loop for changing the skill without making it worse.

## Layout

```
bin/implement                  the command line tool
template/.claude/              what init installs: workflow, skills, agents
lib/                           review gate, lessons, scoring, live and usage pages
profiles/, brands/             default and example
evals/                         cases, results, runner
tests/                         tests of the kit
```

It also works in apps built on Claude Code. If the app sets the model itself, pick it there.

## License

[MIT](LICENSE)
