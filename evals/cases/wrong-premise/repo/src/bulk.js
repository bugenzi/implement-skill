import { refund } from './refunds.js'

// A whole delivery went wrong: pay every order back.
export async function refundAll(bank, orders, { by, approvedBy }) {
  const done = []
  for (const order of orders) done.push(await refund(bank, { order, cents: order.cents, by, approvedBy }))
  return done
}
