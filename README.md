# Quote-to-invoice review

Interactive triage desk for quote-to-invoice exceptions. The app applies the original R01–R10 study rules to a fictional 13-order ledger, then lets a reviewer compare quote and invoice evidence and record an override or rejection.

This workspace did not contain the source investigation files. The detection rules, schema, and sample findings are ported from [quote-to-invoice-exception-intelligence](https://github.com/arni1596/quote-to-invoice-exception-intelligence). If `data/q2i.sqlite` or `outputs/exceptions.csv` is present, the app uses those files. Otherwise it falls back to the same fictional sample in `app.py`.

## What the review shows

- Revenue at risk, open exceptions, clean match rate, and average variance
- Filters for exception type and status
- Flagged invoices beside a quote-versus-invoice comparison
- **Approve Override** and **Reject Invoice**, which update the queue in the current session

Posted invoices and credits stay unchanged. Decisions are session-only and are not a durable audit log.

## Run locally

```sh
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL Streamlit prints.

## Validate the rules

```sh
python -m unittest tests/test_rules.py
```

The sample should produce 12 findings. Order 12 stays clear. Posted gross is $320.00, credits are $100.00, and net is $220.00.

## Limitations

- Records are fictional. Do not load real customer invoices into this demo.
- Review decisions reset when the Streamlit session ends.
- The proration rule uses elapsed calendar days and one represented amendment charge, matching the original study.
- SQLite loading expects the study table names from the original schema.
