# database.py

import sqlite3
import os
import json
from typing import Optional, Dict, List, Any
import base64
from datetime import datetime
from contextlib import contextmanager

from default_data import *
from shared.fuzzy import fuzzy_filter


# ═══════════════════════════════════════════════════
#  PATHS & CONFIG
# ═══════════════════════════════════════════════════
STORE_DIR = os.environ.get("STORE_DIR")

if not STORE_DIR:
    raise RuntimeError("STORE_DIR غير معرّف في متغيرات البيئة")

STORE_DIR = os.path.abspath(STORE_DIR)

try:
    STORE_CONFIG = json.loads(os.environ.get("STORE_CONFIG", "{}"))
except json.JSONDecodeError:
    STORE_CONFIG = {}

ADMIN_DATA = STORE_CONFIG.get("admin") or {}

if not ADMIN_DATA.get("user_id"):
    raise RuntimeError("admin.user_id مطلوب في config.json")

DB_PATH = os.path.join(STORE_DIR, "shop.db")


# ═══════════════════════════════════════════════════
#  CONNECTION & INIT
# ═══════════════════════════════════════════════════
@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'anonymous',
                name TEXT,
                gender TEXT,
                phone TEXT,
                location TEXT,
                credit_balance REAL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activity TIMESTAMP,
                is_blocked INTEGER DEFAULT 0,
                permissions TEXT DEFAULT '[]'
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                description TEXT DEFAULT '',
                images TEXT DEFAULT '[]',
                videos TEXT DEFAULT '[]',
                is_active INTEGER DEFAULT 1,
                UNIQUE(category, name)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS carts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                cart_name TEXT NOT NULL DEFAULT 'السلة الرئيسية',
                is_default INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_reminder_at TIMESTAMP,
                reminder_count INTEGER DEFAULT 0,
                reminders_enabled INTEGER DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cart_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                UNIQUE(cart_id, category, product_name),
                FOREIGN KEY (cart_id) REFERENCES carts(id) ON DELETE CASCADE,
                FOREIGN KEY (category, product_name) REFERENCES products(category, name)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payment_methods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                name TEXT NOT NULL UNIQUE,
                account_details TEXT DEFAULT '{}',
                notes TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                items TEXT NOT NULL,
                total_price REAL NOT NULL,
                payment_method_id INTEGER,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                delivery_location TEXT DEFAULT '',
                delivery_code TEXT DEFAULT '',
                client_order_message_id INTEGER,
                approved_by_user_id INTEGER,
                delivered_by_user_id INTEGER,
                cancelled_by_user_id INTEGER,
                coupon_id INTEGER,
                discount_amount REAL DEFAULT 0,
                pending_reminder_sent INTEGER DEFAULT 0,
                staff_alert_sent INTEGER DEFAULT 0,
                stock_deducted INTEGER DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (payment_method_id) REFERENCES payment_methods(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS offers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                schedule_type TEXT NOT NULL,
                schedule_time TEXT,
                text TEXT NOT NULL,
                description TEXT DEFAULT '',
                media TEXT DEFAULT '[]',
                products TEXT DEFAULT '[]',
                target_criteria TEXT DEFAULT '{}',
                status TEXT DEFAULT 'draft',
                categories TEXT DEFAULT '[]',
                end_time TEXT,
                channel_message_id INTEGER,
                client_message_ids TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_type TEXT NOT NULL,
                owner_id INTEGER NOT NULL,
                media_type TEXT NOT NULL,
                media_order INTEGER DEFAULT 0,
                file_name TEXT DEFAULT '',
                data BLOB NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_media_owner
            ON media(owner_type, owner_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_media_owner_type
            ON media(owner_type, owner_id, media_type)
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                client_message_id INTEGER,
                processed_by_user_id INTEGER,
                resolved_by_user_id INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                criteria TEXT NOT NULL,
                excluded_user_ids TEXT DEFAULT '[]',
                included_user_ids TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                complaint_id INTEGER,
                client_user_id INTEGER NOT NULL,
                staff_user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                initiator TEXT NOT NULL,
                pause_by TEXT DEFAULT 'none',
                postponed_until TIMESTAMP,
                staff_approved_resume INTEGER DEFAULT 0,
                client_approved_resume INTEGER DEFAULT 0,
                staff_last_read_msg_id INTEGER DEFAULT 0,
                client_last_read_msg_id INTEGER DEFAULT 0,
                deadline TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CHECK (order_id IS NOT NULL OR complaint_id IS NOT NULL),
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (complaint_id) REFERENCES complaints(id),
                FOREIGN KEY (client_user_id) REFERENCES users(user_id),
                FOREIGN KEY (staff_user_id) REFERENCES users(user_id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                sender_user_id INTEGER NOT NULL,
                sender_role TEXT NOT NULL,
                message_type TEXT NOT NULL,
                content TEXT DEFAULT '{}',
                caption TEXT DEFAULT '',
                delivered INTEGER DEFAULT 1,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                warning_type TEXT NOT NULL,
                warned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS coupons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL,
                value REAL NOT NULL,
                min_order_amount REAL DEFAULT 0,
                max_discount REAL,
                usage_limit INTEGER,
                used_count INTEGER DEFAULT 0,
                valid_until TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS coupon_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                coupon_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                order_id INTEGER NOT NULL,
                discount_amount REAL NOT NULL,
                used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (coupon_id) REFERENCES coupons(id),
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS product_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                order_id INTEGER,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, product_id, order_id),
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wishlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, product_id),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS moderation_violations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                violation_type TEXT NOT NULL,
                place TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ترقية قواعد البيانات القديمة
        order_columns = {r['name'] for r in cursor.execute("PRAGMA table_info(orders)")}
        if 'stock_deducted' not in order_columns:
            cursor.execute("ALTER TABLE orders ADD COLUMN stock_deducted INTEGER DEFAULT 0")

        conn.commit()

        config_settings = {
            'admin_group_id': str(STORE_CONFIG.get("admin_group_id", "")),
            'channel_id': str(STORE_CONFIG.get("channel_id", "")),
            'admin_password': STORE_CONFIG.get("admin_password", ""),
        }

        for key, value in config_settings.items():
            cursor.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

        settings_defaults = {
            'low_stock_threshold': '5',
            'developer_user_id': str(ADMIN_DATA["user_id"]),
            'abandoned_cart_hours': '24',
            'abandoned_cart_max_reminders': '2',
            'staff_alert_hours': '1',
            'pending_order_reminder_hours': '48',
            'moderation_ban_threshold': '5',
            'credits_total': '25',
            'credits_used': '0',
        }
            
        for key, value in settings_defaults.items():
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))

        cursor.execute("SELECT COUNT(*) FROM users WHERE user_id = ?", (ADMIN_DATA["user_id"],))
        if cursor.fetchone()[0] == 0:
            cursor.execute("""
                INSERT INTO users (user_id, role, name, gender, phone, location, credit_balance, is_blocked, permissions)
                VALUES (?, 'admin', ?, ?, ?, ?, 0, 0, '[]')
            """, (
                ADMIN_DATA["user_id"],
                ADMIN_DATA.get("name", "الأدمن"),
                ADMIN_DATA.get("gender", "رجل"),
                ADMIN_DATA.get("phone", ""),
                ADMIN_DATA.get("location", ""),
            ))

        for client in DUMMY_CLIENTS:
            cursor.execute("""
                INSERT OR IGNORE INTO users (user_id, role, name, gender, phone, location, credit_balance, is_blocked, permissions)
                VALUES (?, 'client', ?, ?, ?, ?, ?, ?, '[]')
            """, (
                client["user_id"], client["name"], client["gender"], client["phone"],
                client["location"], client["credit_balance"],
                client.get("is_blocked", 0)
            ))

        for emp in DEFAULT_EMPLOYEES:
            cursor.execute("""
                INSERT OR IGNORE INTO users (user_id, role, name, gender, phone, location, credit_balance, is_blocked, permissions)
                VALUES (?, 'employee', ?, ?, ?, ?, 0, 0, '[]')
            """, (
                emp["user_id"], emp["name"], emp["gender"], emp["phone"], emp["location"],
            ))

        cursor.execute("SELECT COUNT(*) FROM products")
        if cursor.fetchone()[0] == 0:
            for category, products in DEFAULT_PRODUCTS.items():
                for name, data in products.items():
                    cursor.execute("""
                        INSERT OR IGNORE INTO products
                        (category, name, price, quantity, description, images, videos, is_active)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        category, name, data["price"], data["quantity"],
                        data["description"],
                        json.dumps(data.get("images", [])),
                        json.dumps(data.get("videos", [])),
                        1 if data.get("is_active", True) else 0
                    ))

        cursor.execute("SELECT COUNT(*) FROM payment_methods")
        if cursor.fetchone()[0] == 0:
            for pm in DEFAULT_PAYMENT_METHODS:
                cursor.execute("""
                    INSERT OR IGNORE INTO payment_methods (category, name, account_details, notes, is_active)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    pm["category"], pm["name"],
                    json.dumps(pm.get("account_details", {})),
                    pm.get("notes", ""),
                    pm.get("is_active", 1)
                ))

        cursor.execute("SELECT COUNT(*) FROM orders")
        if cursor.fetchone()[0] == 0:
            for order in DEFAULT_ORDERS:
                cursor.execute("""
                    INSERT INTO orders
                    (user_id, items, total_price, payment_method_id, status, created_at,
                     delivery_location, delivery_code, client_order_message_id,
                     approved_by_user_id, delivered_by_user_id, cancelled_by_user_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    order["user_id"], order["items"], order["total_price"],
                    order["payment_method_id"], order["status"], order["created_at"],
                    order.get("delivery_location", ""),
                    order.get("delivery_code", ""),
                    order.get("client_order_message_id"),
                    order.get("approved_by_user_id"),
                    order.get("delivered_by_user_id"),
                    order.get("cancelled_by_user_id")
                ))

        cursor.execute("SELECT COUNT(*) FROM offers")
        if cursor.fetchone()[0] == 0:
            for offer in DEFAULT_OFFERS:
                cursor.execute("""
                    INSERT INTO offers
                    (type, schedule_type, schedule_time, text, description, media,
                     products, target_criteria, status, categories, end_time,
                     created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    offer["type"], offer["schedule_type"], offer.get("schedule_time"),
                    offer["text"], offer.get("description", ""),
                    json.dumps(offer.get("media", [])),
                    json.dumps(offer.get("products", [])),
                    json.dumps(offer.get("target_criteria", {})),
                    offer.get("status", "draft"),
                    json.dumps(offer.get("categories", [])),
                    offer.get("end_time"),
                    offer.get("created_at"), offer.get("updated_at")
                ))

        cursor.execute("SELECT COUNT(*) FROM complaints")
        if cursor.fetchone()[0] == 0:
            for complaint in DEFAULT_COMPLAINTS:
                cursor.execute("""
                    INSERT INTO complaints
                    (user_id, text, status, created_at, updated_at,
                     client_message_id, processed_by_user_id, resolved_by_user_id)
                    VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
                """, (
                    complaint["user_id"], complaint["text"], complaint["status"],
                    complaint["created_at"], complaint["updated_at"],
                    complaint.get("processed_by_user_id"),
                    complaint.get("resolved_by_user_id"),
                ))

        cursor.execute("SELECT COUNT(*) FROM client_segments")
        if cursor.fetchone()[0] == 0:
            for segment in DEFAULT_SEGMENTS:
                cursor.execute("""
                    INSERT INTO client_segments (name, criteria, excluded_user_ids, included_user_ids)
                    VALUES (?, ?, ?, ?)
                """, (
                    segment["name"], segment["criteria"],
                    segment.get("excluded_user_ids", "[]"),
                    segment.get("included_user_ids", "[]")
                ))

        cursor.execute("SELECT user_id FROM users WHERE role = 'client'")
        for row in cursor.fetchall():
            uid = row['user_id']
            cursor.execute("SELECT id FROM carts WHERE user_id = ? AND is_default = 1", (uid,))
            if cursor.fetchone() is None:
                cursor.execute(
                    "INSERT INTO carts (user_id, cart_name, is_default) VALUES (?, 'السلة الرئيسية', 1)",
                    (uid,)
                )

        conn.commit()
    print(f"✅ تم تهيئة قاعدة البيانات في: {DB_PATH}")


# ═══════════════════════════════════════════════════
#  SETTINGS
# ═══════════════════════════════════════════════════
def get_setting(key: str) -> Optional[str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row['value'] if row else None


def set_setting(key: str, value: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))
        conn.commit()


# ═══════════════════════════════════════════════════
#  CREDITS
# ═══════════════════════════════════════════════════
def get_credits_info() -> Dict[str, int]:
    total = int(get_setting('credits_total') or '25')
    used = int(get_setting('credits_used') or '0')
    return {'total': total, 'used': used, 'remaining': max(0, total - used)}


def has_credits() -> bool:
    return get_credits_info()['remaining'] > 0


def try_deduct_credit() -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT value FROM settings WHERE key = 'credits_total'")
        r = cursor.fetchone()
        total = int(r['value']) if r else 25

        cursor.execute("SELECT value FROM settings WHERE key = 'credits_used'")
        r = cursor.fetchone()
        used = int(r['value']) if r else 0

        if used >= total:
            return False

        cursor.execute("""
            INSERT INTO settings (key, value) VALUES ('credits_used', '1')
            ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT)
        """)
        conn.commit()
        return True


def format_credits() -> str:
    info = get_credits_info()
    return f"{info['remaining']}/{info['total']}"


# ═══════════════════════════════════════════════════
#  USERS
# ═══════════════════════════════════════════════════
def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def create_user(user_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id, role) VALUES (?, 'anonymous')", (user_id,))
        conn.commit()
    return get_user(user_id)


def update_user_field(user_id: int, field: str, value: Any) -> None:
    allowed_fields = {'role', 'name', 'gender', 'phone', 'location', 'credit_balance', 'last_activity'}
    if field not in allowed_fields:
        raise ValueError(f"الحقل {field} غير مسموح به")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        conn.commit()


def is_admin(user_id: int) -> bool:
    user = get_user(user_id)
    return user is not None and user.get('role') == 'admin'


def is_employee(user_id: int) -> bool:
    user = get_user(user_id)
    return user is not None and user.get('role') == 'employee'


def is_staff(user_id: int) -> bool:
    user = get_user(user_id)
    return user is not None and user.get('role') in ('admin', 'employee')


def is_blocked(user_id: int) -> bool:
    user = get_user(user_id)
    return user is not None and user.get('is_blocked', 0) == 1


def block_user(user_id: int) -> None:
    user = get_user(user_id)
    if user and user.get('role') == 'admin': return
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET is_blocked = 1 WHERE user_id = ?", (user_id,))
        conn.commit()


def unblock_user(user_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET is_blocked = 0 WHERE user_id = ?", (user_id,))
        conn.commit()


def check_and_apply_auto_ban(user_id: int) -> bool:
    user = get_user(user_id)
    if not user or user.get('role') == 'admin' or user.get('is_blocked', 0) == 1:
        return False
    threshold_str = get_setting('moderation_ban_threshold')
    threshold = int(threshold_str) if threshold_str else 5
    if count_violations(user_id) >= threshold:
        block_user(user_id)
        return True
    return False


def delete_user(user_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM cart_items WHERE cart_id IN (SELECT id FROM carts WHERE user_id = ?)", (user_id,))
        cursor.execute("DELETE FROM carts WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM orders WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM complaints WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        conn.commit()


# ═══════════════════════════════════════════════════
#  CATEGORIES & PRODUCTS
# ═══════════════════════════════════════════════════
def get_all_categories() -> List[str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT category FROM products")
        return [row['category'] for row in cursor.fetchall()]


def get_products_by_category(category: str) -> Dict[str, Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE category = ? ORDER BY id", (category,))
        return {
            row['name']: {
                'id': row['id'],
                'price': row['price'],
                'quantity': row['quantity'],
                'description': row['description'],
                'images': json.loads(row['images']),
                'videos': json.loads(row['videos']),
                'is_active': bool(row['is_active'])
            }
            for row in cursor.fetchall()
        }


def get_product(category: str, name: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE category = ? AND name = ?", (category, name))
        row = cursor.fetchone()
        if not row:
            return None
        return {
            'price': row['price'],
            'quantity': row['quantity'],
            'description': row['description'],
            'images': json.loads(row['images']),
            'videos': json.loads(row['videos']),
            'is_active': bool(row['is_active'])
        }


def get_product_by_id(product_id: int) -> Optional[tuple]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return (
            row['category'],
            row['name'],
            {
                'price': row['price'],
                'quantity': row['quantity'],
                'description': row['description'],
                'images': json.loads(row['images']),
                'videos': json.loads(row['videos']),
                'is_active': bool(row['is_active'])
            }
        )


def get_product_id_by_name(category: str, name: str) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM products WHERE category = ? AND name = ?", (category, name))
        row = cursor.fetchone()
        return row['id'] if row else None


def get_all_products() -> Dict[str, Dict[str, Dict[str, Any]]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products ORDER BY id")
        result: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in cursor.fetchall():
            result.setdefault(row['category'], {})[row['name']] = {
                'price': row['price'],
                'quantity': row['quantity'],
                'description': row['description'],
                'images': json.loads(row['images']),
                'videos': json.loads(row['videos']),
                'is_active': bool(row['is_active'])
            }
        return result


def add_category(category: str) -> bool:
    return category not in get_all_categories()


def rename_category(old_name: str, new_name: str) -> bool:
    if new_name in get_all_categories():
        return False
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE products SET category = ? WHERE category = ?", (new_name, old_name))
        conn.commit()
    return True


def delete_category(category: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM products WHERE category = ?", (category,))
        conn.commit()


def add_product(category: str, name: str, price: float, quantity: int,
                description: str, images: List[int], videos: List[int]) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO products (category, name, price, quantity, description, images, videos)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (category, name, price, quantity, description, json.dumps(images), json.dumps(videos)))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def update_product_field(category: str, name: str, field: str, value: Any) -> None:
    allowed_fields = {'price', 'quantity', 'description', 'images', 'videos', 'is_active', 'name', 'category'}
    if field not in allowed_fields:
        raise ValueError(f"الحقل {field} غير مسموح به")
    if field in ('images', 'videos'):
        value = json.dumps(value)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE products SET {field} = ? WHERE category = ? AND name = ?",
                       (value, category, name))
        conn.commit()


def set_product_active(category: str, name: str, is_active: bool) -> None:
    update_product_field(category, name, 'is_active', 1 if is_active else 0)


def delete_product(category: str, name: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM products WHERE category = ? AND name = ?", (category, name))
        conn.commit()


# ═══════════════════════════════════════════════════
#  CARTS
# ═══════════════════════════════════════════════════
def create_cart(user_id: int, cart_name: str, is_default: bool = False) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO carts (user_id, cart_name, is_default)
                VALUES (?, ?, ?)
            """, (user_id, cart_name, 1 if is_default else 0))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def get_or_create_default_cart(user_id: int) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM carts WHERE user_id = ? AND is_default = 1 LIMIT 1", (user_id,))
        row = cursor.fetchone()
        if row:
            return row['id']
        cursor.execute(
            "INSERT INTO carts (user_id, cart_name, is_default) VALUES (?, 'السلة الرئيسية', 1)",
            (user_id,)
        )
        conn.commit()
        return cursor.lastrowid


def get_user_carts(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.cart_name, c.is_default, c.created_at, c.last_updated,
                   COUNT(ci.id) AS items_count,
                   COALESCE(SUM(ci.quantity * p.price), 0) AS total_value,
                   COALESCE(SUM(ci.quantity), 0) AS total_quantity
            FROM carts c
            LEFT JOIN cart_items ci ON ci.cart_id = c.id
            LEFT JOIN products p ON ci.category = p.category AND ci.product_name = p.name
            WHERE c.user_id = ?
            GROUP BY c.id
            ORDER BY c.is_default DESC, c.created_at ASC
        """, (user_id,))
        return [dict(r) for r in cursor.fetchall()]


def get_cart_by_id(cart_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM carts WHERE id = ?", (cart_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def rename_cart(cart_id: int, new_name: str) -> bool:
    if not new_name or not new_name.strip():
        return False
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE carts SET cart_name = ?, last_updated = CURRENT_TIMESTAMP WHERE id = ?",
                       (new_name.strip(), cart_id))
        conn.commit()
        return cursor.rowcount > 0


def delete_cart(cart_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT is_default FROM carts WHERE id = ?", (cart_id,))
        row = cursor.fetchone()
        if not row or row['is_default'] == 1:
            return False
        cursor.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
        cursor.execute("DELETE FROM carts WHERE id = ?", (cart_id,))
        conn.commit()
        return True


def add_to_cart_v2(cart_id: int, category: str, product_name: str, quantity: int = 1) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO cart_items (cart_id, category, product_name, quantity)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(cart_id, category, product_name)
            DO UPDATE SET quantity = quantity + excluded.quantity
        """, (cart_id, category, product_name, quantity))
        cursor.execute("UPDATE carts SET last_updated = CURRENT_TIMESTAMP WHERE id = ?", (cart_id,))
        conn.commit()


def remove_from_cart_v2(cart_id: int, category: str, product_name: str, quantity: int = 1) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT quantity FROM cart_items WHERE cart_id = ? AND category = ? AND product_name = ?",
            (cart_id, category, product_name)
        )
        row = cursor.fetchone()
        if not row:
            return False
        new_qty = row['quantity'] - quantity
        if new_qty <= 0:
            cursor.execute(
                "DELETE FROM cart_items WHERE cart_id = ? AND category = ? AND product_name = ?",
                (cart_id, category, product_name)
            )
            deleted = True
        else:
            cursor.execute(
                "UPDATE cart_items SET quantity = ? WHERE cart_id = ? AND category = ? AND product_name = ?",
                (new_qty, cart_id, category, product_name)
            )
            deleted = False
        cursor.execute("UPDATE carts SET last_updated = CURRENT_TIMESTAMP WHERE id = ?", (cart_id,))
        conn.commit()
        return deleted


def get_cart_items_v2(cart_id: int) -> Dict[str, Dict[str, Dict[str, Any]]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT ci.category, ci.product_name, ci.quantity,
                   p.price, p.description, p.images, p.videos, p.is_active
            FROM cart_items ci
            JOIN products p ON ci.category = p.category AND ci.product_name = p.name
            WHERE ci.cart_id = ? AND p.is_active = 1
        """, (cart_id,))
        result: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in cursor.fetchall():
            result.setdefault(row['category'], {})[row['product_name']] = {
                'quantity': row['quantity'],
                'price': row['price'],
                'description': row['description'],
                'images': json.loads(row['images']),
                'videos': json.loads(row['videos']),
                'is_active': bool(row['is_active'])
            }
        return result


def clear_cart_v2(cart_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
        cursor.execute("UPDATE carts SET last_updated = CURRENT_TIMESTAMP WHERE id = ?", (cart_id,))
        conn.commit()


def get_cart_item_v2(cart_id: int, category: str, product_name: str) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT quantity FROM cart_items WHERE cart_id = ? AND category = ? AND product_name = ?",
            (cart_id, category, product_name)
        )
        row = cursor.fetchone()
        return row['quantity'] if row else None


def get_product_total_qty_in_user_carts(user_id: int, category: str, product_name: str) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COALESCE(SUM(ci.quantity), 0) AS total
            FROM cart_items ci
            JOIN carts c ON ci.cart_id = c.id
            WHERE c.user_id = ? AND ci.category = ? AND ci.product_name = ?
        """, (user_id, category, product_name))
        row = cursor.fetchone()
        return row['total'] if row else 0


def get_abandoned_carts(hours_threshold: int = 24, max_reminders: int = 2) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id AS cart_id, c.user_id, c.cart_name,
                   c.last_updated, c.last_reminder_at, c.reminder_count,
                   COUNT(ci.id) AS items_count,
                   COALESCE(SUM(ci.quantity * p.price), 0) AS total_value,
                   COALESCE(SUM(ci.quantity), 0) AS total_quantity
            FROM carts c
            JOIN cart_items ci ON ci.cart_id = c.id
            JOIN users u ON u.user_id = c.user_id
            LEFT JOIN products p ON ci.category = p.category AND ci.product_name = p.name
            WHERE c.reminder_count < ?
              AND COALESCE(c.reminders_enabled, 1) = 1
              AND COALESCE(u.is_blocked, 0) = 0
              AND datetime(c.last_updated) <= datetime('now', '-' || ? || ' hours')
              AND (c.last_reminder_at IS NULL
                   OR datetime(c.last_reminder_at) <= datetime('now', '-12 hours'))
            GROUP BY c.id
            HAVING items_count > 0
            ORDER BY c.last_updated ASC
        """, (max_reminders, hours_threshold))
        return [dict(r) for r in cursor.fetchall()]


def mark_cart_reminded(cart_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE carts
            SET last_reminder_at = CURRENT_TIMESTAMP,
                reminder_count = reminder_count + 1
            WHERE id = ?
        """, (cart_id,))
        conn.commit()


def set_cart_as_used(cart_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE carts SET last_reminder_at = NULL, reminder_count = 0 WHERE id = ?", (cart_id,))
        conn.commit()


def toggle_cart_reminders(cart_id: int, enabled: bool) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE carts SET reminders_enabled = ? WHERE id = ?",
                       (1 if enabled else 0, cart_id))
        conn.commit()
        return cursor.rowcount > 0


def get_cart_reminders_status(cart_id: int) -> Optional[bool]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT reminders_enabled FROM carts WHERE id = ?", (cart_id,))
        row = cursor.fetchone()
        if not row:
            return None
        val = row['reminders_enabled']
        return True if val is None else bool(val)


# ═══════════════════════════════════════════════════
#  PAYMENT METHODS
# ═══════════════════════════════════════════════════
def add_payment_method(category: str, name: str, account_details: dict, notes: str = '') -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO payment_methods (category, name, account_details, notes)
                VALUES (?, ?, ?, ?)
            """, (category, name, json.dumps(account_details), notes))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def get_payment_methods(category: Optional[str] = None, active_only: bool = False) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        query = "SELECT * FROM payment_methods"
        conditions = []
        params: List[Any] = []
        if category:
            conditions.append("category = ?")
            params.append(category)
        if active_only:
            conditions.append("is_active = 1")
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY id"
        cursor.execute(query, params)
        return [
            {
                'id': row['id'],
                'category': row['category'],
                'name': row['name'],
                'account_details': json.loads(row['account_details']),
                'notes': row['notes'],
                'is_active': bool(row['is_active'])
            }
            for row in cursor.fetchall()
        ]


def get_payment_method_by_id(method_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM payment_methods WHERE id = ?", (method_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return {
            'id': row['id'],
            'category': row['category'],
            'name': row['name'],
            'account_details': json.loads(row['account_details']),
            'notes': row['notes'],
            'is_active': bool(row['is_active'])
        }


def update_payment_method(method_id: int, field: str, value: Any) -> None:
    allowed_fields = {'category', 'name', 'account_details', 'notes', 'is_active'}
    if field not in allowed_fields:
        raise ValueError(f"الحقل {field} غير مسموح")
    if field == 'account_details':
        value = json.dumps(value)
    if field == 'is_active':
        value = 1 if value else 0
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE payment_methods SET {field} = ? WHERE id = ?", (value, method_id))
        conn.commit()


def delete_payment_method(method_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM payment_methods WHERE id = ?", (method_id,))
        conn.commit()


def toggle_payment_method(method_id: int, active: bool) -> None:
    update_payment_method(method_id, 'is_active', active)


# ═══════════════════════════════════════════════════
#  ORDERS
# ═══════════════════════════════════════════════════
def _order_row_to_dict(row) -> Dict[str, Any]:
    keys = row.keys()
    return {
        'id': row['id'],
        'user_id': row['user_id'],
        'items': json.loads(row['items']),
        'total_price': row['total_price'],
        'payment_method_id': row['payment_method_id'],
        'status': row['status'],
        'created_at': row['created_at'],
        'delivery_location': row['delivery_location'],
        'delivery_code': row['delivery_code'],
        'client_order_message_id': row['client_order_message_id'],
        'approved_by_user_id': row['approved_by_user_id'],
        'delivered_by_user_id': row['delivered_by_user_id'],
        'cancelled_by_user_id': row['cancelled_by_user_id'],
        'coupon_id': row['coupon_id'] if 'coupon_id' in keys else None,
        'discount_amount': row['discount_amount'] if 'discount_amount' in keys else 0,
        'pending_reminder_sent': row['pending_reminder_sent'] if 'pending_reminder_sent' in keys else 0,
        'staff_alert_sent': row['staff_alert_sent'] if 'staff_alert_sent' in keys else 0,
    }


def create_order(user_id: int, items: Dict[str, Dict[str, Dict[str, Any]]],
                 total_price: float, payment_method_id: int,
                 delivery_location: str = '',
                 coupon_id: int = None, discount_amount: float = 0) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO orders 
            (user_id, items, total_price, payment_method_id, status, 
             delivery_location, coupon_id, discount_amount)
            VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
        """, (user_id, json.dumps(items), total_price, payment_method_id,
              delivery_location, coupon_id, discount_amount))
        conn.commit()
        return cursor.lastrowid


def get_order(order_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        row = cursor.fetchone()
        return _order_row_to_dict(row) if row else None


def _stock_shortages(cursor, items: dict) -> List[str]:
    shortages = []
    for category, products in items.items():
        for name, data in products.items():
            row = cursor.execute(
                "SELECT quantity FROM products WHERE category = ? AND name = ?",
                (category, name)
            ).fetchone()
            # المنتج المحذوف أو المتغير اسمه ملوش مخزون نتابعه
            if row and row['quantity'] < data['quantity']:
                shortages.append(f"{name} (المطلوب {data['quantity']}، المتاح {row['quantity']})")
    return shortages


def get_stock_shortages(items: dict) -> List[str]:
    with get_connection() as conn:
        return _stock_shortages(conn.cursor(), items)


def _change_stock(cursor, items: dict, sign: int) -> None:
    for category, products in items.items():
        for name, data in products.items():
            cursor.execute(
                "UPDATE products SET quantity = quantity + ? WHERE category = ? AND name = ?",
                (sign * data['quantity'], category, name)
            )


def update_order_status(order_id: int, status: str) -> bool:
    """
    يغير حالة الطلب ويظبط المخزون في نفس العملية:
    يتخصم عند الموافقة ويرجع عند الإلغاء.
    يرجع False من غير أي تغيير لو المخزون مش كفاية.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")
        order = cursor.execute(
            "SELECT status, items, stock_deducted FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if not order:
            conn.rollback()
            return False

        items = json.loads(order['items'])
        deducted = order['stock_deducted']

        if status == 'approved' and order['status'] in ('pending', 'cancelled') and not deducted:
            if _stock_shortages(cursor, items):
                conn.rollback()
                return False
            _change_stock(cursor, items, -1)
            deducted = 1
        elif status == 'cancelled' and deducted:
            _change_stock(cursor, items, 1)
            deducted = 0
        elif status == 'pending':
            # العميل بيعيد طلب اتسلم قبل كده: الموافقة الجديدة تخصم من جديد
            deducted = 0

        cursor.execute(
            "UPDATE orders SET status = ?, stock_deducted = ? WHERE id = ?",
            (status, deducted, order_id)
        )
        conn.commit()
        return True


def get_user_orders(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
        return [_order_row_to_dict(row) for row in cursor.fetchall()]


def get_orders_by_status(status: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM orders WHERE status = ? ORDER BY created_at DESC", (status,))
        return [_order_row_to_dict(row) for row in cursor.fetchall()]


def get_active_orders() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM orders 
            WHERE status IN ('pending', 'approved', 'cancellation_requested')
            ORDER BY created_at DESC
        """)
        return [_order_row_to_dict(row) for row in cursor.fetchall()]


def update_order_delivery_code(order_id: int, code: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE orders SET delivery_code = ? WHERE id = ?", (code, order_id))
        conn.commit()


def update_order_client_message_id(order_id: int, message_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE orders SET client_order_message_id = ? WHERE id = ?", (message_id, order_id))
        conn.commit()


def update_order_tracking(order_id: int, field: str, user_id: int) -> None:
    allowed_fields = {'approved_by_user_id', 'delivered_by_user_id', 'cancelled_by_user_id'}
    if field not in allowed_fields:
        raise ValueError(f"الحقل {field} غير مسموح")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE orders SET {field} = ? WHERE id = ?", (user_id, order_id))
        conn.commit()


def mark_order_staff_alerted(order_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE orders SET staff_alert_sent = 1 WHERE id = ?", (order_id,))
        conn.commit()


def mark_order_pending_reminder_sent(order_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE orders SET pending_reminder_sent = 1 WHERE id = ?", (order_id,))
        conn.commit()


def get_pending_orders_past_deadline(hours: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, total_price, created_at
            FROM orders
            WHERE status = 'pending'
              AND COALESCE(staff_alert_sent, 0) = 0
              AND datetime(created_at) <= datetime('now', '-' || ? || ' hours')
            ORDER BY created_at ASC
        """, (hours,))
        return [dict(r) for r in cursor.fetchall()]


def get_approved_orders_pending_reminder(hours: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, total_price, created_at, approved_by_user_id
            FROM orders
            WHERE status = 'approved'
              AND COALESCE(pending_reminder_sent, 0) = 0
              AND datetime(created_at) <= datetime('now', '-' || ? || ' hours')
            ORDER BY created_at ASC
        """, (hours,))
        return [dict(r) for r in cursor.fetchall()]


# ═══════════════════════════════════════════════════
#  OFFERS
# ═══════════════════════════════════════════════════
def _offer_row_to_dict(row) -> Dict[str, Any]:
    keys = row.keys()
    offer = dict(row)
    offer['media'] = json.loads(offer['media']) if offer['media'] else []
    offer['products'] = json.loads(offer['products']) if offer['products'] else []
    offer['categories'] = json.loads(offer['categories']) if offer['categories'] else []
    offer['description'] = offer['description'] if 'description' in keys else ''
    offer['end_time'] = offer['end_time'] if 'end_time' in keys else None
    offer['channel_message_id'] = offer['channel_message_id'] if 'channel_message_id' in keys else None
    offer['client_message_ids'] = json.loads(offer['client_message_ids']) if offer['client_message_ids'] else []
    offer['target_criteria'] = json.loads(offer['target_criteria']) if offer['target_criteria'] else {}
    return offer


def create_offer(offer_type: str, schedule_type: str, text: str,
                 description: str = '', media: List[int] = None,
                 products: List[int] = None,
                 target_criteria: Dict = None, schedule_time: str = None,
                 categories: List[str] = None, end_time: str = None) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO offers (type, schedule_type, schedule_time, text, description, media, products, target_criteria, status, categories, end_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)
        """, (
            offer_type, schedule_type, schedule_time, text, description,
            json.dumps(media or []),
            json.dumps(products or []),
            json.dumps(target_criteria or {}),
            json.dumps(categories or []),
            end_time
        ))
        conn.commit()
        return cursor.lastrowid


def get_offer_by_id(offer_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM offers WHERE id = ?", (offer_id,))
        row = cursor.fetchone()
        return _offer_row_to_dict(row) if row else None


def get_active_offers() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM offers WHERE status = 'active' ORDER BY created_at DESC")
        return [_offer_row_to_dict(row) for row in cursor.fetchall()]


def get_due_scheduled_offers(now_iso: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM offers
            WHERE schedule_type = 'scheduled'
              AND status = 'draft'
              AND schedule_time <= ?
        """, (now_iso,))
        return [_offer_row_to_dict(row) for row in cursor.fetchall()]


def get_expired_offers(now_iso: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM offers
            WHERE status = 'active'
              AND end_time IS NOT NULL
              AND end_time <= ?
        """, (now_iso,))
        return [_offer_row_to_dict(row) for row in cursor.fetchall()]


def get_offers_for_display() -> List[Dict[str, Any]]:
    now_iso = datetime.now().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM offers
            WHERE (status = 'active')
               OR (status = 'draft' AND schedule_type = 'scheduled' AND schedule_time > ?)
            ORDER BY created_at DESC
        """, (now_iso,))
        return [_offer_row_to_dict(row) for row in cursor.fetchall()]


def update_offer_status(offer_id: int, new_status: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE offers SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                       (new_status, offer_id))
        conn.commit()


def update_offer_message_ids(offer_id: int, channel_message_id: Optional[int], client_message_ids: List[dict]) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE offers
            SET channel_message_id = ?, client_message_ids = ?
            WHERE id = ?
        """, (channel_message_id, json.dumps(client_message_ids), offer_id))
        conn.commit()


def get_all_clients() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE role = 'client'")
        return [dict(row) for row in cursor.fetchall()]


def get_user_private_offers(user_id: int) -> List[Dict[str, Any]]:
    now_iso = datetime.now().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM offers
            WHERE type = 'private'
              AND status = 'active'
              AND (end_time IS NULL OR end_time > ?)
            ORDER BY created_at DESC
        """, (now_iso,))
        result = []
        for row in cursor.fetchall():
            try:
                client_msg_ids = json.loads(row['client_message_ids']) if row['client_message_ids'] else []
            except (json.JSONDecodeError, TypeError):
                client_msg_ids = []
            if not any(isinstance(m, dict) and m.get('user_id') == user_id for m in client_msg_ids):
                continue
            result.append(_offer_row_to_dict(row))
        return result


def filter_clients_by_criteria(criteria: Dict[str, Any]) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        query = "SELECT * FROM users WHERE role = 'client'"
        params: List[Any] = []
        conditions: List[str] = []

        if criteria.get('gender'):
            gender_value = criteria['gender']
            if gender_value in ('male', 'female'):
                gender_value = 'رجل' if gender_value == 'male' else 'امرأة'
            conditions.append("gender = ?")
            params.append(gender_value)

        if criteria.get('avg_price_min') or criteria.get('avg_price_max'):
            avg_subquery = """
                SELECT user_id, AVG(total_price) as avg_price
                FROM orders
                WHERE status != 'cancelled'
                GROUP BY user_id
            """
            if criteria.get('avg_price_min') and criteria['avg_price_min'] > 0:
                conditions.append(f"user_id IN (SELECT user_id FROM ({avg_subquery}) WHERE avg_price >= ?)")
                params.append(criteria['avg_price_min'])
            if criteria.get('avg_price_max') and criteria['avg_price_max'] > 0:
                conditions.append(f"user_id IN (SELECT user_id FROM ({avg_subquery}) WHERE avg_price <= ?)")
                params.append(criteria['avg_price_max'])

        if criteria.get('purchase_rate_min') or criteria.get('purchase_rate_max'):
            purchase_subquery = """
                SELECT user_id, COUNT(*) as purchase_count
                FROM orders
                WHERE created_at >= date('now', '-60 days')
                  AND status != 'cancelled'
                GROUP BY user_id
            """
            if criteria.get('purchase_rate_min') and criteria['purchase_rate_min'] > 0:
                conditions.append(f"user_id IN (SELECT user_id FROM ({purchase_subquery}) WHERE purchase_count >= ?)")
                params.append(criteria['purchase_rate_min'])
            if criteria.get('purchase_rate_max') and criteria['purchase_rate_max'] > 0:
                conditions.append(f"user_id IN (SELECT user_id FROM ({purchase_subquery}) WHERE purchase_count <= ?)")
                params.append(criteria['purchase_rate_max'])

        if criteria.get('purchase_hours'):
            hour_ranges = {
                'الفجر': (4, 6), 'الظهر': (11, 13), 'العصر': (14, 16),
                'المغرب': (17, 19), 'العشاء': (20, 22)
            }
            selected_ranges = [hour_ranges[h] for h in criteria['purchase_hours'] if h in hour_ranges]
            if selected_ranges:
                hour_conditions = [
                    f"(CAST(strftime('%H', created_at) AS INTEGER) BETWEEN {start} AND {end})"
                    for start, end in selected_ranges
                ]
                hour_filter = " OR ".join(hour_conditions)
                conditions.append(f"user_id IN (SELECT user_id FROM orders WHERE {hour_filter} AND status != 'cancelled')")

        if conditions:
            query += " AND " + " AND ".join(conditions)
        cursor.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]


def encode_category_for_deeplink(cat_name: str) -> str:
    encoded = base64.urlsafe_b64encode(cat_name.encode('utf-8')).decode('utf-8')
    return encoded.rstrip('=')


def decode_category_from_deeplink(encoded: str) -> str:
    padding = '=' * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding).decode('utf-8')


# ═══════════════════════════════════════════════════
#  COMPLAINTS
# ═══════════════════════════════════════════════════
def add_complaint(user_id: int, text: str, status: str = 'pending_approval', client_message_id: int = None) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO complaints (user_id, text, status, client_message_id)
            VALUES (?, ?, ?, ?)
        """, (user_id, text, status, client_message_id))
        conn.commit()
        return cursor.lastrowid


def get_complaint_by_id(complaint_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_complaints_by_status(status: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.user_id, c.text, c.status, c.created_at, c.updated_at,
                   u.name as user_name, u.phone as user_phone
            FROM complaints c
            JOIN users u ON c.user_id = u.user_id
            WHERE c.status = ?
            ORDER BY c.created_at DESC
        """, (status,))
        return [dict(row) for row in cursor.fetchall()]


def get_complaints_by_user(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.user_id, c.text, c.status, c.created_at, c.updated_at,
                   u.name as user_name, u.phone as user_phone
            FROM complaints c
            JOIN users u ON c.user_id = u.user_id
            WHERE c.user_id = ?
            ORDER BY c.created_at DESC
        """, (user_id,))
        return [dict(row) for row in cursor.fetchall()]


def update_complaint_status(complaint_id: int, new_status: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE complaints
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (new_status, complaint_id))
        conn.commit()


def update_complaint_tracking(complaint_id: int, field: str, user_id: int) -> None:
    allowed_fields = {'processed_by_user_id', 'resolved_by_user_id'}
    if field not in allowed_fields:
        raise ValueError(f"الحقل {field} غير مسموح")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE complaints SET {field} = ? WHERE id = ?", (user_id, complaint_id))
        conn.commit()


def delete_complaint(complaint_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM complaints WHERE id = ?", (complaint_id,))
        conn.commit()


# ═══════════════════════════════════════════════════
#  EMPLOYEES
# ═══════════════════════════════════════════════════
def get_all_employees() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE role = 'employee'")
        return [dict(row) for row in cursor.fetchall()]


def get_employee(user_id: int) -> Optional[Dict[str, Any]]:
    user = get_user(user_id)
    if user and user.get('role') == 'employee':
        return user
    return None


def remove_employee(user_id: int) -> None:
    update_user_field(user_id, 'role', 'client')


def promote_employee_to_admin(user_id: int) -> bool:
    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        return False
    update_user_field(user_id, 'role', 'admin')
    return True


def get_all_admins() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE role = 'admin'")
        return [dict(r) for r in cursor.fetchall()]


def get_default_admin_id() -> int:
    return ADMIN_DATA["user_id"]


# ═══════════════════════════════════════════════════
#  CLIENTS
# ═══════════════════════════════════════════════════
def get_all_clients_with_stats(sort_by: str = 'newest') -> List[Dict[str, Any]]:
    order_clause = {
        'newest': 'u.created_at DESC',
        'oldest': 'u.created_at ASC',
        'most_orders': 'order_count DESC',
        'highest_total': 'total_spent DESC'
    }.get(sort_by, 'u.created_at DESC')

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            SELECT u.user_id, u.name, u.phone, u.location, u.gender, u.is_blocked,
                   u.created_at, u.last_activity,
                   COUNT(o.id) as order_count,
                   COALESCE(SUM(o.total_price), 0) as total_spent,
                   COALESCE(AVG(o.total_price), 0) as avg_order_value
            FROM users u
            LEFT JOIN orders o ON u.user_id = o.user_id AND o.status != 'cancelled'
            WHERE u.role = 'client'
            GROUP BY u.user_id
            ORDER BY {order_clause}
        """)
        result = []
        for row in cursor.fetchall():
            d = dict(row)
            d['is_blocked'] = bool(d['is_blocked'])
            result.append(d)
        return result


def search_clients(query: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT user_id, name, phone, location, gender, is_blocked,
                   created_at, last_activity
            FROM users
            WHERE role = 'client'
        """)
        clients = [dict(row) for row in cursor.fetchall()]
    return fuzzy_filter(clients, query, ['name', 'phone', 'user_id'])


def get_blocked_clients() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT user_id, name, phone, location, gender, created_at, last_activity
            FROM users
            WHERE role = 'client' AND is_blocked = 1
        """)
        return [dict(row) for row in cursor.fetchall()]


# ═══════════════════════════════════════════════════
#  ADMIN PASSWORD
# ═══════════════════════════════════════════════════
def get_admin_password() -> str:
    return get_setting('admin_password') or 'admin123'


def set_admin_password(new_password: str) -> None:
    set_setting('admin_password', new_password)


def check_admin_password(password: str) -> bool:
    return password == get_admin_password()


# ═══════════════════════════════════════════════════
#  SEGMENTS
# ═══════════════════════════════════════════════════
def _segment_row_to_dict(row) -> Dict[str, Any]:
    seg = dict(row)
    seg['criteria'] = json.loads(seg['criteria'])
    seg['excluded_user_ids'] = json.loads(seg['excluded_user_ids'])
    seg['included_user_ids'] = json.loads(seg['included_user_ids'])
    return seg


def create_segment(name: str, criteria: Dict[str, Any]) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO client_segments (name, criteria)
                VALUES (?, ?)
            """, (name, json.dumps(criteria)))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def delete_segment(segment_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM client_segments WHERE id = ?", (segment_id,))
        conn.commit()


def get_segment(segment_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM client_segments WHERE id = ?", (segment_id,))
        row = cursor.fetchone()
        return _segment_row_to_dict(row) if row else None


def get_all_segments() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM client_segments ORDER BY created_at DESC")
        result = []
        for row in cursor.fetchall():
            seg = _segment_row_to_dict(row)
            seg['client_count'] = len(_get_segment_clients_from_seg(seg))
            result.append(seg)
        return result


def _get_segment_clients_from_seg(seg: Dict[str, Any]) -> List[Dict[str, Any]]:
    base_clients = filter_clients_by_criteria(seg['criteria'])
    clients_dict = {c['user_id']: c for c in base_clients if c.get('user_id')}
    for uid in seg.get('included_user_ids', []):
        if uid not in clients_dict:
            user = get_user(uid)
            if user and user.get('role') == 'client':
                clients_dict[uid] = user
    for uid in seg.get('excluded_user_ids', []):
        clients_dict.pop(uid, None)
    return list(clients_dict.values())


def get_segment_clients(segment_id: int) -> List[Dict[str, Any]]:
    seg = get_segment(segment_id)
    if not seg:
        return []
    return _get_segment_clients_from_seg(seg)


def add_client_to_segment(segment_id: int, user_id: int, mode: str = 'included') -> bool:
    seg = get_segment(segment_id)
    if not seg:
        return False
    if mode == 'included':
        included = seg['included_user_ids']
        if user_id not in included:
            included.append(user_id)
            _update_segment_lists(segment_id, included_user_ids=included)
        return True
    if mode == 'excluded':
        excluded = seg['excluded_user_ids']
        if user_id not in excluded:
            excluded.append(user_id)
            _update_segment_lists(segment_id, excluded_user_ids=excluded)
        return True
    return False


def remove_client_from_segment(segment_id: int, user_id: int, mode: str = 'excluded') -> bool:
    seg = get_segment(segment_id)
    if not seg:
        return False
    if mode == 'included':
        included = seg['included_user_ids']
        if user_id in included:
            included.remove(user_id)
            _update_segment_lists(segment_id, included_user_ids=included)
        return True
    if mode == 'excluded':
        excluded = seg['excluded_user_ids']
        if user_id in excluded:
            excluded.remove(user_id)
            _update_segment_lists(segment_id, excluded_user_ids=excluded)
        return True
    return False


def _update_segment_lists(segment_id: int, included_user_ids: List[int] = None, excluded_user_ids: List[int] = None) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        if included_user_ids is not None:
            cursor.execute("UPDATE client_segments SET included_user_ids = ? WHERE id = ?",
                           (json.dumps(included_user_ids), segment_id))
        if excluded_user_ids is not None:
            cursor.execute("UPDATE client_segments SET excluded_user_ids = ? WHERE id = ?",
                           (json.dumps(excluded_user_ids), segment_id))
        conn.commit()


def search_clients_in_segment(segment_id: int, query: str) -> List[Dict[str, Any]]:
    clients = get_segment_clients(segment_id)
    return fuzzy_filter(clients, query, ['name', 'phone', 'user_id'])


def update_segment_name(segment_id: int, new_name: str) -> bool:
    if any(seg['name'] == new_name and seg['id'] != segment_id for seg in get_all_segments()):
        return False
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE client_segments SET name = ? WHERE id = ?", (new_name, segment_id))
        conn.commit()
    return True


# ═══════════════════════════════════════════════════
#  EMPLOYEE PERMISSIONS
# ═══════════════════════════════════════════════════
ALL_EMPLOYEE_PERMISSIONS = ["products", "orders", "offers", "complaints", "reports"]


def get_employee_permissions(user_id: int) -> List[str]:
    user = get_user(user_id)
    if not user:
        return []
    if user.get('role') == 'admin':
        return list(ALL_EMPLOYEE_PERMISSIONS)
    if user.get('role') != 'employee':
        return []
    try:
        perms = json.loads(user.get('permissions') or '[]')
        if not isinstance(perms, list):
            return []
        return [p for p in perms if p in ALL_EMPLOYEE_PERMISSIONS]
    except (json.JSONDecodeError, TypeError):
        return []


def set_employee_permissions(user_id: int, permissions: List[str]) -> None:
    valid = [p for p in permissions if p in ALL_EMPLOYEE_PERMISSIONS]
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET permissions = ? WHERE user_id = ?",
                       (json.dumps(valid), user_id))
        conn.commit()


def toggle_employee_permission(user_id: int, perm_key: str) -> bool:
    if perm_key not in ALL_EMPLOYEE_PERMISSIONS:
        return False
    current = get_employee_permissions(user_id)
    if perm_key in current:
        current.remove(perm_key)
        enabled = False
    else:
        current.append(perm_key)
        enabled = True
    set_employee_permissions(user_id, current)
    return enabled


def has_permission(user_id: int, perm_key: str) -> bool:
    user = get_user(user_id)
    if not user:
        return False
    if user.get('role') == 'admin':
        return True
    if user.get('role') == 'employee':
        return perm_key in get_employee_permissions(user_id)
    return False


# ═══════════════════════════════════════════════════
#  REPORTS
# ═══════════════════════════════════════════════════
def get_employee_performance_stats(date_from: str = None, date_to: str = None,
                                    employee_user_id: int = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        query = """
            SELECT 
                u.user_id,
                u.name,
                u.role,
                COALESCE(SUM(CASE WHEN o.approved_by_user_id = u.user_id THEN 1 ELSE 0 END), 0) AS approved_count,
                COALESCE(SUM(CASE WHEN o.delivered_by_user_id = u.user_id THEN 1 ELSE 0 END), 0) AS delivered_count,
                COALESCE(SUM(CASE WHEN o.cancelled_by_user_id = u.user_id THEN 1 ELSE 0 END), 0) AS cancelled_count,
                COALESCE(SUM(CASE WHEN c.processed_by_user_id = u.user_id THEN 1 ELSE 0 END), 0) AS processed_count,
                COALESCE(SUM(CASE WHEN c.resolved_by_user_id = u.user_id THEN 1 ELSE 0 END), 0) AS resolved_count
            FROM users u
            LEFT JOIN orders o ON 
                (o.approved_by_user_id = u.user_id OR o.delivered_by_user_id = u.user_id OR o.cancelled_by_user_id = u.user_id)
            LEFT JOIN complaints c ON 
                (c.processed_by_user_id = u.user_id OR c.resolved_by_user_id = u.user_id)
            WHERE u.role IN ('admin', 'employee')
        """
        params: List[Any] = []
        conditions: List[str] = []
        if date_from:
            conditions.append("(o.created_at >= ? OR c.created_at >= ?)")
            params.extend([date_from, date_from])
        if date_to:
            conditions.append("(o.created_at <= ? OR c.created_at <= ?)")
            params.extend([date_to, date_to])
        if employee_user_id:
            conditions.append("u.user_id = ?")
            params.append(employee_user_id)
        if conditions:
            query += " AND " + " AND ".join(conditions)
        query += " GROUP BY u.user_id, u.name, u.role"
        query += " ORDER BY (approved_count + delivered_count + cancelled_count + processed_count + resolved_count) DESC"
        cursor.execute(query, params)
        return [
            {
                'user_id': row['user_id'],
                'name': row['name'],
                'role': row['role'],
                'approved': row['approved_count'],
                'delivered': row['delivered_count'],
                'cancelled': row['cancelled_count'],
                'processed': row['processed_count'],
                'resolved': row['resolved_count'],
                'total': row['approved_count'] + row['delivered_count'] + row['cancelled_count'] + row['processed_count'] + row['resolved_count']
            }
            for row in cursor.fetchall()
        ]


def get_sales_report_data(date_from: str, date_to: str, employee_user_id: int = None) -> Dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.cursor()

        if employee_user_id:
            cursor.execute("""
                SELECT o.id, o.total_price, o.payment_method_id, o.created_at,
                       p.name as payment_name, p.category as payment_category
                FROM orders o
                LEFT JOIN payment_methods p ON o.payment_method_id = p.id
                WHERE o.status = 'completed'
                  AND o.created_at >= ?
                  AND o.created_at <= ?
                  AND (o.approved_by_user_id = ? OR o.delivered_by_user_id = ?)
                ORDER BY o.created_at
            """, (date_from, date_to, employee_user_id, employee_user_id))
        else:
            cursor.execute("""
                SELECT o.id, o.total_price, o.payment_method_id, o.created_at,
                       p.name as payment_name, p.category as payment_category
                FROM orders o
                LEFT JOIN payment_methods p ON o.payment_method_id = p.id
                WHERE o.status = 'completed'
                  AND o.created_at >= ?
                  AND o.created_at <= ?
                ORDER BY o.created_at
            """, (date_from, date_to))

        orders = [dict(row) for row in cursor.fetchall()]

        total_sales = sum(order['total_price'] for order in orders)
        total_orders = len(orders)
        avg_order_value = total_sales / total_orders if total_orders > 0 else 0

        payment_distribution: Dict[str, Dict[str, Any]] = {}
        for order in orders:
            pay_name = order.get('payment_name') or 'غير محدد'
            payment_distribution.setdefault(pay_name, {'count': 0, 'total': 0.0})
            payment_distribution[pay_name]['count'] += 1
            payment_distribution[pay_name]['total'] += order['total_price']

        daily_sales: Dict[str, Dict[str, Any]] = {}
        for order in orders:
            day = order['created_at'][:10]
            daily_sales.setdefault(day, {'orders': 0, 'total': 0.0})
            daily_sales[day]['orders'] += 1
            daily_sales[day]['total'] += order['total_price']

        try:
            dt_from = datetime.fromisoformat(date_from)
            dt_to = datetime.fromisoformat(date_to)
            period_days = (dt_to - dt_from).days + 1
            prev_to = dt_from - timedelta(days=1)
            prev_from = prev_to - timedelta(days=period_days - 1)
            prev_from_str = prev_from.isoformat()
            prev_to_str = prev_to.isoformat()

            if employee_user_id:
                cursor.execute("""
                    SELECT COALESCE(SUM(total_price), 0) as total_sales,
                           COUNT(*) as total_orders
                    FROM orders
                    WHERE status = 'completed'
                      AND created_at >= ?
                      AND created_at <= ?
                      AND (approved_by_user_id = ? OR delivered_by_user_id = ?)
                """, (prev_from_str, prev_to_str, employee_user_id, employee_user_id))
            else:
                cursor.execute("""
                    SELECT COALESCE(SUM(total_price), 0) as total_sales,
                           COUNT(*) as total_orders
                    FROM orders
                    WHERE status = 'completed'
                      AND created_at >= ?
                      AND created_at <= ?
                """, (prev_from_str, prev_to_str))
            prev_row = cursor.fetchone()
            prev_sales = prev_row['total_sales']
            prev_orders = prev_row['total_orders']
        except Exception:
            prev_sales = 0
            prev_orders = 0

        change_percent = ((total_sales - prev_sales) / prev_sales * 100) if prev_sales > 0 else None

        return {
            'total_sales': total_sales,
            'total_orders': total_orders,
            'avg_order_value': avg_order_value,
            'payment_distribution': payment_distribution,
            'daily_sales': daily_sales,
            'change_percent': change_percent,
            'prev_sales': prev_sales,
            'prev_orders': prev_orders,
            'orders': orders
        }


def get_products_report_data(report_type: str, date_from: str = None, date_to: str = None,
                              employee_user_id: int = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()

        if report_type == 'disabled':
            cursor.execute("""
                SELECT id, category, name, price, quantity, is_active
                FROM products
                WHERE is_active = 0
                ORDER BY quantity ASC
            """)
            return [
                {
                    'product_id': row['id'], 'category': row['category'], 'name': row['name'],
                    'price': row['price'], 'quantity': row['quantity'],
                    'qty_sold': 0, 'revenue': 0
                }
                for row in cursor.fetchall()
            ]

        params: List[Any] = []
        date_filter = ""
        if date_from and date_to:
            date_filter = "AND o.created_at >= ? AND o.created_at <= ?"
            params = [date_from, date_to]
        if employee_user_id:
            date_filter += " AND (o.approved_by_user_id = ? OR o.delivered_by_user_id = ?)"
            params.extend([employee_user_id, employee_user_id])

        cursor.execute(f"""
            SELECT o.items
            FROM orders o
            WHERE o.status = 'completed'
              {date_filter}
        """, params)

        product_stats: Dict[tuple, Dict[str, Any]] = {}
        for row in cursor.fetchall():
            items = json.loads(row['items'])
            for cat, products in items.items():
                for pro_name, data in products.items():
                    key = (cat, pro_name)
                    qty = data.get('quantity', 0)
                    price = data.get('price', 0)
                    product_stats.setdefault(key, {'qty_sold': 0, 'revenue': 0.0})
                    product_stats[key]['qty_sold'] += qty
                    product_stats[key]['revenue'] += qty * price

        if not product_stats:
            return []

        cursor.execute("SELECT id, category, name, price, quantity, is_active FROM products")
        product_info = {(row['category'], row['name']): row for row in cursor.fetchall()}

        result = []
        for (cat, pro_name), stats in product_stats.items():
            info = product_info.get((cat, pro_name))
            if info:
                result.append({
                    'product_id': info['id'],
                    'category': cat,
                    'name': pro_name,
                    'price': info['price'],
                    'quantity': info['quantity'],
                    'is_active': info['is_active'],
                    'qty_sold': stats['qty_sold'],
                    'revenue': stats['revenue']
                })

        if report_type == 'top_selling':
            result.sort(key=lambda x: x['qty_sold'], reverse=True)
            return result[:10]
        if report_type == 'least_selling':
            result.sort(key=lambda x: x['qty_sold'])
            return result[:10]
        if report_type == 'by_category':
            cat_stats: Dict[str, Dict[str, Any]] = {}
            for item in result:
                cat = item['category']
                cat_stats.setdefault(cat, {'qty_sold': 0, 'revenue': 0.0, 'products': []})
                cat_stats[cat]['qty_sold'] += item['qty_sold']
                cat_stats[cat]['revenue'] += item['revenue']
                cat_stats[cat]['products'].append(item)
            return sorted(
                [
                    {'category': cat, 'qty_sold': data['qty_sold'],
                     'revenue': data['revenue'], 'products': data['products']}
                    for cat, data in cat_stats.items()
                ],
                key=lambda x: x['revenue'],
                reverse=True
            )
        return result


def get_low_stock_products(threshold: int = None) -> List[Dict[str, Any]]:
    if threshold is None:
        threshold_str = get_setting('low_stock_threshold')
        threshold = int(threshold_str) if threshold_str else 5

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, category, name, price, quantity, is_active
            FROM products
            WHERE is_active = 1 AND quantity <= ?
            ORDER BY quantity ASC
        """, (threshold,))
        low_products = cursor.fetchall()
        if not low_products:
            return []

        cursor.execute("SELECT items FROM orders WHERE status = 'completed'")
        sold_qty: Dict[tuple, int] = {}
        for row in cursor.fetchall():
            items = json.loads(row['items'])
            for cat, products in items.items():
                for pro_name, data in items.get(cat, {}).items():
                    key = (cat, pro_name)
                    sold_qty[key] = sold_qty.get(key, 0) + data.get('quantity', 0)

        result = [
            {
                'product_id': prod['id'],
                'category': prod['category'],
                'name': prod['name'],
                'price': prod['price'],
                'quantity': prod['quantity'],
                'qty_sold': sold_qty.get((prod['category'], prod['name']), 0),
                'priority_score': sold_qty.get((prod['category'], prod['name']), 0)
            }
            for prod in low_products
        ]
        result.sort(key=lambda x: (x['quantity'], -x['qty_sold']))
        return result


def get_peak_hours_data(by: str = 'hour', employee_user_id: int = None) -> Dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.cursor()

        where = "WHERE status != 'cancelled'"
        params: List[Any] = []
        if employee_user_id:
            where += " AND (approved_by_user_id = ? OR delivered_by_user_id = ?)"
            params = [employee_user_id, employee_user_id]

        if by == 'hour':
            cursor.execute(f"""
                SELECT strftime('%H', created_at) as hour,
                       COUNT(*) as order_count
                FROM orders
                {where}
                GROUP BY hour
                ORDER BY hour
            """, params)
            hour_counts = {int(row['hour']): row['order_count'] for row in cursor.fetchall()}
            data = [{'hour': h, 'order_count': hour_counts.get(h, 0)} for h in range(24)]
            data_sorted = sorted(data, key=lambda x: x['order_count'], reverse=True)
            return {'type': 'hour', 'data': data, 'top': data_sorted[0] if data_sorted else None}

        if by == 'period':
            hour_ranges = {
                'الفجر': (4, 6), 'الظهر': (11, 13), 'العصر': (14, 16),
                'المغرب': (17, 19), 'العشاء': (20, 22)
            }
            cursor.execute(f"""
                SELECT strftime('%H', created_at) as hour,
                       COUNT(*) as order_count
                FROM orders
                {where}
                GROUP BY hour
            """, params)
            period_counts = {p: 0 for p in hour_ranges}
            for row in cursor.fetchall():
                hour = int(row['hour'])
                count = row['order_count']
                for p, (start, end) in hour_ranges.items():
                    if start <= hour <= end:
                        period_counts[p] += count
                        break
            data = [{'period': p, 'order_count': period_counts[p]} for p in period_counts]
            data_sorted = sorted(data, key=lambda x: x['order_count'], reverse=True)
            return {'type': 'period', 'data': data, 'top': data_sorted[0] if data_sorted else None}

        return {'type': by, 'data': [], 'top': None}


# ═══════════════════════════════════════════════════
#  COUPONS
# ═══════════════════════════════════════════════════
def create_coupon(code: str, coupon_type: str, value: float,
                  min_order_amount: float = 0, max_discount: float = None,
                  usage_limit: int = None, valid_until: str = None,
                  created_by: int = None) -> Optional[int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO coupons (code, type, value, min_order_amount, max_discount,
                                     usage_limit, valid_until, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (code.upper(), coupon_type, value, min_order_amount,
                  max_discount, usage_limit, valid_until, created_by))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def get_coupon_by_code(code: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM coupons WHERE code = ?", (code.upper(),))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_coupon_by_id(coupon_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM coupons WHERE id = ?", (coupon_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_all_coupons() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM coupons ORDER BY created_at DESC")
        return [dict(r) for r in cursor.fetchall()]


def update_coupon(coupon_id: int, **fields) -> None:
    allowed = {'code', 'type', 'value', 'min_order_amount', 'max_discount',
               'usage_limit', 'valid_until', 'is_active'}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    if 'code' in updates:
        updates['code'] = updates['code'].upper()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [coupon_id]
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE coupons SET {set_clause} WHERE id = ?", values)
        conn.commit()


def delete_coupon(coupon_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM coupons WHERE id = ?", (coupon_id,))
        conn.commit()


def toggle_coupon(coupon_id: int, active: bool) -> None:
    update_coupon(coupon_id, is_active=1 if active else 0)


def validate_coupon(code: str, user_id: int, order_total: float) -> Dict[str, Any]:
    result = {'valid': False, 'coupon': None, 'discount': 0.0, 'error': None}

    coupon = get_coupon_by_code(code)
    if not coupon:
        result['error'] = "الكود غير موجود."
        return result

    if not coupon['is_active']:
        result['error'] = "هذا الكوبون غير نشط."
        return result

    if coupon['valid_until']:
        try:
            if datetime.fromisoformat(coupon['valid_until']) < datetime.now():
                result['error'] = "انتهت صلاحية الكوبون."
                return result
        except (ValueError, TypeError):
            pass

    if coupon['usage_limit'] and coupon['used_count'] >= coupon['usage_limit']:
        result['error'] = "تم استهلاك الكوبون بالكامل."
        return result

    if coupon['min_order_amount'] and order_total < coupon['min_order_amount']:
        result['error'] = f"الحد الأدنى للطلب {coupon['min_order_amount']:.2f} جنيه."
        return result

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM coupon_usage WHERE coupon_id = ? AND user_id = ?",
            (coupon['id'], user_id)
        )
        if cursor.fetchone()[0] > 0:
            result['error'] = "لقد استخدمت هذا الكوبون من قبل."
            return result

    if coupon['type'] == 'percentage':
        discount = order_total * (coupon['value'] / 100.0)
        if coupon['max_discount'] and discount > coupon['max_discount']:
            discount = coupon['max_discount']
    else:
        discount = min(coupon['value'], order_total)

    result['valid'] = True
    result['coupon'] = coupon
    result['discount'] = round(discount, 2)
    return result


def record_coupon_usage(coupon_id: int, user_id: int, order_id: int, discount_amount: float) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO coupon_usage (coupon_id, user_id, order_id, discount_amount)
            VALUES (?, ?, ?, ?)
        """, (coupon_id, user_id, order_id, discount_amount))
        cursor.execute("UPDATE coupons SET used_count = used_count + 1 WHERE id = ?", (coupon_id,))
        conn.commit()


def revert_coupon_usage(coupon_id: int, order_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM coupon_usage WHERE coupon_id = ? AND order_id = ?",
                       (coupon_id, order_id))
        cursor.execute("UPDATE coupons SET used_count = MAX(0, used_count - 1) WHERE id = ?",
                       (coupon_id,))
        conn.commit()


def get_coupon_usage_history(coupon_id: int, page: int = 0, per_page: int = 10) -> tuple:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM coupon_usage WHERE coupon_id = ?", (coupon_id,))
        total = cursor.fetchone()[0]

        offset = page * per_page
        cursor.execute("""
            SELECT cu.*, u.name as user_name
            FROM coupon_usage cu
            LEFT JOIN users u ON cu.user_id = u.user_id
            WHERE cu.coupon_id = ?
            ORDER BY cu.used_at DESC
            LIMIT ? OFFSET ?
        """, (coupon_id, per_page, offset))
        return [dict(r) for r in cursor.fetchall()], total


# ═══════════════════════════════════════════════════
#  CHAT SESSIONS
# ═══════════════════════════════════════════════════
def create_chat_session(order_id: Optional[int] = None,
                        complaint_id: Optional[int] = None,
                        client_user_id: Optional[int] = None,
                        staff_user_id: Optional[int] = None,
                        initiator: Optional[str] = None,
                        deadline: Optional[str] = None) -> Optional[int]:
    if not order_id and not complaint_id:
        return None
    if not client_user_id or not staff_user_id or not initiator:
        return None

    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO chat_sessions
                (order_id, complaint_id, client_user_id, staff_user_id,
                 status, initiator, deadline)
                VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """, (order_id, complaint_id, client_user_id, staff_user_id,
                  initiator, deadline))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def get_chat_session(session_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_chat_session_by_order(order_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM chat_sessions WHERE order_id = ? ORDER BY id DESC LIMIT 1",
            (order_id,)
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def get_chat_session_by_complaint(complaint_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM chat_sessions WHERE complaint_id = ?", (complaint_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_all_chat_sessions_by_order(order_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM chat_sessions WHERE order_id = ? ORDER BY id ASC",
            (order_id,)
        )
        return [dict(r) for r in cursor.fetchall()]


def get_active_chat_session_for_user(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE (client_user_id = ? OR staff_user_id = ?)
              AND status IN ('active', 'paused')
            ORDER BY updated_at DESC
            LIMIT 1
        """, (user_id, user_id))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_any_chat_session_for_user(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE client_user_id = ? OR staff_user_id = ?
            ORDER BY updated_at DESC
            LIMIT 1
        """, (user_id, user_id))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_chat_session_status(session_id: int, status: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE chat_sessions
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (status, session_id))
        conn.commit()


def update_chat_session(session_id: int, **fields) -> None:
    allowed = {
        'status', 'pause_by', 'postponed_until',
        'staff_approved_resume', 'client_approved_resume',
        'staff_last_read_msg_id', 'client_last_read_msg_id', 'deadline'
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [session_id]
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            UPDATE chat_sessions
            SET {set_clause}, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, values)
        conn.commit()


def get_pending_chat_sessions_past_deadline(now_iso: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE status = 'pending'
              AND deadline IS NOT NULL
              AND deadline <= ?
        """, (now_iso,))
        return [dict(r) for r in cursor.fetchall()]


def get_pending_chat_sessions_past_hours(hours: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE status = 'pending'
              AND datetime(created_at) <= datetime('now', '-' || ? || ' hours')
            ORDER BY created_at ASC
        """, (hours,))
        return [dict(r) for r in cursor.fetchall()]


def get_postponed_chat_sessions_due(now_iso: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE status = 'postponed'
              AND postponed_until IS NOT NULL
              AND postponed_until <= ?
        """, (now_iso,))
        return [dict(r) for r in cursor.fetchall()]


def get_awaiting_both_sessions_past_deadline(now_iso: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_sessions
            WHERE status = 'awaiting_both'
              AND deadline IS NOT NULL
              AND deadline <= ?
        """, (now_iso,))
        return [dict(r) for r in cursor.fetchall()]


def get_all_chat_sessions(status_filter: Optional[str] = None,
                          page: int = 0, per_page: int = 10) -> tuple:
    with get_connection() as conn:
        cursor = conn.cursor()

        if status_filter and status_filter != 'all':
            cursor.execute("SELECT COUNT(*) FROM chat_sessions WHERE status = ?", (status_filter,))
        else:
            cursor.execute("SELECT COUNT(*) FROM chat_sessions")
        total = cursor.fetchone()[0]

        offset = page * per_page
        if status_filter and status_filter != 'all':
            cursor.execute("""
                SELECT * FROM chat_sessions
                WHERE status = ?
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
            """, (status_filter, per_page, offset))
        else:
            cursor.execute("""
                SELECT * FROM chat_sessions
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
            """, (per_page, offset))
        return [dict(r) for r in cursor.fetchall()], total


def get_chat_sessions_count_by_status() -> Dict[str, int]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT status, COUNT(*) as c FROM chat_sessions GROUP BY status")
        result = {r['status']: r['c'] for r in cursor.fetchall()}
        result['all'] = sum(result.values())
        return result


def get_session_subject_ar(session: Dict[str, Any]) -> str:
    if session.get('order_id'):
        return f"الطلب #{session['order_id']}"
    if session.get('complaint_id'):
        return f"الشكوى #{session['complaint_id']}"
    return "المحادثة"


# ═══════════════════════════════════════════════════
#  CHAT MESSAGES
# ═══════════════════════════════════════════════════
def add_chat_message(session_id: int, sender_user_id: int, sender_role: str,
                     message_type: str, content: str, caption: str = '',
                     delivered: int = 1) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO chat_messages
            (session_id, sender_user_id, sender_role, message_type,
             content, caption, delivered)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (session_id, sender_user_id, sender_role, message_type,
              content, caption, delivered))
        conn.commit()
        return cursor.lastrowid


def get_chat_messages(session_id: int, page: int = 0, per_page: int = 20) -> tuple:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id = ?", (session_id,))
        total = cursor.fetchone()[0]

        offset = page * per_page
        cursor.execute("""
            SELECT * FROM chat_messages
            WHERE session_id = ?
            ORDER BY id ASC
            LIMIT ? OFFSET ?
        """, (session_id, per_page, offset))
        return [dict(r) for r in cursor.fetchall()], total


def get_undelivered_chat_messages(session_id: int, receiver_role: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM chat_messages
            WHERE session_id = ?
              AND sender_role != ?
              AND delivered = 0
            ORDER BY id ASC
        """, (session_id, receiver_role))
        return [dict(r) for r in cursor.fetchall()]


def mark_chat_message_delivered(message_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE chat_messages SET delivered = 1 WHERE id = ?", (message_id,))
        conn.commit()


def mark_chat_messages_read(session_id: int, reader_role: str, up_to_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE chat_messages
            SET is_read = 1
            WHERE session_id = ?
              AND sender_role != ?
              AND id <= ?
              AND is_read = 0
        """, (session_id, reader_role, up_to_id))
        conn.commit()


def get_chat_messages_count(session_id: int) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id = ?", (session_id,))
        return cursor.fetchone()[0]


# ═══════════════════════════════════════════════════
#  CHAT WARNINGS
# ═══════════════════════════════════════════════════
def has_chat_warning(user_id: int, session_id: int, warning_type: str) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 1 FROM chat_warnings
            WHERE user_id = ? AND session_id = ? AND warning_type = ?
            LIMIT 1
        """, (user_id, session_id, warning_type))
        return cursor.fetchone() is not None


def add_chat_warning(user_id: int, session_id: int, warning_type: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO chat_warnings (user_id, session_id, warning_type)
            VALUES (?, ?, ?)
        """, (user_id, session_id, warning_type))
        conn.commit()


# ═══════════════════════════════════════════════════
#  PRODUCT REVIEWS
# ═══════════════════════════════════════════════════
def add_review(product_id: int, user_id: int, order_id: Optional[int], rating: int) -> Optional[int]:
    if rating < 1 or rating > 5:
        return None
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO product_reviews (product_id, user_id, order_id, rating)
                VALUES (?, ?, ?, ?)
            """, (product_id, user_id, order_id, rating))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def has_user_reviewed(user_id: int, product_id: int, order_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 1 FROM product_reviews
            WHERE user_id = ? AND product_id = ? AND order_id = ?
            LIMIT 1
        """, (user_id, product_id, order_id))
        return cursor.fetchone() is not None


def get_product_review_stats(product_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) AS cnt, COALESCE(AVG(rating), 0) AS avg_rating
            FROM product_reviews WHERE product_id = ?
        """, (product_id,))
        row = cursor.fetchone()
        cursor.execute("""
            SELECT rating, COUNT(*) AS c FROM product_reviews
            WHERE product_id = ? GROUP BY rating
        """, (product_id,))
        dist = {r['rating']: r['c'] for r in cursor.fetchall()}
        return {
            'count': row['cnt'] or 0,
            'avg': round(row['avg_rating'] or 0, 2),
            'distribution': {i: dist.get(i, 0) for i in range(1, 6)}
        }


def get_all_products_reviews_stats() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.id AS product_id, p.category, p.name,
                   COALESCE(r.review_count, 0) AS review_count,
                   COALESCE(r.avg_rating, 0) AS avg_rating,
                   COALESCE(w.wishlist_count, 0) AS wishlist_count
            FROM products p
            LEFT JOIN (
                SELECT product_id, COUNT(*) AS review_count, AVG(rating) AS avg_rating
                FROM product_reviews GROUP BY product_id
            ) r ON r.product_id = p.id
            LEFT JOIN (
                SELECT product_id, COUNT(*) AS wishlist_count
                FROM wishlist GROUP BY product_id
            ) w ON w.product_id = p.id
            WHERE p.is_active = 1
            ORDER BY avg_rating DESC, review_count DESC, wishlist_count DESC
        """)
        return [dict(r) for r in cursor.fetchall()]


def get_unreviewed_products_in_order(user_id: int, order_id: int) -> List[Dict[str, Any]]:
    order = get_order(order_id)
    if not order:
        return []
    result = []
    for cat, products in order.get('items', {}).items():
        for pro_name in products.keys():
            pid = get_product_id_by_name(cat, pro_name)
            if not pid:
                continue
            if has_user_reviewed(user_id, pid, order_id):
                continue
            result.append({'product_id': pid, 'name': pro_name, 'category': cat})
    return result


# ═══════════════════════════════════════════════════
#  WISHLIST
# ═══════════════════════════════════════════════════
def add_to_wishlist(user_id: int, product_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO wishlist (user_id, product_id) VALUES (?, ?)",
                           (user_id, product_id))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def remove_from_wishlist(user_id: int, product_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM wishlist WHERE user_id = ? AND product_id = ?",
                       (user_id, product_id))
        conn.commit()
        return cursor.rowcount > 0


def is_in_wishlist(user_id: int, product_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM wishlist WHERE user_id = ? AND product_id = ? LIMIT 1",
                       (user_id, product_id))
        return cursor.fetchone() is not None


def get_user_wishlist(user_id: int, page: int = 0, per_page: int = 10) -> tuple:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM wishlist WHERE user_id = ?", (user_id,))
        total = cursor.fetchone()[0]
        offset = page * per_page
        cursor.execute("""
            SELECT w.added_at, p.id AS product_id, p.category, p.name, p.price,
                   p.quantity, p.images, p.is_active
            FROM wishlist w
            JOIN products p ON w.product_id = p.id
            WHERE w.user_id = ?
            ORDER BY w.added_at DESC
            LIMIT ? OFFSET ?
        """, (user_id, per_page, offset))
        items = []
        for r in cursor.fetchall():
            d = dict(r)
            d['images'] = json.loads(d['images']) if d.get('images') else []
            items.append(d)
        return items, total


def get_product_wishlist_count(product_id: int) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM wishlist WHERE product_id = ?", (product_id,))
        return cursor.fetchone()[0]


# ═══════════════════════════════════════════════════
#  CART SUGGESTIONS
# ═══════════════════════════════════════════════════
def get_cart_suggestions(cart_items: Dict[str, Dict[str, Dict[str, Any]]], limit: int = 3) -> List[Dict[str, Any]]:
    cart_names = set()
    for cat, products in cart_items.items():
        for pro in products:
            cart_names.add((cat, pro))

    if not cart_names:
        return []

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT items FROM orders WHERE status = 'completed'")
        rows = cursor.fetchall()

    co_occur: Dict[tuple, int] = {}
    for row in rows:
        try:
            items = json.loads(row['items'])
        except (json.JSONDecodeError, TypeError):
            continue
        order_names = set()
        for cat, products in items.items():
            for pro in products:
                order_names.add((cat, pro))
        if not (order_names & cart_names):
            continue
        for name in (order_names - cart_names):
            co_occur[name] = co_occur.get(name, 0) + 1

    if not co_occur:
        return []

    sorted_items = sorted(co_occur.items(), key=lambda x: x[1], reverse=True)

    result: List[Dict[str, Any]] = []
    for (cat, pro), count in sorted_items:
        if len(result) >= limit:
            break
        product = get_product(cat, pro)
        if not product or not product.get('is_active', True):
            continue
        if product.get('quantity', 0) <= 0:
            continue
        pid = get_product_id_by_name(cat, pro)
        if not pid:
            continue
        result.append({
            'category': cat,
            'name': pro,
            'product_id': pid,
            'count': count,
            'price': product['price'],
            'quantity': product['quantity'],
        })
    return result


# ═══════════════════════════════════════════════════
#  CHANNEL URL
# ═══════════════════════════════════════════════════
def get_channel_url() -> Optional[str]:
    return get_setting('channel_url')


def set_channel_url(url: str) -> None:
    set_setting('channel_url', url)


# ═══════════════════════════════════════════════════
#  MEDIA
# ═══════════════════════════════════════════════════
def save_media(owner_type: str, owner_id: int, media_type: str,
               data: bytes, file_name: str = '', media_order: int = 0) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO media (owner_type, owner_id, media_type, media_order, file_name, data)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (owner_type, owner_id, media_type, media_order, file_name, data))
        conn.commit()
        return cursor.lastrowid


def save_media_bulk(owner_type: str, owner_id: int, media_type: str,
                    items: List[Dict[str, Any]]) -> List[int]:
    if not items:
        return []
    with get_connection() as conn:
        cursor = conn.cursor()
        ids = []
        for idx, item in enumerate(items):
            cursor.execute("""
                INSERT INTO media (owner_type, owner_id, media_type, media_order, file_name, data)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                owner_type, owner_id, media_type,
                item.get('media_order', idx),
                item.get('file_name', ''),
                item['data'],
            ))
            ids.append(cursor.lastrowid)
        conn.commit()
        return ids


def get_media(media_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM media WHERE id = ?", (media_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        d['data'] = bytes(d['data']) if d['data'] is not None else b''
        return d


def get_media_by_owner(owner_type: str, owner_id: int,
                       media_type: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        if media_type:
            cursor.execute("""
                SELECT * FROM media
                WHERE owner_type = ? AND owner_id = ? AND media_type = ?
                ORDER BY media_order ASC, id ASC
            """, (owner_type, owner_id, media_type))
        else:
            cursor.execute("""
                SELECT * FROM media
                WHERE owner_type = ? AND owner_id = ?
                ORDER BY media_type ASC, media_order ASC, id ASC
            """, (owner_type, owner_id))
        result = []
        for row in cursor.fetchall():
            d = dict(row)
            d['data'] = bytes(d['data']) if d['data'] is not None else b''
            result.append(d)
        return result


def get_media_ids_by_owner(owner_type: str, owner_id: int,
                           media_type: Optional[str] = None) -> List[int]:
    return [m['id'] for m in get_media_by_owner(owner_type, owner_id, media_type)]


def get_first_media(owner_type: str, owner_id: int,
                    media_type: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        if media_type:
            cursor.execute("""
                SELECT * FROM media
                WHERE owner_type = ? AND owner_id = ? AND media_type = ?
                ORDER BY media_order ASC, id ASC
                LIMIT 1
            """, (owner_type, owner_id, media_type))
        else:
            cursor.execute("""
                SELECT * FROM media
                WHERE owner_type = ? AND owner_id = ?
                ORDER BY id ASC
                LIMIT 1
            """, (owner_type, owner_id))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        d['data'] = bytes(d['data']) if d['data'] is not None else b''
        return d


def delete_media(media_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM media WHERE id = ?", (media_id,))
        conn.commit()


def delete_media_by_owner(owner_type: str, owner_id: int,
                          media_type: Optional[str] = None) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        if media_type:
            cursor.execute("""
                DELETE FROM media
                WHERE owner_type = ? AND owner_id = ? AND media_type = ?
            """, (owner_type, owner_id, media_type))
        else:
            cursor.execute("""
                DELETE FROM media
                WHERE owner_type = ? AND owner_id = ?
            """, (owner_type, owner_id))
        conn.commit()


def count_media(owner_type: str, owner_id: int,
                media_type: Optional[str] = None) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        if media_type:
            cursor.execute("""
                SELECT COUNT(*) FROM media
                WHERE owner_type = ? AND owner_id = ? AND media_type = ?
            """, (owner_type, owner_id, media_type))
        else:
            cursor.execute("""
                SELECT COUNT(*) FROM media
                WHERE owner_type = ? AND owner_id = ?
            """, (owner_type, owner_id))
        return cursor.fetchone()[0]


# ═══════════════════════════════════════════════════
#  MODERATION
# ═══════════════════════════════════════════════════
def log_violation(user_id: int, violation_type: str, place: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO moderation_violations (user_id, violation_type, place)
            VALUES (?, ?, ?)
        """, (user_id, violation_type, place))
        conn.commit()


def count_violations(user_id: int) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM moderation_violations WHERE user_id = ?", (user_id,))
        return cursor.fetchone()[0]


def get_violations(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM moderation_violations
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (user_id, limit))
        return [dict(r) for r in cursor.fetchall()]
