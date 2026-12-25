// Runs the implement workflow with stubbed agents so tests can check its control flow.
//   node tests/workflow-harness.js <implement.js> <scenario>
// Prints {status, reason, calls} as JSON, or {error} when the workflow throws.
const fs = require('fs')

const src = fs.readFileSync(process.argv[2], 'utf8').replace(/^export const meta/m, 'const meta')
const AsyncFunction = (async () => {}).constructor
const run = new AsyncFunction('args', 'agent', 'pipeline', 'parallel', 'phase', 'log', src)

const twoTasks = [
  { repo: 'r1', goal: 'g1', files: [], test: 't1' },
  { repo: 'r2', goal: 'g2', files: [], test: 't2' },
]
const defaults = {
  atlas: { pages: [], facts: [], repos: [], gaps: [] },
  plan: { summary: 's', hypothesis: 'h', tasks: twoTasks, risks: [] },
  worktrees: { worktrees: [
    { repo: 'r1', path: '/w/r1', branch: 'b', dirty: false },
    { repo: 'r2', path: '/w/r2', branch: 'b', dirty: false },
  ] },
  test: { test_file: 'f', command: 'c' },
  baseline: { repo: 'r', target_passed: true, passed: false, output_tail: '', problems: ['old lint at x.py:3'] },
  scout: { facts: ['f at a.js:1'], files: ['a.js'], rules: ['no semicolons'], open_questions: [] },
  'test-check': { command: 'c', passed: false, failure_kind: 'assertion', output_tail: '' },
  build: { repo: 'r', changed_files: ['x'], tests: '', notes: '' },
  guard: { repo: 'r', target_passed: true, passed: true, output_tail: '', problems: [], git_status: [' M x'] },
  fix: 'fixed',
  review: { verdict: 'ok', findings: [], files: ['r1/x', 'r2/x'] },
  'review-fixes': 'fixed',
  repro: { reproduced: false, test_file: '', command: '', failure: 'no' },
  rethink: { stop: true, reason: 'not a code bug', hypothesis: '', test: '' },
  answer: 'get() strips the error at a.js:1. post() does the same.',
  check: { claims: [
    { claim: 'get() strips the error', status: 'ran', evidence: 'npx jest x: 1 passed' },
    { claim: 'post() does the same', status: 'refuted', evidence: 'a.js:40 rethrows the original error' },
  ], unchecked: ['put() was not read'] },
}

const fourTasks = { ...defaults.plan, tasks: ['g1', 'g2', 'g3', 'g4'].map(goal => ({ repo: 'r1', goal, files: ['plan.js'], test: 't' })) }
const fourRepo = { models: {}, guards: { r1: { lint: 'LINT', test: 'TESTS' } } }
defaults.guard.commands = [{ command: 'x', exit_code: 0 }]
const ok4 = { ...defaults.review, files: ['x'] }
const kit = { models: {}, kit: '/kit' }
const newFile = { ...defaults.guard, git_status: [' M x', '?? src/new.js'] }

const scenarios = {
  'bad-slug': { args: { kind: 'feature', slug: 'Bad Slug' } },
  'string-profile-no-models': { args: { kind: 'feature', profile: '{"name":"x"}' } },
  'manager-stops': { args: { kind: 'bug' } },
  'atlas-null': { args: { kind: 'feature' }, over: { atlas: null } },
  'dirty-worktree': { args: { kind: 'feature' }, over: { worktrees: { worktrees: [
    { repo: 'r1', path: '/w/r1', branch: 'b', dirty: true },
    { repo: 'r2', path: '/w/r2', branch: 'b', dirty: false },
  ] } } },
  'all-pass': { args: { kind: 'feature' } },
  'guard-fails': { args: { kind: 'feature' }, over: { guard: { repo: 'r', target_passed: true, passed: false, output_tail: '', problems: ['lint'] } } },
  'test-errors': { args: { kind: 'feature' }, over: { 'test-check': { command: 'c', passed: false, failure_kind: 'error', output_tail: 'SyntaxError' } } },
  'test-errors-once': { args: { kind: 'feature' }, over: { test: { test_file: 'first.test.js', command: 'run first' }, 'test-check': [{ command: 'c', passed: false, failure_kind: 'error', output_tail: 'Cannot find module' }, defaults['test-check']] } },
  'baseline-null': { args: { kind: 'feature' }, over: { baseline: null } },
  'review-fix-breaks': { args: { kind: 'feature' }, over: { review: { ...defaults.review, verdict: 'fix', findings: ['bug at a.js:1'] },
    guard: [defaults.guard, defaults.guard, { repo: 'r', target_passed: true, passed: false, output_tail: '', problems: ['new lint at b.js:2'] }] } },
  'guard-unsure': { args: { kind: 'feature' }, over: { guard: { repo: 'r', target_passed: true, passed: false, commands: [{ command: 'lint', exit_code: 0 }], output_tail: '', problems: [], notes: ['not verified'] } } },
  'guard-not-run': { args: { kind: 'feature', profile: { models: {}, guards: { r1: { lint: 'l' }, r2: { lint: 'l' } } } }, over: { guard: { repo: 'r', target_passed: true, passed: true, commands: [], output_tail: '', problems: [], notes: [] } } },
  'guard-rewrote': { args: { kind: 'feature' }, over: { guard: { repo: 'r', target_passed: true, passed: false, commands: [{ command: 'lint', exit_code: 0 }], output_tail: '', problems: ['guard changed a.js'], notes: [] } } },
  'guard-fixed': { args: { kind: 'feature' }, over: { guard: [
    { repo: 'r', target_passed: true, passed: false, commands: [{ command: 'lint', exit_code: 1 }], output_tail: '', problems: ['run npm ci first'], notes: [] },
    { repo: 'r', target_passed: true, passed: true, commands: [{ command: 'lint', exit_code: 0 }], output_tail: '', problems: [], notes: ['all good'] },
  ] } },
  'bug': { args: { kind: 'bug' }, over: { repro: { reproduced: true, test_file: 'f', command: 'c', failure: 'x' }, 'repro-check': defaults['test-check'] } },
  'broken-lint': { args: { kind: 'feature' }, over: { baseline: { repo: 'r', target_passed: true, passed: false, output_tail: '', problems: ['could not run: npm run lint: SyntaxError'] } } },
  'with-lessons': { args: { kind: 'feature', lessons: '- [L1, guard, seen 2x] run npm ci first' } },
  'chat-checked': { args: { kind: 'chat' } },
  'chat-check-null': { args: { kind: 'chat' }, over: { check: null } },
  'outside-repo': { args: { kind: 'feature', profile: { models: {}, repos: ['r1'] } } },
  'all-repos-named': { args: { kind: 'feature', profile: { models: {}, repos: ['r1', 'r2'] } } },
  'no-atlas': { args: { kind: 'feature', profile: { models: {} } } },
  'review-fails': { args: { kind: 'feature' }, over: { review: { ...defaults.review, verdict: 'fix', findings: ['bug at a.js:1'] } } },
  'four-in-one-repo': { args: { kind: 'feature', profile: fourRepo }, over: { plan: fourTasks, review: [{ ...ok4, verdict: 'fix', findings: ['bug at a.js:1'] }, ok4] } },
  'full-tests-fail': { args: { kind: 'feature', profile: fourRepo }, over: { plan: fourTasks, guard: [defaults.guard, defaults.guard, defaults.guard, { ...defaults.guard, passed: false, commands: [{ command: 'TESTS', exit_code: 1 }], problems: ['old test broke'] }] } },
  'only-tests': { args: { kind: 'feature', profile: { models: {}, guards: { r1: { test: 'TESTS' } } } }, over: { plan: fourTasks, review: ok4,
    guard: [defaults.guard, defaults.guard, defaults.guard, { ...defaults.guard, commands: [{ command: 'TESTS', exit_code: 0 }] }] } },
  'new-file-missed': { args: { kind: 'feature', profile: kit }, over: { guard: newFile, review: defaults.review } },
  'new-file-read-later': { args: { kind: 'feature', profile: kit }, over: { guard: newFile, review: [defaults.review, { ...defaults.review, files: ['r1/x', '/w/r2/x', 'r1/src/new.js (new)', '?? r2/src/new.js'] }] } },
  'fix-without-finding': { args: { kind: 'feature', profile: kit }, over: { review: { ...defaults.review, verdict: 'fix' } } },
  'fix-without-finding-once': { args: { kind: 'feature', profile: kit }, over: { review: [{ ...defaults.review, verdict: 'fix' }, defaults.review] } },
  'ok-with-findings': { args: { kind: 'feature', profile: kit }, over: { review: [{ ...defaults.review, findings: ['bug at a.js:1'] }, { ...defaults.review, findings: ['bug at a.js:1'] }, defaults.review] } },
}

const sc = scenarios[process.argv[3]]
if (!sc) throw new Error('unknown scenario ' + process.argv[3])
const responses = structuredClone({ ...defaults, ...(sc.over || {}) })
const calls = []
const prompts = {}
const sent = []
const busy = new Set()
const together = new Set()
const agent = async (prompt, o = {}) => {
  const label = o.label || ''
  for (const other of busy) together.add(`${other} + ${label}`)
  busy.add(label)
  await new Promise(setImmediate)
  busy.delete(label)
  calls.push(label)
  prompts[label] = prompt
  sent.push([label, prompt])
  const answer = responses[label.split(':')[0]]
  return Array.isArray(answer) ? (answer.length > 1 ? answer.shift() : answer[0]) : answer
}
const args = {
  task: 'sell umbrellas',
  design: 'agreed: blue ones',
  slug: 'demo-task',
  atlasDir: '/atlas',
  profile: { models: {}, atlases: [{ name: 'a', answers: 'x', start: 'README.md' }] },
  ...sc.args,
}
const pipeline = async () => { throw new Error('pipeline not stubbed') }
const parallel = async thunks => Promise.all(thunks.map(t => t().catch(() => null)))

run(args, agent, pipeline, parallel, () => {}, () => {})
  .then(r => console.log(JSON.stringify({ status: r && r.status, reason: r && r.reason, calls, signals: r && r.signals, check: r && r.check,
    checkSeesAnswer: !!(prompts.check && prompts.check.includes('post() does the same')),
    baselineInGuard: Object.keys(prompts).some(l => l.startsWith('guard:') && prompts[l].includes('old lint at x.py:3')),
    retrySeesError: Object.keys(prompts).some(l => l.startsWith('test:') && prompts[l].includes('Cannot find module') && prompts[l].includes('first.test.js') && prompts[l].includes('run first')),
    results: r && r.results,
    together: [...together],
    reviewSees: ['sell umbrellas', 'agreed: blue ones', 'g1', 'g2'].filter(x => (prompts.review || '').includes(x)),
    asksForStub: Object.keys(prompts).filter(l => l.startsWith('test:')).every(l => /stub/.test(prompts[l])),
    scoutOnlyReads: /do not create, change or delete any file/.test(prompts.scout || ''),
    fullRuns: sent.filter(([l, p]) => /^(baseline|guard):/.test(l) && p.includes('run LINT then TESTS')).map(([l]) => l),
    lintRuns: sent.filter(([l, p]) => /^guard:/.test(l) && p.includes('run LINT.') && p.includes('full tests alone')).map(([l]) => l),
    withoutNotes: sent.filter(([l, p]) => /^(repro|test|build)(:|$)/.test(l) && !(p.includes('f at a.js:1') && p.includes('no semicolons'))).map(([l]) => l),
    knowsEarlierTasks: /Already built[^]*r1 at \/w\/r1: g1 \(x\)/.test(prompts['test:r2#2'] || ''),
    reviews: sent.filter(([l]) => l === 'review').map(([, p]) => p),
    baseline: r && r.baseline,
    scopeInPlan: /may use: r1, r2/.test(prompts.plan || ''),
    noOrigin: ['scout', 'worktrees'].every(l => /no remote/.test(prompts[l] || '')),
    lessonsIn: Object.keys(prompts).filter(l => prompts[l].includes('run npm ci first')) })))
  .catch(e => console.log(JSON.stringify({ error: e.message, calls })))
