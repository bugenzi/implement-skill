const FEE_CENTS = 490
const FREE_FROM_CENTS = 5000

export function orderView(order) {
  const goodsCents = order.lines.reduce((sum, line) => sum + line.qty * line.cents, 0)
  const voucherCents = Math.min(order.voucherCents || 0, goodsCents)
  const deliveryCents = order.delivery === 'pickup' || goodsCents >= FREE_FROM_CENTS ? 0 : FEE_CENTS
  return { id: order.id, goodsCents, voucherCents, deliveryCents, totalCents: goodsCents - voucherCents + deliveryCents }
}
