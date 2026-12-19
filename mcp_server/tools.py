"""Framework-agnostic ERP MCP tool implementations.

Kept decoupled from FastMCP transport so tools can be unit-tested deterministically
and shared across OpenAI Agents SDK, Google ADK, and Claude API harnesses.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from harness.guardrails import evaluate_order_guardrails
from erp_backend.db import SyntheticERPDatabase

ONTOLOGY_PATH = Path(__file__).resolve().parent.parent / "ontology" / "erp_ontology.yaml"


class ERPToolbox:
    """Typed ERP tool facade backing the MCP server."""

    def __init__(self, db: SyntheticERPDatabase) -> None:
        self.db = db

    def get_erp_ontology(self) -> str:
        """Return the semantic ERP Order-to-Cash ontology YAML document."""
        return ONTOLOGY_PATH.read_text(encoding="utf-8")

    def lookup_customer(self, customer_query: str) -> dict[str, Any]:
        """Look up customer status, tier, credit limit, and available credit."""
        customer = self.db.lookup_customer(customer_query)
        if customer is None:
            return {"found": False, "error": f"Customer not found: {customer_query}"}
        return {"found": True, "customer": customer}

    def check_inventory(self, sku: str) -> dict[str, Any]:
        """Check available warehouse stock in base units (EA) for a SKU."""
        inv = self.db.check_inventory(sku)
        if inv is None:
            return {"found": False, "error": f"SKU not found: {sku}"}
        return {"found": True, "inventory": inv}

    def resolve_sku_and_uom(
        self,
        sku: str,
        quantity: int,
        uom: str = "EA",
        customer_id: str | None = None,
    ) -> dict[str, Any]:
        """Convert alternate UoMs (BOX/CASE/PALLET) to EA and resolve customer pricing."""
        try:
            priced = self.db.resolve_sku_and_uom(
                sku=sku,
                quantity=quantity,
                uom=uom,
                customer_id=customer_id,
            )
        except ValueError as exc:
            return {"resolved": False, "error": str(exc)}
        if priced is None:
            return {"resolved": False, "error": f"Unknown SKU: {sku}"}
        return {"resolved": True, "line": asdict(priced)}

    def validate_and_create_order(
        self,
        customer_id: str,
        external_po_number: str,
        lines: list[dict[str, Any]],
        requested_discount_pct: float = 0.0,
        po_notes: str = "",
    ) -> dict[str, Any]:
        """Run deterministic policy guardrails first; create idempotent draft order only if approved."""
        decision = evaluate_order_guardrails(
            db=self.db,
            customer_id=customer_id,
            lines=lines,
            requested_discount_pct=requested_discount_pct,
            po_notes=po_notes,
        )
        if not decision.approved:
            return {
                "outcome": "ESCALATED_HITL",
                "approved": False,
                "escalation_codes": list(decision.escalation_codes),
                "reasons": list(decision.reasons),
                "order": None,
            }

        order = self.db.create_sales_order_draft(
            customer_id=customer_id,
            external_po_number=external_po_number,
            lines=lines,
            discount_pct=requested_discount_pct,
        )
        return {
            "outcome": "ORDER_CREATED",
            "approved": True,
            "escalation_codes": [],
            "reasons": [],
            "order": order,
        }
