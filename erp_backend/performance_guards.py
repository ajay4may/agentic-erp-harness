"""SQL performance engineering and idempotency primitives for agentic ERP writes.

Demonstrates production database guardrails:
1. Deterministic idempotency keys so retried agent tool calls never double-book orders.
2. EXPLAIN QUERY PLAN inspection to catch accidental full table scans in CI.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QueryPlanReport:
    """Structured result of inspecting a SQLite EXPLAIN QUERY PLAN."""

    sql: str
    details: tuple[str, ...]
    uses_index: bool
    has_full_table_scan: bool


def compute_order_idempotency_key(
    customer_id: str,
    external_po_number: str,
    lines: Sequence[dict[str, Any]],
) -> str:
    """Compute a deterministic SHA-256 idempotency key for an incoming purchase order.

    Canonicalizes customer ID, external PO number, and sorted line items so that
    retrying an agent tool call produces the exact same key regardless of JSON key
    ordering or whitespace differences.
    """
    canonical_lines = sorted(
        (
            {
                "sku": str(line["sku"]).strip().upper(),
                "quantity": int(line["quantity"]),
                "uom": str(line.get("uom", "EA")).strip().upper(),
            }
            for line in lines
        ),
        key=lambda item: (item["sku"], item["uom"], item["quantity"]),
    )
    payload = {
        "customer_id": customer_id.strip().upper(),
        "external_po_number": external_po_number.strip().upper(),
        "lines": canonical_lines,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def inspect_query_plan(
    conn: sqlite3.Connection,
    sql: str,
    params: Sequence[Any] = (),
) -> QueryPlanReport:
    """Run EXPLAIN QUERY PLAN and flag any unindexed full table scan."""
    rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall()
    details = tuple(str(row[-1]) for row in rows)
    uses_index = any("USING INDEX" in d or "USING COVERING INDEX" in d or "INTEGER PRIMARY KEY" in d for d in details)
    has_full_scan = any(d.startswith("SCAN ") and "USING COVERING INDEX" not in d and "USING INDEX" not in d for d in details)
    return QueryPlanReport(
        sql=sql,
        details=details,
        uses_index=uses_index,
        has_full_table_scan=has_full_scan,
    )
