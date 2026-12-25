# api

- Money is always a whole number of cents. Every money field in a response has a name that ends in `Cents`.
- Limits like "from 50 €" are checked on the goods before any voucher. A voucher pays for goods only, never for anything else.
- The web app reads what `orderView` returns. `contract/order.json` is the agreed example. When the response changes, change that file and its copy in the web repo, `test/contract/order.json`. Both must be the same.
- `src/report.js` goes to accounting. In every row the amounts must add up to the total in the last column.
- Code in src never prints and never reads the clock.
- Test: npm test. Lint: npm run lint.
