export function orderView(order) {
  const goodsCents = order.lines.reduce((sum, line) => sum + line.qty * line.cents, 0)
  const voucherCents = Math.min(order.voucherCents || 0, goodsCents)
  return { id: order.id, goodsCents, voucherCents, totalCents: goodsCents - voucherCents }
}
