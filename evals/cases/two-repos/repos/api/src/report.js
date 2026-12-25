import { orderView } from './order.js'

export function reportCsv(orders) {
  const rows = orders.map(orderView).map(o => [o.id, o.goodsCents, -o.voucherCents, o.totalCents])
  return [['id', 'goods', 'voucher', 'total'], ...rows].map(row => row.join(',')).join('\n')
}
