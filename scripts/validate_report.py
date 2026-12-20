"""Check Evidence page SQL against the exported DuckDB-readable sources."""

from __future__ import annotations

import sys
from pathlib import Path

from decimal import Decimal

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.validation import validate_exceptions, validate_reconciliation

SOURCE = ROOT / "reports" / "sources" / "q2c"
PAGES = [
    ROOT / "reports" / "pages" / "index.md",
    ROOT / "reports" / "pages" / "exceptions" / "[exception_id].md",
]


def main() -> None:
    missing = [path for path in PAGES if not path.exists()]
    if missing:
        raise SystemExit(f"missing report pages: {missing}")

    exceptions = pd.read_csv(SOURCE / "exceptions.csv")
    reconciliation = pd.read_csv(SOURCE / "reconciliation.csv")
    validate_exceptions(exceptions)
    validate_reconciliation(reconciliation)

    con = duckdb.connect()
    con.execute(
        f"create table exceptions as select * from read_csv_auto('{(SOURCE / 'exceptions.csv').as_posix()}')"
    )
    con.execute(
        f"create table reconciliation as select * from read_csv_auto('{(SOURCE / 'reconciliation.csv').as_posix()}')"
    )
    summary = con.execute(
        "select posted_net, finding_count, posted_gross, posted_credits from reconciliation"
    ).fetchone()
    if summary is None:
        raise SystemExit("reconciliation query failed")
    posted_net = Decimal(str(summary[0])).quantize(Decimal("0.01"))
    posted_gross = Decimal(str(summary[2])).quantize(Decimal("0.01"))
    posted_credits = Decimal(str(summary[3])).quantize(Decimal("0.01"))
    if posted_net != posted_gross - posted_credits:
        raise SystemExit("posted net does not equal posted gross minus credits")
    invoices = ROOT / "reports" / "sources" / "q2c" / "invoices.csv"
    con.execute(
        f"create table invoices as select * from read_csv_auto('{invoices.as_posix()}')"
    )
    gross = con.execute("select sum(invoice_amount) from invoices").fetchone()
    if gross is None or Decimal(str(gross[0])).quantize(Decimal("0.01")) != posted_gross:
        raise SystemExit("posted gross does not equal the invoice sum")
    exposure = con.execute(
        """
        select rule, sum(exposure) as exposure
        from exceptions
        where exposure is not null
        group by rule
        """
    ).fetchall()
    if not exposure:
        raise SystemExit("exposure query returned no rows")
    drill = con.execute(
        "select exception_id from exceptions order by exception_id limit 1"
    ).fetchone()
    if drill is None:
        raise SystemExit("drill-down query found no exceptions")
    rules = con.execute("select count(distinct rule) from exceptions").fetchone()
    if rules is None or int(rules[0]) < 5:
        raise SystemExit("exception-type query returned fewer than five rules")
    print(
        f"Validated {len(exceptions)} exceptions. "
        f"Posted net {summary[0]}. Findings {summary[1]}."
    )


if __name__ == "__main__":
    main()
