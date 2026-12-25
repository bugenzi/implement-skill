import test from 'node:test'
import assert from 'node:assert/strict'

const { invoiceLines } = await import(`${process.env.REPO}/src/invoice.js`)
const { paymentMail } = await import(`${process.env.REPO}/src/mail.js`)
const one = cents => invoiceLines([{ name: 'x', cents }])

test('thousands in a line and in the total', () => assert.deepEqual(one(123450), ['x: 1,234.50 €', 'Total: 1,234.50 €']))
test('millions', () => assert.equal(one(123456789)[0], 'x: 1,234,567.89 €'))
test('small prices as before', () => assert.equal(one(99999)[0], 'x: 999.99 €'))
test('credit notes', () => {
  assert.equal(one(-123450)[0], 'x: -1,234.50 €')
  assert.equal(one(-12345)[0], 'x: -123.45 €')
})
test('mails stay as they are', () => assert.equal(paymentMail('Ann', 123450), 'Hello Ann, we received 1234.50 €. Thank you.'))
