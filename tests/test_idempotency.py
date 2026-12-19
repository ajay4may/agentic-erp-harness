"""Tests proving agent retries never duplicate sales orders or double-reserve inventory."""

from __future__ import annotations

import unittest

from erp_backend.db import SyntheticERPDatabase


class TestOrderIdempotency(unittest.TestCase):
    def setUp(self) -> None:
        self.db = SyntheticERPDatabase(":memory:")

    def tearDown(self) -> None:
        self.db.close()

    def test_retrying_order_creation_is_strictly_idempotent(self) -> None:
        before = self.db.check_inventory("SKU-VALVE-200")
        assert before is not None
        initial_reserved = before["qty_reserved"]

        lines_attempt_1 = [
            {"sku": "SKU-VALVE-200", "quantity": 1, "uom": "CASE"},
            {"sku": "SKU-GASKET-10", "quantity": 2, "uom": "BOX"},
        ]
        # Same semantic PO with shuffled line ordering and extra whitespace/casing
        lines_attempt_2 = [
            {"sku": "sku-gasket-10 ", "quantity": 2, "uom": "box"},
            {"sku": "SKU-VALVE-200", "quantity": 1, "uom": "CASE"},
        ]

        first = self.db.create_sales_order_draft("CUST-1001", "PO-RETRY-01", lines_attempt_1)
        second = self.db.create_sales_order_draft("cust-1001", " po-retry-01 ", lines_attempt_2)
        third = self.db.create_sales_order_draft("CUST-1001", "PO-RETRY-01", lines_attempt_1)

        self.assertFalse(first["idempotent_replay"])
        self.assertTrue(second["idempotent_replay"])
        self.assertTrue(third["idempotent_replay"])
        self.assertEqual(first["order_id"], second["order_id"])
        self.assertEqual(first["order_id"], third["order_id"])

        # Exactly one order row persisted
        order_count = self.db.conn.execute("SELECT COUNT(*) FROM sales_orders").fetchone()[0]
        self.assertEqual(order_count, 1)

        # Inventory reserved exactly once (1 CASE = 24 EA)
        after = self.db.check_inventory("SKU-VALVE-200")
        assert after is not None
        self.assertEqual(after["qty_reserved"], initial_reserved + 24)
        self.assertEqual(after["row_version"], before["row_version"] + 1)


if __name__ == "__main__":
    unittest.main()
