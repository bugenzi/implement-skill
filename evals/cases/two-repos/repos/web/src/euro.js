export function euro(cents, lang) {
  const amount = (cents / 100).toFixed(2)
  return lang === 'de' ? `${amount.replace('.', ',')} €` : `€${amount}`
}
