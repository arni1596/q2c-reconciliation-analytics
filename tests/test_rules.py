from src.q2c import build_batch, generate_invoices


def test_generator_is_deterministic():
    assert generate_invoices(20) == generate_invoices(20)


def test_every_finding_points_at_an_invoice():
    batch = build_batch(500)
    invoice_ids = {row["invoice_id"] for row in batch["invoices"]}
    assert batch["exceptions"]
    assert all(row["invoice_id"] in invoice_ids for row in batch["exceptions"])
