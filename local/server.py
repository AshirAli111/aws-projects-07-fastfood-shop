"""Try the shop on your computer without AWS. Data is kept in memory only."""
import os
import sys
import types
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.modules.setdefault("boto3", types.ModuleType("boto3"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lambdas"))
os.environ.setdefault("ADMIN_TOKEN", "local-admin-token")
import fastfood  # noqa: E402


class MemoryTable:
    def __init__(self, key):
        self.key, self.rows = key, {}

    def scan(self):
        return {"Items": [dict(r) for r in self.rows.values()]}

    def get_item(self, Key):
        row = self.rows.get(Key[self.key])
        return {"Item": dict(row)} if row else {}

    def put_item(self, Item):
        self.rows[Item[self.key]] = dict(Item)

    def delete_item(self, Key):
        self.rows.pop(Key[self.key], None)


fastfood._tables.update(MENU_TABLE_NAME=MemoryTable("id"), ORDERS_TABLE_NAME=MemoryTable("code"))


class Handler(BaseHTTPRequestHandler):
    def handle_any(self):
        length = int(self.headers.get("Content-Length") or 0)
        res = fastfood.lambda_handler({
            "rawPath": self.path.split("?")[0],
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length).decode() if length else None,
            "requestContext": {"http": {"method": self.command}}}, None)
        self.send_response(res["statusCode"])
        for name, value in res["headers"].items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(res["body"].encode())

    do_GET = do_POST = do_DELETE = handle_any


if __name__ == "__main__":
    print("Shop:  http://localhost:8000")
    print("Staff token:", os.environ["ADMIN_TOKEN"])
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
