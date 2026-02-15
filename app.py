import os
import re
import socket
import sys
import threading
import time
import webbrowser

import yaml
from flask import Flask, jsonify, request

from db import get_connection, init_schema, seed_if_empty, validate_db


def _config_path():
    """Return the path to config.yml next to the script or executable."""
    if getattr(sys, "_MEIPASS", None):
        return os.path.join(os.path.dirname(sys.executable), "config.yml")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yml")


def load_config():
    """Load config.yml with defaults for any missing keys."""
    defaults = {
        "data_dir": "~/subscription-tracker",
        "host": "127.0.0.1",
        "port": 0,
        "browser": "auto",
        "open_browser": True,
        "app_name": "subscription-tracker",
    }
    path = _config_path()
    if os.path.isfile(path):
        with open(path, "r") as f:
            user_cfg = yaml.safe_load(f) or {}
        defaults.update(user_cfg)
    defaults["data_dir"] = os.path.expanduser(str(defaults["data_dir"]))
    return defaults


config = load_config()
DEFAULT_DIR = config["data_dir"]

# Detect PyInstaller bundle
if getattr(sys, "_MEIPASS", None):
    static_folder = os.path.join(sys._MEIPASS, "static")
else:
    static_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

app = Flask(__name__, static_folder=static_folder, static_url_path="/static")

# Server-side session: active database path
active_db_path = None


def require_db(f):
    """Decorator that returns 409 if no database is selected."""
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if active_db_path is None:
            return jsonify({"error": "No database selected"}), 409
        return f(*args, **kwargs)

    return wrapper


def get_item_dict(conn, item_row):
    tags = [
        row[0]
        for row in conn.execute(
            "SELECT tag FROM tags WHERE item_id = ? ORDER BY tag", (item_row["id"],)
        ).fetchall()
    ]
    annual_cost = round(item_row["price"] * item_row["payments_per_year"], 2)
    return {
        "id": item_row["id"],
        "name": item_row["name"],
        "price": item_row["price"],
        "payments_per_year": item_row["payments_per_year"],
        "annual_cost": annual_cost,
        "tags": tags,
    }


# --- Static file serving ---


@app.route("/")
def index():
    return app.send_static_file("index.html")


# --- Database management ---


@app.route("/api/databases", methods=["GET"])
def list_databases():
    os.makedirs(DEFAULT_DIR, exist_ok=True)
    files = sorted(f for f in os.listdir(DEFAULT_DIR) if f.endswith(".db"))
    return jsonify({"default_dir": DEFAULT_DIR, "databases": files})


@app.route("/api/databases", methods=["POST"])
def create_database():
    data = request.get_json()
    name = (data or {}).get("name", "")
    if not name or not re.match(r"^[a-zA-Z0-9_-]+$", name):
        return jsonify({"error": "Invalid name. Use only letters, numbers, hyphens, and underscores."}), 400
    os.makedirs(DEFAULT_DIR, exist_ok=True)
    filename = name + ".db"
    filepath = os.path.join(DEFAULT_DIR, filename)
    if os.path.exists(filepath):
        return jsonify({"error": "Database already exists"}), 409
    init_schema(filepath)
    return jsonify({"path": filepath}), 201


@app.route("/api/databases/open", methods=["POST"])
def open_database():
    global active_db_path
    data = request.get_json()
    path = (data or {}).get("path", "")

    if not path:
        return jsonify({"error": "Path is required"}), 400

    # If just a filename, look in default dir
    if not os.path.isabs(path):
        path = os.path.join(DEFAULT_DIR, path)

    if not os.path.isfile(path):
        return jsonify({"error": "File does not exist"}), 400

    # Init schema first (adds tables if missing), then validate
    init_schema(path)
    if not validate_db(path):
        return jsonify({"error": "Not a valid database file"}), 400

    active_db_path = path
    return jsonify({"path": path, "name": os.path.basename(path)})


@app.route("/api/databases/current", methods=["GET"])
def current_database():
    if active_db_path is None:
        return jsonify({"path": None})
    return jsonify({"path": active_db_path, "name": os.path.basename(active_db_path)})


@app.route("/api/databases/close", methods=["POST"])
def close_database():
    global active_db_path
    active_db_path = None
    return jsonify({"ok": True})


# --- Item CRUD ---


@app.route("/api/items", methods=["GET"])
@require_db
def list_items():
    tag_filter = request.args.get("tag", "").strip()
    conn = get_connection(active_db_path)
    try:
        if tag_filter:
            rows = conn.execute(
                """SELECT DISTINCT i.id, i.name, i.price, i.payments_per_year
                   FROM items i JOIN tags t ON t.item_id = i.id
                   WHERE t.tag = ? ORDER BY i.name""",
                (tag_filter,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, name, price, payments_per_year FROM items ORDER BY name"
            ).fetchall()

        items = [get_item_dict(conn, row) for row in rows]
        total = round(sum(item["annual_cost"] for item in items), 2)
        return jsonify({"items": items, "total_annual_cost": total})
    finally:
        conn.close()


def parse_tags(tags_str):
    if not tags_str:
        return []
    parts = tags_str.split(",")
    seen = set()
    result = []
    for p in parts:
        t = p.strip().lower()
        if t and t not in seen:
            seen.add(t)
            result.append(t)
    return result


@app.route("/api/items", methods=["POST"])
@require_db
def create_item():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400

    try:
        price = float(data.get("price", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Price must be a number"}), 400
    if price <= 0:
        return jsonify({"error": "Price must be greater than 0"}), 400

    try:
        payments_per_year = int(data.get("payments_per_year", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Payments per year must be an integer"}), 400
    if payments_per_year <= 0:
        return jsonify({"error": "Payments per year must be greater than 0"}), 400

    tags = parse_tags(data.get("tags", ""))

    conn = get_connection(active_db_path)
    try:
        try:
            cursor = conn.execute(
                "INSERT INTO items (name, price, payments_per_year) VALUES (?, ?, ?)",
                (name, price, payments_per_year),
            )
        except Exception as e:
            if "UNIQUE" in str(e):
                return jsonify({"error": "An item with this name already exists"}), 409
            raise
        item_id = cursor.lastrowid
        for tag in tags:
            conn.execute("INSERT INTO tags (item_id, tag) VALUES (?, ?)", (item_id, tag))
        conn.commit()

        row = conn.execute(
            "SELECT id, name, price, payments_per_year FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        return jsonify(get_item_dict(conn, row)), 201
    finally:
        conn.close()


@app.route("/api/items/<int:item_id>", methods=["PUT"])
@require_db
def update_item(item_id):
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400

    try:
        price = float(data.get("price", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Price must be a number"}), 400
    if price <= 0:
        return jsonify({"error": "Price must be greater than 0"}), 400

    try:
        payments_per_year = int(data.get("payments_per_year", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Payments per year must be an integer"}), 400
    if payments_per_year <= 0:
        return jsonify({"error": "Payments per year must be greater than 0"}), 400

    tags = parse_tags(data.get("tags", ""))

    conn = get_connection(active_db_path)
    try:
        existing = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Item not found"}), 404

        try:
            conn.execute(
                "UPDATE items SET name = ?, price = ?, payments_per_year = ? WHERE id = ?",
                (name, price, payments_per_year, item_id),
            )
        except Exception as e:
            if "UNIQUE" in str(e):
                return jsonify({"error": "An item with this name already exists"}), 409
            raise

        conn.execute("DELETE FROM tags WHERE item_id = ?", (item_id,))
        for tag in tags:
            conn.execute("INSERT INTO tags (item_id, tag) VALUES (?, ?)", (item_id, tag))
        conn.commit()

        row = conn.execute(
            "SELECT id, name, price, payments_per_year FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        return jsonify(get_item_dict(conn, row))
    finally:
        conn.close()


@app.route("/api/items/<int:item_id>", methods=["DELETE"])
@require_db
def delete_item(item_id):
    conn = get_connection(active_db_path)
    try:
        existing = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Item not found"}), 404
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/tags", methods=["GET"])
@require_db
def list_tags():
    conn = get_connection(active_db_path)
    try:
        rows = conn.execute("SELECT DISTINCT tag FROM tags ORDER BY tag").fetchall()
        return jsonify({"tags": [row[0] for row in rows]})
    finally:
        conn.close()


def find_free_port(host):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((host, 0))
    port = s.getsockname()[1]
    s.close()
    return port


def launch_browser(url, browser_pref):
    import shutil
    import subprocess

    time.sleep(1.5)

    if browser_pref == "none":
        return

    if browser_pref in ("chrome", "auto"):
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            path = shutil.which(name)
            if path:
                subprocess.Popen([path, "--new-window", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return

    if browser_pref in ("firefox", "auto"):
        for name in ("firefox",):
            path = shutil.which(name)
            if path:
                subprocess.Popen([path, "--new-window", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return

    if browser_pref == "auto":
        webbrowser.open(url)


if __name__ == "__main__":
    os.makedirs(DEFAULT_DIR, exist_ok=True)
    host = config["host"]
    port = config["port"]
    if port == 0:
        port = find_free_port(host)
    url = f"http://{host}:{port}"
    print(f"Subscription Tracker running at {url}")
    print("Press Ctrl+C to stop the server")
    if config["open_browser"]:
        threading.Thread(target=launch_browser, args=(url, config["browser"]), daemon=True).start()
    app.run(host=host, port=port, use_reloader=False)
