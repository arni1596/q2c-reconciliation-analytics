"""Quote-to-invoice reconciliation and variance controls.

Posted invoice lines and credits are partitioned into output buckets. Quote
amounts are partitioned separately so a missing order amount cannot be treated
as zero revenue. Discount and tax fields are optional controls: the published
study does not record either, so a null value is treated as zero and a negative
value fails closed.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
VARIANCE_TOLERANCE = Decimal("0.01")
MAX_DISCOUNT_RATE = Decimal("1.00")
MAX_TAX_RATE = Decimal("0.25")


class ReconciliationError(ValueError):
    """Raised when an input cannot be reconciled without leaking or inventing revenue."""


def money(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _require_non_negative(value: Decimal | None, field: str) -> Decimal:
    if value is None:
        return Decimal("0.00")
    amount = money(value)
    if amount is None:
        return Decimal("0.00")
    if amount < 0:
        raise ReconciliationError(f"{field} cannot be negative: {amount}")
    return amount


def posted_buckets(ledger: dict) -> dict:
    invoices = {row["id"]: row for row in ledger["invoice"]}
    lines = {row["id"]: row for row in ledger["invoice_line"]}
    seen_lines: set[int] = set()
    posted_gross = Decimal("0.00")
    input_posted = Decimal("0.00")

    for line in ledger["invoice_line"]:
        invoice = invoices.get(line["invoice_id"])
        if not invoice or not invoice["posted"]:
            continue
        amount = money(line["amount"])
        if amount is None:
            raise ReconciliationError(f"posted invoice line {line['id']} has a null amount")
        if amount < 0:
            raise ReconciliationError(f"posted invoice line {line['id']} has a negative amount")
        if line["id"] in seen_lines:
            raise ReconciliationError(f"invoice line {line['id']} was counted twice")
        seen_lines.add(line["id"])
        input_posted += amount
        posted_gross += amount

    posted_credits = Decimal("0.00")
    input_credits = Decimal("0.00")
    seen_credits: set[int] = set()
    for credit in ledger["credit_adjustment"]:
        line = lines.get(credit["invoice_line_id"])
        invoice = invoices.get(line["invoice_id"]) if line else None
        if not credit["posted"] or not invoice or not invoice["posted"]:
            continue
        amount = money(credit["amount"])
        if amount is None:
            raise ReconciliationError(f"posted credit {credit['id']} has a null amount")
        if amount <= 0:
            raise ReconciliationError(f"posted credit {credit['id']} must be positive")
        if credit["id"] in seen_credits:
            raise ReconciliationError(f"credit {credit['id']} was counted twice")
        seen_credits.add(credit["id"])
        input_credits += amount
        posted_credits += amount

    posted_net = posted_gross - posted_credits
    leakage = (input_posted - posted_gross) + (input_credits - posted_credits)
    return {
        "input_posted": input_posted,
        "input_credits": input_credits,
        "posted_gross": posted_gross,
        "posted_credits": posted_credits,
        "posted_net": posted_net,
        "leakage": leakage,
        "line_count": len(seen_lines),
        "credit_count": len(seen_credits),
    }


def quote_buckets(ledger: dict) -> dict:
    quote_lines = {row["id"]: row for row in ledger["quote_line"]}
    contracts = {row["id"]: row for row in ledger["contract"]}
    orders = {row["id"]: row for row in ledger["sales_order"]}

    buckets = {
        "matched": Decimal("0.00"),
        "commercial_variance": Decimal("0.00"),
        "zero_quote": Decimal("0.00"),
        "unresolved": Decimal("0.00"),
    }
    input_quotes = Decimal("0.00")
    unresolved_orders: list[int] = []

    for line in ledger["order_line"]:
        quote = quote_lines.get(line["quote_line_id"])
        order = orders[line["order_id"]]
        contract = contracts[order["contract_id"]]
        if quote is None or quote["amount"] is None:
            raise ReconciliationError(f"order {line['order_id']} has no quote amount")
        quote_amount = money(quote["amount"])
        if quote_amount < 0:
            raise ReconciliationError(f"quote {quote['id']} has a negative amount")
        input_quotes += quote_amount

        linked = quote["quote_id"] == contract["quote_id"]
        order_amount = money(line["amount"])
        if order_amount is not None and order_amount < 0:
            raise ReconciliationError(f"order {line['order_id']} has a negative amount")

        if not linked or order_amount is None:
            buckets["unresolved"] += quote_amount
            unresolved_orders.append(line["order_id"])
        elif quote_amount == 0:
            buckets["zero_quote"] += quote_amount
        elif order_amount == quote_amount:
            buckets["matched"] += quote_amount
        else:
            buckets["commercial_variance"] += quote_amount

    allocated = sum(buckets.values(), Decimal("0.00"))
    return {
        "input_quotes": input_quotes,
        "buckets": buckets,
        "allocated": allocated,
        "leakage": input_quotes - allocated,
        "unresolved_orders": unresolved_orders,
    }


def discount_check(quote_amount, order_amount, discount_amount=None) -> dict:
    quote = money(quote_amount)
    order = money(order_amount)
    if quote is None:
        raise ReconciliationError("discount check requires a quote amount")
    if quote < 0:
        raise ReconciliationError("quote amount cannot be negative")
    discount = _require_non_negative(discount_amount, "discount")
    if order is None:
        return {
            "status": "unresolved",
            "discount": discount,
            "discount_rate": None,
            "within_boundary": False,
        }
    if order < 0:
        raise ReconciliationError("order amount cannot be negative")

    implied = quote - order
    rate = (discount / quote) if quote > 0 else (Decimal("0.00") if discount == 0 else None)
    within = True
    if discount > quote and quote > 0:
        within = False
    if rate is not None and rate > MAX_DISCOUNT_RATE:
        within = False
    if quote == 0 and discount > 0:
        within = False
    return {
        "status": "checked",
        "implied_discount": implied if implied > 0 else Decimal("0.00"),
        "discount": discount,
        "discount_rate": rate,
        "within_boundary": within,
        "at_boundary": rate == MAX_DISCOUNT_RATE,
    }


def tax_check(taxable_base, tax_amount=None, expected_tax=None) -> dict:
    base = money(taxable_base)
    if base is None:
        raise ReconciliationError("tax check requires a taxable base")
    if base < 0:
        raise ReconciliationError("taxable base cannot be negative")
    tax = _require_non_negative(tax_amount, "tax")
    expected = _require_non_negative(expected_tax, "expected tax")
    variance = tax - expected
    rate = (tax / base) if base > 0 else (Decimal("0.00") if tax == 0 else None)
    within = abs(variance) <= VARIANCE_TOLERANCE
    if rate is not None and rate > MAX_TAX_RATE:
        within = False
    if base == 0 and tax > 0:
        within = False
    return {
        "tax": tax,
        "expected_tax": expected,
        "variance": variance,
        "tax_rate": rate,
        "within_boundary": within,
        "at_tolerance": abs(variance) == VARIANCE_TOLERANCE,
    }


def reconcile(ledger: dict) -> dict:
    posted = posted_buckets(ledger)
    quotes = quote_buckets(ledger)
    return {
        "posted_gross": posted["posted_gross"],
        "posted_credits": posted["posted_credits"],
        "posted_net": posted["posted_net"],
        "posted": posted,
        "quotes": quotes,
        "leakage": posted["leakage"] + quotes["leakage"],
    }
