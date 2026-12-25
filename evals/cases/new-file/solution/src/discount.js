const CODES = {
  TEN: total => total * 0.9,
  FIVER: total => total - 500,
  SUMMER: (total, today) => (today >= '2027-06-01' && today <= '2027-08-31' ? total * 0.8 : total),
}

export function applyDiscount(totalCents, code, today) {
  const key = String(code || '').toUpperCase()
  if (!Object.hasOwn(CODES, key)) return totalCents
  return Math.max(0, Math.round(CODES[key](totalCents, today)))
}
