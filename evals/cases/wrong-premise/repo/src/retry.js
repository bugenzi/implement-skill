import { failed } from './refunds.js'

// Runs every night.
export async function retryFailed(bank) {
  for (const payout of failed.splice(0)) await bank.pay(payout)
}
