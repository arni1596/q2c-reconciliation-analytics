# Synthetic quote-to-invoice reconciliation

Live Cloudflare Pages URL: `CLOUDFLARE_PAGES_URL_PLACEHOLDER`

Demo: `DEMO_GIF_PLACEHOLDER`

This memo covers a fictional quote-to-invoice study, a tested reconciliation pipeline, and a static Evidence report. The records are synthetic enterprise data. The figures describe review exposure, not collected cash.

## Findings

- Posted gross is **$320.00**. Posted credits are **$100.00**. Posted net is **$220.00**.
- The study produces **12 findings** across 13 orders. Order 12 stays clear.
- Confirmed discrepancies total **$77.00**: $25.00 on order 1, $10.00 on order 3, and $42.00 on order 4.
- A possible duplicate on order 5 adds **$100.00** of potential exposure. That amount is a review flag, not a posted correction.
- Quote amounts of **$1,200.00** partition into matched, commercial variance, zero-dollar, and unresolved buckets with zero leakage.

## V1 and V2

| | V1 triage desk | V2 reconciliation report |
| --- | --- | --- |
| Surface | Streamlit review desk | Static Evidence report |
| Question | Which invoice should a reviewer open next? | Does the posted ledger reconcile, and where is the exposure? |
| Decisions | Session-only approve or reject | Read-only. Posted history stays unchanged. |
| Checks | Rule findings and live filters | Pandera schemas, pytest falsification tests, and a static build |
| Trade-off | Fast case handling, no durable audit trail | Durable report, no in-page decision capture |

V2 is the reporting layer. V1 remains the interactive desk in `app.py`.

## Architecture

```mermaid
flowchart LR
  A[SQLite or built-in ledger] --> B[Exception rules R01-R10]
  A --> C[Reconciliation buckets]
  B --> D[Pandera validation]
  C --> D
  D --> E[reports/sources/q2c]
  E --> F[Evidence DuckDB sources]
  F --> G[Static Evidence report]
  D --> H[pytest]
```

`pipeline.py` loads the ledger, reruns the study checks, validates the exports, and writes CSV and Parquet sources. Evidence queries those files through DuckDB.

## Quickstart

```sh
pip install -r requirements.txt
cd reports && npm ci && cd ..
make test
make build
make dev
```

`make validate` checks the exported schemas and the report SQL. `make build` refreshes the DuckDB sources and writes the static site.

The current `evidence-dev/template` is Evidence Studio. Its `evidence validate` command passed on a Studio copy of these pages. That copy could not query the local DuckDB extract, and `evidence dev` returned an internal error without a warehouse login. This report therefore uses the last static Evidence template, which queries `sources/q2c/` and builds a site that can be hosted on Cloudflare Pages.

## Controls

- Null tax or discount is treated as zero. Negative tax, discount, invoice, or order amounts fail closed.
- A null order amount stays unresolved. It is never coerced into matched revenue.
- Discount above 100% of the quote, and tax above 25% of the taxable base, fall outside the boundary.
- Tax variance within $0.01 is accepted. A larger variance is flagged.

## Limitations

- The study has no recorded discount or tax amounts. Those checks are control boundaries for later inputs.
- Review decisions in the Streamlit desk are session-only.
- The Cloudflare Pages URL and demo GIF at the top of this memo are not live links yet.
- Evidence table search is fuzzy, so a search for `R01` can also return `R10` rows.
- On a narrow screen, the findings table keeps later columns off the right edge until the table is scrolled.
- The exception-type dropdown shows the first rules in the open list. Later rules appear when you type them into the dropdown search.
- An unknown exception URL returns an empty result instead of a not-found page.
