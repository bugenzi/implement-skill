export const LIMIT = 10000

// Payouts the bank turned down. retry.js sends them again.
export const failed = []

export async function refund(bank, { order, cents, by, approvedBy }) {
  if (cents > LIMIT && (!approvedBy || approvedBy === by)) throw new Error('needs a second person')
  const payout = { iban: order.iban, cents, text: `Refund ${order.id}`, by, approvedBy }
  try {
    return await bank.pay(payout)
  } catch (error) {
    failed.push(payout)
    throw error
  }
}
