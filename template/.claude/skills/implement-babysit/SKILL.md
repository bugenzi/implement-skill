---
name: implement-babysit
description: Use whenever the user asks to babysit, watch, mind, look after, fix up or "get green" a pull request - "babysit this", "can you babysit PR 64", "watch this PR", "get this PR merge-ready", a PR link with "babysit" - and right after the implement skill opened a PR. Finds the PR, sets up its own worktree, then fixes merge conflicts, failing CI and review comments one small commit at a time, each checked by the repo's guards and passed through the review gate, until the PR is merge-ready or needs a human. Never merges, never force-pushes.
---

# Babysit a pull request

You get a PR to merge-ready, one clean commit at a time, and stop when only a human can act.

## 1. Find the PR

- From what the user gave: a URL, `repo#number`, a number (ask which repo if it is not obvious from this thread), or "this" (the PR this thread created or talked about last, or the PR of the current branch: `gh pr view --json url`).
- Several PRs ("babysit these"): handle them one at a time, in merge order if the thread names one.
- Read its state: `gh pr view <n> -R <owner/repo> --json url,headRefName,baseRefName,isDraft,mergeable,mergeStateStatus,statusCheckRollup,reviewDecision`.
- Closed or merged: say so and stop.

## 2. Get a worktree

Work only in a task worktree, never in someone's main checkout.

- Workspace: the folder with `.claude/implement/profile.json` (`workspace` in it says where the repos are, `worktrees` where worktrees go).
- If the repo already has a worktree on the PR's head branch (`git -C <workspace>/<repo> worktree list`), use it. If it has changes you did not make, stop and ask.
- Otherwise: `git -C <workspace>/<repo> fetch origin <head>` then `git -C <workspace>/<repo> worktree add <the profile's worktrees path, with the head branch as slug and / as -> <head>` (track `origin/<head>`, never `main`).
- Load the profile's `guards` for the repo and the lessons: `"$(cat .claude/implement/kit)/bin/implement" lessons list`. Read the repo's AGENTS.md, CLAUDE.md and `.cursor/rules`.

## 3. Ask once before pushing

One line: "Babysit <PR url>: I'll push fix commits to <head>. OK?" The yes covers fix pushes to that PR in this session, nothing else. Without it, commit locally and report what is ready to push. Never push to `main`, never force-push, never merge.

## 4. Loop: one signal, one fix, one commit

Collect the signals, then take them in this order: merge conflict, failing CI job, review comment that asks for a change.

1. **Name the signal.** The CI job and its failing test or line (`gh run view <id> --log-failed`, last 100 lines), or the review comment and its link. One signal per fix.
2. **Is it this PR's?** A failure that also fails on `origin/<base>`, a flaky infra job, or a comment asking for out-of-scope work is not fixed in code. Note it for the report; for a comment, draft a short reply with the reason and ask before posting it (it posts in the user's name).
3. **Smallest fix.** Change only what that signal needs. No drive-by refactors, no formatting churn. Do not skip, weaken or delete a test to get green.
4. **Check it.** Run the repo's guards in check mode (linters with no auto-fix, no pre-commit hooks that rewrite files). Only failures that are not on `origin/<base>` count.
5. **Review it.** Spawn the `implement-manager` agent on the worktree with the signal and `git diff`: "real bugs and broken repo rules only, with file:line". Fix what it finds and review again. On a pass it records the review gate; the gate hook refuses the commit otherwise.
6. **Commit it.** Stage only that fix's files and check `git diff --cached --stat`. Message: imperative subject of at most 72 characters saying what changed, blank line, why, naming the signal. Follow the repo's commit style. No ticket ids in code comments.
7. **Push** (with the step 3 yes).

Merge conflict: `git merge origin/<base>`, resolve, guards, review, commit the merge. Never rebase a pushed branch.

## 5. Wait for CI

If this app has a tool that watches a PR and wakes you, use it, end your turn, and continue from step 4 when it does. Otherwise: `gh pr checks <n> -R <owner/repo> --watch` with a timeout of at most 10 minutes per wait. Never a sleep loop.

At most **3 CI fix cycles** per PR. Then stop.

## 6. Keep the history clean

- Each commit builds, passes the guards and does one thing. No "wip", "fix", "address comments" or fixup commits.
- Before a push you may amend your own local commit. After a push, never rewrite: add a commit.
- A signal that needs two repos is two commits in two worktrees.

## 7. Stop and report

Stop when the PR is merge-ready (checks green, no conflicts, change-requesting comments handled), when 3 fix cycles are used, or when only human review or a human decision is left. Stop any PR watch you started first.

Report in short lines: the PR link and its state; each commit (hash, subject, the signal it fixed); what is left and who must act; that a human merges it. Add a lesson for anything general you learned: `"$(cat .claude/implement/kit)/bin/implement" lessons add --kind guard|review|other --text "..."`.
