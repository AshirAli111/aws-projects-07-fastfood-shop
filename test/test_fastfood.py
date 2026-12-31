import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "local"))
os.environ["ADMIN_TOKEN"] = "secret-token-123"
os.environ["DELIVERY_FEE"] = "150"
import server  # noqa: E402  (installs the in-memory tables)

app = server.fastfood
TOKEN = "secret-token-123"


def call(method, path, body=None, token=None):
    res = app.lambda_handler({
        "rawPath": path, "headers": {"x-admin-token": token} if token else {},
        "body": json.dumps(body) if body is not None else None,
        "requestContext": {"http": {"method": method}}}, None)
    data = res["body"]
    return res["statusCode"], json.loads(data) if data.startswith("{") else data


class Tests(unittest.TestCase):
    def setUp(self):
        for t in app._tables.values():
            t.rows.clear()
        call("POST", "/api/menu/sample", token=TOKEN)

    def order(self, **changes):
        body = {"type": "Delivery", "customer": "Ali", "phone": "0300 1234567", "address": "Street 1",
                "items": [{"id": "sample-2", "quantity": 2}, {"id": "sample-7", "quantity": 1}]}
        body.update(changes)
        return call("POST", "/api/orders", body)

    def test_page_is_served(self):
        self.assertEqual(call("GET", "/")[0], 200)

    def test_staff_routes_need_token(self):
        routes = (("GET", "/api/orders"), ("GET", "/api/session"), ("POST", "/api/progress"),
                  ("POST", "/api/menu"), ("POST", "/api/menu/sample"),
                  ("POST", "/api/menu/availability"), ("DELETE", "/api/menu/sample-2"))
        for method, path in routes:
            self.assertEqual(call(method, path, {})[0], 401, path)
            self.assertEqual(call(method, path, {}, "wrong")[0], 401, path)

    def test_total_comes_from_database_prices(self):
        status, data = self.order(total=1)
        self.assertEqual((status, data["total"]), (200, 2 * 450 + 250 + 150))

    def test_pickup_has_no_fee_or_address(self):
        self.assertEqual(self.order(type="Pickup", address="")[1]["total"], 1150)

    def test_bad_orders_are_rejected(self):
        for changes in ({"items": []}, {"items": [{"id": "sample-2", "quantity": 0}]},
                        {"items": [{"id": "sample-2", "quantity": "²"}]},
                        {"items": [{"id": "sample-2", "quantity": 15}] * 2},
                        {"phone": "abc"}, {"address": ""}, {"type": "Drone"}):
            self.assertEqual(self.order(**changes)[0], 400, changes)
        self.assertEqual(self.order(items=[{"id": "nope", "quantity": 1}])[0], 404)

    def test_sold_out_item_cannot_be_ordered(self):
        call("POST", "/api/menu/availability", {"id": "sample-2", "available": False}, TOKEN)
        self.assertEqual(self.order()[0], 409)

    def test_tracking_hides_personal_details(self):
        code = self.order()[1]["code"]
        call("POST", "/api/progress", {"code": code, "status": "Preparing"}, TOKEN)
        data = call("GET", "/api/status/" + code.lower())[1]
        self.assertEqual(data["status"], "Preparing")
        self.assertFalse({"customer", "phone", "address"} & set(data))

    def test_add_and_remove_item(self):
        self.assertEqual(call("POST", "/api/menu", {"name": "Cola", "category": "Drinks", "price": "90"}, TOKEN)[0], 200)
        self.assertEqual(len(call("GET", "/api/menu")[1]["menu"]), 11)
        call("DELETE", "/api/menu/sample-0", token=TOKEN)
        self.assertEqual(len(call("GET", "/api/menu")[1]["menu"]), 10)


if __name__ == "__main__":
    unittest.main()
