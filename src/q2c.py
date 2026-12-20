"""Synthetic quote-to-cash records and the rules that flag them.

Amounts are Decimal values quantized to cents. A finding is review exposure,
not a confirmed cash loss. Missing purchase orders and currency mismatches stay
potential until a person reviews the invoice.
"""

from __future__ import annotations

import random
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")
TAX_RATE = Decimal("0.08")
TRANSACTION_COUNT = 25_000
SEED = 20_261_220

RULES = (
    "Pricing Discrepancies",
    "Billing Mismatches",
    "Missing Purchase Orders",
    "Duplicate Invoices",
    "Tax Discrepancies",
    "Currency Mismatches",
)


class Q2CError(ValueError):
    """Raised when a record cannot be reconciled without inventing an amount."""


def money(value: object) -> Decimal:
    if value is None or value == "":
        raise Q2CError("amount is missing")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise Q2CError("amount must be finite")
        if amount < 0:
            raise Q2CError(f"amount cannot be negative: {amount}")
        return amount.quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise Q2CError("amount is not a valid decimal") from exc


def _text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def expected_tax(taxable: Decimal) -> Decimal:
    return (taxable * TAX_RATE).quantize(CENT, rounding=ROUND_HALF_UP)


def validate_invoice(row: dict) -> dict:
    invoice_id = _text(row.get("invoice_id"))
    order_id = row.get("order_id")
    if invoice_id is None:
        raise Q2CError("invoice_id is missing")
    if order_id is None or order_id == "":
        raise Q2CError(f"{invoice_id} is missing order_id")
    currency = _text(row.get("currency"))
    if currency is None:
        raise Q2CError(f"{invoice_id} is missing currency")
    return {
        "invoice_id": invoice_id,
        "order_id": int(order_id),
        "quote_amount": money(row.get("quote_amount")),
        "order_amount": money(row.get("order_amount")),
        "invoice_amount": money(row.get("invoice_amount")),
        "discount_amount": money(row.get("discount_amount", "0")),
        "tax_amount": money(row.get("tax_amount")),
        "credit_amount": money(row.get("credit_amount", "0")),
        "purchase_order_id": _text(row.get("purchase_order_id")),
        "currency": currency,
        "duplicate_of": _text(row.get("duplicate_of")),
    }


def detect_exceptions(invoices: list[dict]) -> list[dict]:
    findings: list[dict] = []

    def add(invoice: dict, rule: str, issue: str, certainty: str, exposure: Decimal) -> None:
        if exposure <= TOLERANCE:
            return
        findings.append(
            {
                "exception_id": f"{invoice['invoice_id']}-{len(findings) + 1:04d}",
                "invoice_id": invoice["invoice_id"],
                "order_id": invoice["order_id"],
                "rule": rule,
                "issue": issue,
                "certainty": certainty,
                "severity": "high" if certainty == "confirmed" else "medium",
                "exposure": f"{exposure:.2f}",
                "disposition": "Open",
            }
        )

    checked = [validate_invoice(raw) for raw in invoices]
    known_ids = [invoice["invoice_id"] for invoice in checked]
    if len(known_ids) != len(set(known_ids)):
        raise Q2CError("invoice_id values are not unique")
    known = set(known_ids)

    for invoice in checked:
        invoice_id = invoice["invoice_id"]

        price_gap = abs(invoice["invoice_amount"] - invoice["quote_amount"])
        if price_gap > TOLERANCE:
            add(
                invoice,
                "Pricing Discrepancies",
                "Invoice amount differs from the quote",
                "confirmed",
                price_gap,
            )

        bill_gap = abs(invoice["invoice_amount"] - invoice["order_amount"])
        if bill_gap > TOLERANCE:
            add(
                invoice,
                "Billing Mismatches",
                "Invoice amount differs from the order",
                "confirmed",
                bill_gap,
            )

        if invoice["purchase_order_id"] is None:
            add(
                invoice,
                "Missing Purchase Orders",
                "Posted invoice has no purchase order",
                "potential",
                invoice["invoice_amount"],
            )

        if invoice["duplicate_of"] is not None:
            referenced = invoice["duplicate_of"]
            if referenced == invoice_id or referenced not in known:
                raise Q2CError(
                    f"{invoice_id} duplicate_of does not match another invoice"
                )
            add(
                invoice,
                "Duplicate Invoices",
                f"Invoice repeats {referenced}",
                "confirmed",
                invoice["invoice_amount"],
            )

        calculated_tax = expected_tax(invoice["invoice_amount"])
        tax_gap = abs(invoice["tax_amount"] - calculated_tax)
        if tax_gap > TOLERANCE:
            add(
                invoice,
                "Tax Discrepancies",
                "Posted tax differs from 8% of the invoice amount",
                "confirmed",
                tax_gap,
            )

        if invoice["currency"] != "USD":
            add(
                invoice,
                "Currency Mismatches",
                f"Invoice currency is {invoice['currency']}, not USD",
                "potential",
                invoice["invoice_amount"],
            )

        if invoice["discount_amount"] > invoice["quote_amount"]:
            raise Q2CError(f"{invoice_id} discount exceeds the quote")
        if invoice["credit_amount"] > invoice["invoice_amount"]:
            raise Q2CError(f"{invoice_id} credit exceeds the invoice")

    findings.sort(key=lambda row: (row["rule"], row["invoice_id"]))
    for index, finding in enumerate(findings, start=1):
        finding["exception_id"] = f"Q2C-{index:05d}"
    return findings


def reconcile(invoices: list[dict], findings: list[dict] | None = None) -> dict:
    checked = [validate_invoice(row) for row in invoices]
    ids = [row["invoice_id"] for row in checked]
    if len(ids) != len(set(ids)):
        raise Q2CError("invoice_id values are not unique")
    findings = detect_exceptions(invoices) if findings is None else findings
    gross = sum((row["invoice_amount"] for row in checked), Decimal("0.00"))
    credits = sum((row["credit_amount"] for row in checked), Decimal("0.00"))
    confirmed = sum(
        (Decimal(row["exposure"]) for row in findings if row["certainty"] == "confirmed"),
        Decimal("0.00"),
    )
    potential = sum(
        (Decimal(row["exposure"]) for row in findings if row["certainty"] == "potential"),
        Decimal("0.00"),
    )
    return {
        "source": "Synthetic quote-to-cash batch",
        "transaction_count": len(checked),
        "posted_gross": f"{gross:.2f}",
        "posted_credits": f"{credits:.2f}",
        "posted_net": f"{(gross - credits):.2f}",
        "finding_count": len(findings),
        "confirmed_exposure": f"{confirmed:.2f}",
        "potential_exposure": f"{potential:.2f}",
    }


def generate_invoices(count: int = TRANSACTION_COUNT) -> list[dict]:
    rng = random.Random(SEED)
    rows = []
    for index in range(1, count + 1):
        quote = money(Decimal(rng.randint(8_000, 32_000)) / Decimal(100))
        order = quote
        invoice = quote
        discount = Decimal("0.00")
        credit = Decimal("0.00")
        currency = "USD"
        purchase_order = f"PO-{index:05d}"
        duplicate_of = None
        tax = expected_tax(invoice)

        # Defects are injected on a fixed cadence, then detected from the fields.
        if index % 211 == 0:
            invoice = money(quote + Decimal("12.50"))
            tax = expected_tax(invoice)
        elif index % 223 == 0:
            order = money(quote + Decimal("8.00"))
            invoice = quote
            tax = expected_tax(invoice)
        elif index % 227 == 0:
            purchase_order = None
        elif index % 233 == 0 and rows:
            duplicate_of = rows[-1]["invoice_id"]
            invoice = money(rows[-1]["invoice_amount"])
            quote = money(rows[-1]["quote_amount"])
            order = money(rows[-1]["order_amount"])
            tax = expected_tax(invoice)
        elif index % 239 == 0:
            tax = money(expected_tax(invoice) + Decimal("1.25"))
        elif index % 241 == 0:
            currency = "EUR"
        elif index % 251 == 0:
            credit = money(invoice * Decimal("0.10"))

        rows.append(
            {
                "invoice_id": f"INV-{index:05d}",
                "order_id": index,
                "quote_amount": f"{quote:.2f}",
                "order_amount": f"{order:.2f}",
                "invoice_amount": f"{invoice:.2f}",
                "discount_amount": f"{discount:.2f}",
                "tax_amount": f"{tax:.2f}",
                "credit_amount": f"{credit:.2f}",
                "purchase_order_id": purchase_order or "",
                "currency": currency,
                "duplicate_of": duplicate_of or "",
            }
        )
    return rows


def build_batch(count: int = TRANSACTION_COUNT) -> dict:
    invoices = generate_invoices(count)
    findings = detect_exceptions(invoices)
    return {
        "invoices": invoices,
        "exceptions": findings,
        "reconciliation": reconcile(invoices, findings),
    }
