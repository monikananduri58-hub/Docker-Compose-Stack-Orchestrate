"""Items API: Flask service backed by PostgreSQL (runs as the `api` container)."""
import os

from flask import Flask, jsonify, request


class ValidationError(Exception):
    pass


# ---------- input checks ----------
def parse_int(value, field, minimum=None, maximum=None):
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be an integer")
    if isinstance(value, float) and value != number:
        raise ValidationError(f"{field} must be an integer")
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field} must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValidationError(f"{field} must be <= {maximum}")
    return number


def validate_item(body):
    if not isinstance(body, dict):
        raise ValidationError("request body must be a JSON object")
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("name is required and must be a non-empty string")
    if len(name.strip()) > 100:
        raise ValidationError("name must be at most 100 characters")
    if "quantity" not in body:
        raise ValidationError("quantity is required")
    quantity = parse_int(body["quantity"], "quantity", minimum=0)
    return {"name": name.strip(), "quantity": quantity}


# ---------- data access ----------
class PgRepo:
    """PostgreSQL repository. psycopg2 is imported lazily so tests don't need it."""

    def __init__(self, dsn):
        self.dsn = dsn

    def _conn(self):
        import psycopg2
        return psycopg2.connect(self.dsn)

    def ping(self):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        return True

    def list(self, limit, offset):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM items")
            total = cur.fetchone()[0]
            cur.execute(
                "SELECT id, name, quantity FROM items ORDER BY id LIMIT %s OFFSET %s",
                (limit, offset),
            )
            rows = [{"id": r[0], "name": r[1], "quantity": r[2]} for r in cur.fetchall()]
        return rows, total

    def create(self, name, quantity):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO items (name, quantity) VALUES (%s, %s) RETURNING id",
                (name, quantity),
            )
            return {"id": cur.fetchone()[0], "name": name, "quantity": quantity}

    def get(self, item_id):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT id, name, quantity FROM items WHERE id = %s", (item_id,))
            r = cur.fetchone()
        return {"id": r[0], "name": r[1], "quantity": r[2]} if r else None

    def delete(self, item_id):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM items WHERE id = %s", (item_id,))
            return cur.rowcount > 0


# ---------- app ----------
def create_app(repo=None):
    app = Flask(__name__)
    repo = repo or PgRepo(os.environ.get("DATABASE_URL", ""))

    def err(status, code, message):
        return jsonify({"error": code, "message": message}), status

    @app.errorhandler(ValidationError)
    def on_validation(exc):
        return err(400, "bad_request", str(exc))

    @app.errorhandler(404)
    def on_404(_):
        return err(404, "not_found", "resource not found")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/health/db")
    def health_db():
        try:
            repo.ping()
        except Exception:
            return err(503, "db_unavailable", "database is not reachable")
        return jsonify({"status": "ok", "db": "up"})

    @app.get("/api/items")
    def list_items():
        limit = parse_int(request.args.get("limit", 20), "limit", 1, 100)
        offset = parse_int(request.args.get("offset", 0), "offset", 0)
        items, total = repo.list(limit, offset)
        return jsonify({"items": items, "total": total, "limit": limit, "offset": offset})

    @app.post("/api/items")
    def create_item():
        body = request.get_json(silent=True)
        if body is None:
            raise ValidationError("request body must be valid JSON")
        data = validate_item(body)
        return jsonify(repo.create(data["name"], data["quantity"])), 201

    @app.get("/api/items/<item_id>")
    def get_item(item_id):
        item = repo.get(parse_int(item_id, "item_id", minimum=1))
        return jsonify(item) if item else err(404, "not_found", "item not found")

    @app.delete("/api/items/<item_id>")
    def delete_item(item_id):
        if not repo.delete(parse_int(item_id, "item_id", minimum=1)):
            return err(404, "not_found", "item not found")
        return "", 204

    return app


app = create_app()
