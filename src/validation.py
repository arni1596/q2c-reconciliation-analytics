"""Pandera schemas for the quote-to-cash exports."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

from src.q2c import RULES, money

exceptions_schema = DataFrameSchema(
    {
        "exception_id": Column(str, Check.str_matches(r"^Q2C-\d{5}$"), unique=True),
        "invoice_id": Column(str, Check.str_matches(r"^INV-\d+$"), unique=False),
        "order_id": Column(int, Check.ge(1)),
        "rule": Column(str, Check.isin(RULES)),
        "issue": Column(str, Check.str_length(min_value=1)),
        "certainty": Column(str, Check.isin(["confirmed", "potential"])),
        "severity": Column(str, Check.isin(["high", "medium"])),
        "exposure": Column(float, Check.gt(0)),
        "disposition": Column(str, Check.isin(["Open"])),
    },
    strict=True,
    coerce=True,
)

reconciliation_schema = DataFrameSchema(
    {
        "source": Column(str, Check.str_length(min_value=1)),
        "transaction_count": Column(int, Check.ge(1)),
        "posted_gross": Column(float, Check.ge(0)),
        "posted_credits": Column(float, Check.ge(0)),
        "posted_net": Column(float),
        "finding_count": Column(int, Check.ge(0)),
        "confirmed_exposure": Column(float, Check.ge(0)),
        "potential_exposure": Column(float, Check.ge(0)),
    },
    strict=True,
    coerce=True,
)


def validate_exceptions(frame: pd.DataFrame) -> pd.DataFrame:
    return exceptions_schema.validate(frame, lazy=True)


def validate_reconciliation(frame: pd.DataFrame) -> pd.DataFrame:
    checked = reconciliation_schema.validate(frame, lazy=True)
    row = checked.iloc[0]
    posted_net = money(row["posted_gross"]) - money(row["posted_credits"])
    if money(row["posted_net"]) != posted_net:
        raise pa.errors.SchemaError(
            reconciliation_schema,
            checked,
            "posted_net must equal posted_gross minus posted_credits",
        )
    if posted_net < Decimal("0.00"):
        raise pa.errors.SchemaError(
            reconciliation_schema,
            checked,
            "posted_net cannot be negative",
        )
    return checked
