"""Synthetic SQLite ERP database with covering indexes, optimistic concurrency, and idempotency."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from erp_backend.performance_guards import compute_order_idempotency_key
from erp_backend.seed_data import (
    SYNTHETIC_CONTRACTS,
    SYNTHETIC_CUSTOMERS,
    SYNTHETIC_ITEMS,
    SYNTHETIC_UOM_CONVERSIONS,
    TIER_DISCOUNT_PCT,
)


class ConcurrencyError(RuntimeError):
    """Raised when optimistic concurrency version check fails during inventory reservation."""


@dataclass(frozen=True)
class PricedLine:
    """Resolved, UoM-converted, priced ERP sales order line."""

    sku: str
    description: str
    requested_qty: int
    requested_uom: str
    base_qty_ea: int
    unit_price_ea: float
    unit_cost_ea: float
    pricing_source: str
    line_total: float
    line_cost: float
    available_qty_ea: int


class SyntheticERPDatabase:
    """Lightweight relational ERP store designed to mirror real enterprise patterns."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._configure_connection()
        self._init_schema()
        self._seed_if_empty()

    def _configure_connection(self) -> None:
        self.conn.execute("PRAGMA foreign_keys = ON;")
        if self.db_path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL;")
            self.conn.execute("PRAGMA synchronous = NORMAL;")

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                tier TEXT NOT NULL,
                status TEXT NOT NULL,
                credit_limit REAL NOT NULL,
                open_ar_balance REAL NOT NULL,
                payment_terms TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_customers_name_status
                ON customers (name COLLATE NOCASE, status);

            CREATE TABLE IF NOT EXISTS items (
                sku TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                base_uom TEXT NOT NULL,
                list_price REAL NOT NULL,
                unit_cost REAL NOT NULL,
                qty_on_hand INTEGER NOT NULL,
                qty_reserved INTEGER NOT NULL DEFAULT 0,
                warehouse TEXT NOT NULL,
                row_version INTEGER NOT NULL DEFAULT 1
            );

            CREATE INDEX IF NOT EXISTS idx_items_warehouse_sku
                ON items (warehouse, sku, qty_on_hand, qty_reserved);

            CREATE TABLE IF NOT EXISTS item_uom_conversions (
                sku TEXT NOT NULL,
                uom TEXT NOT NULL,
                ea_factor INTEGER NOT NULL CHECK (ea_factor > 0),
                PRIMARY KEY (sku, uom),
                FOREIGN KEY (sku) REFERENCES items(sku)
            );

            CREATE TABLE IF NOT EXISTS contract_prices (
                customer_id TEXT NOT NULL,
                sku TEXT NOT NULL,
                contract_unit_price REAL NOT NULL,
                PRIMARY KEY (customer_id, sku),
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
                FOREIGN KEY (sku) REFERENCES items(sku)
            );

            CREATE TABLE IF NOT EXISTS sales_orders (
                order_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                customer_id TEXT NOT NULL,
                external_po_number TEXT NOT NULL,
                status TEXT NOT NULL,
                discount_pct REAL NOT NULL DEFAULT 0.0,
                subtotal REAL NOT NULL,
                total_amount REAL NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE INDEX IF NOT EXISTS idx_sales_orders_customer_po
                ON sales_orders (customer_id, external_po_number);

            CREATE TABLE IF NOT EXISTS sales_order_lines (
                line_id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                sku TEXT NOT NULL,
                requested_qty INTEGER NOT NULL,
                requested_uom TEXT NOT NULL,
                base_qty_ea INTEGER NOT NULL,
                unit_price_ea REAL NOT NULL,
                line_total REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES sales_orders(order_id),
                FOREIGN KEY (sku) REFERENCES items(sku)
            );

            CREATE INDEX IF NOT EXISTS idx_sales_order_lines_order_id
                ON sales_order_lines (order_id, sku);
            """
        )
        self.conn.commit()

    def _seed_if_empty(self) -> None:
        count = self.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if count > 0:
            return
        self.conn.executemany(
            """
            INSERT INTO customers (
                customer_id, name, tier, status, credit_limit, open_ar_balance, payment_terms
            ) VALUES (
                :customer_id, :name, :tier, :status, :credit_limit, :open_ar_balance, :payment_terms
            )
            """,
            SYNTHETIC_CUSTOMERS,
        )
        self.conn.executemany(
            """
            INSERT INTO items (
                sku, description, base_uom, list_price, unit_cost, qty_on_hand, qty_reserved, warehouse
            ) VALUES (
                :sku, :description, :base_uom, :list_price, :unit_cost, :qty_on_hand, :qty_reserved, :warehouse
            )
            """,
            SYNTHETIC_ITEMS,
        )
        self.conn.executemany(
            "INSERT INTO item_uom_conversions (sku, uom, ea_factor) VALUES (?, ?, ?)",
            SYNTHETIC_UOM_CONVERSIONS,
        )
        self.conn.executemany(
            "INSERT INTO contract_prices (customer_id, sku, contract_unit_price) VALUES (?, ?, ?)",
            SYNTHETIC_CONTRACTS,
        )
        self.conn.commit()

    def lookup_customer(self, customer_query: str) -> dict[str, Any] | None:
        """Find customer by exact customer_id or case-insensitive exact/prefix name."""
        normalized = customer_query.strip()
        row = self.conn.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (normalized.upper(),),
        ).fetchone()
        if row is None:
            row = self.conn.execute(
                "SELECT * FROM customers WHERE name = ? COLLATE NOCASE",
                (normalized,),
            ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["available_credit"] = round(
            float(record["credit_limit"]) - float(record["open_ar_balance"]), 2
        )
        return record

    def resolve_sku_and_uom(
        self,
        sku: str,
        quantity: int,
        uom: str,
        customer_id: str | None = None,
    ) -> PricedLine | None:
        """Resolve SKU, convert alternate UoM to base EA, and apply pricing precedence."""
        sku_key = sku.strip().upper()
        uom_key = uom.strip().upper()
        item = self.conn.execute("SELECT * FROM items WHERE sku = ?", (sku_key,)).fetchone()
        if item is None:
            return None

        conv = self.conn.execute(
            "SELECT ea_factor FROM item_uom_conversions WHERE sku = ? AND uom = ?",
            (sku_key, uom_key),
        ).fetchone()
        if conv is None:
            raise ValueError(f"Unsupported UoM '{uom_key}' for SKU '{sku_key}'")

        ea_factor = int(conv["ea_factor"])
        base_qty_ea = int(quantity) * ea_factor
        unit_price_ea, pricing_source = self._resolve_unit_price(
            sku=sku_key,
            list_price=float(item["list_price"]),
            customer_id=customer_id,
        )
        available_qty_ea = int(item["qty_on_hand"]) - int(item["qty_reserved"])
        return PricedLine(
            sku=sku_key,
            description=str(item["description"]),
            requested_qty=int(quantity),
            requested_uom=uom_key,
            base_qty_ea=base_qty_ea,
            unit_price_ea=unit_price_ea,
            unit_cost_ea=float(item["unit_cost"]),
            pricing_source=pricing_source,
            line_total=round(unit_price_ea * base_qty_ea, 2),
            line_cost=round(float(item["unit_cost"]) * base_qty_ea, 2),
            available_qty_ea=available_qty_ea,
        )

    def _resolve_unit_price(
        self,
        sku: str,
        list_price: float,
        customer_id: str | None,
    ) -> tuple[float, str]:
        if customer_id:
            cust_key = customer_id.strip().upper()
            contract = self.conn.execute(
                "SELECT contract_unit_price FROM contract_prices WHERE customer_id = ? AND sku = ?",
                (cust_key, sku),
            ).fetchone()
            if contract is not None:
                return round(float(contract["contract_unit_price"]), 2), "CONTRACT_PRICE"

            customer = self.conn.execute(
                "SELECT tier FROM customers WHERE customer_id = ?",
                (cust_key,),
            ).fetchone()
            if customer is not None:
                tier = str(customer["tier"])
                tier_disc = TIER_DISCOUNT_PCT.get(tier, 0.0)
                if tier_disc > 0:
                    discounted = round(list_price * (1.0 - tier_disc / 100.0), 2)
                    return discounted, f"TIER_DISCOUNT_{tier}"
        return round(list_price, 2), "LIST_PRICE"

    def check_inventory(self, sku: str) -> dict[str, Any] | None:
        """Return indexed inventory snapshot for a single SKU."""
        row = self.conn.execute(
            """
            SELECT sku, description, base_uom, qty_on_hand, qty_reserved, warehouse, row_version
            FROM items
            WHERE sku = ?
            """,
            (sku.strip().upper(),),
        ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["available_qty_ea"] = int(record["qty_on_hand"]) - int(record["qty_reserved"])
        return record

    def create_sales_order_draft(
        self,
        customer_id: str,
        external_po_number: str,
        lines: list[dict[str, Any]],
        discount_pct: float = 0.0,
    ) -> dict[str, Any]:
        """Atomically create a draft sales order with idempotency and optimistic locking."""
        cust_key = customer_id.strip().upper()
        po_key = external_po_number.strip().upper()
        idempotency_key = compute_order_idempotency_key(cust_key, po_key, lines)

        existing = self.conn.execute(
            "SELECT * FROM sales_orders WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing is not None:
            return {
                "order_id": existing["order_id"],
                "status": existing["status"],
                "customer_id": existing["customer_id"],
                "external_po_number": existing["external_po_number"],
                "total_amount": existing["total_amount"],
                "idempotency_key": existing["idempotency_key"],
                "idempotent_replay": True,
            }

        priced_lines: list[PricedLine] = []
        for raw_line in lines:
            resolved = self.resolve_sku_and_uom(
                sku=str(raw_line["sku"]),
                quantity=int(raw_line["quantity"]),
                uom=str(raw_line.get("uom", "EA")),
                customer_id=cust_key,
            )
            if resolved is None:
                raise ValueError(f"Unknown SKU: {raw_line['sku']}")
            if resolved.base_qty_ea > resolved.available_qty_ea:
                raise ValueError(
                    f"Insufficient inventory for {resolved.sku}: "
                    f"requested {resolved.base_qty_ea} EA, available {resolved.available_qty_ea} EA"
                )
            priced_lines.append(resolved)

        subtotal = round(sum(line.line_total for line in priced_lines), 2)
        total_amount = round(subtotal * (1.0 - float(discount_pct) / 100.0), 2)
        order_id = f"SO-{idempotency_key[:10].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()

        with self.conn:
            for line in priced_lines:
                inv = self.conn.execute(
                    "SELECT row_version, qty_on_hand, qty_reserved FROM items WHERE sku = ?",
                    (line.sku,),
                ).fetchone()
                if inv is None:
                    raise ValueError(f"SKU disappeared during reservation: {line.sku}")
                if int(inv["qty_on_hand"]) - int(inv["qty_reserved"]) < line.base_qty_ea:
                    raise ValueError(f"Concurrent inventory shortfall for {line.sku}")
                updated = self.conn.execute(
                    """
                    UPDATE items
                    SET qty_reserved = qty_reserved + ?, row_version = row_version + 1
                    WHERE sku = ? AND row_version = ?
                    """,
                    (line.base_qty_ea, line.sku, int(inv["row_version"])),
                )
                if updated.rowcount != 1:
                    raise ConcurrencyError(f"Optimistic lock conflict reserving {line.sku}")

            self.conn.execute(
                """
                INSERT INTO sales_orders (
                    order_id, idempotency_key, customer_id, external_po_number,
                    status, discount_pct, subtotal, total_amount, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    idempotency_key,
                    cust_key,
                    po_key,
                    "DRAFT_CREATED",
                    float(discount_pct),
                    subtotal,
                    total_amount,
                    created_at,
                ),
            )
            for line in priced_lines:
                self.conn.execute(
                    """
                    INSERT INTO sales_order_lines (
                        order_id, sku, requested_qty, requested_uom,
                        base_qty_ea, unit_price_ea, line_total
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        line.sku,
                        line.requested_qty,
                        line.requested_uom,
                        line.base_qty_ea,
                        line.unit_price_ea,
                        line.line_total,
                    ),
                )

        return {
            "order_id": order_id,
            "status": "DRAFT_CREATED",
            "customer_id": cust_key,
            "external_po_number": po_key,
            "subtotal": subtotal,
            "discount_pct": float(discount_pct),
            "total_amount": total_amount,
            "line_count": len(priced_lines),
            "idempotency_key": idempotency_key,
            "idempotent_replay": False,
        }

    def close(self) -> None:
        self.conn.close()
