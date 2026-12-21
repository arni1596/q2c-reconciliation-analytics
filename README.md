# Quote-to-cash exception review

> Archived companion study. For the primary billing reconciliation project and its current demonstration, see [billing-reconciliation](https://github.com/arni1596/billing-reconciliation). This repository preserves the separate Evidence/DuckDB experiment and its limitations.

Live report: https://b6d9d6dc.q2c-reconciliation.pages.dev

This project compares synthetic quote, order, and invoice records and flags discrepancies before the batch is treated as clean. Python applies the rules, Pandera checks the exported tables, and Evidence builds a static report from those tables through DuckDB.

The records are fictional. Exposure on a finding is the amount under review. It is not a confirmed cash loss. One invoice can produce more than one finding, so the exposure totals are not additive loss.

## What it checks

Each invoice carries a quote amount, an order amount, an invoice amount, a discount, tax, a credit, a purchase order, a currency, and an optional duplicate reference.

- Pricing discrepancy: invoice amount differs from the quote by more than $0.01.
- Billing mismatch: invoice amount differs from the order by more than $0.01.
- Missing purchase order: the purchase order field is blank. This stays potential. Exposure is the invoice amount.
- Duplicate invoice: `duplicate_of` points at another invoice in the same batch. Exposure is the repeated invoice amount. A reference to the same invoice or a missing invoice stops the run.
- Tax discrepancy: posted tax differs from 8% of the invoice amount, rounded half up to the cent, by more than $0.01.
- Currency mismatch: currency is not USD. This stays potential. Exposure is the invoice amount. Amounts are not converted.

A missing invoice id, a repeated invoice id, a missing currency, a negative amount, a discount above the quote, or a credit above the invoice stops the run.

The current summary adds invoice amounts and credits as raw numbers, even when a row is labeled EUR. These are synthetic control totals, not valid USD financial totals. A real multi-currency report must either group by currency or apply documented exchange rates. Posted net is gross minus credits. There is no separate cash ledger, so the project does not measure cash leakage. The latest generated batch has 25,000 invoices, 775 findings and raw posted gross 4,980,157.25, credits 1,937.78, net 4,978,219.47. Raw confirmed and potential review exposure totals are 26,109.47 and 45,134.35, respectively. Those figures come from the generator seed in `src/q2c.py`. They are not company results.

## Run it

```sh
pip install -r requirements.txt
cd reports && npm ci && cd ..
python3 -m pytest -q
python3 pipeline.py
cd reports && npm run sources && npm run build
```

`make test` runs pytest; `make validate` regenerates the tables and validates the report data; `make build` regenerates the tables and builds Evidence. The static site is written to `reports/build`.

Cloudflare Pages rejects files larger than 25 MiB, and the Evidence build includes larger DuckDB wasm files. After `npm run build`, run `node scripts/point-wasm-at-cdn.mjs` from `reports/`, then deploy `reports/build` to the `q2c-reconciliation` Pages project. The script points the site at the matching DuckDB 1.32.0 wasm files on jsDelivr.

## Tests

`tests/test_q2c.py` uses a six-invoice fixture with hand-calculated totals: gross $482.50, credits $10.00, confirmed review exposure $126.25, and potential review exposure $80.00. A one-cent difference does not flag. A two-cent difference does. The generated batch is checked separately so every finding points at an invoice and no non-tax exposure exceeds that invoice.

## Limitations

- The report uses a fixed 8% illustrative tax rate and does not model actual tax jurisdictions.
- Non-USD records are flagged but their amounts are not converted or excluded from aggregate monetary totals. Do not interpret these totals as USD exposure.
- Missing PO, duplicate and currency findings at or below one cent are suppressed by the common exposure threshold.

- The batch is synthetic and deterministic. It is useful for checking the rules, not for estimating a real billing population.
- Confirmed and potential exposure can overlap on one invoice. In the latest batch, 120 invoices have more than one finding.
- A discount below the quote is recorded and is not compared with the invoice. A partial shipment is treated as a billing mismatch.
- Duplicate detection trusts `duplicate_of`. It does not search for repeated amounts on its own.
- The Evidence dropdown shows five options unless `reports/scripts/expand-dropdown.mjs` raises that limit after `npm ci`.
- The published report loads DuckDB wasm from jsDelivr because Cloudflare Pages rejects the local wasm files.
