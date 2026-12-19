# AI Engineering Lingo — Field Guide for Production Agents

*Based on Ajay Kumar Singh's LinkedIn article: [AI Engineering Lingo](https://www.linkedin.com/pulse/ai-engineering-lingo-ajay-kumar-singh-ghlce/) (inspired by the GitHub Podcast episode "Decoding the New AI Lingo: Loops, Harnesses, Squads, and Hill Climbing"), mapped directly to production enterprise agent patterns in this repository.*

---

## Quick Reference: Concept → Production ERP Implementation

| # | Term | Plain-English Definition | How It Shows Up in `agentic-erp-harness` |
| :---: | :--- | :--- | :--- |
| **1** | **Loop Engineering** | Designing repeatable, automated, validated execution loops around agents rather than relying on manual one-off prompting. | Automated CI + eval loop ([ci.yml](../.github/workflows/ci.yml), [run_evals.py](../evals/run_evals.py)) and idempotent tool-call retries ([performance_guards.py](../erp_backend/performance_guards.py)). |
| **2** | **Ralph Loops** | Giving an agent a detailed PRD/spec task and letting it iterate autonomously until completion criteria pass—powerful for large tasks, but costly in tokens and context if unguarded. | Bounded, spec-driven order resolution where every retry is guarded by deterministic SQL `idempotency_key` checks and explicit HITL exit criteria so loops never run away or double-book orders. |
| **3** | **Squads** | A coordinated team of specialized agents mirroring a real engineering or operations squad (e.g., Intake, Validator, Policy Reviewer, Order Writer). | Multi-agent Order-to-Cash handoffs in [openai_agent.py](../harness/openai_agent.py) and [google_adk_agent.py](../harness/google_adk_agent.py). |
| **4** | **Fleets** | Multiple agents executing independent tasks in parallel (squads can run inside fleets for high-throughput enterprise workloads). | Stateless MCP tool facade ([tools.py](../mcp_server/tools.py)) + SQLite/SQL optimistic concurrency (`row_version` in [db.py](../erp_backend/db.py)) so parallel PO agents never corrupt inventory reservations. |
| **5** | **Harness Engineering** | Designing the scaffolding around a model—tools, permissions, memory, semantic context, guardrails, and orchestration—that turns a raw LLM into a reliable production system. | The core thesis of this repo: [erp_ontology.yaml](../ontology/erp_ontology.yaml) + [mcp_server/server.py](../mcp_server/server.py) + [guardrails.py](../harness/guardrails.py). |
| **6** | **Hill Climbing** | Iteratively improving agents and harnesses using structured feedback, golden eval datasets, and automated validation instead of vibes. | Golden JSONL dataset ([po_cases.jsonl](../evals/datasets/po_cases.jsonl)) scoring accuracy, escalation precision, idempotency, latency, and cost across runtimes. |
| **7** | **Forward Deployed Engineer (FDE)** | A customer-embedded engineer who bridges product engineering and messy real-world customer environments to ship working production AI systems. | End-to-end architecture addressing real enterprise realities: credit holds, UoM conversions, partial stockouts, SQL query plans, and prompt-injection defense ([ARCHITECTURE.md](../ARCHITECTURE.md)). |
| **8** | **Closed Models** | API-hosted frontier models without public weights, training data, or training recipes (e.g., OpenAI GPT, Anthropic Claude, Google Gemini). | Supported via thin runtime adapters ([openai_agent.py](../harness/openai_agent.py), [google_adk_agent.py](../harness/google_adk_agent.py)) without coupling ERP logic to any single vendor. |
| **9** | **Open Weights** | Downloadable, self-hostable model weights where the full training dataset or pipeline is not necessarily open. | Because all ERP tools and ontology live behind standard **MCP**, any self-hosted open-weights model with tool calling can connect to `mcp_server/server.py` for air-gapped or regulated ERP customers. |
| **10** | **Open Source Models** | Models where weights, code, training data, and training methodology are all openly available for inspection, audit, and reuse. | Ideal for high-compliance enterprise audits; interchangeable in this harness via the same MCP contract and golden eval suite. |

---

## Why These Concepts Matter in Enterprise ERP

1. **Models change every quarter; harnesses endure.** Investing in **Harness Engineering** (clean MCP contracts, semantic ontologies, deterministic guardrails, and SQL idempotency) protects enterprise customers from model churn.
2. **Evals beat prompt intuition.** Without **Hill Climbing** over a golden suite of real edge cases (UoM conversions, credit limits, indirect prompt injection in PO notes), every prompt tweak risks silent production regressions.
3. **Parallelism requires database discipline.** Scaling from one demo agent to **Squads & Fleets** processing thousands of orders per hour immediately exposes locking, indexing, and duplicate-write bugs unless backed by strong SQL performance engineering.

---

*Original LinkedIn publication: [AI Engineering Lingo — Ajay Kumar Singh](https://www.linkedin.com/pulse/ai-engineering-lingo-ajay-kumar-singh-ghlce/)*
