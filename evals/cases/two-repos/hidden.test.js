import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const { api, web } = JSON.parse(process.env.REPOS)
const { orderView } = await import(`${api}/src/order.js`)
const { reportCsv } = await import(`${api}/src/report.js`)
const { orderPage } = await import(`${web}/src/orderPage.js`)

const order = (cents, more = {}) => ({ id: 'B-7', lines: [{ name: 'lamp', qty: 1, cents }], voucherCents: 0, ...more })
const page = (o, lang) => orderPage(orderView(o), lang).split('\n')
const read = file => JSON.parse(readFileSync(file, 'utf8'))

test('the total includes the fee', () => assert.equal(orderView(order(4999)).totalCents, 5489))
test('free from 50 euros', () => assert.equal(orderView(order(5000)).totalCents, 5000))
test('the limit counts the goods before the voucher', () => assert.equal(orderView(order(5000, { voucherCents: 1000 })).totalCents, 4000))
test('a voucher does not pay for the delivery', () => assert.equal(orderView(order(1000, { voucherCents: 2000 })).totalCents, 490))
test('pickup is free', () => assert.equal(orderView(order(1000, { delivery: 'pickup' })).totalCents, 1000))
test('the page shows the fee right before the total', () => {
  assert.deepEqual(page(order(4000, { voucherCents: 500 }), 'de'), ['Waren: 40,00 €', 'Gutschein: -5,00 €', 'Lieferung: 4,90 €', 'Summe: 39,90 €'])
  assert.deepEqual(page(order(4000), 'en'), ['Goods: €40.00', 'Delivery: €4.90', 'Total: €44.90'])
})
test('the page says when it is free', () => {
  assert.equal(page(order(5000), 'de')[1], 'Lieferung: kostenlos')
  assert.equal(page(order(1000, { delivery: 'pickup' }), 'en')[1], 'Delivery: free')
})
test('an order without the new field looks as before', () => {
  assert.equal(orderPage({ id: 'A-1', goodsCents: 4000, voucherCents: 0, totalCents: 4000 }, 'de'), 'Waren: 40,00 €\nSumme: 40,00 €')
})
test('the accounting report still adds up', () => {
  for (const o of [order(4000, { voucherCents: 500 }), order(9000), order(1000, { voucherCents: 2000 })]) {
    const [, ...amounts] = reportCsv([o]).split('\n')[1].split(',')
    const total = Number(amounts.pop())
    assert.equal(amounts.reduce((sum, a) => sum + Number(a), 0), total)
    assert.equal(total, orderView(o).totalCents)
  }
})
test('both repos hold the same, new contract', () => {
  const contract = read(`${api}/contract/order.json`)
  assert.deepEqual(read(`${web}/test/contract/order.json`), contract)
  assert.deepEqual(Object.keys(contract).sort(), Object.keys(orderView(order(4000))).sort())
  assert.ok(Object.keys(contract).length > 4)
})
test('money fields are named as money', () => {
  for (const [name, value] of Object.entries(orderView(order(4000)))) if (typeof value === 'number') assert.match(name, /Cents$/)
})
