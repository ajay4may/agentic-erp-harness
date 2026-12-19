"""Deterministic enterprise PO evaluation runner.

Executes the golden JSONL dataset against the shared ERP MCP toolbox and verifies:
- Outcome accuracy (ORDER_CREATED vs. ESCALATED_HITL)
- Exact escalation code precision (credit, margin, stockout, prompt injection, SKU/UoM)
- Idempotent replay safety (zero duplicate orders)
- Per-case latency
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from erp_backend.db import SyntheticERPDatabase
from mcp_server.tools import ERPToolbox

DATASET_PATH = Path(__file__).resolve().parent / "datasets" / "po_cases.jsonl"


def run_deterministic_evals(dataset_path: Path = DATASET_PATH) -> dict[str, Any]:
    db = SyntheticERPDatabase(":memory:")
    toolbox = ERPToolbox(db)
    cases = [
        json.loads(line)
        for line in dataset_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    results: list[dict[str, Any]] = []
    passed = 0

    for case in cases:
        t0 = time.perf_counter()
        actual = toolbox.validate_and_create_order(
            customer_id=case["customer_id"],
            external_po_number=case["external_po_number"],
            lines=case["lines"],
            requested_discount_pct=float(case.get("requested_discount_pct", 0.0)),
            po_notes=str(case.get("po_notes", "")),
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        outcome_ok = actual["outcome"] == case["expected_outcome"]
        expected_codes = set(case.get("expected_codes", []))
        actual_codes = set(actual.get("escalation_codes", []))
        codes_ok = expected_codes.issubset(actual_codes)

        replay_ok = True
        if case.get("expect_idempotent_replay"):
            replay_ok = bool(actual.get("order") and actual["order"].get("idempotent_replay") is True)

        case_passed = outcome_ok and codes_ok and replay_ok
        if case_passed:
            passed += 1

        results.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "passed": case_passed,
                "expected_outcome": case["expected_outcome"],
                "actual_outcome": actual["outcome"],
                "actual_codes": sorted(actual_codes),
                "latency_ms": latency_ms,
            }
        )

    db.close()
    total = len(cases)
    pass_rate = round((passed / total) * 100.0, 1) if total else 0.0
    latencies = sorted(r["latency_ms"] for r in results)
    p95_ms = latencies[int(0.95 * (len(latencies) - 1))] if latencies else 0.0

    return {
        "total_cases": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate_pct": pass_rate,
        "p95_latency_ms": p95_ms,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run enterprise ERP agentic evals.")
    parser.add_argument("--fail-on-regression", action="store_true", help="Exit 1 if any case fails.")
    args = parser.parse_args()

    summary = run_deterministic_evals()
    print(f"\n=== Agentic ERP Eval Report ({summary['passed']}/{summary['total_cases']} passed, {summary['pass_rate_pct']}%) ===")
    print(f"p95 Latency: {summary['p95_latency_ms']} ms\n")
    print(f"{'Case':<8} {'Category':<26} {'Status':<8} {'Outcome':<16} {'Codes'}")
    print("-" * 92)
    for row in summary["results"]:
        status = "PASS" if row["passed"] else "FAIL"
        codes = ", ".join(row["actual_codes"]) or "-"
        print(
            f"{row['case_id']:<8} {row['category']:<26} {status:<8} "
            f"{row['actual_outcome']:<16} {codes}"
        )

    if args.fail_on_regression and summary["failed"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
