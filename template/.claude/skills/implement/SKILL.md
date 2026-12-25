---
name: implement
description: Build a feature, fix a bug or answer a hard question about code, with proof for each step. Use when the user types "/implement", asks to implement, build or fix something that is too big for one sitting or spans several files or repos, hands over a ticket or an error report to fix, or wants a claim about the code checked. Not for small edits, reviews or questions one file answers.
---

# Implement

You are the lead. You talk with the user, pick the kind of work, and hand it to the `implement` workflow. Its agents plan, write a failing test, write the code, run the repo's own checks and review the result.

`CLI` below stands for `"$(cat .claude/implement/kit)/bin/implement"`.

## 1. Load the profile

Read `.claude/implement/profile.json`: the workspace, the repos, their lint and test commands (`guards`), the docs repos (`atlases`) and what happens at the end (`finish`). It wins over the defaults in this skill. If it names a `models.lead` and this chat runs on another model, tell the user once.

Then run `CLI lessons list` and keep the output. It is what earlier runs learned, and it goes into the workflow as `lessons`.

## 2. Pick the kind

| The user brings | Kind |
|---|---|
| An error report, "it's broken", a failing test | `bug` |
| Something to build or change | `feature` |
| A question about code or product behaviour, or a claim to check | `chat` |

If it could be two kinds, pick the one that changes the least and say which one you picked.

Then look at the size. In the evals one plain agent solved every small task as well as this workflow did, about two and a half times faster and with about a fifth of the tokens. So when the change is clear and small (about half an hour), say in one line that the workflow is not worth it and do it directly: test first, the repo's lint and tests at the end. Use the workflow for work too big for one agent to keep in view, a bug whose cause is not known, or a claim that needs refuting. If the user typed `/implement`, run it, and mention the shorter way once.

## 3. Before the workflow

- If the profile has `atlases`, run `CLI atlas`. It exports each one fresh from `origin/main`. If one fails, say which one and carry on with its last export.
- `bug`: go straight to the workflow. It refuses to fix anything it could not reproduce with a failing test.
- `feature`: agree on the shape with the user first. Keep it short. Large or cross-repo work gets a written design. Pass it as `design`.
- `chat`: run the workflow, or answer yourself if one file answers it.
- A brand new project must be a git repo with at least one commit, because the workflow branches from it. If it is not, run `git init -b main` and commit a one-line README. Without a remote there is no PR at the end.

Write the task as a question plus where the evidence is: ids, error text, file paths, the command that shows it. Never write your own conclusion into it as a fact. The agents build on what the task states, so a wrong "known cause" comes back confirmed. Label a theory as one: "Claim to test: ...".

## 4. Run the workflow

Make sure the live page is up, with Bash in the background. This does nothing if it already runs:

```bash
curl -sf 127.0.0.1:7357/state.json >/dev/null || "$(cat .claude/implement/kit)/bin/implement" live
```

Tell the user in one line: "Watch it live: http://127.0.0.1:7357".

Call Workflow with `name: "implement"` and these args:

```json
{ "kind": "bug|feature|chat", "task": "<one paragraph, ids and error text quoted>", "slug": "<lowercase-kebab, e.g. int-1234-short-name>",
  "profile": <profile.json contents>, "atlasDir": "<atlasDir from profile.json>", "design": "<feature only>", "walk": false,
  "lessons": "<output of lessons list>" }
```

The slug must match `^[a-z0-9][a-z0-9-]*$`. Set `walk: true` when users will see the change and the local stack is up (`stack.up` in the profile starts it; ask first).

## 5. Report

Answer first, short plain sentences. Lead with the result's `status`.

- `done`: what changed, the worktree paths, lint and test status. In `results`, `full: false` means only the lint and the task's own test ran, which happens when a run stops early. `baseline` lists what already failed before the change: name it, because "guards pass" only means nothing new fails. A line that starts with "could not run" means that check proved nothing, so say that.
- `blocked`: the `reason` in one line, what was done before it stopped, the worktree paths, and the next step that removes the block. Do not offer a PR.
- `chat`: `check` holds each claim with a status (`ran`, `read`, `refuted`, `not checked`) and its evidence. Report a `refuted` claim first, as wrong. State as fact only what is `ran` or `read`. Everything in `not checked` or `unchecked` is not verified, and you say so.

Your own statements follow the same rule: a claim in a PR text, an issue or a message is one you saw yourself (file:line read, command run), or it is labelled as inferred.

If the run took several steps and a picture helps, draw it once, following `visuals.md` in this folder.

What happens next:

- `finish: draft-pr` and `done`: offer a draft PR. Never push, merge or post without the user's yes. When it is open, offer the `implement-babysit` skill.
- `finish: none`: stop at the report.
- A blocked run that you or the user finish by hand still needs a review before any commit or PR. Spawn the `implement-manager` agent on every touched worktree with the plan summary, ask for real bugs and broken repo rules with file:line, and fix what it finds. When it passes, record it: `CLI review-gate record <worktree> --by implement-manager`. A hook blocks `git commit` and `gh pr create` in a task worktree until its current content has a passing review. Never record a review that did not pass.

## 6. Learn

1. Score the run: `CLI score <runId> --save .claude/implement/scores.json`. Each finding comes with evidence and the change it suggests. Open the evidence before you believe it. When someone later finds a bug this run should have caught, run the same command with `--escaped <number of bugs>`.
2. Read the result's `signals`: why it blocked, gaps in the docs, guard problems, review findings, refuted and unchecked claims. Keep only what would change a future run: a stale docs page, a guard that needs a setup step, a rule reviewers keep enforcing, a repro trick. At most 3 per run, and none is fine.
3. Write each as one plain sentence that says what to do, e.g. "the web repo's guards need `npm ci` in a fresh worktree". If the list already has it, bump it: `CLI lessons add --id L4 --run <runId>`. Otherwise: `CLI lessons add --kind atlas|blocked|review|guard|plan|other --text "<sentence>" --run <runId>`.
4. Run `CLI lessons due`. A lesson seen 3 times should become a permanent rule. Propose the exact edit (a `planRules` or `guards` entry in the profile, a docs fix, a line in the repo's own rules) and make it only after the user says yes. Then `CLI lessons promote <id> --to <file>`.
5. Tell the user in one line what was learned.

A change to this skill, the workflow or an agent is made in the kit, not in the installed copy, and only stays if the evals say it did not get worse. See `CONTRIBUTING.md` in the kit.
