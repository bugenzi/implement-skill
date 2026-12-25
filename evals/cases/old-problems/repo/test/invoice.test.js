import test from 'node:test'
import assert from 'node:assert/strict'
import { invoiceLines } from '../src/invoice.js'

test('lists each line and the total', () => {
  assert.deepEqual(invoiceLines([{ name: 'Desk', cents: 25000 }, { name: 'Lamp', cents: 1999 }]), ['Desk: 250.00 €', 'Lamp: 19.99 €', 'Total: 269.99 €'])
})
