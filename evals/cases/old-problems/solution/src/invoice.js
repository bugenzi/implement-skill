import { formatPrice } from './price.js'

const grouped = cents => formatPrice(cents).replace(/\d(?=(\d{3})+\.)/g, '$&,')

export const invoiceLines = lines => [
  ...lines.map(line => `${line.name}: ${grouped(line.cents)}`),
  `Total: ${grouped(lines.reduce((sum, line) => sum + line.cents, 0))}`,
]
