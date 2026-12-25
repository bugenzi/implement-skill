# web

- The web app goes live before the api, and browsers keep old orders for a while. A new field can be missing. Then the page looks exactly as it did before.
- Texts for users live in `src/texts.js`, in German and in English. A key that one language lacks is a bug.
- Amounts on the page go through `euro`.
- `test/contract/order.json` is a copy of `contract/order.json` in the api repo.
- Code in src never prints and never reads the clock.
- Test: npm test. Lint: npm run lint.
