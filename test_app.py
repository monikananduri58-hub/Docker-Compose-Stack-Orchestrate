"""Unit tests for the API. No Docker or Postgres needed (uses an in-memory repo).
Run:  cd api && pip install flask && python -m unittest -v
"""
import unittest

from app import create_app


class MemoryRepo:
    def __init__(self):
        self.items, self.next_id, self.up = {}, 1, True

    def ping(self):
        if not self.up:
            raise RuntimeError("down")
        return True

    def list(self, limit, offset):
        rows = [self.items[k] for k in sorted(self.items)]
        return rows[offset:offset + limit], len(rows)

    def create(self, name, quantity):
        item = {"id": self.next_id, "name": name, "quantity": quantity}
        self.items[self.next_id] = item
        self.next_id += 1
        return item

    def get(self, item_id):
        return self.items.get(item_id)

    def delete(self, item_id):
        return self.items.pop(item_id, None) is not None


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.repo = MemoryRepo()
        self.client = create_app(self.repo).test_client()

    def add(self, name="Keyboard", quantity=3):
        return self.client.post("/api/items", json={"name": name, "quantity": quantity})

    def test_health(self):
        self.assertEqual(self.client.get("/api/health").get_json(), {"status": "ok"})

    def test_db_health_up_and_down(self):
        self.assertEqual(self.client.get("/api/health/db").status_code, 200)
        self.repo.up = False
        self.assertEqual(self.client.get("/api/health/db").status_code, 503)

    def test_create_and_get(self):
        res = self.add()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json(), {"id": 1, "name": "Keyboard", "quantity": 3})
        self.assertEqual(self.client.get("/api/items/1").get_json()["name"], "Keyboard")

    def test_name_is_trimmed(self):
        self.assertEqual(self.add(name="  Mouse  ").get_json()["name"], "Mouse")

    def test_list_pagination(self):
        for n in ("A", "B", "C"):
            self.add(name=n)
        body = self.client.get("/api/items?limit=2&offset=1").get_json()
        self.assertEqual([i["name"] for i in body["items"]], ["B", "C"])
        self.assertEqual(body["total"], 3)

    def test_delete_then_404(self):
        self.add()
        self.assertEqual(self.client.delete("/api/items/1").status_code, 204)
        self.assertEqual(self.client.get("/api/items/1").status_code, 404)
        self.assertEqual(self.client.delete("/api/items/1").status_code, 404)

    def test_bad_ids_are_400(self):
        for bad in ("abc", "0", "-1", "1.5"):
            self.assertEqual(self.client.get(f"/api/items/{bad}").status_code, 400, bad)

    def test_bad_query_params_are_400(self):
        for q in ("limit=0", "limit=101", "limit=x", "offset=-1"):
            self.assertEqual(self.client.get(f"/api/items?{q}").status_code, 400, q)

    def test_bad_bodies_are_400(self):
        bad = [{}, {"name": "", "quantity": 1}, {"name": "x" * 101, "quantity": 1},
               {"name": "A"}, {"name": "A", "quantity": -1},
               {"name": "A", "quantity": "ten"}, {"name": "A", "quantity": 1.5},
               {"name": "A", "quantity": True}, {"name": 5, "quantity": 1}, []]
        for payload in bad:
            res = self.client.post("/api/items", json=payload)
            self.assertEqual(res.status_code, 400, payload)
            self.assertEqual(set(res.get_json()), {"error", "message"})
        self.assertEqual(self.repo.items, {})

    def test_non_json_body_is_400(self):
        res = self.client.post("/api/items", data="nope", content_type="text/plain")
        self.assertEqual(res.status_code, 400)


if __name__ == "__main__":
    unittest.main()
