import hashlib
import hmac

from app.security import generate_secret, sign_payload, verify_signature


def test_sign_payload_matches_manual_hmac():
    secret, timestamp, body = "s3cret", "1700000000", b'{"a":1}'
    expected = hmac.new(b"s3cret", b'1700000000.{"a":1}', hashlib.sha256).hexdigest()
    assert sign_payload(secret, timestamp, body) == f"sha256={expected}"


def test_verify_signature_accepts_valid_signature():
    signature = sign_payload("s3cret", "1700000000", b"hello")
    assert verify_signature("s3cret", "1700000000", b"hello", signature)


def test_verify_signature_rejects_tampering():
    signature = sign_payload("s3cret", "1700000000", b"hello")
    assert not verify_signature("s3cret", "1700000000", b"HELLO", signature)  # body changed
    assert not verify_signature("other", "1700000000", b"hello", signature)  # wrong secret
    assert not verify_signature("s3cret", "1700000001", b"hello", signature)  # wrong timestamp


def test_generate_secret_is_unique_and_long_enough():
    first, second = generate_secret(), generate_secret()
    assert first != second
    assert first.startswith("whsec_")
    assert len(first) >= 32
