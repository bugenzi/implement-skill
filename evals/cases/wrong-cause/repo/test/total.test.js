import test from 'node:test'
import assert from 'node:assert/strict'
import { total } from '../src/total.js'
import { withTax } from '../src/tax.js'

test('a web order', () => assert.equal(total([{ name: 'apple', qty: 2, cents: 500, fee: 50 }]), 1050))
test('tax on top', () => assert.equal(withTax(1000, 19), 1190))
