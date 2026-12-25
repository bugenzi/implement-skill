import { formatPrice } from './price.js'

export const paymentMail = (name, cents) => `Hello ${name}, we received ${formatPrice(cents)}. Thank you.`
