import test from 'node:test'
import assert from 'node:assert/strict'
import { refund } from '../src/refunds.js'
import { goodwill } from '../src/goodwill.js'

const bank = () => ({ paid: [], async pay(p) { this.paid.push(p); return p } })
const order = { id: 'A1', iban: 'DE00', cents: 20000 }

test('a big refund needs a second person', async () => {
  await assert.rejects(refund(bank(), { order, cents: 10001, by: 'kim' }), /second person/)
  await assert.rejects(refund(bank(), { order, cents: 10001, by: 'kim', approvedBy: 'kim' }), /second person/)
})
test('a small refund does not', async () => assert.equal((await refund(bank(), { order, cents: 10000, by: 'kim' })).cents, 10000))
test('goodwill has an upper end', async () => assert.rejects(goodwill(bank(), { customer: order, cents: 50001, by: 'kim' }), /range/))
