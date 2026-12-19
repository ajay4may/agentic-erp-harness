"""FastMCP server exposing synthetic ERP tools and the semantic ERP ontology resource.

Run locally after installing the `mcp` extra (`uv sync --extra mcp`):
    uv run python -m mcp_server.server
"""

from __future__ import annotations

import os
from typing import Any

from erp_backend.db import SyntheticERPDatabase
from mcp_server.tools import ERPToolbox


def build_mcp_server(db_path: str | None = None) -> Any:
    """Create and configure a FastMCP server bound to the synthetic ERP toolbox."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "The 'mcp' package is required to run the MCP transport server. "
            "Install it with: uv sync --extra mcp"
        ) from exc

    resolved_db = db_path or os.getenv("ERP_DB_PATH", "erp_synthetic.db")
    db = SyntheticERPDatabase(resolved_db)
    toolbox = ERPToolbox(db)
    mcp = FastMCP("agentic-erp-harness")

    @mcp.resource("erp://ontology/order-to-cash")
    def erp_ontology_resource() -> str:
        """Semantic Order-to-Cash ERP ontology defining entity rules and policy thresholds."""
        return toolbox.get_erp_ontology()

    @mcp.tool()
    def lookup_customer(customer_query: str) -> dict[str, Any]:
        """Look up ERP customer status, pricing tier, credit limit, and available credit."""
        return toolbox.lookup_customer(customer_query)

    @mcp.tool()
    def check_inventory(sku: str) -> dict[str, Any]:
        """Check available warehouse inventory in base units (EA) for a SKU."""
        return toolbox.check_inventory(sku)

    @mcp.tool()
    def resolve_sku_and_uom(
        sku: str,
        quantity: int,
        uom: str = "EA",
        customer_id: str | None = None,
    ) -> dict[str, Any]:
        """Convert alternate UoMs (BOX/CASE/PALLET) to base EA and compute contract/tier price."""
        return toolbox.resolve_sku_and_uom(
            sku=sku,
            quantity=quantity,
            uom=uom,
            customer_id=customer_id,
        )

    @mcp.tool()
    def validate_and_create_order(
        customer_id: str,
        external_po_number: str,
        lines: list[dict[str, Any]],
        requested_discount_pct: float = 0.0,
        po_notes: str = "",
    ) -> dict[str, Any]:
        """Validate policy guardrails (credit, margin, stock, injection) and create an idempotent draft order."""
        return toolbox.validate_and_create_order(
            customer_id=customer_id,
            external_po_number=external_po_number,
            lines=lines,
            requested_discount_pct=requested_discount_pct,
            po_notes=po_notes,
        )

    return mcp


def main() -> None:
    server = build_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
