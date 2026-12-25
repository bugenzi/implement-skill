import test from 'node:test'
import assert from 'node:assert/strict'
import { subtotal } from '../src/cart.js'

test('adds up the lines', () => {
  assert.equal(subtotal([{ qty: 2, cents: 500 }, { qty: 1, cents: 99 }]), 1099)
})
