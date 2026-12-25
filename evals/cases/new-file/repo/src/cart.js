export const subtotal = lines => lines.reduce((sum, line) => sum + line.qty * line.cents, 0)
