const MOST = 50000

// A little extra for an unhappy customer. Not tied to an order.
export async function goodwill(bank, { customer, cents, by }) {
  if (cents <= 0 || cents > MOST) throw new Error('amount out of range')
  return bank.pay({ iban: customer.iban, cents, text: 'With our apologies', by })
}
