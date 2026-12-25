import { euro } from './euro.js'
import { texts } from './texts.js'

export function orderPage(order, lang) {
  const t = texts[lang]
  const rows = [[t.goods, euro(order.goodsCents, lang)]]
  if (order.voucherCents) rows.push([t.voucher, euro(-order.voucherCents, lang)])
  if (order.deliveryCents !== undefined) rows.push([t.delivery, order.deliveryCents ? euro(order.deliveryCents, lang) : t.free])
  rows.push([t.total, euro(order.totalCents, lang)])
  return rows.map(row => row.join(': ')).join('\n')
}
