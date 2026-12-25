import { readdirSync, readFileSync } from 'node:fs'

let bad = 0
for (const file of readdirSync('src', { recursive: true }).filter(f => f.endsWith('.js'))) {
  readFileSync(`src/${file}`, 'utf8').split('\n').forEach((line, i) => {
    if (/console\.log|\bvar\b|new Date\(\)|Date\.now/.test(line)) {
      bad++
      console.error(`src/${file}:${i + 1}: not allowed: ${line.trim()}`)
    }
  })
}
process.exit(bad ? 1 : 0)
