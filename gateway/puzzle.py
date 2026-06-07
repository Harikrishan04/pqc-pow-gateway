import secrets
import hmac
import time
from .config import settings
from .metrics import ROTATION_STATE
from .pow import pack_challenge, unpack_challenge, hash_nonce, satisfies_difficulty

def make_challenge(client_ip: str, current_diff: int) -> bytes:
    """
    Generates a new cryptographic puzzle. Binds the client's IP, difficulty, 
    and a timestamp bucket into an HMAC signature to prevent puzzle tampering or reuse.
    """
    ts_bucket = int(time.time() / settings.challenge_bucket_seconds)
    token = secrets.token_bytes(32)

    sig_payload = token + client_ip.encode() + ts_bucket.to_bytes(8, "big") + current_diff.to_bytes(4, "big")
    sig = hmac.new(ROTATION_STATE["current_key"], sig_payload, "sha3_256").digest()[:8]

    expiry = int(time.time()) + settings.token_ttl
    return pack_challenge(token, sig, expiry, current_diff, ts_bucket)

def verify_solution(
    challenge: bytes,
    nonce: bytes,
    client_ip: str,
    current_key: bytes | None = None,
    previous_key: bytes | None = None,
) -> bool:
    """
    Validates the client's answer. 
    1. Verifies the HMAC signature to ensure the puzzle was issued by us and belongs to this IP.
    2. Hashes the token+nonce using Argon2id and verifies it meets the difficulty threshold.
    Verification is O(1) server-side but memory-hard for the client.
    """
    if len(nonce) != 8:
        return False

    try:
        parts = unpack_challenge(challenge)
    except ValueError:
        return False

    if int(time.time()) > parts.expiry:
        return False

    sig_payload = (
        parts.token
        + client_ip.encode()
        + parts.issued_bucket.to_bytes(8, "big")
        + parts.diff.to_bytes(4, "big")
    )

    active_current_key = current_key if current_key is not None else ROTATION_STATE["current_key"]
    active_previous_key = previous_key if previous_key is not None else ROTATION_STATE["previous_key"]

    keys_to_try = [active_current_key]
    if active_previous_key:
        keys_to_try.append(active_previous_key)

    verified = False
    for key in keys_to_try:
        expected_sig = hmac.new(key, sig_payload, "sha3_256").digest()[:8]
        if hmac.compare_digest(parts.sig, expected_sig):
            verified = True
            break

    if not verified:
        return False

    try:
        digest = hash_nonce(parts.token, nonce)
        return satisfies_difficulty(digest, parts.diff)
    except Exception:
        return False
