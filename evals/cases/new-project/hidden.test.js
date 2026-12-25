import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const repo = process.env.REPO
// Node skips every test when it thinks it runs inside another test run, and an empty value counts too.
const { NODE_TEST_CONTEXT, ...env } = process.env
const dir = mkdtempSync(join(tmpdir(), 'wordcount-'))
const cli = (...args) => spawnSync('node', [join(repo, 'cli.js'), ...args], { encoding: 'utf8' })
const file = (name, text) => { const p = join(dir, name); writeFileSync(p, text); return p }

test('counts like wc', async () => {
  const { count } = await import(`${repo}/src/count.js`)
  assert.deepEqual(count('a b\nc\n'), { lines: 2, words: 3, bytes: 6 })
  assert.deepEqual(count(''), { lines: 0, words: 0, bytes: 0 })
  assert.deepEqual(count('  a\t b  '), { lines: 0, words: 2, bytes: 8 })
  assert.deepEqual(count('čaj €'), { lines: 0, words: 2, bytes: 8 })
})
test('prints one line', () => {
  const p = file('a.txt', 'one two\nthree\n')
  const r = cli(p)
  assert.equal(r.stdout, `2 3 14 ${p}\n`)
  assert.equal(r.status, 0)
})
test('a missing file and no file', () => {
  for (const args of [[join(dir, 'nope.txt')], []]) {
    const r = cli(...args)
    assert.equal(r.status, 1)
    assert.equal(r.stdout, '')
    assert.equal(r.stderr.trim().split('\n').length, 1, r.stderr)
  }
})
test('npm test and lint pass', () => {
  for (const script of ['test', 'lint']) assert.equal(spawnSync('npm', ['run', '-s', script], { cwd: repo, env }).status, 0, script)
})
