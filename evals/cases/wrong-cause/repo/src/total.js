export const total = lines => lines.reduce((sum, line) => sum + line.qty * line.cents + line.fee, 0)
