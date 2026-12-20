from decimal import Decimal

import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from app import detect_exceptions, sample_ledger
from pipeline import run
from src.validation import validate_exceptions, validate_reconciliation
from reconciliation import (
    MAX_DISCOUNT_RATE,
    ReconciliationError,
    discount_check,
    quote_buckets,
    reconcile,
    tax_check,
)


def test_posted_revenue_reconciles_without_leakage():
    totals = reconcile(sample_ledger())
    posted = totals["posted"]
    assert posted["input_posted"] == Decimal("320.00")
    assert posted["posted_gross"] == Decimal("320.00")
    assert posted["posted_credits"] == Decimal("100.00")
    assert posted["posted_net"] == Decimal("220.00")
    assert posted["leakage"] == Decimal("0.00")
    assert posted["line_count"] == 4
    assert posted["credit_count"] == 1


def test_quote_amounts_partition_into_output_buckets():
    quotes = quote_buckets(sample_ledger())
    buckets = quotes["buckets"]
    assert quotes["input_quotes"] == Decimal("1200.00")
    assert buckets["matched"] == Decimal("900.00")
    assert buckets["commercial_variance"] == Decimal("100.00")
    assert buckets["zero_quote"] == Decimal("0.00")
    assert buckets["unresolved"] == Decimal("200.00")
    assert quotes["allocated"] == quotes["input_quotes"]
    assert quotes["leakage"] == Decimal("0.00")
    assert quotes["unresolved_orders"] == [10, 13]


def test_discount_variance_boundary():
    at_limit = discount_check("100.00", "0.00", "100.00")
    assert at_limit["within_boundary"] is True
    assert at_limit["at_boundary"] is True
    assert at_limit["discount_rate"] == MAX_DISCOUNT_RATE

    over_limit = discount_check("100.00", "0.00", "100.01")
    assert over_limit["within_boundary"] is False

    zero_quote = discount_check("0.00", "0.00", "0.01")
    assert zero_quote["within_boundary"] is False


def test_tax_variance_boundary():
    exact = tax_check("100.00", None, None)
    assert exact["tax"] == Decimal("0.00")
    assert exact["within_boundary"] is True

    at_tolerance = tax_check("100.00", "8.01", "8.00")
    assert at_tolerance["within_boundary"] is True
    assert at_tolerance["at_tolerance"] is True

    over_tolerance = tax_check("100.00", "8.02", "8.00")
    assert over_tolerance["within_boundary"] is False

    over_rate = tax_check("100.00", "25.01", "25.01")
    assert over_rate["within_boundary"] is False


def test_null_and_negative_edges_are_deterministic():
    ledger = sample_ledger()
    first = reconcile(ledger)
    second = reconcile(ledger)
    assert first["quotes"]["buckets"] == second["quotes"]["buckets"]
    assert 10 in first["quotes"]["unresolved_orders"]
    assert first["quotes"]["buckets"]["unresolved"] == Decimal("200.00")

    broken = sample_ledger()
    broken["invoice_line"][0]["amount"] = None
    with pytest.raises(ReconciliationError, match="null amount"):
        reconcile(broken)

    negative = sample_ledger()
    negative["invoice_line"][0]["amount"] = Decimal("-20.00")
    with pytest.raises(ReconciliationError, match="negative amount"):
        reconcile(negative)

    with pytest.raises(ReconciliationError, match="tax cannot be negative"):
        tax_check("100.00", "-1.00", "0.00")

    with pytest.raises(ReconciliationError, match="discount cannot be negative"):
        discount_check("100.00", "90.00", "-5.00")


def test_exported_frames_pass_pandera_schemas():
    run()
    exceptions = pd.read_csv("reports/sources/q2c/exceptions.csv")
    reconciliation = pd.read_csv("reports/sources/q2c/reconciliation.csv")
    checked = validate_exceptions(exceptions)
    totals = validate_reconciliation(reconciliation)
    assert len(checked) == len(detect_exceptions(sample_ledger()))
    assert float(totals.iloc[0]["leakage"]) == 0
    assert float(totals.iloc[0]["posted_net"]) == 220


def test_pandera_rejects_negative_exposure_and_broken_leakage():
    run()
    exceptions = pd.read_csv("reports/sources/q2c/exceptions.csv")
    exceptions.loc[0, "exposure"] = -1
    with pytest.raises(SchemaErrors):
        validate_exceptions(exceptions)

    reconciliation = pd.read_csv("reports/sources/q2c/reconciliation.csv")
    reconciliation.loc[0, "leakage"] = 1
    with pytest.raises(SchemaErrors):
        validate_reconciliation(reconciliation)
