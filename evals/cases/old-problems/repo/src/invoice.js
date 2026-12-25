import { formatPrice } from './price.js'

export const invoiceLines = lines => [
  ...lines.map(line => `${line.name}: ${formatPrice(line.cents)}`),
  `Total: ${formatPrice(lines.reduce((sum, line) => sum + line.cents, 0))}`,
]
