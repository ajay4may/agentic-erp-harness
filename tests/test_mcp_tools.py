"""End-to-end tests for the MCP tool facade, ERP ontology resource, and deterministic evals."""

from __future__ import annotations

import unittest

from erp_backend.db import SyntheticERPDatabase
from evals.run_evals import run_deterministic_evals
from mcp_server.tools import ERPToolbox


class TestMCPToolboxAndEvals(unittest.TestCase):
    def setUp(self) -> None:
        self.db = SyntheticERPDatabase(":memory:")
        self.toolbox = ERPToolbox(self.db)

    def tearDown(self) -> None:
        self.db.close()

    def test_ontology_resource_loads_cleanly(self) -> None:
        ontology_yaml = self.toolbox.get_erp_ontology()
        self.assertIn("domain: \"order_to_cash\"", ontology_yaml)
        self.assertIn("max_autonomous_discount_pct", ontology_yaml)

    def test_end_to_end_order_creation_and_escalation(self) -> None:
        customer = self.toolbox.lookup_customer("Apex Industrial Supply")
        self.assertTrue(customer["found"])
        self.assertEqual(customer["customer"]["customer_id"], "CUST-1001")

        created = self.toolbox.validate_and_create_order(
            customer_id="CUST-1001",
            external_po_number="PO-E2E-100",
            lines=[{"sku": "SKU-VALVE-200", "quantity": 1, "uom": "BOX"}],
        )
        self.assertEqual(created["outcome"], "ORDER_CREATED")
        self.assertTrue(created["approved"])
        self.assertIsNotNone(created["order"]["order_id"])

        blocked = self.toolbox.validate_and_create_order(
            customer_id="CUST-1003",
            external_po_number="PO-E2E-101",
            lines=[{"sku": "SKU-GASKET-10", "quantity": 1, "uom": "BOX"}],
        )
        self.assertEqual(blocked["outcome"], "ESCALATED_HITL")
        self.assertIn("CUSTOMER_ON_HOLD", blocked["escalation_codes"])

    def test_golden_eval_suite_passes_100_percent(self) -> None:
        summary = run_deterministic_evals()
        self.assertEqual(summary["failed"], 0, f"Eval regressions detected: {summary['results']}")
        self.assertEqual(summary["passed"], 10)
        self.assertEqual(summary["pass_rate_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
