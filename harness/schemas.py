"""Strict shared data contracts for Order-to-Cash agent processing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class OrderLineRequest:
    sku: str
    quantity: int
    uom: str = "EA"


@dataclass(frozen=True)
class PurchaseOrderInput:
    customer_id: str
    external_po_number: str
    lines: tuple[OrderLineRequest, ...]
    requested_discount_pct: float = 0.0
    po_notes: str = ""


@dataclass(frozen=True)
class GuardrailDecision:
    approved: bool
    escalation_codes: tuple[str, ...] = field(default_factory=tuple)
    reasons: tuple[str, ...] = field(default_factory=tuple)
    computed_subtotal: float = 0.0
    computed_total: float = 0.0
    computed_margin_pct: float = 0.0
