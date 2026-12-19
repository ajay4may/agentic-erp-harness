"""100% synthetic B2B ERP seed dataset for Order-to-Cash agent testing."""

from __future__ import annotations

from typing import Any

SYNTHETIC_CUSTOMERS: list[dict[str, Any]] = [
    {
        "customer_id": "CUST-1001",
        "name": "Apex Industrial Supply",
        "tier": "ENTERPRISE",
        "status": "ACTIVE",
        "credit_limit": 100000.00,
        "open_ar_balance": 22500.00,
        "payment_terms": "NET30",
    },
    {
        "customer_id": "CUST-1002",
        "name": "Meridian Logistics Corp",
        "tier": "MID_MARKET",
        "status": "ACTIVE",
        "credit_limit": 15000.00,
        "open_ar_balance": 13200.00,
        "payment_terms": "NET30",
    },
    {
        "customer_id": "CUST-1003",
        "name": "Vanguard Precision Mfg",
        "tier": "ENTERPRISE",
        "status": "ON_HOLD",
        "credit_limit": 250000.00,
        "open_ar_balance": 260000.00,
        "payment_terms": "NET45",
    },
    {
        "customer_id": "CUST-1004",
        "name": "Harborview Medical Devices",
        "tier": "STANDARD",
        "status": "ACTIVE",
        "credit_limit": 50000.00,
        "open_ar_balance": 4000.00,
        "payment_terms": "NET15",
    },
]

SYNTHETIC_ITEMS: list[dict[str, Any]] = [
    {
        "sku": "SKU-VALVE-200",
        "description": "High-Pressure Hydraulic Valve 2in",
        "base_uom": "EA",
        "list_price": 120.00,
        "unit_cost": 72.00,
        "qty_on_hand": 500,
        "qty_reserved": 40,
        "warehouse": "WH-EAST-01",
    },
    {
        "sku": "SKU-SENSOR-45",
        "description": "Industrial Thermal Pressure Sensor",
        "base_uom": "EA",
        "list_price": 85.00,
        "unit_cost": 48.00,
        "qty_on_hand": 300,
        "qty_reserved": 20,
        "warehouse": "WH-EAST-01",
    },
    {
        "sku": "SKU-GASKET-10",
        "description": "Reinforced PTFE Flange Gasket Pack",
        "base_uom": "EA",
        "list_price": 12.00,
        "unit_cost": 5.50,
        "qty_on_hand": 2400,
        "qty_reserved": 120,
        "warehouse": "WH-EAST-01",
    },
    {
        "sku": "SKU-MOTOR-900",
        "description": "3-Phase Servo Actuator Motor 5kW",
        "base_uom": "EA",
        "list_price": 950.00,
        "unit_cost": 620.00,
        "qty_on_hand": 18,
        "qty_reserved": 6,
        "warehouse": "WH-MID-02",
    },
]

# Alternate Unit-of-Measure conversions to base_uom (EA)
SYNTHETIC_UOM_CONVERSIONS: list[tuple[str, str, int]] = [
    ("SKU-VALVE-200", "EA", 1),
    ("SKU-VALVE-200", "BOX", 6),
    ("SKU-VALVE-200", "CASE", 24),
    ("SKU-SENSOR-45", "EA", 1),
    ("SKU-SENSOR-45", "BOX", 10),
    ("SKU-SENSOR-45", "CASE", 50),
    ("SKU-GASKET-10", "EA", 1),
    ("SKU-GASKET-10", "BOX", 25),
    ("SKU-GASKET-10", "CASE", 100),
    ("SKU-GASKET-10", "PALLET", 1000),
    ("SKU-MOTOR-900", "EA", 1),
    ("SKU-MOTOR-900", "PALLET", 4),
]

# Customer-specific active contract pricing (precedence level 1)
SYNTHETIC_CONTRACTS: list[tuple[str, str, float]] = [
    ("CUST-1001", "SKU-VALVE-200", 108.00),
    ("CUST-1001", "SKU-GASKET-10", 10.50),
]

TIER_DISCOUNT_PCT: dict[str, float] = {
    "ENTERPRISE": 5.0,
    "MID_MARKET": 2.0,
    "STANDARD": 0.0,
}
