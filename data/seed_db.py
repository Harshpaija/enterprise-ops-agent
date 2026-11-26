import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import datetime
import random
import sqlite3
from faker import Faker
import psycopg

from app.config import settings
from app.db.postgres import init_db, SQLITE_DB_PATH

fake = Faker()

VENDORS_DATA = [
    {
        "vendor_name": "Apex Logistics",
        "tier": "Gold",
        "contact_email": "contact@apexlogistics.com",
        "contract_doc_name": "apex_logistics_sla.pdf",
        "sla_days": 3
    },
    {
        "vendor_name": "SwiftFreight",
        "tier": "Gold",
        "contact_email": "ops@swiftfreight.com",
        "contract_doc_name": "swiftfreight_sla.pdf",
        "sla_days": 2
    },
    {
        "vendor_name": "NovaSupply",
        "tier": "Silver",
        "contact_email": "support@novasupply.io",
        "contract_doc_name": "novasupply_sla.pdf",
        "sla_days": 5
    },
    {
        "vendor_name": "Zenith Cargo",
        "tier": "Silver",
        "contact_email": "dispatch@zenithcargo.com",
        "contract_doc_name": "zenith_cargo_sla.pdf",
        "sla_days": 4
    },
    {
        "vendor_name": "MetroHaul",
        "tier": "Standard",
        "contact_email": "service@metrohaul.com",
        "contract_doc_name": "metrohaul_sla.pdf",
        "sla_days": 5
    }
]

PRODUCTS_DATA = [
    # Industrial Sensors (5)
    {"sku": "SEN-IND-101", "product_name": "Vibration Sensor Pro 4X", "category": "Industrial Sensors", "unit_price": 280.00},
    {"sku": "SEN-IND-102", "product_name": "Thermal Infrared Detector", "category": "Industrial Sensors", "unit_price": 450.00},
    {"sku": "SEN-IND-103", "product_name": "Pressure Transducer High-Precision", "category": "Industrial Sensors", "unit_price": 620.00},
    {"sku": "SEN-IND-104", "product_name": "Ultrasonic Flow Meter", "category": "Industrial Sensors", "unit_price": 890.00},
    {"sku": "SEN-IND-105", "product_name": "Optical Surface Analyzer", "category": "Industrial Sensors", "unit_price": 1250.00},
    # Networking Hardware (5)
    {"sku": "NET-HDW-201", "product_name": "24-Port Managed Gigabit Switch", "category": "Networking Hardware", "unit_price": 750.00},
    {"sku": "NET-HDW-202", "product_name": "48-Port Enterprise PoE Core Switch", "category": "Networking Hardware", "unit_price": 1850.00},
    {"sku": "NET-HDW-203", "product_name": "High-Throughput Ruggedized Gateway", "category": "Networking Hardware", "unit_price": 990.00},
    {"sku": "NET-HDW-204", "product_name": "Industrial Wi-Fi 6 Access Point", "category": "Networking Hardware", "unit_price": 540.00},
    {"sku": "NET-HDW-205", "product_name": "Fiber Optic Transceiver Module 100G", "category": "Networking Hardware", "unit_price": 320.00},
    # Power Units (5)
    {"sku": "PWR-UNT-301", "product_name": "DIN-Rail Modular Power Supply 24V", "category": "Power Units", "unit_price": 180.00},
    {"sku": "PWR-UNT-302", "product_name": "Industrial UPS 3000VA Rackmount", "category": "Power Units", "unit_price": 2100.00},
    {"sku": "PWR-UNT-303", "product_name": "Redundant DC Power Distribution Unit", "category": "Power Units", "unit_price": 680.00},
    {"sku": "PWR-UNT-304", "product_name": "Isolated DC-DC Voltage Regulator", "category": "Power Units", "unit_price": 240.00},
    {"sku": "PWR-UNT-305", "product_name": "Smart Solar Charge Controller 60A", "category": "Power Units", "unit_price": 420.00},
    # Edge Gateways (5)
    {"sku": "EDG-GTW-401", "product_name": "Compact Edge IoT Controller", "category": "Edge Gateways", "unit_price": 850.00},
    {"sku": "EDG-GTW-402", "product_name": "AI Edge Inference Box 64GB", "category": "Edge Gateways", "unit_price": 2400.00},
    {"sku": "EDG-GTW-403", "product_name": "Multi-Protocol SCADA Bridge", "category": "Edge Gateways", "unit_price": 1350.00},
    {"sku": "EDG-GTW-404", "product_name": "Rugged Vehicle Telematics Edge Unit", "category": "Edge Gateways", "unit_price": 1100.00},
    {"sku": "EDG-GTW-405", "product_name": "Substation Security Edge Gateway", "category": "Edge Gateways", "unit_price": 1950.00},
]


def seed_database():
    random.seed(42)
    Faker.seed(42)

    print("Initializing database tables...")
    init_db()

    total_orders = 5000
    regions = ["North", "South", "East", "West"]
    quarter_ranges = {
        "Q1": (datetime.date(2026, 1, 1), datetime.date(2026, 3, 31)),
        "Q2": (datetime.date(2026, 4, 1), datetime.date(2026, 6, 30)),
        "Q3": (datetime.date(2026, 7, 1), datetime.date(2026, 9, 30)),
        "Q4": (datetime.date(2026, 10, 1), datetime.date(2026, 12, 31)),
    }
    quarters = ["Q1", "Q2", "Q3", "Q4"]

    # Try PostgreSQL first
    try:
        with psycopg.connect(settings.POSTGRES_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE shipments, orders, products, vendors RESTART IDENTITY CASCADE;")
                vendor_id_map = {}
                for v in VENDORS_DATA:
                    cur.execute(
                        """
                        INSERT INTO vendors (vendor_name, tier, contact_email, contract_doc_name)
                        VALUES (%s, %s, %s, %s) RETURNING vendor_id;
                        """,
                        (v["vendor_name"], v["tier"], v["contact_email"], v["contract_doc_name"])
                    )
                    v_id = cur.fetchone()[0]
                    vendor_id_map[v["vendor_name"]] = {"id": v_id, "sla_days": v["sla_days"]}

                product_ids = []
                product_prices = {}
                for p in PRODUCTS_DATA:
                    cur.execute(
                        """
                        INSERT INTO products (sku, product_name, category, unit_price)
                        VALUES (%s, %s, %s, %s) RETURNING product_id;
                        """,
                        (p["sku"], p["product_name"], p["category"], p["unit_price"])
                    )
                    pid = cur.fetchone()[0]
                    product_ids.append(pid)
                    product_prices[pid] = p["unit_price"]

                vendor_list = list(vendor_id_map.values())
                orders_to_insert = []
                shipments_to_insert = []

                for order_idx in range(1, total_orders + 1):
                    q = quarters[(order_idx - 1) % 4]
                    start_date, end_date = quarter_ranges[q]
                    day_offset = random.randint(0, (end_date - start_date).days)
                    order_date = start_date + datetime.timedelta(days=day_offset)
                    region = random.choice(regions)
                    pid = random.choice(product_ids)
                    quantity = random.randint(1, 20)
                    total_rev = round(quantity * product_prices[pid], 2)
                    is_breached = random.random() < 0.18
                    status = "Delayed" if is_breached else ("Delivered" if random.random() > 0.05 else "Cancelled")

                    orders_to_insert.append((order_idx, order_date, q, region, pid, quantity, total_rev, status))

                    v_info = random.choice(vendor_list)
                    promised = v_info["sla_days"]
                    actual = promised + random.randint(1, 6) if is_breached else random.randint(1, promised)
                    shipments_to_insert.append((order_idx, order_idx, v_info["id"], promised, actual, is_breached))

                cur.executemany(
                    "INSERT INTO orders (order_id, order_date, quarter, region, product_id, quantity, total_revenue, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s);",
                    orders_to_insert
                )
                cur.executemany(
                    "INSERT INTO shipments (shipment_id, order_id, vendor_id, promised_days, actual_days, sla_breached) VALUES (%s, %s, %s, %s, %s, %s);",
                    shipments_to_insert
                )
                cur.execute("SELECT setval('orders_order_id_seq', (SELECT MAX(order_id) FROM orders));")
                cur.execute("SELECT setval('shipments_shipment_id_seq', (SELECT MAX(shipment_id) FROM shipments));")
            conn.commit()
            print(f"Successfully seeded PostgreSQL with {total_orders} orders & shipments.")
    except Exception as e:
        print(f"PostgreSQL not reachable ({e}). Seeding local SQLite database...")

    # Always ensure SQLite database is populated as well
    random.seed(42)
    Faker.seed(42)
    with sqlite3.connect(SQLITE_DB_PATH) as s_conn:
        s_cur = s_conn.cursor()
        s_cur.execute("DELETE FROM shipments;")
        s_cur.execute("DELETE FROM orders;")
        s_cur.execute("DELETE FROM products;")
        s_cur.execute("DELETE FROM vendors;")

        vendor_id_map = {}
        for v in VENDORS_DATA:
            s_cur.execute(
                "INSERT INTO vendors (vendor_name, tier, contact_email, contract_doc_name) VALUES (?, ?, ?, ?);",
                (v["vendor_name"], v["tier"], v["contact_email"], v["contract_doc_name"])
            )
            v_id = s_cur.lastrowid
            vendor_id_map[v["vendor_name"]] = {"id": v_id, "sla_days": v["sla_days"]}

        product_ids = []
        product_prices = {}
        for p in PRODUCTS_DATA:
            s_cur.execute(
                "INSERT INTO products (sku, product_name, category, unit_price) VALUES (?, ?, ?, ?);",
                (p["sku"], p["product_name"], p["category"], p["unit_price"])
            )
            pid = s_cur.lastrowid
            product_ids.append(pid)
            product_prices[pid] = p["unit_price"]

        vendor_list = list(vendor_id_map.values())
        orders_to_insert = []
        shipments_to_insert = []

        for order_idx in range(1, total_orders + 1):
            q = quarters[(order_idx - 1) % 4]
            start_date, end_date = quarter_ranges[q]
            day_offset = random.randint(0, (end_date - start_date).days)
            order_date = (start_date + datetime.timedelta(days=day_offset)).isoformat()
            region = random.choice(regions)
            pid = random.choice(product_ids)
            quantity = random.randint(1, 20)
            total_rev = round(quantity * product_prices[pid], 2)
            is_breached = random.random() < 0.18
            status = "Delayed" if is_breached else ("Delivered" if random.random() > 0.05 else "Cancelled")

            orders_to_insert.append((order_idx, order_date, q, region, pid, quantity, total_rev, status))

            v_info = random.choice(vendor_list)
            promised = v_info["sla_days"]
            actual = promised + random.randint(1, 6) if is_breached else random.randint(1, promised)
            shipments_to_insert.append((order_idx, order_idx, v_info["id"], promised, actual, 1 if is_breached else 0))

        s_cur.executemany(
            "INSERT INTO orders (order_id, order_date, quarter, region, product_id, quantity, total_revenue, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
            orders_to_insert
        )
        s_cur.executemany(
            "INSERT INTO shipments (shipment_id, order_id, vendor_id, promised_days, actual_days, sla_breached) VALUES (?, ?, ?, ?, ?, ?);",
            shipments_to_insert
        )
        s_conn.commit()
        print(f"Successfully seeded SQLite fallback with {total_orders} orders & shipments at {SQLITE_DB_PATH}.")


if __name__ == "__main__":
    seed_database()
