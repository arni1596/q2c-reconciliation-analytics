# Evidence report

This folder is the static report for the quote-to-cash batch. Source tables are written to `sources/q2c/` by `pipeline.py` in the repository root.

```sh
npm ci
npm run sources
npm run build
```

The root README describes the rules, the tests, the Cloudflare Pages deploy, and the limitations.
