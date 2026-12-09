"""Secret generation and HMAC-SHA256 payload signing. Standard library only."""

import hashlib
import hmac
import secrets


def generate_secret() -> str:
    """Create a random, URL-safe webhook secret."""
    return "whsec_" + secrets.token_urlsafe(32)


def sign_payload(secret: str, timestamp: str, body: bytes) -> str:
    """Return 'sha256=<hex>' signing `"<timestamp>.<body>"` with the secret.

    Including the timestamp lets receivers reject old (replayed) requests.
    """
    message = timestamp.encode() + b"." + body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    """What a webhook receiver should do to check a request really came from HookFlow."""
    expected = sign_payload(secret, timestamp, body)
    return hmac.compare_digest(expected, signature)
