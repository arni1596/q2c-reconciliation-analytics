"""Pandera schemas for the synthetic quote-to-invoice exports."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

RULES = tuple(f"R{index:02d}" for index in range(1, 11))
CERTAINTIES = ("confirmed", "potential", "informational")
SEVERITIES = ("high", "medium", "info")

exceptions_schema = DataFrameSchema(
    {
        "exception_id": Column(str, Check.str_matches(r"^\d+-R\d{2}$"), unique=True),
        "order_id": Column(int, Check.in_range(1, 13)),
        "rule": Column(str, Check.isin(RULES)),
        "issue": Column(str, Check.str_length(min_value=1)),
        "certainty": Column(str, Check.isin(CERTAINTIES)),
        "severity": Column(str, Check.isin(SEVERITIES)),
        "exposure": Column(float, Check.ge(0), nullable=True),
        "disposition": Column(str, Check.str_length(min_value=1)),
    },
    strict=True,
    coerce=True,
)

reconciliation_schema = DataFrameSchema(
    {
        "source": Column(str, Check.str_length(min_value=1)),
        "posted_gross": Column(float, Check.ge(0)),
        "posted_credits": Column(float, Check.ge(0)),
        "posted_net": Column(float),
        "quote_input": Column(float, Check.ge(0)),
        "quote_matched": Column(float, Check.ge(0)),
        "quote_variance": Column(float, Check.ge(0)),
        "quote_zero": Column(float, Check.ge(0)),
        "quote_unresolved": Column(float, Check.ge(0)),
        "leakage": Column(float, Check.eq(0)),
        "finding_count": Column(int, Check.ge(0)),
        "confirmed_exposure": Column(float, Check.ge(0)),
    },
    strict=True,
    coerce=True,
)


def validate_exceptions(frame: pd.DataFrame) -> pd.DataFrame:
    checked = exceptions_schema.validate(frame, lazy=True)
    expected = checked["order_id"].astype(str) + "-" + checked["rule"]
    if not checked["exception_id"].eq(expected).all():
        raise pa.errors.SchemaError(
            exceptions_schema,
            checked,
            "exception_id must be order_id-rule",
        )
    return checked


def validate_reconciliation(frame: pd.DataFrame) -> pd.DataFrame:
    checked = reconciliation_schema.validate(frame, lazy=True)
    row = checked.iloc[0]
    posted_net = round(float(row["posted_gross"]) - float(row["posted_credits"]), 2)
    if round(float(row["posted_net"]), 2) != posted_net:
        raise pa.errors.SchemaError(
            reconciliation_schema,
            checked,
            "posted_net must equal posted_gross minus posted_credits",
        )
    quote_total = round(
        float(row["quote_matched"])
        + float(row["quote_variance"])
        + float(row["quote_zero"])
        + float(row["quote_unresolved"]),
        2,
    )
    if quote_total != round(float(row["quote_input"]), 2):
        raise pa.errors.SchemaError(
            reconciliation_schema,
            checked,
            "quote buckets must partition quote_input",
        )
    return checked
