import { readFileSync } from 'node:fs'
import { count } from './src/count.js'

const file = process.argv[2]
try {
  const { lines, words, bytes } = count(readFileSync(file, 'utf8'))
  console.log(lines, words, bytes, file)
} catch {
  console.error(`cannot read ${file || 'a file: none given'}`)
  process.exitCode = 1
}
