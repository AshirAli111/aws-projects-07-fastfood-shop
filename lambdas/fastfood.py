"""Fast Food Shop Lambda."""
import base64
import hmac
import json
import logging
import os
import re
import secrets
import time
from decimal import Decimal

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)
_tables = {}

CATEGORIES = ("Deals", "Burgers", "Pizza", "Wraps", "Sides", "Drinks")
STAGES = ("Received", "Preparing", "Ready", "Out for delivery", "Completed", "Cancelled")
ORDER_TYPES = ("Delivery", "Pickup")
MAX_QTY = 20
MAX_LINES = 20

# Placeholder items and prices; staff can change them from the admin panel.
SAMPLE_MENU = (
    ("Family Deal (4 burgers, fries, 1.5L drink)", "Deals", 2200),
    ("Student Deal (burger, fries, drink)", "Deals", 550),
    ("Zinger Burger", "Burgers", 450),
    ("Beef Smash Burger", "Burgers", 650),
    ("Chicken Fajita Pizza (medium)", "Pizza", 1100),
    ("Pepperoni Pizza (medium)", "Pizza", 1200),
    ("Chicken Shawarma Wrap", "Wraps", 300),
    ("French Fries", "Sides", 250),
    ("Chicken Nuggets (6 pcs)", "Sides", 380),
    ("Soft Drink (500ml)", "Drinks", 120),
)


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def table(env):
    if env not in _tables:
        _tables[env] = boto3.resource("dynamodb").Table(os.environ[env])
    return _tables[env]


def scan(t):
    resp = t.scan()
    items = resp["Items"]
    while "LastEvaluatedKey" in resp:
        resp = t.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp["Items"])
    return items


def delivery_fee():
    return int(os.environ.get("DELIVERY_FEE", "150"))


def check_admin(event):
    supplied = (event.get("headers") or {}).get("x-admin-token", "")
    if not hmac.compare_digest(supplied.encode(), os.environ["ADMIN_TOKEN"].encode()):
        raise ApiError(401, "Invalid or missing admin token")


def json_body(event):
    try:
        body = event.get("body") or ""
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode()
        data = json.loads(body)
    except ValueError:
        raise ApiError(400, "Body must be valid JSON")
    if not isinstance(data, dict):
        raise ApiError(400, "Body must be a JSON object")
    return data


def text(data, field, maximum=80):
    value = str(data.get(field, "")).strip()
    if not value or len(value) > maximum:
        raise ApiError(400, f"'{field}' is required (max {maximum} characters)")
    return value


def whole(value, label, low, high):
    raw = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,6}", raw) or not low <= int(raw) <= high:
        raise ApiError(400, f"{label} must be a whole number from {low} to {high}")
    return int(raw)


def respond(status, body, content_type="application/json"):
    return {
        "statusCode": status,
        "headers": {"Content-Type": content_type, "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff"},
        # DynamoDB returns numbers as Decimal; every number we store is whole.
        "body": body if isinstance(body, str) else json.dumps(body, default=_number),
    }


def _number(value):
    if isinstance(value, Decimal):
        return int(value)
    raise TypeError(f"Cannot serialise {type(value)}")


def find_dish(menu, dish_id):
    dish = menu.get_item(Key={"id": dish_id}).get("Item")
    if not dish:
        raise ApiError(404, "Item not found. Refresh the menu and try again")
    return dish


def build_lines(menu, items):
    """Validate the cart and price it from the database, never from the browser."""
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINES:
        raise ApiError(400, f"Cart must have 1 to {MAX_LINES} items")
    quantities = {}
    for entry in items:
        if not isinstance(entry, dict):
            raise ApiError(400, "Invalid cart item")
        dish_id = text(entry, "id", 40)
        qty = whole(entry.get("quantity"), "Quantity", 1, MAX_QTY)
        quantities[dish_id] = quantities.get(dish_id, 0) + qty
    lines = []
    for dish_id, qty in quantities.items():
        dish = find_dish(menu, dish_id)
        if not dish.get("available", True):
            raise ApiError(409, f"{dish['name']} is sold out")
        if qty > MAX_QTY:
            raise ApiError(400, f"Maximum {MAX_QTY} of each item")
        price = int(dish["price"])
        lines.append({"name": dish["name"], "quantity": qty, "price": price, "total": price * qty})
    return lines


def place_order(event, menu, orders):
    data = json_body(event)
    order_type = data.get("type")
    if order_type not in ORDER_TYPES:
        raise ApiError(400, "Choose Delivery or Pickup")
    customer = text(data, "customer")
    phone = text(data, "phone", 20)
    if not re.fullmatch(r"\+?[0-9][0-9 \-]{6,18}", phone):
        raise ApiError(400, "Enter a valid phone number")
    address = text(data, "address", 200) if order_type == "Delivery" else ""
    lines = build_lines(menu, data.get("items"))
    fee = delivery_fee() if order_type == "Delivery" else 0
    order = {"code": secrets.token_hex(5).upper(), "items": lines, "fee": fee,
             "total": sum(line["total"] for line in lines) + fee, "type": order_type,
             "customer": customer, "phone": phone, "address": address,
             "status": "Received", "created": int(time.time())}
    orders.put_item(Item=order)
    return respond(200, {"code": order["code"], "total": order["total"]})


def route(event, method, path):
    menu, orders = table("MENU_TABLE_NAME"), table("ORDERS_TABLE_NAME")

    # Public routes
    if method == "GET" and path == "/api/menu":
        rows = sorted(scan(menu), key=lambda m: (CATEGORIES.index(m["category"]), m["name"]))
        return respond(200, {"menu": rows, "categories": CATEGORIES, "deliveryFee": delivery_fee()})
    if method == "POST" and path == "/api/orders":
        return place_order(event, menu, orders)
    if method == "GET" and path.startswith("/api/status/"):
        order = orders.get_item(Key={"code": path.rsplit("/", 1)[1].upper()}).get("Item")
        if not order:
            raise ApiError(404, "Order not found")
        # No name, phone or address: anyone holding the code can see this.
        return respond(200, {k: order[k] for k in ("status", "type", "total", "items")})

    # Staff routes: everything below needs the token
    check_admin(event)
    if method == "GET" and path == "/api/orders":
        rows = sorted(scan(orders), key=lambda o: o["created"], reverse=True)
        return respond(200, {"orders": rows, "stages": STAGES})
    if method == "POST" and path == "/api/progress":
        data = json_body(event)
        order = orders.get_item(Key={"code": text(data, "code", 20).upper()}).get("Item")
        if not order or data.get("status") not in STAGES:
            raise ApiError(400, "Unknown order or status")
        orders.put_item(Item={**order, "status": data["status"]})
        return respond(200, {"updated": True})
    if method == "POST" and path == "/api/menu":
        data = json_body(event)
        if data.get("category") not in CATEGORIES:
            raise ApiError(400, "Unknown category")
        menu.put_item(Item={"id": secrets.token_hex(4), "name": text(data, "name"),
                            "category": data["category"], "available": True,
                            "price": whole(data.get("price"), "Price", 1, 100000)})
        return respond(200, {"saved": True})
    if method == "POST" and path == "/api/menu/sample":
        if scan(menu):
            raise ApiError(409, "Menu already has items")
        for number, (name, category, price) in enumerate(SAMPLE_MENU):
            menu.put_item(Item={"id": f"sample-{number}", "name": name, "category": category,
                                "price": price, "available": True})
        return respond(200, {"added": len(SAMPLE_MENU)})
    if method == "POST" and path == "/api/menu/availability":
        data = json_body(event)
        if not isinstance(data.get("available"), bool):
            raise ApiError(400, "'available' must be true or false")
        dish = find_dish(menu, text(data, "id", 40))
        menu.put_item(Item={**dish, "available": data["available"]})
        return respond(200, {"updated": True})
    if method == "DELETE" and path.startswith("/api/menu/"):
        menu.delete_item(Key={"id": path.rsplit("/", 1)[1]})
        return respond(200, {"deleted": True})
    raise ApiError(404, "Not found")


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    logger.info("Request: %s %s", method, path)
    try:
        if method == "GET" and path == "/":
            with open(os.path.join(os.path.dirname(__file__), "shop.html"), encoding="utf-8") as f:
                return respond(200, f.read(), "text/html; charset=utf-8")
        if method == "GET" and path == "/api/session":
            check_admin(event)
            return respond(200, {"admin": True})
        return route(event, method, path)
    except ApiError as exc:
        return respond(exc.status, {"error": str(exc)})
