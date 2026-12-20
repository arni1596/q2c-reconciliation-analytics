"""Check Evidence page SQL against the exported DuckDB-readable sources."""

from __future__ import annotations

import sys
from pathlib import Path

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
    summary = con.execute("select posted_net, finding_count, leakage from reconciliation").fetchone()
    if summary is None or float(summary[2]) != 0:
        raise SystemExit("reconciliation query failed")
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
        "select exception_id from exceptions where exception_id = '1-R01'"
    ).fetchone()
    if drill is None:
        raise SystemExit("drill-down query missed 1-R01")
    print(
        f"Validated {len(exceptions)} exceptions. "
        f"Posted net {summary[0]}. Findings {summary[1]}."
    )


if __name__ == "__main__":
    main()
