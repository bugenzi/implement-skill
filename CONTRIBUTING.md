# Contributing

## Before you open a pull request

```bash
tests/test.sh
shellcheck -S warning bin/implement tests/test.sh
```

Both run in CI on Linux and macOS. They use no model and no network. A change in behaviour comes with a test: control flow of the workflow is tested in `tests/workflow-harness.js` with stubbed agents, everything else in `tests/test.sh`.

Keep private things out: no company names, internal links, tickets or paths of your machine. Your own profiles belong in `~/.config/implement`.

## Changing the skill without making it worse

Prompts look better after an edit far more often than they are better. So measure.

1. **Start from evidence.** A finding that keeps coming back in `implement score --history`, an escaped bug, or an eval case that fails. Not a hunch.
2. **Make it a case** if none covers it: a small project where the current version fails. See "Add a case" in [evals/README.md](evals/README.md).
3. **Measure before**: `implement eval run --runs 3`. Skip this if the current version already has 3 runs per case in `evals/results.json`.
4. **Change one thing** in `template/.claude/workflows/implement.js` or an agent. Each change gives the skill a new version id.
5. **Measure after**: `implement eval run --runs 3`, then `implement eval compare <old id> now`. It exits 1 if any case got worse or was not run.
6. **Prefer less.** If two versions do equally well, keep the shorter and cheaper one. Try deleting a step before adding one.

If you changed a skill's `description`, run `implement eval triggers --runs 3` too.

Put the `compare` output in the pull request. Results you add to `evals/results.json` must be real runs, also the bad ones.
