FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ARCHITECTURE.md ./
COPY ontology ./ontology
COPY erp_backend ./erp_backend
COPY mcp_server ./mcp_server
COPY harness ./harness
COPY evals ./evals
COPY tests ./tests

RUN python -m unittest discover -s tests -v

CMD ["python", "-m", "evals.run_evals"]
