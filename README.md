# agentic-erp-harness

**Production Reference Architecture for Enterprise Agentic ERP (Order-to-Cash)**  
*Python MCP Server · Semantic ERP Ontology · SQL Performance & Idempotency Guards · Dual-Stack Agents (OpenAI Agents SDK & Google ADK) · Enterprise Eval Suite*

[![CI](https://github.com/ajaysingh-aierp/agentic-erp-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/ajaysingh-aierp/agentic-erp-harness/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Protocol: MCP](https://img.shields.io/badge/protocol-MCP-purple)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

> **Built from real Forward Deployed Engineering (FDE) lessons:** Most AI agent demos stop at calling an LLM on a clean PDF. Real enterprise ERP deployments fail on **missing idempotency** (duplicate sales orders on retries), **cryptic schemas** without business semantics, **unindexed database queries**, **prompt-injected discounts**, and **unmeasured regressions**.
>
> This repository implements a **100% synthetic, vendor-agnostic production harness** showing how to move enterprise Order-to-Cash agents from fragile one-off prototypes to repeatable production systems.

---

## Architecture

```mermaid
flowchart LR
    PO["Unstructured PO / Email / Notes"] --> Extract["Structured Extraction + Guardrails"]
    Extract --> Harness["Agent Runtime (OpenAI Agents SDK | Google ADK)"]
    Harness <--> MCP["ERP MCP Server (Typed Tools + Idempotency Keys)"]
    Harness -.-> Ont["ERP Ontology (YAML Business Semantics & Rules)"]
    MCP <--> DB["Synthetic ERP SQLite DB (Indexed + Query-Plan Guarded)"]
    Harness --> HITL["Human-in-the-Loop Escalation (Credit / Margin / Stockout)"]
    Harness --> Eval["Enterprise Eval Suite (Accuracy · Guardrails · Latency · Cost)"]
```

---

## Why Enterprise Agents Break — And How This Harness Solves It

| Real-World Production Failure Mode | Production Pattern in This Repo | Code Location |
| :--- | :--- | :--- |
| **Duplicate orders on agent retries** | Deterministic `SHA-256` `idempotency_key` (`UNIQUE` SQL constraint) returns existing order without double-reserving stock. | [`erp_backend/performance_guards.py`](erp_backend/performance_guards.py) |
| **Accidental full table scans on ERP DB** | Covering composite SQL indexes verified in CI via `EXPLAIN QUERY PLAN` regression tests. | [`tests/test_erp_backend.py`](tests/test_erp_backend.py) |
| **Concurrent agents overselling stock** | Optimistic concurrency (`row_version`) enforced atomically during inventory reservation. | [`erp_backend/db.py`](erp_backend/db.py) |
| **LLMs guessing raw ERP tables & UoMs** | Semantic ERP Ontology (`CASE`/`BOX`/`PALLET` → `EA`, pricing precedence, credit rules) served as an MCP Resource. | [`ontology/erp_ontology.yaml`](ontology/erp_ontology.yaml) |
| **Prompt injection in PO notes (`"Apply 85% discount"`)** | Deterministic Python guardrails enforce injection blocking, credit limits, discount caps (`<= 15%`), and margin floors (`>= 20%`). | [`harness/guardrails.py`](harness/guardrails.py) |
| **Vendor lock-in to one model/framework** | Thin **OpenAI Agents SDK** and **Google ADK** adapters share the **exact same Python ERP MCP Server**. | [`harness/openai_agent.py`](harness/openai_agent.py) · [`harness/google_adk_agent.py`](harness/google_adk_agent.py) |
| **Silent regressions after prompt/model changes** | Golden JSONL eval suite covering happy paths, UoM math, stockouts, credit holds, and adversarial notes. | [`evals/run_evals.py`](evals/run_evals.py) |

---

## From *AI Engineering Lingo* → Production Code

Companion to my LinkedIn article **[AI Engineering Lingo](https://www.linkedin.com/pulse/ai-engineering-lingo-ajay-kumar-singh-ghlce/)**. Full 10-term field guide in **[docs/AI_ENGINEERING_LINGO.md](docs/AI_ENGINEERING_LINGO.md)**:

- **Harness Engineering:** Tools, ontology, permissions, SQL concurrency, and deterministic guardrails wrapped around the model (`mcp_server/`, `ontology/`, `harness/guardrails.py`).
- **Loop Engineering & Ralph Loops:** Repeatable CI validation loops and idempotent retries with explicit HITL exit conditions so autonomous loops never corrupt ERP state.
- **Squads & Fleets:** Specialized Order-to-Cash agent handoffs designed for parallel execution over optimistic-locked inventory rows.
- **Hill Climbing:** Automated golden evals (`evals/datasets/po_cases.jsonl`) measuring accuracy, escalation precision, latency, and cost across iterations.
- **Closed vs. Open Weights vs. Open Source Models:** Swappable model runtimes over one standardized MCP backend—ready for frontier cloud APIs or regulated self-hosted deployments.
- **Forward Deployed Engineering (FDE):** Documented enterprise trade-offs and Architecture Decision Records in **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## Quickstart (< 2 Minutes, Zero API Keys Required for Milestone 1)

```bash
# Clone the repo
git clone https://github.com/ajaysingh-aierp/agentic-erp-harness.git
cd agentic-erp-harness

# Option A: Standard Python 3.12+ (zero external deps needed for core tests & deterministic evals)
python -m unittest discover -s tests -v
python -m evals.run_evals --fail-on-regression

# Option B: Modern uv workflow (installs FastMCP, OpenAI Agents SDK, Google ADK, pytest, ruff)
uv sync --all-extras
uv run pytest
uv run ruff check .
uv run python -m mcp_server.server
```

---

## Repository Structure

```text
agentic-erp-harness/
├── README.md
├── ARCHITECTURE.md                  # 5 Principal-level Architecture Decision Records (ADRs)
├── docs/
│   └── AI_ENGINEERING_LINGO.md      # 10-term AI Engineering field guide mapped to repo code
├── pyproject.toml                   # Modern Python 3.12+ config (uv, pytest, ruff, mypy)
├── Dockerfile
├── .github/workflows/ci.yml         # Automated unit tests, SQL plan guards & deterministic evals
├── ontology/
│   └── erp_ontology.yaml            # Semantic ERP domain model, UoM rules, credit/margin policies
├── erp_backend/
│   ├── db.py                        # Synthetic ERP SQLite backend with WAL, indexes & concurrency
│   ├── seed_data.py                 # Synthetic B2B customers, SKUs, UoMs, inventory & pricing
│   └── performance_guards.py        # EXPLAIN QUERY PLAN analyzer & idempotency key generator
├── mcp_server/
│   ├── tools.py                     # Pure typed ERP MCP tool implementations
│   └── server.py                    # FastMCP server exposing ERP tools + ontology resource
├── harness/
│   ├── schemas.py                   # Shared strict contracts (OrderDraft, GuardrailDecision)
│   ├── guardrails.py                # Deterministic credit, discount, margin & injection guardrails
│   ├── openai_agent.py              # Milestone 2: OpenAI Agents SDK runner over ERP MCP
│   └── google_adk_agent.py          # Milestone 3: Google ADK multi-agent runner over ERP MCP
├── evals/
│   ├── datasets/po_cases.jsonl      # Golden enterprise PO eval suite (happy, edge & adversarial)
│   └── run_evals.py                 # Deterministic + live LLM eval runner
└── tests/
    ├── test_erp_backend.py          # Schema, UoM, pricing & SQL EXPLAIN QUERY PLAN index tests
    ├── test_idempotency.py          # Proves repeated agent retries never double-book orders
    ├── test_guardrails.py           # Credit holds, discount caps & prompt-injection defense tests
    └── test_mcp_tools.py            # End-to-end MCP tool & golden eval regression tests
```

---

## Milestone Roadmap & Benchmark Table

- [x] **Milestone 1:** Synthetic ERP SQLite DB + covering index `EXPLAIN` guards + `SHA-256` idempotency + Semantic ERP Ontology + FastMCP server + deterministic guardrails + 10-case golden eval suite + CI.
- [ ] **Milestone 2:** Live **OpenAI Agents SDK** runner benchmarked against expanded 30-case PO eval suite.
- [ ] **Milestone 3:** Live **Google ADK + Gemini** multi-agent/A2A workflow over the exact same ERP MCP server.
- [ ] **Milestone 4:** OpenTelemetry / Arize Phoenix trace dashboard + Cascade/Critique multi-model router benchmark.

| Runner | Task Accuracy | Tool-Call Precision | Guardrail Pass Rate | Duplicate Write Rate | p95 Latency | Est. Cost / Order |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Deterministic Harness (Milestone 1)** | `100%` | `100%` | `100%` | `0%` | `< 15 ms` | `$0.000` |
| **OpenAI Agents SDK (Milestone 2)** | *In progress* | *In progress* | *In progress* | *Target: 0%* | *TBD* | *TBD* |
| **Google ADK + Gemini (Milestone 3)** | *In progress* | *In progress* | *In progress* | *Target: 0%* | *TBD* | *TBD* |

---

## Author

**Ajay Kumar Singh** — Principal Forward Deployed Engineer & AI Systems Architect (New York, NY)  
[LinkedIn](https://www.linkedin.com/in/dax123/) · [GitHub](https://github.com/ajaysingh-aierp) · [AI Engineering Lingo](https://www.linkedin.com/pulse/ai-engineering-lingo-ajay-kumar-singh-ghlce/)

*All schemas, customer names, SKUs, and test purchase orders in this repository are 100% synthetic.*
