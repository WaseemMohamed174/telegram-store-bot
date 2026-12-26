"""Stock follows the order status. Runs against a temporary database."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["STORE_DIR"] = tempfile.mkdtemp()
os.environ["STORE_CONFIG"] = json.dumps({"admin": {"user_id": 1}})
sys.path.insert(0, str(ROOT / "core"))

import database as db  # noqa: E402

db.init_db()
with db.get_connection() as conn:
    product = conn.execute("SELECT category, name FROM products LIMIT 1").fetchone()
    CATEGORY, NAME = product["category"], product["name"]


def stock():
    with db.get_connection() as conn:
        return conn.execute(
            "SELECT quantity FROM products WHERE category = ? AND name = ?", (CATEGORY, NAME)
        ).fetchone()["quantity"]


def set_stock(value):
    db.update_product_field(CATEGORY, NAME, "quantity", value)


def new_order(quantity):
    return db.create_order(1, {CATEGORY: {NAME: {"quantity": quantity, "price": 1}}}, quantity, 1)


def move(order_id, status, expected_stock):
    assert db.update_order_status(order_id, status), status
    assert stock() == expected_stock, (status, stock(), expected_stock)


set_stock(10)
order = new_order(3)
assert stock() == 10  # pending orders do not reserve stock
move(order, "approved", 7)
move(order, "cancellation_requested", 7)
move(order, "approved", 7)  # cancellation rejected: no second deduction
move(order, "completed", 7)
move(order, "approved", 7)  # staff reopens a delivered order
move(order, "cancelled", 10)
move(order, "cancelled", 10)  # restored only once
move(order, "approved", 7)  # reactivated after cancellation
move(order, "completed", 7)
move(order, "pending", 7)  # client orders the same items again
move(order, "approved", 4)

set_stock(2)
big = new_order(3)
assert db.update_order_status(big, "approved") is False
assert db.get_order(big)["status"] == "pending" and stock() == 2
assert db.get_stock_shortages(db.get_order(big)["items"])
move(big, "cancelled", 2)  # never deducted, so nothing to restore

print("Stock tests passed")
