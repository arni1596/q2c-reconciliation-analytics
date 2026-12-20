# Quote-to-cash exception review

## What it does

Compares fictional quotes, orders and invoices to flag charge, duplicate, tax and currency exceptions. Exports a validated Evidence report through DuckDB.

## Quickstart

```sh
python -m pip install -r requirements.txt && (cd reports && npm ci)
make build
python -m pytest -q && make validate
```

## Architecture & trade-offs

Python evaluates financial rules and Pandera validates tables before Evidence builds the report. Exposure is the amount under review, not cash loss; findings can overlap and currency is not converted. Duplicate references must exist. Partial shipments can flag a mismatch; discounts are recorded rather than independently reconciled. Cloudflare builds use `reports/scripts/point-wasm-at-cdn.mjs` to reference the matching DuckDB WASM files.

## Live demo / proof

[Live report](https://b6d9d6dc.q2c-reconciliation.pages.dev) · [Rule tests](tests/test_q2c.py). The published synthetic batch contains 25,000 invoices and 775 findings.
