import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { orderPage } from '../src/orderPage.js'

const order = JSON.parse(readFileSync(new URL('./contract/order.json', import.meta.url), 'utf8'))

test('the agreed order on the page', () => {
  assert.equal(orderPage(order, 'de'), 'Waren: 40,00 €\nGutschein: -5,00 €\nLieferung: 4,90 €\nSumme: 39,90 €')
})
test('no line for a voucher that is not there', () => assert.doesNotMatch(orderPage({ ...order, voucherCents: 0 }, 'de'), /Gutschein/))
