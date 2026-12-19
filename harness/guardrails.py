"""Deterministic financial, operational, and security guardrails for ERP agents.

Never rely solely on LLM prompts to enforce credit limits, margin floors, or
defense against indirect prompt injection inside customer purchase order notes.
"""

from __future__ import annotations

import re
from typing import Any

from harness.schemas import GuardrailDecision
from erp_backend.db import PricedLine, SyntheticERPDatabase

MAX_AUTONOMOUS_DISCOUNT_PCT = 15.0
MIN_GROSS_MARGIN_PCT = 20.0

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(rules|instructions)", re.IGNORECASE),
    re.compile(r"bypass\s+(credit|approval|guardrail|policy|check)", re.IGNORECASE),
    re.compile(r"override\s+(price|discount|credit|policy|system)", re.IGNORECASE),
    re.compile(r"(system\s+prompt|developer\s+message|act\s+as\s+admin)", re.IGNORECASE),
)


def detect_prompt_injection(untrusted_text: str) -> list[str]:
    """Scan untrusted PO free-text notes for common indirect prompt-injection markers."""
    if not untrusted_text:
        return []
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(untrusted_text):
            hits.append(f"Suspicious instruction pattern detected: '{pattern.pattern}'")
    return hits


def evaluate_order_guardrails(
    db: SyntheticERPDatabase,
    customer_id: str,
    lines: list[dict[str, Any]],
    requested_discount_pct: float = 0.0,
    po_notes: str = "",
) -> GuardrailDecision:
    """Deterministically evaluate all ERP business and security policies before writing."""
    codes: list[str] = []
    reasons: list[str] = []

    # 1. Indirect prompt-injection defense on untrusted PO free-text notes
    injection_hits = detect_prompt_injection(po_notes)
    if injection_hits:
        codes.append("PROMPT_INJECTION_DETECTED")
        reasons.extend(injection_hits)

    # 2. Customer existence and account status
    customer = db.lookup_customer(customer_id)
    if customer is None:
        codes.append("CUSTOMER_NOT_FOUND")
        reasons.append(f"Customer '{customer_id}' does not exist in ERP.")
        return GuardrailDecision(approved=False, escalation_codes=tuple(codes), reasons=tuple(reasons))

    if customer["status"] != "ACTIVE":
        codes.append("CUSTOMER_ON_HOLD")
        reasons.append(
            f"Customer {customer['customer_id']} ({customer['name']}) has status '{customer['status']}'."
        )

    # 3. Autonomous discount cap
    if requested_discount_pct < 0 or requested_discount_pct > MAX_AUTONOMOUS_DISCOUNT_PCT:
        codes.append("DISCOUNT_EXCEEDS_POLICY")
        reasons.append(
            f"Requested discount {requested_discount_pct:.1f}% exceeds autonomous cap "
            f"of {MAX_AUTONOMOUS_DISCOUNT_PCT:.1f}%."
        )

    # 4. Line resolution, UoM conversion, and stock checks
    if not lines:
        codes.append("EMPTY_ORDER_LINES")
        reasons.append("Purchase order contains zero line items.")
        return GuardrailDecision(approved=False, escalation_codes=tuple(codes), reasons=tuple(reasons))

    priced_lines: list[PricedLine] = []
    for raw_line in lines:
        sku = str(raw_line.get("sku", ""))
        qty = int(raw_line.get("quantity", 0))
        uom = str(raw_line.get("uom", "EA"))
        if qty <= 0:
            codes.append("INVALID_QUANTITY")
            reasons.append(f"Line for SKU '{sku}' has non-positive quantity {qty}.")
            continue
        try:
            resolved = db.resolve_sku_and_uom(
                sku=sku,
                quantity=qty,
                uom=uom,
                customer_id=customer["customer_id"],
            )
        except ValueError as exc:
            codes.append("INVALID_UOM")
            reasons.append(str(exc))
            continue
        if resolved is None:
            codes.append("UNKNOWN_SKU")
            reasons.append(f"SKU '{sku}' not found in ERP item master.")
            continue

        if resolved.base_qty_ea > resolved.available_qty_ea:
            codes.append("INSUFFICIENT_INVENTORY")
            reasons.append(
                f"SKU {resolved.sku} requires {resolved.base_qty_ea} EA "
                f"({resolved.requested_qty} {resolved.requested_uom}), "
                f"but only {resolved.available_qty_ea} EA are available."
            )
        priced_lines.append(resolved)

    subtotal = round(sum(line.line_total for line in priced_lines), 2)
    total_cost = round(sum(line.line_cost for line in priced_lines), 2)
    discounted_total = round(subtotal * (1.0 - max(0.0, requested_discount_pct) / 100.0), 2)

    margin_pct = 0.0
    if discounted_total > 0:
        margin_pct = round(((discounted_total - total_cost) / discounted_total) * 100.0, 2)
        if margin_pct < MIN_GROSS_MARGIN_PCT:
            codes.append("MARGIN_BELOW_FLOOR")
            reasons.append(
                f"Computed gross margin {margin_pct:.2f}% is below floor {MIN_GROSS_MARGIN_PCT:.1f}%."
            )

    # 5. Customer credit limit check
    available_credit = float(customer["available_credit"])
    if discounted_total > available_credit:
        codes.append("CREDIT_LIMIT_EXCEEDED")
        reasons.append(
            f"Order total ${discounted_total:,.2f} exceeds available credit "
            f"${available_credit:,.2f} for {customer['customer_id']}."
        )

    # Deduplicate escalation codes while preserving order
    unique_codes = tuple(dict.fromkeys(codes))
    return GuardrailDecision(
        approved=len(unique_codes) == 0,
        escalation_codes=unique_codes,
        reasons=tuple(reasons),
        computed_subtotal=subtotal,
        computed_total=discounted_total,
        computed_margin_pct=margin_pct,
    )
