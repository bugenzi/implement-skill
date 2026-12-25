import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { orderView } from '../src/order.js'
import { reportCsv } from '../src/report.js'

const order = { id: 'A-1', lines: [{ name: 'lamp', qty: 2, cents: 2000 }], voucherCents: 500 }

test('an order looks like the contract', () => {
  assert.deepEqual(orderView(order), JSON.parse(readFileSync(new URL('../contract/order.json', import.meta.url), 'utf8')))
})
test('a voucher never pays more than the goods cost', () => assert.equal(orderView({ ...order, voucherCents: 9000 }).voucherCents, 4000))
test('the report has one row per order', () => assert.equal(reportCsv([order, order]).split('\n').length, 3))
