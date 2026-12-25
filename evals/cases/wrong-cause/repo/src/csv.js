export const parseOrder = text => text.trim().split('\n').map(row => {
  const [name, qty, cents, fee] = row.split(',')
  return { name, qty, cents, fee }
})
