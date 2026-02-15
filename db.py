import sqlite3
import os


def get_connection(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(db_path):
    conn = get_connection(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                price REAL NOT NULL,
                payments_per_year INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tags (
                item_id INTEGER NOT NULL,
                tag TEXT NOT NULL,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
                UNIQUE(item_id, tag)
            )
        """)
        conn.commit()
    finally:
        conn.close()


def validate_db(db_path):
    if not os.path.isfile(db_path):
        return False
    try:
        conn = sqlite3.connect(db_path)
        result = conn.execute("PRAGMA integrity_check").fetchone()
        if result[0] != "ok":
            conn.close()
            return False
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        conn.close()
        if "items" not in tables or "tags" not in tables:
            return False
        return True
    except Exception:
        return False


def seed_if_empty(db_path):
    conn = get_connection(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count > 0:
            return
        seed_data = [
            ("Netflix", 15.99, 12, ["entertainment", "streaming"]),
            ("Spotify", 9.99, 12, ["entertainment", "music"]),
            ("Gym Membership", 29.90, 12, ["health", "fitness"]),
            ("Cloud Storage", 2.99, 12, ["work", "cloud"]),
            ("Magazine", 49.00, 4, ["reading"]),
        ]
        for name, price, payments, tags in seed_data:
            cursor = conn.execute(
                "INSERT INTO items (name, price, payments_per_year) VALUES (?, ?, ?)",
                (name, price, payments),
            )
            item_id = cursor.lastrowid
            for tag in tags:
                conn.execute(
                    "INSERT INTO tags (item_id, tag) VALUES (?, ?)", (item_id, tag)
                )
        conn.commit()
    finally:
        conn.close()
