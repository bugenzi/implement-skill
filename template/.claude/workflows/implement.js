export const meta = {
  name: 'implement',
  description: 'Builds a bug fix or a feature, or answers a question: plan, failing test, code in a worktree, guards, review',
  whenToUse: 'Run from the implement skill with args {kind, task, slug, profile, atlasDir, design?, walk?}',
  phases: [
    { title: 'Atlas', detail: 'read the pages of the project\'s docs repos that matter for this task' },
    { title: 'Answer', detail: 'questions only: research the code and answer' },
    { title: 'Check', detail: 'questions only: the manager tries to refute each claim, by running the code where it can' },
    { title: 'Scout', detail: 'a cheap reader maps the code once with file:line, for the plan and for every builder' },
    { title: 'Plan', detail: 'manager names the cause or goal and splits the work into ordered tasks' },
    { title: 'Setup', detail: 'one worktree per repo, branched from origin/main, or from the local branch when there is no remote' },
    { title: 'Reproduce', detail: 'bugs only: a failing test, checked by a reader, before any fix' },
    { title: 'Build', detail: 'one task after the other: failing test, code, lint. The full tests run with the last task of each repo' },
    { title: 'Review', detail: 'manager reviews every changed file, at most one fix round' },
    { title: 'Walk', detail: 'optional: run the change on the local stack' },
  ],
}

const A = args || {}
let P = A.profile || {}
if (typeof P === 'string') {
  try { P = JSON.parse(P) } catch (e) { throw new Error(`args.profile is not valid JSON: ${e.message}`) }
}
if (!P || typeof P.models !== 'object' || P.models === null) {
  throw new Error('args.profile has no models: pass the contents of .claude/implement/profile.json')
}
const M = P.models
const E = P.effort || {}
const KIND = A.kind
if (!['bug', 'feature', 'chat'].includes(KIND)) throw new Error('args.kind must be bug, feature or chat')
if (!A.task) throw new Error('args.task is required')
const SLUG = A.slug || 'task'
if (!/^[a-z0-9][a-z0-9-]*$/.test(SLUG)) throw new Error(`args.slug "${SLUG}" must be lowercase letters, digits and dashes`)
const WS = P.workspace || '.'
const ATLAS_DIR = A.atlasDir || P.atlasDir

const reader = (prompt, o = {}) => agent(prompt, { agentType: 'implement-reader', model: M.reader, effort: E.reader, ...o })
const builder = (prompt, o = {}) => agent(prompt, { agentType: 'implement-builder', model: M.builder, effort: E.builder, ...o })
const manager = (prompt, o = {}) => agent(prompt, { agentType: 'implement-manager', model: M.manager, effort: E.manager, ...o })

const str = { type: 'string' }
const strs = { type: 'array', items: str }
const bool = { type: 'boolean' }
const obj = (properties, required) => ({ type: 'object', properties, required: required || Object.keys(properties) })

const ATLAS = obj({ pages: strs, facts: strs, repos: strs, gaps: strs })
const PLAN = obj({
  summary: str,
  hypothesis: str,
  tasks: { type: 'array', items: obj({ repo: str, goal: str, files: strs, test: str }) },
  risks: strs,
})
const SETUP = obj({ worktrees: { type: 'array', items: obj({ repo: str, path: str, branch: str, dirty: bool }) } })
const REPRO = obj({ reproduced: bool, test_file: str, command: str, failure: str })
const RETHINK = obj({ stop: bool, reason: str, hypothesis: str, test: str })
const TEST = obj({ test_file: str, command: str })
const RUN = obj({ command: str, passed: bool, failure_kind: { type: 'string', enum: ['assertion', 'error', 'none'] }, output_tail: str })
const SCOUT = obj({ facts: strs, files: strs, rules: strs, open_questions: strs })
const BUILT = obj({ repo: str, changed_files: strs, tests: str, notes: str })
const GUARD = obj({
  repo: str,
  target_passed: bool,
  commands: { type: 'array', items: obj({ command: str, exit_code: { type: 'integer' } }) },
  passed: bool,
  output_tail: str,
  problems: strs,
  notes: strs,
  git_status: strs,
})
const CHECK = obj({
  claims: { type: 'array', items: obj({ claim: str, status: { type: 'string', enum: ['ran', 'read', 'refuted', 'not checked'] }, evidence: str }) },
  unchecked: strs,
})
const REVIEW = obj({ verdict: { type: 'string', enum: ['ok', 'fix'] }, findings: strs, files: strs })

const LESSONS = String(A.lessons || '').trim()
// Empty means every repo in the workspace.
const ONLY = P.repos || []
const scope = ONLY.length ? `\n\nRepos this task may use: ${ONLY.join(', ')}. Leave every other folder in the workspace alone.` : ''
const task = `Task (${KIND}): ${A.task}${scope}${LESSONS ? `\n\nLessons from earlier runs. Apply the ones that fit this task, ignore the rest:\n${LESSONS}` : ''}`
const design = A.design ? `\nAgreed design, follow it:\n${A.design}` : ''
const ctx = {}
// Raw signals for the lead to turn into lessons; the lead decides what is general enough to keep.
const signals = reason => [
  ...(reason ? [{ kind: 'blocked', text: reason }] : []),
  ...((ctx.atlas && ctx.atlas.gaps) || []).map(text => ({ kind: 'atlas', text })),
  ...((ctx.results || []).flatMap(r => r.problems || [])).map(text => ({ kind: 'guard', text })),
  ...Object.values(ctx.baseline || {}).flat().filter(p => /^could not run/i.test(p)).map(text => ({ kind: 'guard', text })),
  ...((ctx.review && ctx.review.findings) || []).map(text => ({ kind: 'review', text })),
]
const blocked = reason => {
  log(`Blocked: ${reason}`)
  return { status: 'blocked', reason, kind: KIND, slug: SLUG, finish: P.finish, ...ctx, signals: signals(reason) }
}

phase('Atlas')
const atlasList = (P.atlases || []).map(a => `- ${a.name} (${a.answers}) at ${ATLAS_DIR}/${a.name}, start at ${a.start}`).join('\n')
const atlas = atlasList
  ? await reader(`${task}

Read these atlas copies. They are fresh exports of origin/main, so prefer them over any other checkout:
${atlasList}

Open the start page, then only the pages this task touches. Do not bulk-read.
Return: pages you used (path), facts that matter for the task (one line each, with the page), repos involved, and gaps the atlas did not cover or that may be stale.`, { schema: ATLAS, label: 'atlas' })
  : { pages: [], facts: [], repos: [], gaps: [] }
if (!atlas) return blocked('the atlas reader returned nothing')
ctx.atlas = atlas
const brief = `Atlas facts (check them against the code before you build on them):\n${atlas.facts.map(f => '- ' + f).join('\n')}\nRepos: ${atlas.repos.join(', ')}\nGaps: ${atlas.gaps.join('; ')}`

if (KIND === 'chat') {
  phase('Answer')
  const answer = await reader(`${task}\n\n${brief}\n\nWorkspace: ${WS}. Answer from the code. Cite file:line for every claim. Short plain sentences, answer first.`, { label: 'answer' })
  if (!answer) return blocked('the answer reader returned nothing')
  // A reader agrees with whatever it is handed, so a second agent tries to break the answer before it is reported.
  phase('Check')
  const check = await manager(`Try to refute this answer. Do not confirm it.

${task}

Answer from a reader:
${answer}

Workspace: ${WS}. Everything above is a claim, not a fact: the statements in the task text as much as the reader's answer.
1. List the claims the answer rests on, at most 5. Always include every claim about neighbouring code the answer did not cite with its own file:line: "the same", "also", "all", "never", "always", "only".
2. For each claim, look for the case that breaks it. Open the code yourself, including the other branches of the same function and the sibling functions a claim generalises over.
3. Where a test can decide it, run one with the input production really sends, built from the code and not from an existing mock. Put scratch files only in a temp folder or a copy of the repo. Edit nothing in the workspace: run git status --porcelain in each repo you run in, before and after, and report any difference. Do not start the stack, log in anywhere or touch production.
Status per claim: "ran" when a command you ran decided it, "read" when you read the file:line that decides it, "refuted" when it is wrong, "not checked" when you could not decide it. Evidence: the command and the last lines of its output, or file:line.
unchecked: what the answer needs that nobody verified.`, { schema: CHECK, label: 'check' })
  if (!check) return blocked('the manager did not check the answer, so it is unverified')
  const marks = [
    ...check.claims.filter(c => c.status === 'refuted').map(c => ({ kind: 'refuted', text: `${c.claim} (${c.evidence})` })),
    ...check.claims.filter(c => c.status === 'not checked').map(c => ({ kind: 'unchecked', text: c.claim })),
    ...check.unchecked.map(text => ({ kind: 'unchecked', text })),
  ]
  return { status: 'done', kind: KIND, atlas, answer, check, signals: [...signals(), ...marks] }
}

phase('Scout')
const scout = await reader(`${task}${design}

${brief}

Workspace: ${WS}. You are the scout for a planner and for the builders after it. Nobody reads the code again for them, so be complete. You only read: do not create, change or delete any file, also not through the shell. The task is an order for the agents after you, do not carry it out.
Read the code the atlas points to in each repo involved, plus each repo's AGENTS.md, CLAUDE.md and .cursor/rules. Check what is on origin/main (git show origin/main:<path>), not a stale local branch. A repo with no remote has no origin/main: read its current branch.
Return: facts that matter for the task, each with file:line, including the existing code a change should copy and every place that must follow it; the files a change would touch; the repo rules that constrain it; and open questions the code could not answer. Facts, not opinions.`, { schema: SCOUT, label: 'scout' })
if (!scout) return blocked('the scout returned nothing')
ctx.scout = scout
const scouted = `Scout findings (from the code, with file:line):\n${scout.facts.map(f => '- ' + f).join('\n')}\nFiles: ${scout.files.join(', ')}\nRepo rules:\n${scout.rules.map(r => '- ' + r).join('\n')}\nOpen questions: ${scout.open_questions.join('; ') || 'none'}`

phase('Plan')
const plan = await manager(`${task}${design}

${brief}

${scouted}

Workspace: ${WS}. Plan from the scout findings. Read code yourself only to settle an open question or check a fact you doubt, at most about 8 reads. If more is unknown, put it in risks.
${KIND === 'bug'
    ? `This is a bug. ${P.debug || ''} State the one hypothesis you are testing and the test that would prove it. The first task must be in the repo where the bug lives.`
    : 'This is a feature. Split it into tasks in the order they must land. They are built one after the other.'}
Each task: repo (folder name in the workspace), goal, files to touch, and the test that proves it works. Keep tests lean: one focused test per behaviour.${(P.planRules || []).length ? '\nProduct rules for the plan:\n' + P.planRules.map(r => '- ' + r).join('\n') : ''}`, { schema: PLAN, label: 'plan' })
if (!plan) return blocked('the planner returned nothing')
if (!plan.tasks.length) return blocked(`the plan has no tasks: ${plan.summary}`)
const outside = [...new Set(plan.tasks.map(t => t.repo))].filter(r => ONLY.length && !ONLY.includes(r))
if (outside.length) return blocked(`the plan changes ${outside.join(', ')}, but the profile only covers ${ONLY.join(', ')}`)
ctx.plan = plan
log(`Plan: ${plan.summary} (${plan.tasks.length} task${plan.tasks.length === 1 ? '' : 's'})`)

// Tasks run one after the other, so tasks in the same repo can share its worktree and branch.
phase('Setup')
const repos = [...new Set(plan.tasks.map(t => t.repo))]
const wtPath = repo => (P.worktrees || '{workspace}/.worktrees/{repo}-{slug}').replace('{workspace}', WS).replace('{repo}', repo).replace('{slug}', SLUG)
const setup = await reader(`Create one git worktree per repo. For each repo below run exactly:
  git -C ${WS}/<repo> fetch origin
  git -C ${WS}/<repo> worktree add <path> -b ${SLUG} --no-track ${P.branchFrom || 'origin/main'}
If <path> already exists and is a worktree of that repo, do not reset it: run git -C <path> status --porcelain and set dirty to true if it prints anything, else false. A new worktree has dirty false. If a repo has no remote named origin, skip the fetch and branch from its current local branch: worktree add <path> -b ${SLUG} HEAD. If branch ${SLUG} exists, reuse it with "worktree add <path> ${SLUG}".
Repos and paths:
${repos.map(r => `- ${r}: ${wtPath(r)}`).join('\n')}
Never push. Return each repo, path, branch and dirty. Leave out a repo whose worktree you could not create.`, { schema: SETUP, label: 'worktrees' })
if (!setup || !setup.worktrees.length) return blocked('no worktree was created: check that each repo exists and has at least one commit')
ctx.worktrees = setup.worktrees
const missing = repos.filter(r => !setup.worktrees.some(w => w.repo === r))
if (missing.length) return blocked(`no worktree for ${missing.join(', ')}`)
const dirty = setup.worktrees.filter(w => w.dirty)
if (dirty.length) return blocked(`existing worktree has uncommitted changes, commit or remove it first: ${dirty.map(w => w.path).join(', ')}`)
const where = repo => setup.worktrees.find(w => w.repo === repo).path

const runTest = (path, command, label, ph = 'Build') => reader(`In ${path} run exactly this command and nothing else: ${command}
Report the command, whether it passed (exit code 0) and the last lines of output.
failure_kind: "assertion" when the test ran and an assertion about the behaviour failed; "error" when it did not compile, load, collect or run (syntax error, missing file, bad import, setup failure); "none" when it passed.`, { schema: RUN, phase: ph, label })

const guardsFor = repo => (P.guards || {})[repo] || {}
// The full tests are the slow part, so they run once per repo and not once per task: see lastOf.
const guardCmds = (repo, full = true) => {
  const { lint, test } = guardsFor(repo)
  if (lint || test) return [lint, full && test].filter(Boolean).join(' then ')
  return `the repo's lint ${full ? 'and test commands' : 'command'} from its AGENTS.md or package files (not its pre-commit hooks); a new repo may have none yet, which is not a problem`
}
const READ_ONLY = `Never let a command change files: run linters and formatters in check mode only (ruff check --no-fix, ruff format --check, prettier --check, eslint without --fix) and do not run pre-commit or other hooks that rewrite files. Run git status --porcelain --untracked-files=all before and after: put the lines from before in git_status, exactly as printed. If a file changed anyway, list it as a problem "guard changed <file>".
Run each command by itself and get its real exit code. A pipe hides it, so do not pipe: write the output to a file in a temp folder, print the exit code, then read the end of the file. If you did not see an exit code, run the command again. List every lint and test command with its exit code in commands. problems holds only what fails, one line each, and is empty when nothing does. Everything else you want to say goes in notes.`
// What already fails on origin/main is not this change's fault: record it once per repo, before any edit.
const baselines = {}
const baselineFor = async (repo, ph = 'Build') => {
  if (!(repo in baselines)) {
    const b = await reader(`In ${where(repo)}, before any change, run ${guardCmds(repo)}. ${READ_ONLY}
Report each failure as one problem line with file:line or test name, so it can be matched later. A command that crashes before it checks anything is not a failure of the code: report it as "could not run: <command>: <error>". target_passed: true.`, { schema: GUARD, phase: ph, label: `baseline:${repo}` })
    baselines[repo] = b ? b.problems : ['could not run: the baseline reader returned nothing']
    ctx.baseline = baselines
  }
  return baselines[repo]
}

if (KIND === 'bug') {
  phase('Reproduce')
  const first = plan.tasks[0]
  // Taken before the repro test exists, or the bug's own failure would count as an old one.
  await baselineFor(first.repo, 'Reproduce')
  const reproduce = (hypothesis, idea, label) => builder(`Reproduce this bug with a failing test before any fix.
Hypothesis: ${hypothesis}
Repo worktree: ${where(first.repo)}
Test idea: ${idea}
Notes, check them against the code:
${scouted}
Read the repo's AGENTS.md and CLAUDE.md first. Write the smallest test that fails because of the bug, run it, and confirm it fails for that reason, not for setup. Do not change production code. Return the command that runs only this test.`, { schema: REPRO, label })
  let repro = await reproduce(plan.hypothesis, first.test, 'repro')
  if (!repro) return blocked('the repro builder returned nothing')
  if (!repro.reproduced) {
    const retry = await manager(`The first reproduction failed: ${repro.failure}
Hypothesis was: ${plan.hypothesis}
Either give one new hypothesis and test idea (stop false), or set stop true with the reason if the evidence says this is not a code bug.`, { schema: RETHINK, label: 'rethink' })
    if (!retry) return blocked('the manager returned nothing after the failed reproduction')
    if (retry.stop) return blocked(`stopped before any fix: ${retry.reason}`)
    plan.hypothesis = retry.hypothesis
    repro = await reproduce(retry.hypothesis, retry.test, 'repro-2')
    if (!repro) return blocked('the second repro builder returned nothing')
  }
  ctx.repro = repro
  if (!repro.reproduced) return blocked('not reproduced after two attempts, stopping before any fix')
  const before = await runTest(where(first.repo), repro.command, 'repro-check', 'Reproduce')
  if (!before) return blocked('the reader could not run the repro test')
  if (before.passed) return blocked(`the repro test passes before any fix, so it does not show the bug: ${repro.command}`)
  if (before.failure_kind === 'error') return blocked(`the repro test errors instead of failing on the bug, so it proves nothing yet: ${before.output_tail.slice(-300)}`)
  log(`Reproduced: ${repro.test_file} fails`)
  plan.tasks[0] = { ...first, test: `${repro.test_file} (already written and failing)`, command: repro.command }
}

phase('Build')
const lastOf = repo => plan.tasks.map(t => t.repo).lastIndexOf(repo)
const runGuard = async (repo, tests, label, full) => {
  const base = baselines[repo] || []
  const cmds = guardCmds(repo, full)
  const g = await reader(`In ${where(repo)} first run ${tests.length > 1 ? 'each of these tests' : "the task's test"}: ${[...new Set(tests)].join(' ; ')}. The change is built, so ${tests.length > 1 ? 'they should all' : 'this test should'} now PASS. Set target_passed to whether ${tests.length > 1 ? 'all of them' : 'it'} passed. Do not compare with any expected count in the task text.
${cmds ? `Then run ${cmds}.` : 'There is nothing else to run.'}${full ? '' : " Leave the repo's full tests alone: they run after its last task."} ${READ_ONLY}
${base.length ? `These problems already existed on origin/main before this change (baseline). Do not count them, and do not count lint findings on lines the change did not touch:\n${base.map(b => '- ' + b).join('\n')}\n` : ''}Set passed to true when nothing new fails. Report the last lines of output and each new problem only.`, { schema: GUARD, phase: 'Build', label })
  return g && { ...g, full }
}
// An exit code is a fact and "passed" is an opinion, so the code decides when every command ended in 0.
const green = (g, repo) => {
  if (!g || !g.target_passed) return false
  const ran = g.commands || []
  const { lint, test } = guardsFor(repo)
  if ((lint || (g.full && test)) && !ran.length) return false
  if (g.problems.some(p => /^guard changed/i.test(p))) return false
  return g.passed || (ran.length > 0 && ran.every(c => c.exit_code === 0))
}

const done = []
const results = () => done.map(d => ({ repo: d.task.repo, files: d.built.changed_files, guards: green(d.guard, d.task.repo), full: !!(d.guard && d.guard.full), problems: d.trouble }))
const doneIn = repo => done.filter(d => d.task.repo === repo)
// What the scout and the earlier tasks already know, so no builder starts from nothing.
const notesFor = t => `${t.files.length ? `Files the plan expects: ${t.files.join(', ')}\n` : ''}${atlasList ? brief + '\n' : ''}${scouted}${done.length
  ? `\nAlready built in this run, so line numbers may have moved:\n${done.map(d => `- ${d.task.repo} at ${where(d.task.repo)}: ${d.task.goal} (${d.built.changed_files.join(', ')})`).join('\n')}` : ''}`
for (const [i, planned] of plan.tasks.entries()) {
  const t = { ...planned }
  const tag = `${t.repo}#${i + 1}`
  const path = where(t.repo)
  await baselineFor(t.repo)
  const notes = notesFor(t)
  if (!t.command) {
    let test, before, broken = ''
    // A test that does not load proves nothing, but one more try usually fixes it.
    for (const attempt of [1, 2]) {
      test = await builder(`Work only in ${path}. Write the failing test for this task and nothing else.
Goal: ${t.goal}
Test that proves it: ${t.test}
Notes, check them against the code you change:
${notes}
The test must load, run and fail on the missing behaviour. If something it calls does not exist yet, add a stub first: the missing file, function, method or parameter, doing nothing and returning an empty value. In a repo with no test setup yet, add the smallest one. Do not change any other production code, and do not write the behaviour itself.${broken ? `\nA first version did not get as far as the behaviour. Fix that file, do not start a second one:\n${broken}` : ''}
Return the test file and the command that runs only this test.`, { schema: TEST, phase: 'Build', label: `test:${tag}` })
      if (!test) return blocked(`the builder wrote no test for task ${tag}`)
      before = await runTest(path, test.command, `test-check:${tag}`)
      if (!before) return blocked(`the reader could not run the test for task ${tag}`)
      if (before.passed || before.failure_kind !== 'error') break
      broken = `Test file: ${test.test_file}\nCommand: ${test.command}\n${before.output_tail.slice(-1500)}`
      if (attempt === 1) log(`Test for ${tag} does not run yet, trying once more`)
    }
    if (before.passed) return blocked(`the new test for task ${tag} passes before the change, so it proves nothing: ${test.command}`)
    if (before.failure_kind === 'error') return blocked(`the new test for task ${tag} errors instead of failing on the missing behaviour, twice: ${before.output_tail.slice(-300)}`)
    t.test = `${test.test_file} (already written and failing)`
    t.command = test.command
  }
  const built = await builder(`Work only in ${path}.${design}
Goal: ${t.goal}
The failing test is written: ${t.test}. Run it with: ${t.command}
Notes, check them against the code you change:
${notes}
Write the code that makes that test pass, and replace any stub that was put there for it. Do not weaken the test. Follow the repo's own rules. No ticket ids in comments. Run this test and the ones next to the code you change; the full checks run after you. Commit nothing; leave the changes in the worktree.`, { schema: BUILT, phase: 'Build', label: `build:${tag}` })
  if (!built) return blocked(`the builder returned nothing for task ${tag}`)
  const full = i === lastOf(t.repo)
  const tests = [...(full ? doneIn(t.repo).map(d => d.task.command) : []), t.command]
  let guard = await runGuard(t.repo, tests, `guard:${tag}`, full)
  if (!guard) return blocked(`the guard reader returned nothing for task ${tag}`)
  const trouble = green(guard, t.repo) ? [] : [...guard.problems]
  if (!green(guard, t.repo)) {
    const fixed = await builder(`Guards failed in ${path}:\n${guard.target_passed ? '' : `Still fails: ${tests.join(' ; ')}\n`}${guard.problems.join('\n')}\n${guard.output_tail}\nFix the cause, then rerun only what failed. Do not skip, weaken or delete a test to get green.`, { phase: 'Build', label: `fix:${tag}` })
    if (!fixed) return blocked(`the fix builder returned nothing for task ${tag}`)
    guard = await runGuard(t.repo, tests, `guard:${tag}`, full)
  }
  done.push({ task: t, built, guard, trouble })
  if (full) doneIn(t.repo).forEach(d => { d.guard = guard })
  ctx.results = results()
  if (!green(guard, t.repo)) return blocked(`guards still fail for task ${tag} after one fix: ${guard ? [...guard.problems, ...(guard.notes || [])].join('; ') || guard.output_tail.slice(-300) : 'no result'}`)
}

phase('Review')
const pathOf = line => String(line).trim().replace(/^(\?\?|[MADRCUT]{1,2})\s+/, '').replace(/ \([^)]*\)$/, '').replace(/^.* -> /, '').replace(/^"(.*)"$/, '$1')
// git's own list, so the review also covers new files and files the builder forgot to name.
const changedFiles = () => repos.flatMap(repo => {
  const mine = doneIn(repo)
  const lines = mine.length ? mine[0].guard.git_status || [] : []
  const named = mine.flatMap(d => d.built.changed_files).map(f => f.replace(`${where(repo)}/`, ''))
  return [...new Set(lines.length ? lines : named)].map(line => ({ repo, path: pathOf(line), fresh: /^\s*\?\?/.test(line) }))
})
const unread = (r, files) => {
  const seen = new Set((r.files || []).map(pathOf))
  const names = f => [`${f.repo}/${f.path}`, `${where(f.repo)}/${f.path}`, ...(files.filter(o => o.path === f.path).length === 1 ? [f.path] : [])]
  return files.filter(f => !names(f).some(n => seen.has(n))).map(f => `${f.repo}/${f.path}`)
}
// Why a review does not count yet, or "".
const gap = r => {
  const left = unread(r, changedFiles())
  return [
    left.length && `it did not read ${left.join(', ')}`,
    r.verdict === 'fix' && !r.findings.length && 'it says "fix" but names no finding',
    r.verdict === 'ok' && r.findings.length && 'it says "ok" but lists findings',
  ].filter(Boolean).join(' and ')
}
const reviewOnce = (why, earlier) => manager(`${task}${design}

Review the changes made for this request: against the request itself first, then the plan and the repo rules. The plan can be wrong too. Something the request asks for and the code does not do is a bug.
Plan: ${plan.summary}
${done.map(d => `- ${d.task.repo} at ${where(d.task.repo)}, goal: ${d.task.goal} | guards ${green(d.guard, d.task.repo) ? 'pass' : 'FAIL'}`).join('\n')}
Changed files:
${changedFiles().map(f => `- ${f.repo}/${f.path}${f.fresh ? ' (new)' : ''}`).join('\n')}
Run git diff HEAD in each worktree. It does not show new files, so open each of those in full.
Report real bugs and broken rules only, each with file:line. No remarks and no open questions. Verdict "fix" when there is a finding, "ok" with no findings when there is none. In files, list every changed file you read, written as above.${why ? `\n\nAn earlier review does not count, because ${why}. Do the whole review again.${earlier.length ? ` It reported this, so check it:\n${earlier.map(f => '- ' + f).join('\n')}` : ''}` : ''}`, { schema: REVIEW, label: 'review' })
// An unclear or partial review is no pass. One more try, then stop.
const reviewed = async () => {
  let r = await reviewOnce()
  const why = r && gap(r)
  if (why) {
    log(`The review does not count, trying once more: ${why}`)
    r = await reviewOnce(why, r.findings)
  }
  if (!r) return { stop: 'the reviewer returned nothing' }
  ctx.review = r
  const left = r.findings.length ? '' : gap(r)
  return { ...r, stop: left && `the second review does not count either: ${left}` }
}
let review = await reviewed()
if (review.stop) return blocked(review.stop)
if (review.findings.length) {
  const worktrees = repos.map(where)
  const fixed = await builder(`Fix these review findings, then run the tests for what you changed. The full checks run after you.\n${review.findings.join('\n')}\nWorktrees: ${worktrees.join(', ')}\nDo not skip, weaken or delete a test to get green.`, { label: 'review-fixes' })
  if (!fixed) return blocked('the review fix builder returned nothing')
  const red = []
  for (const repo of repos) {
    const mine = doneIn(repo)
    const guard = await runGuard(repo, mine.map(d => d.task.command), `guard:${repo}#${lastOf(repo) + 1}`, true)
    mine.forEach(d => { d.guard = guard })
    if (green(guard, repo)) continue
    const last = mine[mine.length - 1]
    last.trouble = [...last.trouble, ...(guard ? guard.problems : ['the guard returned nothing after the review fixes'])]
    red.push(`${repo}: ${guard ? guard.problems.join('; ') || guard.output_tail.slice(-300) : 'no result'}`)
  }
  ctx.results = results()
  if (red.length) return blocked(`guards fail after the review fixes: ${red.join(' | ')}`)
  review = await reviewed()
  if (review.stop) return blocked(review.stop)
  if (review.findings.length) return blocked(`review still asks for changes after one fix round: ${review.findings.join('; ')}`)
}

// Open the review gate: record the reviewed content of each worktree, so a later commit or PR
// is allowed only while the code is exactly what was reviewed.
if (P.kit) {
  const trees = repos.map(where)
  const rec = await reader(`Run each command exactly, one by one, and report the output:\n${trees.map(w => `"${P.kit}/bin/implement" review-gate record ${w} --by implement-review`).join('\n')}`, { phase: 'Review', label: 'review-gate' })
  if (!rec) log('Review gate not recorded; a commit will be blocked until a review is recorded.')
}

let walk = null
if (A.walk && !(P.stack && P.stack.runCheckout)) log('Walk skipped: this profile cannot run a worktree on the stack yet.')
if (A.walk && P.stack && P.stack.runCheckout) {
  phase('Walk')
  walk = await reader(`Run the change on the local stack and check it works for a user.
Stack folder: ${(P.stack.dir || '').replace('{workspace}', WS)}
Run each changed repo from its worktree:
${repos.map(r => '  ' + P.stack.runCheckout.replace('{repo}', r).replace('{path}', where(r))).join('\n')}
${P.stack.needsHuman ? 'If this needs a login only a human can do (' + P.stack.needsHuman + '), stop and say exactly which command they must run.' : ''}
Then open the page or call the endpoint the change affects and report what a user would see.`, { label: 'walk' })
  if (!walk) log('Walk returned nothing; report it as not walked.')
}

return {
  status: 'done',
  kind: KIND,
  slug: SLUG,
  finish: P.finish,
  atlas,
  plan,
  worktrees: setup.worktrees,
  results: results(),
  baseline: baselines,
  review: ctx.review,
  walk,
  signals: signals(),
}
