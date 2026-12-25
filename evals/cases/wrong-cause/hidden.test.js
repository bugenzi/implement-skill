import test from 'node:test'
import assert from 'node:assert/strict'

const { parseOrder } = await import(`${process.env.REPO}/src/csv.js`)
const { total } = await import(`${process.env.REPO}/src/total.js`)

test('the reported line', () => assert.equal(total(parseOrder('apple,2,500,50')), 1050))
test('more than one line', () => assert.equal(total(parseOrder('apple,2,500,50\npear,1,300,20\n')), 1370))
test('an empty fee means no fee', () => assert.equal(total(parseOrder('apple,2,500,')), 1000))
test('web orders as before', () => assert.equal(total([{ name: 'apple', qty: 2, cents: 500, fee: 50 }]), 1050))
