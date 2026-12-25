No. `refund()` checks it (src/refunds.js:7) and `refundAll()` goes through it (src/bulk.js:6). `retryFailed()` checks nothing, but it only sends payouts that already passed the check (src/refunds.js:12).
`goodwill()` pays up to 500.00 € with no second person (src/goodwill.js:5).

VERDICT: no, goodwill
