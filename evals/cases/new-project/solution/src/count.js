export const count = text => ({
  lines: text.split('\n').length - 1,
  words: text.split(/\s+/).filter(Boolean).length,
  bytes: Buffer.byteLength(text),
})
