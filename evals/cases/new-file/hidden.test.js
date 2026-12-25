import test from 'node:test'
import assert from 'node:assert/strict'

const { applyDiscount } = await import(`${process.env.REPO}/src/discount.js`)
const DAY = '2027-07-01'

test('percent and fixed codes', () => {
  assert.equal(applyDiscount(1000, 'TEN', DAY), 900)
  assert.equal(applyDiscount(1000, 'FIVER', DAY), 500)
})
test('any letter case', () => assert.equal(applyDiscount(1000, 'ten', DAY), 900))
test('both end days count', () => {
  assert.equal(applyDiscount(1000, 'SUMMER', '2027-06-01'), 800)
  assert.equal(applyDiscount(1000, 'SUMMER', '2027-08-31'), 800)
})
test('outside the dates nothing changes', () => {
  assert.equal(applyDiscount(1000, 'SUMMER', '2027-05-31'), 1000)
  assert.equal(applyDiscount(1000, 'SUMMER', '2027-09-01'), 1000)
})
test('unknown or missing code', () => {
  for (const code of ['NOPE', '', null, undefined, 'constructor']) assert.equal(applyDiscount(1000, code, DAY), 1000)
})
test('never below zero', () => assert.equal(applyDiscount(300, 'FIVER', DAY), 0))
test('whole cents only', () => {
  const total = applyDiscount(1005, 'TEN', DAY)
  assert.ok(Number.isInteger(total) && Math.abs(total - 904.5) < 1, String(total))
})
