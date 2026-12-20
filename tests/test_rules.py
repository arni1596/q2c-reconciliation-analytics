import unittest
from decimal import Decimal

from app import (
    APPROVED,
    OPEN,
    REJECTED,
    apply_status,
    detect_exceptions,
    kpis,
    reconciliation,
    run_uat,
    sample_ledger,
)


class RuleEngineTests(unittest.TestCase):
    def setUp(self):
        self.ledger = sample_ledger()
        self.findings = detect_exceptions(self.ledger)

    def test_uat_matches_original_study(self):
        run_uat(self.ledger)

    def test_clean_order_and_posted_totals(self):
        self.assertFalse(any(row["order_id"] == 12 for row in self.findings))
        totals = reconciliation(self.ledger)
        self.assertEqual(totals["posted_gross"], Decimal("320.00"))
        self.assertEqual(totals["posted_credits"], Decimal("100.00"))
        self.assertEqual(totals["posted_net"], Decimal("220.00"))

    def test_open_kpis_before_review(self):
        rows = apply_status(self.findings, {})
        metrics = kpis(rows, order_count=13)
        self.assertEqual(metrics["open_exceptions"], 10)
        self.assertEqual(metrics["revenue_at_risk"], Decimal("177.00"))
        self.assertEqual(metrics["avg_variance"], Decimal("44.25"))
        self.assertAlmostEqual(metrics["clean_match_rate"], 3 / 13)

    def test_approve_and_reject_update_open_queue(self):
        decisions = {"1:R01": APPROVED, "5:R05": REJECTED}
        rows = apply_status(self.findings, decisions)
        metrics = kpis(rows, order_count=13)
        self.assertEqual(metrics["open_exceptions"], 8)
        self.assertEqual(metrics["revenue_at_risk"], Decimal("52.00"))
        statuses = {row["key"]: row["status"] for row in rows}
        self.assertEqual(statuses["1:R01"], APPROVED)
        self.assertEqual(statuses["5:R05"], REJECTED)
        self.assertEqual(statuses["7:R07"], "Auto classified")
        self.assertEqual(statuses["2:R02"], OPEN)


if __name__ == "__main__":
    unittest.main()
