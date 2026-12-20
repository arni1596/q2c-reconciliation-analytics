import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from pipeline import run
from src.validation import validate_exceptions, validate_reconciliation


def test_exported_frames_pass_pandera_and_match_invoice_gross():
    batch = run()
    exceptions = pd.read_csv("reports/sources/q2c/exceptions.csv")
    reconciliation = pd.read_csv("reports/sources/q2c/reconciliation.csv")
    invoices = pd.read_csv("reports/sources/q2c/invoices.csv")
    validate_exceptions(exceptions)
    totals = validate_reconciliation(reconciliation)
    assert len(invoices) == batch["reconciliation"]["transaction_count"]
    assert round(float(invoices["invoice_amount"].sum()), 2) == round(
        float(totals.iloc[0]["posted_gross"]), 2
    )
    assert int(totals.iloc[0]["finding_count"]) == len(exceptions)
    assert "leakage" not in totals.columns


def test_pandera_rejects_negative_exposure_and_a_broken_net():
    run()
    exceptions = pd.read_csv("reports/sources/q2c/exceptions.csv")
    exceptions.loc[0, "exposure"] = -1
    with pytest.raises(SchemaErrors):
        validate_exceptions(exceptions)

    reconciliation = pd.read_csv("reports/sources/q2c/reconciliation.csv")
    reconciliation.loc[0, "posted_net"] = float(reconciliation.loc[0, "posted_net"]) + 1
    with pytest.raises(Exception, match="posted_net must equal"):
        validate_reconciliation(reconciliation)
