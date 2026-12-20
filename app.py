"""Quote-to-invoice exception triage.

Connects to local study files when they exist, otherwise uses the fictional
13-order sample that matches the original PostgreSQL investigation.
"""

from __future__ import annotations

import sqlite3
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
SQLITE_CANDIDATES = (
    ROOT / "data" / "q2i.sqlite",
    ROOT / "q2i.sqlite",
    ROOT / "outputs" / "q2i.sqlite",
)
CSV_CANDIDATES = (
    ROOT / "outputs" / "exceptions.csv",
    ROOT / "data" / "exceptions.csv",
    ROOT / "exceptions.csv",
)

OPEN = "Open"
APPROVED = "Approved override"
REJECTED = "Rejected"
AUTO = "Auto classified"

RULE_LABELS = {
    "R01": "Quote / order amount",
    "R02": "Schedule frequency",
    "R03": "Amendment proration",
    "R04": "Unbilled usage",
    "R05": "Repeated charge",
    "R06": "Missing schedule",
    "R07": "Zero-dollar quote",
    "R08": "Non-standard terms",
    "R09": "Posted credit",
    "R10": "Missing evidence",
}


def money(value) -> Decimal | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def money_text(value) -> str:
    amount = money(value)
    if amount is None:
        return "—"
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def parse_date(value) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value)[:10])


def sample_ledger() -> dict:
    """Fictional 13-order study from sql/fixtures.sql."""
    quote_lines = []
    contracts = []
    orders = []
    order_lines = []
    schedules = []
    invoices = []
    for n in range(1, 14):
        amount = Decimal("0.00") if n == 7 else Decimal("100.00")
        quote_lines.append({"id": n, "quote_id": n, "amount": amount})
        contracts.append(
            {
                "id": n,
                "quote_id": n,
                "frequency": "monthly",
                "standard": n != 8,
            }
        )
        orders.append({"id": n, "contract_id": n, "account": f"Fictional account {n}"})
        order_amount = None if n == 10 else (Decimal("125.00") if n == 1 else amount)
        order_lines.append(
            {
                "id": n,
                "order_id": n,
                "quote_line_id": 12 if n == 13 else n,
                "amount": order_amount,
            }
        )
        if n != 6:
            schedules.append(
                {
                    "id": n,
                    "order_line_id": n,
                    "frequency": "annual" if n == 2 else "monthly",
                    "period_start": date(2026, 1, 1),
                    "period_end": date(2026, 2, 1),
                }
            )
        invoices.append({"id": n, "order_id": n, "posted": True})

    return {
        "quote_line": quote_lines,
        "contract": contracts,
        "amendment": [
            {
                "id": 1,
                "contract_id": 3,
                "monthly_delta": Decimal("62.00"),
                "effective_on": date(2026, 1, 17),
                "approved": True,
            }
        ],
        "sales_order": orders,
        "order_line": order_lines,
        "billing_schedule": schedules,
        "usage_charge": [
            {"id": 1, "order_id": 4, "amount": Decimal("42.00"), "verified": True},
            {"id": 2, "order_id": 11, "amount": Decimal("22.00"), "verified": False},
        ],
        "invoice": invoices,
        "invoice_line": [
            {
                "id": 1,
                "invoice_id": 3,
                "order_line_id": 3,
                "usage_id": None,
                "charge_ref": "amendment-1",
                "kind": "proration",
                "amount": Decimal("20.00"),
            },
            {
                "id": 2,
                "invoice_id": 5,
                "order_line_id": 5,
                "usage_id": None,
                "charge_ref": "subscription-Jan",
                "kind": "subscription",
                "amount": Decimal("100.00"),
            },
            {
                "id": 3,
                "invoice_id": 5,
                "order_line_id": 5,
                "usage_id": None,
                "charge_ref": "subscription-Jan",
                "kind": "subscription",
                "amount": Decimal("100.00"),
            },
            {
                "id": 4,
                "invoice_id": 9,
                "order_line_id": 9,
                "usage_id": None,
                "charge_ref": "subscription-Jan",
                "kind": "subscription",
                "amount": Decimal("100.00"),
            },
        ],
        "credit_adjustment": [
            {
                "id": 1,
                "invoice_line_id": 4,
                "amount": Decimal("100.00"),
                "posted": True,
            }
        ],
    }


def _rows(conn: sqlite3.Connection, table: str) -> list[dict]:
    frame = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    records = frame.to_dict(orient="records")
    cleaned = []
    for row in records:
        item = {}
        for key, value in row.items():
            if pd.isna(value):
                item[key] = None
            elif key in {"amount", "monthly_delta"}:
                item[key] = money(value)
            elif key in {"period_start", "period_end", "effective_on"}:
                item[key] = parse_date(value)
            elif key in {"standard", "approved", "verified", "posted"}:
                item[key] = bool(value)
            else:
                item[key] = value
        cleaned.append(item)
    return cleaned


def load_sqlite(path: Path) -> dict:
    tables = (
        "quote_line",
        "contract",
        "amendment",
        "sales_order",
        "order_line",
        "billing_schedule",
        "usage_charge",
        "invoice",
        "invoice_line",
        "credit_adjustment",
    )
    with sqlite3.connect(path) as conn:
        ledger = {table: _rows(conn, table) for table in tables}
        accounts = {
            row["id"]: row["name"]
            for row in pd.read_sql_query("SELECT id, name FROM account", conn).to_dict(
                orient="records"
            )
        }
    for order in ledger["sales_order"]:
        order["account"] = accounts.get(order.get("contract_id"), f"Order {order['id']}")
    return ledger


def write_sqlite(path: Path, ledger: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE account(id integer PRIMARY KEY, name text NOT NULL);
            CREATE TABLE quote_line(id integer PRIMARY KEY, quote_id integer, amount numeric);
            CREATE TABLE contract(id integer PRIMARY KEY, quote_id integer, frequency text, standard integer);
            CREATE TABLE amendment(id integer PRIMARY KEY, contract_id integer, monthly_delta numeric, effective_on text, approved integer);
            CREATE TABLE sales_order(id integer PRIMARY KEY, contract_id integer);
            CREATE TABLE order_line(id integer PRIMARY KEY, order_id integer, quote_line_id integer, amount numeric);
            CREATE TABLE billing_schedule(id integer PRIMARY KEY, order_line_id integer, frequency text, period_start text, period_end text);
            CREATE TABLE usage_charge(id integer PRIMARY KEY, order_id integer, amount numeric, verified integer);
            CREATE TABLE invoice(id integer PRIMARY KEY, order_id integer, posted integer);
            CREATE TABLE invoice_line(id integer PRIMARY KEY, invoice_id integer, order_line_id integer, usage_id integer, charge_ref text, kind text, amount numeric);
            CREATE TABLE credit_adjustment(id integer PRIMARY KEY, invoice_line_id integer, amount numeric, posted integer);
            """
        )
        for n in range(1, 14):
            conn.execute(
                "INSERT INTO account(id, name) VALUES (?, ?)",
                (n, f"Fictional account {n}"),
            )
        for row in ledger["quote_line"]:
            conn.execute(
                "INSERT INTO quote_line VALUES (?, ?, ?)",
                (row["id"], row["quote_id"], str(row["amount"])),
            )
        for row in ledger["contract"]:
            conn.execute(
                "INSERT INTO contract VALUES (?, ?, ?, ?)",
                (row["id"], row["quote_id"], row["frequency"], int(row["standard"])),
            )
        for row in ledger["amendment"]:
            conn.execute(
                "INSERT INTO amendment VALUES (?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["contract_id"],
                    str(row["monthly_delta"]),
                    row["effective_on"].isoformat(),
                    int(row["approved"]),
                ),
            )
        for row in ledger["sales_order"]:
            conn.execute(
                "INSERT INTO sales_order VALUES (?, ?)",
                (row["id"], row["contract_id"]),
            )
        for row in ledger["order_line"]:
            conn.execute(
                "INSERT INTO order_line VALUES (?, ?, ?, ?)",
                (
                    row["id"],
                    row["order_id"],
                    row["quote_line_id"],
                    None if row["amount"] is None else str(row["amount"]),
                ),
            )
        for row in ledger["billing_schedule"]:
            conn.execute(
                "INSERT INTO billing_schedule VALUES (?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["order_line_id"],
                    row["frequency"],
                    row["period_start"].isoformat(),
                    row["period_end"].isoformat(),
                ),
            )
        for row in ledger["usage_charge"]:
            conn.execute(
                "INSERT INTO usage_charge VALUES (?, ?, ?, ?)",
                (row["id"], row["order_id"], str(row["amount"]), int(row["verified"])),
            )
        for row in ledger["invoice"]:
            conn.execute(
                "INSERT INTO invoice VALUES (?, ?, ?)",
                (row["id"], row["order_id"], int(row["posted"])),
            )
        for row in ledger["invoice_line"]:
            conn.execute(
                "INSERT INTO invoice_line VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["invoice_id"],
                    row["order_line_id"],
                    row["usage_id"],
                    row["charge_ref"],
                    row["kind"],
                    str(row["amount"]),
                ),
            )
        for row in ledger["credit_adjustment"]:
            conn.execute(
                "INSERT INTO credit_adjustment VALUES (?, ?, ?, ?)",
                (
                    row["id"],
                    row["invoice_line_id"],
                    str(row["amount"]),
                    int(row["posted"]),
                ),
            )


def load_ledger() -> tuple[dict, str]:
    for path in SQLITE_CANDIDATES:
        if path.exists():
            try:
                return load_sqlite(path), f"SQLite · {path.relative_to(ROOT)}"
            except (sqlite3.Error, ValueError, KeyError, OSError):
                continue
    return sample_ledger(), "Built-in fictional sample"


def detect_exceptions(ledger: dict) -> list[dict]:
    quote_lines = {row["id"]: row for row in ledger["quote_line"]}
    contracts = {row["id"]: row for row in ledger["contract"]}
    orders = {row["id"]: row for row in ledger["sales_order"]}
    order_lines = ledger["order_line"]
    schedules = {row["order_line_id"]: row for row in ledger["billing_schedule"]}
    invoices = {row["id"]: row for row in ledger["invoice"]}
    posted_invoices = {row["id"] for row in ledger["invoice"] if row["posted"]}
    findings: list[dict] = []

    def add(order_id, rule, issue, certainty, severity, exposure, disposition):
        findings.append(
            {
                "order_id": int(order_id),
                "rule": rule,
                "issue": issue,
                "certainty": certainty,
                "severity": severity,
                "exposure": money(exposure),
                "disposition": disposition,
            }
        )

    for line in order_lines:
        order = orders[line["order_id"]]
        contract = contracts[order["contract_id"]]
        quote = quote_lines.get(line["quote_line_id"])
        if quote is None:
            continue
        if (
            quote["quote_id"] == contract["quote_id"]
            and line["amount"] is not None
            and money(line["amount"]) != money(quote["amount"])
        ):
            add(
                line["order_id"],
                "R01",
                "Contract-linked quote and order amounts differ",
                "confirmed",
                "high",
                abs(money(line["amount"]) - money(quote["amount"])),
                "human approval",
            )
        schedule = schedules.get(line["id"])
        if (
            contract["standard"]
            and schedule is not None
            and schedule["frequency"] != contract["frequency"]
        ):
            add(
                line["order_id"],
                "R02",
                "Schedule frequency differs from contract",
                "confirmed",
                "high",
                None,
                "human approval",
            )
        if (
            line["amount"] is not None
            and money(line["amount"]) > 0
            and contract["standard"]
            and schedule is None
        ):
            add(
                line["order_id"],
                "R06",
                "Standard order line has no schedule",
                "confirmed",
                "high",
                None,
                "human approval",
            )
        if line["amount"] is None or quote["quote_id"] != contract["quote_id"]:
            add(
                line["order_id"],
                "R10",
                "Missing or contradictory order evidence",
                "potential",
                "high",
                None,
                "unresolved",
            )

    for amendment in ledger["amendment"]:
        if not amendment["approved"]:
            continue
        contract_orders = [
            order
            for order in ledger["sales_order"]
            if order["contract_id"] == amendment["contract_id"]
        ]
        for order in contract_orders:
            lines = [line for line in order_lines if line["order_id"] == order["id"]]
            for line in lines:
                schedule = schedules.get(line["id"])
                if schedule is None:
                    continue
                start = parse_date(schedule["period_start"])
                end = parse_date(schedule["period_end"])
                effective = parse_date(amendment["effective_on"])
                if not (effective >= start and effective < end):
                    continue
                period_days = Decimal((end - start).days)
                remaining = Decimal((end - effective).days)
                expected = (
                    money(amendment["monthly_delta"]) * remaining / period_days
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                billed = Decimal("0.00")
                for invoice_line in ledger["invoice_line"]:
                    invoice = invoices.get(invoice_line["invoice_id"])
                    if (
                        invoice
                        and invoice["posted"]
                        and invoice["order_id"] == order["id"]
                        and invoice_line["order_line_id"] == line["id"]
                        and invoice_line["kind"] == "proration"
                        and invoice_line["charge_ref"] == f"amendment-{amendment['id']}"
                    ):
                        billed += money(invoice_line["amount"])
                if expected != billed:
                    add(
                        order["id"],
                        "R03",
                        "Approved mid-term amendment proration differs",
                        "confirmed",
                        "high",
                        abs(expected - billed),
                        "human approval",
                    )

    invoiced_usage = set()
    for invoice_line in ledger["invoice_line"]:
        invoice = invoices.get(invoice_line["invoice_id"])
        if invoice and invoice["posted"] and invoice_line["usage_id"] is not None:
            invoiced_usage.add((invoice["order_id"], invoice_line["usage_id"]))
    for usage in ledger["usage_charge"]:
        if (usage["order_id"], usage["id"]) in invoiced_usage:
            continue
        verified = bool(usage["verified"])
        add(
            usage["order_id"],
            "R04",
            "Usage has no posted invoice line",
            "confirmed" if verified else "potential",
            "high" if verified else "medium",
            usage["amount"] if verified else None,
            "human approval" if verified else "unresolved",
        )

    groups: dict[tuple, list] = {}
    for invoice_line in ledger["invoice_line"]:
        invoice = invoices.get(invoice_line["invoice_id"])
        if not invoice or not invoice["posted"] or not invoice_line["charge_ref"]:
            continue
        key = (
            invoice["order_id"],
            invoice_line["order_line_id"],
            invoice_line["charge_ref"],
            invoice_line["kind"],
            money(invoice_line["amount"]),
        )
        groups.setdefault(key, []).append(invoice_line)
    for key, rows in groups.items():
        if len(rows) > 1:
            add(
                key[0],
                "R05",
                "Repeated posted charge needs review",
                "potential",
                "high",
                (len(rows) - 1) * key[4],
                "human approval",
            )

    for order in ledger["sales_order"]:
        contract = contracts[order["contract_id"]]
        quotes = [
            row for row in ledger["quote_line"] if row["quote_id"] == contract["quote_id"]
        ]
        if any(money(row["amount"]) == 0 for row in quotes):
            add(
                order["id"],
                "R07",
                "Zero-dollar quote preserved",
                "informational",
                "info",
                None,
                "auto classify",
            )
        if not contract["standard"]:
            add(
                order["id"],
                "R08",
                "Non-standard billing terms need evidence",
                "potential",
                "medium",
                None,
                "unresolved",
            )

    lines_by_id = {row["id"]: row for row in ledger["invoice_line"]}
    for credit in ledger["credit_adjustment"]:
        line = lines_by_id.get(credit["invoice_line_id"])
        if not line or not credit["posted"]:
            continue
        invoice = invoices.get(line["invoice_id"])
        if invoice and invoice["posted"]:
            add(
                invoice["order_id"],
                "R09",
                "Posted credit retained as a separate entry",
                "informational",
                "info",
                None,
                "auto classify",
            )

    findings.sort(key=lambda row: (row["rule"], row["order_id"]))
    return findings


def reconciliation(ledger: dict) -> dict:
    invoices = {row["id"]: row for row in ledger["invoice"]}
    posted_gross = sum(
        (
            money(line["amount"])
            for line in ledger["invoice_line"]
            if invoices.get(line["invoice_id"], {}).get("posted")
        ),
        Decimal("0.00"),
    )
    lines = {row["id"]: row for row in ledger["invoice_line"]}
    posted_credits = sum(
        (
            money(credit["amount"])
            for credit in ledger["credit_adjustment"]
            if credit["posted"]
            and invoices.get(lines.get(credit["invoice_line_id"], {}).get("invoice_id"), {}).get(
                "posted"
            )
        ),
        Decimal("0.00"),
    )
    return {
        "posted_gross": posted_gross,
        "posted_credits": posted_credits,
        "posted_net": posted_gross - posted_credits,
    }


def default_status(finding: dict) -> str:
    if finding["disposition"] == "auto classify":
        return AUTO
    return OPEN


def finding_key(finding: dict) -> str:
    return f"{finding['order_id']}:{finding['rule']}"


def apply_status(findings: list[dict], decisions: dict) -> list[dict]:
    rows = []
    for finding in findings:
        row = deepcopy(finding)
        row["status"] = decisions.get(finding_key(finding), default_status(finding))
        row["key"] = finding_key(finding)
        rows.append(row)
    return rows


def kpis(rows: list[dict], order_count: int) -> dict:
    open_rows = [row for row in rows if row["status"] == OPEN]
    quantified = [row["exposure"] for row in open_rows if row["exposure"] is not None]
    flagged_orders = {row["order_id"] for row in open_rows}
    clean = order_count - len(flagged_orders)
    return {
        "revenue_at_risk": sum(quantified, Decimal("0.00")),
        "open_exceptions": len(open_rows),
        "clean_match_rate": (clean / order_count) if order_count else 0,
        "avg_variance": (
            (sum(quantified, Decimal("0.00")) / len(quantified)) if quantified else None
        ),
    }


def order_evidence(ledger: dict, order_id: int) -> dict:
    order = next(row for row in ledger["sales_order"] if row["id"] == order_id)
    contract = next(row for row in ledger["contract"] if row["id"] == order["contract_id"])
    lines = [row for row in ledger["order_line"] if row["order_id"] == order_id]
    quote_ids = {line["quote_line_id"] for line in lines}
    quotes = [row for row in ledger["quote_line"] if row["id"] in quote_ids]
    contract_quotes = [
        row for row in ledger["quote_line"] if row["quote_id"] == contract["quote_id"]
    ]
    schedules = [
        row
        for row in ledger["billing_schedule"]
        if row["order_line_id"] in {line["id"] for line in lines}
    ]
    invoices = [row for row in ledger["invoice"] if row["order_id"] == order_id]
    invoice_ids = {row["id"] for row in invoices}
    invoice_lines = [
        row for row in ledger["invoice_line"] if row["invoice_id"] in invoice_ids
    ]
    usage = [row for row in ledger["usage_charge"] if row["order_id"] == order_id]
    amendments = [
        row for row in ledger["amendment"] if row["contract_id"] == contract["id"]
    ]
    credits = [
        row
        for row in ledger["credit_adjustment"]
        if row["invoice_line_id"] in {line["id"] for line in invoice_lines}
    ]
    return {
        "order": order,
        "contract": contract,
        "order_lines": lines,
        "linked_quotes": quotes,
        "contract_quotes": contract_quotes,
        "schedules": schedules,
        "invoices": invoices,
        "invoice_lines": invoice_lines,
        "usage": usage,
        "amendments": amendments,
        "credits": credits,
    }


def expected_uat() -> list[tuple]:
    return [
        (1, "R01", "confirmed", Decimal("25.00"), "human approval"),
        (2, "R02", "confirmed", None, "human approval"),
        (3, "R03", "confirmed", Decimal("10.00"), "human approval"),
        (4, "R04", "confirmed", Decimal("42.00"), "human approval"),
        (11, "R04", "potential", None, "unresolved"),
        (5, "R05", "potential", Decimal("100.00"), "human approval"),
        (6, "R06", "confirmed", None, "human approval"),
        (7, "R07", "informational", None, "auto classify"),
        (8, "R08", "potential", None, "unresolved"),
        (9, "R09", "informational", None, "auto classify"),
        (10, "R10", "potential", None, "unresolved"),
        (13, "R10", "potential", None, "unresolved"),
    ]


def run_uat(ledger: dict | None = None) -> None:
    ledger = ledger or sample_ledger()
    findings = detect_exceptions(ledger)
    actual = {
        (row["order_id"], row["rule"]): (
            row["certainty"],
            row["exposure"],
            row["disposition"],
        )
        for row in findings
    }
    expected = {
        (order_id, rule): (certainty, exposure, disposition)
        for order_id, rule, certainty, exposure, disposition in expected_uat()
    }
    if actual != expected:
        raise AssertionError(f"UAT mismatch.\nexpected={expected}\nactual={actual}")
    if any(row["order_id"] == 12 for row in findings):
        raise AssertionError("Clean order 12 was flagged")
    totals = reconciliation(ledger)
    if totals["posted_gross"] != Decimal("320.00") or totals["posted_credits"] != Decimal(
        "100.00"
    ):
        raise AssertionError(f"Posted history changed: {totals}")
    if totals["posted_net"] != Decimal("220.00"):
        raise AssertionError(f"Posted net mismatch: {totals}")


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

html, body, [data-testid="stAppViewContainer"], .stApp {
  background: #09090b !important;
  color: #fafafa !important;
  font-family: "IBM Plex Sans", sans-serif !important;
}
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer, header {
  display: none !important;
  visibility: hidden !important;
}
[data-testid="stAppViewContainer"] > .main { padding-top: 1.25rem; }
.block-container { padding-top: 1.4rem !important; max-width: 1440px; }
h1, h2, h3, p, label, span, div { font-family: "IBM Plex Sans", sans-serif; }
.q2i-kicker {
  color: #a1a1aa;
  font-size: 0.75rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin: 0 0 0.35rem 0;
}
.q2i-title {
  font-size: 1.55rem;
  font-weight: 600;
  letter-spacing: -0.03em;
  margin: 0;
}
.q2i-sub {
  color: #a1a1aa;
  margin: 0.35rem 0 1.1rem 0;
  font-size: 0.95rem;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.kpi-card, .panel, .compare-card {
  background: #18181b;
  border: 1px solid #27272a;
  border-radius: 10px;
}
.kpi-card { padding: 14px 16px; }
.kpi-label { color: #a1a1aa; font-size: 0.78rem; margin-bottom: 8px; }
.kpi-value {
  font-family: "IBM Plex Mono", monospace;
  font-variant-numeric: tabular-nums;
  font-size: 1.45rem;
  font-weight: 500;
  letter-spacing: -0.03em;
}
.kpi-note { color: #71717a; font-size: 0.75rem; margin-top: 6px; }
.panel { padding: 14px; }
.panel h3, .compare-card h3 {
  margin: 0 0 10px 0;
  font-size: 0.92rem;
  font-weight: 600;
}
.money, .mono {
  font-family: "IBM Plex Mono", monospace;
  font-variant-numeric: tabular-nums;
}
.status-open { color: #fb7185; }
.status-approved { color: #34d399; }
.status-rejected { color: #fb7185; }
.status-auto { color: #a1a1aa; }
.sev-high { color: #fb7185; }
.sev-medium { color: #fbbf24; }
.sev-info { color: #34d399; }
.compare-wrap {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.compare-card { padding: 12px; }
.compare-card .side {
  color: #a1a1aa;
  font-size: 0.72rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-bottom: 8px;
}
.field {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 7px 0;
  border-bottom: 1px solid #27272a;
  font-size: 0.86rem;
}
.field:last-child { border-bottom: 0; }
.field span:first-child { color: #a1a1aa; }
.mismatch { color: #fb7185; }
.match { color: #34d399; }
.watch { color: #fbbf24; }
.note {
  color: #a1a1aa;
  font-size: 0.82rem;
  line-height: 1.45;
  margin-top: 10px;
}
div[data-testid="stSelectbox"] label, div[data-testid="stMultiSelect"] label {
  color: #a1a1aa !important;
  font-size: 0.78rem !important;
}
.stButton > button {
  border-radius: 8px;
  border: 1px solid #27272a;
  background: #18181b;
  color: #fafafa;
  font-weight: 500;
}
.stButton > button[kind="primary"] {
  background: #052e1c;
  border-color: #065f46;
  color: #6ee7b7;
}
.stButton > button[kind="secondary"] {
  background: #3f1219;
  border-color: #9f1239;
  color: #fda4af;
}
[data-testid="stDataFrame"] { border: 1px solid #27272a; border-radius: 10px; }
@media (max-width: 900px) {
  .kpi-grid, .compare-wrap { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 640px) {
  .kpi-grid, .compare-wrap { grid-template-columns: 1fr; }
}
</style>
"""


def render_kpis(metrics: dict) -> None:
    avg = money_text(metrics["avg_variance"]) if metrics["avg_variance"] is not None else "—"
    html = f"""
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Revenue at Risk</div>
        <div class="kpi-value">{money_text(metrics["revenue_at_risk"])}</div>
        <div class="kpi-note">Open quantified exposure</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Open Exceptions</div>
        <div class="kpi-value">{metrics["open_exceptions"]}</div>
        <div class="kpi-note">Awaiting a review decision</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Clean Match Rate</div>
        <div class="kpi-value">{metrics["clean_match_rate"]:.1%}</div>
        <div class="kpi-note">Orders with no open flags</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Avg Variance</div>
        <div class="kpi-value">{avg}</div>
        <div class="kpi-note">Mean open quantified variance</div>
      </div>
    </div>
    """
    st.markdown(html, unsafe_allow_html=True)


def exposure_chart(rows: list[dict]) -> go.Figure:
    frame = pd.DataFrame(rows)
    open_rows = frame[frame["status"] == OPEN]
    grouped = (
        open_rows.dropna(subset=["exposure"])
        .groupby("rule", as_index=False)["exposure"]
        .sum()
    )
    fig = go.Figure()
    if grouped.empty:
        fig.add_annotation(
            text="No open quantified exposure",
            showarrow=False,
            font=dict(color="#a1a1aa", size=13),
        )
    else:
        fig.add_bar(
            x=grouped["rule"],
            y=[float(value) for value in grouped["exposure"]],
            marker_color="#34d399",
            hovertemplate="%{x}: $%{y:.2f}<extra></extra>",
        )
    fig.update_layout(
        paper_bgcolor="#18181b",
        plot_bgcolor="#18181b",
        font=dict(color="#a1a1aa", family="IBM Plex Sans"),
        margin=dict(l=8, r=8, t=8, b=8),
        height=180,
        xaxis=dict(showgrid=False, color="#a1a1aa"),
        yaxis=dict(gridcolor="#27272a", zeroline=False, tickprefix="$", color="#a1a1aa"),
    )
    return fig


def field_html(label: str, value: str, tone: str = "") -> str:
    klass = f" {tone}" if tone else ""
    return f'<div class="field"><span>{label}</span><span class="mono{klass}">{value}</span></div>'


def comparison_html(evidence: dict, finding: dict) -> str:
    quote_amount = (
        money_text(evidence["contract_quotes"][0]["amount"])
        if evidence["contract_quotes"]
        else "—"
    )
    order_amount = (
        money_text(evidence["order_lines"][0]["amount"])
        if evidence["order_lines"]
        else "—"
    )
    quote_tone = "mismatch" if finding["rule"] == "R01" else ""
    freq_contract = evidence["contract"]["frequency"]
    freq_schedule = (
        evidence["schedules"][0]["frequency"] if evidence["schedules"] else "missing"
    )
    freq_tone = "mismatch" if finding["rule"] in {"R02", "R06"} else ""
    posted = sum(
        (money(line["amount"]) for line in evidence["invoice_lines"]), Decimal("0.00")
    )
    credits = sum((money(row["amount"]) for row in evidence["credits"]), Decimal("0.00"))
    usage = (
        ", ".join(
            f"{money_text(row['amount'])}{' verified' if row['verified'] else ' unverified'}"
            for row in evidence["usage"]
        )
        or "None"
    )
    invoice_ids = ", ".join(str(row["id"]) for row in evidence["invoices"]) or "None"
    charge_refs = (
        ", ".join(
            f"{line['charge_ref'] or '—'} {money_text(line['amount'])}"
            for line in evidence["invoice_lines"]
        )
        or "No posted lines"
    )
    amendment = "None"
    if evidence["amendments"]:
        item = evidence["amendments"][0]
        amendment = (
            f"{money_text(item['monthly_delta'])} from {item['effective_on']}"
        )
    quote_side = "".join(
        [
            field_html("Account", evidence["order"].get("account", "—")),
            field_html("Contract quote", quote_amount, quote_tone),
            field_html("Order amount", order_amount, quote_tone),
            field_html("Contract cadence", freq_contract, freq_tone),
            field_html("Standard terms", "Yes" if evidence["contract"]["standard"] else "No"),
            field_html("Amendment", amendment, "watch" if finding["rule"] == "R03" else ""),
            field_html("Usage", usage, "watch" if finding["rule"] == "R04" else ""),
        ]
    )
    invoice_side = "".join(
        [
            field_html("Invoice", invoice_ids),
            field_html("Posted lines", charge_refs, "mismatch" if finding["rule"] == "R05" else ""),
            field_html("Posted gross", money_text(posted)),
            field_html("Posted credits", money_text(credits), "match" if finding["rule"] == "R09" else ""),
            field_html("Schedule", freq_schedule, freq_tone),
            field_html(
                "Linked quote line",
                str(evidence["order_lines"][0]["quote_line_id"])
                if evidence["order_lines"]
                else "—",
                "mismatch" if finding["rule"] == "R10" else "",
            ),
            field_html("Exposure", money_text(finding["exposure"])),
        ]
    )
    return f"""
    <div class="compare-wrap">
      <div class="compare-card">
        <div class="side">Quote and contract</div>
        {quote_side}
      </div>
      <div class="compare-card">
        <div class="side">Invoice and posting</div>
        {invoice_side}
      </div>
    </div>
    <p class="note">{finding["issue"]}. Certainty {finding["certainty"]}. Original disposition: {finding["disposition"]}. Posted invoices and credits stay unchanged.</p>
    """


def main() -> None:
    st.set_page_config(
        page_title="Quote-to-invoice review",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CSS, unsafe_allow_html=True)

    if "decisions" not in st.session_state:
        st.session_state.decisions = {}
    if "selected_key" not in st.session_state:
        st.session_state.selected_key = None

    ledger, source = load_ledger()
    try:
        findings = detect_exceptions(ledger)
        run_uat(ledger if source.startswith("Built-in") else sample_ledger())
        load_error = None
    except Exception as exc:  # noqa: BLE001 - surface loader/rule failures in the UI
        findings = detect_exceptions(sample_ledger())
        ledger = sample_ledger()
        source = "Built-in fictional sample"
        load_error = str(exc)

    csv_note = None
    for path in CSV_CANDIDATES:
        if path.exists():
            csv_note = path.relative_to(ROOT).as_posix()
            break

    rows = apply_status(findings, st.session_state.decisions)
    order_count = len(ledger["sales_order"])

    st.markdown('<p class="q2i-kicker">Revenue operations</p>', unsafe_allow_html=True)
    st.markdown('<h1 class="q2i-title">Quote-to-invoice review</h1>', unsafe_allow_html=True)
    st.markdown(
        f'<p class="q2i-sub">Triage confirmed, potential, and informational findings against quote, order, and posted invoice evidence. Source: {source}.'
        + (f" Findings file present: {csv_note}." if csv_note else "")
        + " Sample records are fictional.</p>",
        unsafe_allow_html=True,
    )
    if load_error:
        st.warning(f"Live files could not be evaluated ({load_error}). Showing the built-in sample.")

    render_kpis(kpis(rows, order_count))

    type_options = ["All types"] + [f"{rule} · {label}" for rule, label in RULE_LABELS.items()]
    status_options = ["All statuses", OPEN, APPROVED, REJECTED, AUTO]
    filter_cols = st.columns([1.3, 1.1, 1.4, 0.8])
    with filter_cols[0]:
        type_choice = st.selectbox("Exception type", type_options)
    with filter_cols[1]:
        status_choice = st.selectbox("Status", status_options)
    with filter_cols[2]:
        st.plotly_chart(exposure_chart(rows), width="stretch", config={"displayModeBar": False})
    with filter_cols[3]:
        st.write("")
        if st.button("Reset decisions", width="stretch"):
            st.session_state.decisions = {}
            st.rerun()

    filtered = rows
    if type_choice != "All types":
        rule = type_choice.split(" · ", 1)[0]
        filtered = [row for row in filtered if row["rule"] == rule]
    if status_choice != "All statuses":
        filtered = [row for row in filtered if row["status"] == status_choice]

    left, right = st.columns([1.15, 1], gap="medium")
    with left:
        st.markdown('<div class="panel"><h3>Flagged invoices</h3></div>', unsafe_allow_html=True)
        if not filtered:
            st.info("No exceptions match the current filters.")
            selected = None
        else:
            table = pd.DataFrame(
                [
                    {
                        "Order": row["order_id"],
                        "Rule": row["rule"],
                        "Finding": row["issue"],
                        "Certainty": row["certainty"],
                        "Severity": row["severity"],
                        "Exposure": None if row["exposure"] is None else float(row["exposure"]),
                        "Status": row["status"],
                    }
                    for row in filtered
                ]
            )
            event = st.dataframe(
                table,
                hide_index=True,
                width="stretch",
                height=460,
                on_select="rerun",
                selection_mode="single-row",
                key="exception_table",
                column_config={
                    "Exposure": st.column_config.NumberColumn("Exposure", format="$%.2f"),
                    "Order": st.column_config.NumberColumn("Order", format="%d"),
                },
                placeholder="—",
            )
            selected_rows = event.selection.rows if event and event.selection else []
            if selected_rows:
                st.session_state.selected_key = filtered[selected_rows[0]]["key"]
            keys = {row["key"] for row in filtered}
            if st.session_state.selected_key not in keys:
                st.session_state.selected_key = filtered[0]["key"]
            selected = next(row for row in filtered if row["key"] == st.session_state.selected_key)

    with right:
        st.markdown('<div class="panel"><h3>Quote vs invoice</h3></div>', unsafe_allow_html=True)
        if selected is None:
            st.info("Select a flagged invoice to compare quote and posting evidence.")
        else:
            evidence = order_evidence(ledger, selected["order_id"])
            st.markdown(comparison_html(evidence, selected), unsafe_allow_html=True)
            status_class = {
                OPEN: "status-open",
                APPROVED: "status-approved",
                REJECTED: "status-rejected",
                AUTO: "status-auto",
            }[selected["status"]]
            st.markdown(
                f'<p class="note">Order {selected["order_id"]} · {selected["rule"]} · '
                f'<span class="{status_class}">{selected["status"]}</span></p>',
                unsafe_allow_html=True,
            )
            approve_col, reject_col = st.columns(2)
            disabled = selected["status"] in {APPROVED, REJECTED}
            with approve_col:
                if st.button(
                    "Approve Override",
                    type="primary",
                    width="stretch",
                    disabled=disabled,
                ):
                    st.session_state.decisions[selected["key"]] = APPROVED
                    st.rerun()
            with reject_col:
                if st.button(
                    "Reject Invoice",
                    type="secondary",
                    width="stretch",
                    disabled=disabled,
                ):
                    st.session_state.decisions[selected["key"]] = REJECTED
                    st.rerun()

    totals = reconciliation(ledger)
    st.caption(
        f"Posted gross {money_text(totals['posted_gross'])} · "
        f"credits {money_text(totals['posted_credits'])} · "
        f"net {money_text(totals['posted_net'])}. "
        "Review decisions stay in this session and do not rewrite posted history."
    )


if __name__ == "__main__":
    main()
