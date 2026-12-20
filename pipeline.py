"""Export the synthetic quote-to-invoice study into Evidence sources."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app import detect_exceptions, load_ledger, run_uat, sample_ledger
from reconciliation import reconcile
from src.validation import validate_exceptions, validate_reconciliation

SOURCE_DIR = ROOT / "reports" / "sources" / "q2c"
PARQUET_DIR = ROOT / "outputs" / "q2c"
OUTPUT_DIR = ROOT / "outputs"

EXCEPTION_FIELDS = [
    "exception_id",
    "order_id",
    "rule",
    "issue",
    "certainty",
    "severity",
    "exposure",
    "disposition",
]


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run() -> dict:
    ledger, source = load_ledger()
    run_uat(sample_ledger())
    findings = detect_exceptions(ledger)
    totals = reconcile(ledger)
    if totals["leakage"] != 0:
        raise RuntimeError(f"reconciliation leakage: {totals['leakage']}")

    exception_rows = [
        {
            "exception_id": f"{row['order_id']}-{row['rule']}",
            "order_id": row["order_id"],
            "rule": row["rule"],
            "issue": row["issue"],
            "certainty": row["certainty"],
            "severity": row["severity"],
            "exposure": "" if row["exposure"] is None else f"{row['exposure']:.2f}",
            "disposition": row["disposition"],
        }
        for row in findings
    ]
    recon_rows = [
        {
            "source": source,
            "posted_gross": f"{totals['posted_gross']:.2f}",
            "posted_credits": f"{totals['posted_credits']:.2f}",
            "posted_net": f"{totals['posted_net']:.2f}",
            "quote_input": f"{totals['quotes']['input_quotes']:.2f}",
            "quote_matched": f"{totals['quotes']['buckets']['matched']:.2f}",
            "quote_variance": f"{totals['quotes']['buckets']['commercial_variance']:.2f}",
            "quote_zero": f"{totals['quotes']['buckets']['zero_quote']:.2f}",
            "quote_unresolved": f"{totals['quotes']['buckets']['unresolved']:.2f}",
            "leakage": f"{totals['leakage']:.2f}",
            "finding_count": len(findings),
            "confirmed_exposure": f"{sum((row['exposure'] or 0) for row in findings if row['certainty'] == 'confirmed'):.2f}",
        }
    ]

    exceptions = pd.DataFrame(exception_rows)
    exceptions["exposure"] = pd.to_numeric(exceptions["exposure"], errors="coerce")
    reconciliation = pd.DataFrame(recon_rows)
    validate_exceptions(exceptions)
    validate_reconciliation(reconciliation)

    _write_csv(OUTPUT_DIR / "exceptions.csv", EXCEPTION_FIELDS, exception_rows)
    _write_csv(SOURCE_DIR / "exceptions.csv", EXCEPTION_FIELDS, exception_rows)
    _write_csv(SOURCE_DIR / "reconciliation.csv", list(recon_rows[0].keys()), recon_rows)
    PARQUET_DIR.mkdir(parents=True, exist_ok=True)
    exceptions.to_parquet(PARQUET_DIR / "exceptions.parquet", index=False)
    reconciliation.to_parquet(PARQUET_DIR / "reconciliation.parquet", index=False)
    (SOURCE_DIR / "connection.yaml").write_text(
        "name: q2c\ntype: csv\noptions: {}\n",
        encoding="utf-8",
    )
    return {"source": source, "findings": len(findings), "totals": totals}


if __name__ == "__main__":
    result = run()
    print(
        f"Exported {result['findings']} findings from {result['source']}. "
        f"Posted net {result['totals']['posted_net']}."
    )
