"""A tiny local webhook receiver for trying HookFlow out. Standard library only.

Run:   python scripts/receiver.py <secret>
Then register a webhook pointing at http://localhost:9000 (or
http://host.docker.internal:9000 if HookFlow runs in Docker).

It checks the HMAC signature on every request and prints the result.
Add ?fail=1 to the webhook URL to make it always answer 500 (to test retries).
"""

import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.security import verify_signature  # noqa: E402

SECRET = sys.argv[1] if len(sys.argv) > 1 else ""


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        timestamp = self.headers.get("X-HookFlow-Timestamp", "")
        signature = self.headers.get("X-HookFlow-Signature", "")
        valid = bool(SECRET) and verify_signature(SECRET, timestamp, body, signature)

        print(f"--- {self.headers.get('X-HookFlow-Event')} | signature valid: {valid}")
        print(body.decode())

        should_fail = "1" in parse_qs(urlparse(self.path).query).get("fail", [])
        status = 500 if should_fail else (200 if valid else 401)
        self.send_response(status)
        self.end_headers()
        self.wfile.write(b"ok" if status == 200 else b"rejected")

    def log_message(self, *args):  # silence default request logging
        pass


if __name__ == "__main__":
    print("Receiver listening on http://0.0.0.0:9000")
    HTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
