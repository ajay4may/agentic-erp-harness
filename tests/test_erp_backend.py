"""Tests for synthetic ERP relational schema, pricing precedence, UoM math, and SQL query plans."""

from __future__ import annotations

import unittest

from erp_backend.db import SyntheticERPDatabase
from erp_backend.performance_guards import inspect_query_plan


class TestERPBackendAndSQLPerformance(unittest.TestCase):
    def setUp(self) -> None:
        self.db = SyntheticERPDatabase(":memory:")

    def tearDown(self) -> None:
        self.db.close()

    def test_contract_and_tier_pricing_precedence(self) -> None:
        # Precedence 1: Customer-specific contract price ($108 vs $120 list)
        contract_line = self.db.resolve_sku_and_uom(
            sku="SKU-VALVE-200", quantity=2, uom="CASE", customer_id="CUST-1001"
        )
        assert contract_line is not None
        self.assertEqual(contract_line.base_qty_ea, 48)
        self.assertEqual(contract_line.unit_price_ea, 108.00)
        self.assertEqual(contract_line.pricing_source, "CONTRACT_PRICE")

        # Precedence 2: Tier discount (MID_MARKET 2% off $120 = $117.60)
        tier_line = self.db.resolve_sku_and_uom(
            sku="SKU-VALVE-200", quantity=1, uom="BOX", customer_id="CUST-1002"
        )
        assert tier_line is not None
        self.assertEqual(tier_line.base_qty_ea, 6)
        self.assertEqual(tier_line.unit_price_ea, 117.60)
        self.assertEqual(tier_line.pricing_source, "TIER_DISCOUNT_MID_MARKET")

        # Precedence 3: Standard list price ($120)
        list_line = self.db.resolve_sku_and_uom(
            sku="SKU-VALVE-200", quantity=1, uom="EA", customer_id="CUST-1004"
        )
        assert list_line is not None
        self.assertEqual(list_line.unit_price_ea, 120.00)
        self.assertEqual(list_line.pricing_source, "LIST_PRICE")

    def test_hot_erp_queries_use_indexes_and_avoid_full_table_scans(self) -> None:
        hot_queries = [
            (
                "SELECT * FROM customers WHERE name = ? COLLATE NOCASE AND status = ?",
                ("Apex Industrial Supply", "ACTIVE"),
            ),
            (
                "SELECT sku, qty_on_hand, qty_reserved FROM items WHERE warehouse = ? AND sku = ?",
                ("WH-EAST-01", "SKU-VALVE-200"),
            ),
            (
                "SELECT * FROM sales_orders WHERE customer_id = ? AND external_po_number = ?",
                ("CUST-1001", "PO-1"),
            ),
            (
                "SELECT * FROM sales_orders WHERE idempotency_key = ?",
                ("dummy-key",),
            ),
        ]
        for sql, params in hot_queries:
            plan = inspect_query_plan(self.db.conn, sql, params)
            self.assertTrue(plan.uses_index, f"Expected index usage for {sql}; got {plan.details}")
            self.assertFalse(
                plan.has_full_table_scan,
                f"Unexpected full table scan for {sql}; got {plan.details}",
            )


if __name__ == "__main__":
    unittest.main()
