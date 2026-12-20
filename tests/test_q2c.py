from decimal import Decimal

import pytest

from src.q2c import Q2CError, build_batch, detect_exceptions, reconcile

# Hand-built fixture. Expected exposures are calculated below, not by the detector.
# INV-1 clean: quote = order = invoice 100.00, tax 8.00, PO present.
# INV-2 pricing: quote 100.00, invoice 112.50, exposure 12.50. Tax matches 9.00.
# INV-3 missing PO: invoice 80.00, exposure 80.00, potential.
# INV-4 duplicate of INV-1: invoice 100.00, exposure 100.00.
# INV-5 tax: invoice 50.00, expected tax 4.00, posted 5.25, exposure 1.25.
# INV-6 credit note 10.00 on a clean 40.00 invoice. No finding.
FIXTURE = [
    {
        "invoice_id": "INV-1",
        "order_id": 1,
        "quote_amount": "100.00",
        "order_amount": "100.00",
        "invoice_amount": "100.00",
        "discount_amount": "0.00",
        "tax_amount": "8.00",
        "credit_amount": "0.00",
        "purchase_order_id": "PO-1",
        "currency": "USD",
        "duplicate_of": "",
    },
    {
        "invoice_id": "INV-2",
        "order_id": 2,
        "quote_amount": "100.00",
        "order_amount": "100.00",
        "invoice_amount": "112.50",
        "discount_amount": "0.00",
        "tax_amount": "9.00",
        "credit_amount": "0.00",
        "purchase_order_id": "PO-2",
        "currency": "USD",
        "duplicate_of": "",
    },
    {
        "invoice_id": "INV-3",
        "order_id": 3,
        "quote_amount": "80.00",
        "order_amount": "80.00",
        "invoice_amount": "80.00",
        "discount_amount": "0.00",
        "tax_amount": "6.40",
        "credit_amount": "0.00",
        "purchase_order_id": "",
        "currency": "USD",
        "duplicate_of": "",
    },
    {
        "invoice_id": "INV-4",
        "order_id": 4,
        "quote_amount": "100.00",
        "order_amount": "100.00",
        "invoice_amount": "100.00",
        "discount_amount": "0.00",
        "tax_amount": "8.00",
        "credit_amount": "0.00",
        "purchase_order_id": "PO-4",
        "currency": "USD",
        "duplicate_of": "INV-1",
    },
    {
        "invoice_id": "INV-5",
        "order_id": 5,
        "quote_amount": "50.00",
        "order_amount": "50.00",
        "invoice_amount": "50.00",
        "discount_amount": "0.00",
        "tax_amount": "5.25",
        "credit_amount": "0.00",
        "purchase_order_id": "PO-5",
        "currency": "USD",
        "duplicate_of": "",
    },
    {
        "invoice_id": "INV-6",
        "order_id": 6,
        "quote_amount": "40.00",
        "order_amount": "40.00",
        "invoice_amount": "40.00",
        "discount_amount": "0.00",
        "tax_amount": "3.20",
        "credit_amount": "10.00",
        "purchase_order_id": "PO-6",
        "currency": "USD",
        "duplicate_of": "",
    },
]


def test_fixture_findings_match_hand_calculated_exposure():
    findings = detect_exceptions(FIXTURE)
    by_invoice = {(row["invoice_id"], row["rule"]): row for row in findings}
    assert set(by_invoice) == {
        ("INV-2", "Pricing Discrepancies"),
        ("INV-2", "Billing Mismatches"),
        ("INV-3", "Missing Purchase Orders"),
        ("INV-4", "Duplicate Invoices"),
        ("INV-5", "Tax Discrepancies"),
    }
    assert by_invoice[("INV-2", "Pricing Discrepancies")]["exposure"] == "12.50"
    # Order stayed at the quote, so the invoice-to-order gap is the same 12.50.
    assert by_invoice[("INV-2", "Billing Mismatches")]["exposure"] == "12.50"
    assert by_invoice[("INV-3", "Missing Purchase Orders")]["exposure"] == "80.00"
    assert by_invoice[("INV-3", "Missing Purchase Orders")]["certainty"] == "potential"
    assert by_invoice[("INV-4", "Duplicate Invoices")]["exposure"] == "100.00"
    assert by_invoice[("INV-5", "Tax Discrepancies")]["exposure"] == "1.25"
    assert ("INV-1", "Pricing Discrepancies") not in by_invoice
    assert ("INV-6", "Tax Discrepancies") not in by_invoice


def test_fixture_totals_are_independent_of_finding_count():
    summary = reconcile(FIXTURE)
    # 100 + 112.50 + 80 + 100 + 50 + 40 = 482.50
    assert summary["posted_gross"] == "482.50"
    assert summary["posted_credits"] == "10.00"
    assert summary["posted_net"] == "472.50"
    assert summary["finding_count"] == 5
    # Confirmed: 12.50 + 12.50 + 100.00 + 1.25 = 126.25. Potential PO: 80.00.
    assert summary["confirmed_exposure"] == "126.25"
    assert summary["potential_exposure"] == "80.00"


def test_tolerance_boundary_does_not_flag_one_cent():
    row = dict(FIXTURE[0])
    row["invoice_amount"] = "100.01"
    row["order_amount"] = "100.01"
    row["tax_amount"] = "8.00"
    findings = detect_exceptions([row])
    assert findings == []

    row["invoice_amount"] = "100.02"
    row["order_amount"] = "100.00"
    row["tax_amount"] = "8.00"
    findings = detect_exceptions([row])
    assert {item["rule"] for item in findings} == {
        "Pricing Discrepancies",
        "Billing Mismatches",
    }


def test_missing_invoice_id_and_negative_amount_fail_closed():
    missing = dict(FIXTURE[0])
    missing["invoice_id"] = ""
    with pytest.raises(Q2CError, match="invoice_id is missing"):
        detect_exceptions([missing])

    negative = dict(FIXTURE[0])
    negative["invoice_amount"] = "-1.00"
    with pytest.raises(Q2CError, match="cannot be negative"):
        detect_exceptions([negative])


def test_duplicate_invoice_id_fails_closed():
    clone = dict(FIXTURE[0])
    with pytest.raises(Q2CError, match="invoice_id values are not unique"):
        detect_exceptions([FIXTURE[0], clone])


def test_duplicate_reference_must_point_at_another_invoice():
    row = dict(FIXTURE[3])
    row["duplicate_of"] = "INV-MISSING"
    with pytest.raises(Q2CError, match="duplicate_of does not match another invoice"):
        detect_exceptions([FIXTURE[0], row])

    row["duplicate_of"] = "INV-4"
    with pytest.raises(Q2CError, match="duplicate_of does not match another invoice"):
        detect_exceptions([FIXTURE[0], row])


def test_tax_tolerance_and_currency_use_hand_calculated_exposure():
    tax_row = dict(FIXTURE[0])
    tax_row["tax_amount"] = "8.01"
    assert detect_exceptions([tax_row]) == []

    tax_row["tax_amount"] = "8.02"
    findings = detect_exceptions([tax_row])
    assert len(findings) == 1
    assert findings[0]["rule"] == "Tax Discrepancies"
    assert findings[0]["exposure"] == "0.02"

    currency_row = dict(FIXTURE[0])
    currency_row["currency"] = "EUR"
    findings = detect_exceptions([currency_row])
    assert len(findings) == 1
    assert findings[0]["rule"] == "Currency Mismatches"
    assert findings[0]["certainty"] == "potential"
    assert findings[0]["exposure"] == "100.00"


def test_discount_above_quote_and_credit_above_invoice_fail_closed():
    discount = dict(FIXTURE[0])
    discount["discount_amount"] = "100.01"
    with pytest.raises(Q2CError, match="discount exceeds the quote"):
        detect_exceptions([discount])

    credit = dict(FIXTURE[0])
    credit["credit_amount"] = "100.01"
    with pytest.raises(Q2CError, match="credit exceeds the invoice"):
        detect_exceptions([credit])


def test_generated_batch_findings_are_supported_by_invoice_amounts():
    batch = build_batch()
    invoices = {row["invoice_id"]: row for row in batch["invoices"]}
    assert len(invoices) == 25_000
    gross = sum((Decimal(row["invoice_amount"]) for row in batch["invoices"]), Decimal("0.00"))
    assert Decimal(batch["reconciliation"]["posted_gross"]) == gross
    for finding in batch["exceptions"]:
        invoice = invoices[finding["invoice_id"]]
        exposure = Decimal(finding["exposure"])
        assert exposure > 0
        if finding["rule"] != "Tax Discrepancies":
            assert exposure <= Decimal(invoice["invoice_amount"])
        else:
            assert exposure < Decimal(invoice["invoice_amount"])


def test_blank_purchase_order_is_required_for_the_missing_po_finding():
    findings = detect_exceptions(FIXTURE)
    missing = [row for row in findings if row["invoice_id"] == "INV-3"]
    assert [row["rule"] for row in missing] == ["Missing Purchase Orders"]

    present = dict(FIXTURE[2])
    present["purchase_order_id"] = "PO-3"
    assert detect_exceptions([present]) == []


@pytest.mark.parametrize("invalid", ["NaN", "Infinity", "-Infinity", "not-money", "-0.001", True])
def test_malformed_or_negative_subcent_amount_is_rejected(invalid):
    row = dict(FIXTURE[0], invoice_amount=invalid)
    with pytest.raises(Q2CError):
        detect_exceptions([row])
