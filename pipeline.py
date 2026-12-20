"""Build the synthetic invoice batch, detect exceptions, and write Evidence sources."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.q2c import build_batch
from src.validation import validate_exceptions, validate_reconciliation

SOURCE_DIR = ROOT / "reports" / "sources" / "q2c"
INVOICE_FIELDS = [
    "invoice_id",
    "order_id",
    "quote_amount",
    "order_amount",
    "invoice_amount",
    "discount_amount",
    "tax_amount",
    "credit_amount",
    "purchase_order_id",
    "currency",
    "duplicate_of",
]
EXCEPTION_FIELDS = [
    "exception_id",
    "invoice_id",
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
    batch = build_batch()
    validate_exceptions(pd.DataFrame(batch["exceptions"]))
    validate_reconciliation(pd.DataFrame([batch["reconciliation"]]))

    _write_csv(SOURCE_DIR / "invoices.csv", INVOICE_FIELDS, batch["invoices"])
    _write_csv(SOURCE_DIR / "exceptions.csv", EXCEPTION_FIELDS, batch["exceptions"])
    _write_csv(
        SOURCE_DIR / "reconciliation.csv",
        list(batch["reconciliation"].keys()),
        [batch["reconciliation"]],
    )
    (SOURCE_DIR / "connection.yaml").write_text(
        "name: q2c\ntype: csv\noptions: {}\n",
        encoding="utf-8",
    )
    stale = SOURCE_DIR / "transactions.csv"
    if stale.exists():
        stale.unlink()
    return batch


if __name__ == "__main__":
    result = run()
    summary = result["reconciliation"]
    print(
        f"Checked {summary['transaction_count']} invoices. "
        f"Posted gross {summary['posted_gross']}. "
        f"Findings {summary['finding_count']}."
    )
