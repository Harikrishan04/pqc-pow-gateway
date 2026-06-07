from __future__ import annotations

from dataclasses import dataclass
import hmac
import secrets
import struct
import time

from .config import settings
from .metrics import ROTATION_STATE

RESUME_TOKEN_VERSION = 1
RESUME_SIG_LEN = 16
RESUME_TOKEN_ID_LEN = 16
RESUME_TOKEN_STRUCT = struct.Struct(f">BI{RESUME_TOKEN_ID_LEN}s{RESUME_SIG_LEN}s")
RESUME_TOKEN_LEN = RESUME_TOKEN_STRUCT.size


@dataclass(frozen=True)
class ResumeTokenParts:
    version: int
    expiry: int
    token_id: bytes
    sig: bytes


def _resume_payload(expiry: int, token_id: bytes, client_ip: str) -> bytes:
    return (
        RESUME_TOKEN_VERSION.to_bytes(1, "big")
        + expiry.to_bytes(4, "big")
        + token_id
        + client_ip.encode()
    )


def _sign_resume_payload(key: bytes, expiry: int, token_id: bytes, client_ip: str) -> bytes:
    return hmac.new(
        key,
        _resume_payload(expiry, token_id, client_ip),
        "sha3_256",
    ).digest()[:RESUME_SIG_LEN]


def parse_resume_token(token: bytes) -> ResumeTokenParts:
    if len(token) != RESUME_TOKEN_LEN:
        raise ValueError("bad resume token length")

    version, expiry, token_id, sig = RESUME_TOKEN_STRUCT.unpack(token)
    if version != RESUME_TOKEN_VERSION:
        raise ValueError("bad resume token version")

    return ResumeTokenParts(
        version=version,
        expiry=expiry,
        token_id=token_id,
        sig=sig,
    )


def issue_resume_token(client_ip: str) -> bytes:
    expiry = int(time.time()) + settings.resume_token_ttl
    token_id = secrets.token_bytes(RESUME_TOKEN_ID_LEN)
    sig = _sign_resume_payload(ROTATION_STATE["current_key"], expiry, token_id, client_ip)
    return RESUME_TOKEN_STRUCT.pack(RESUME_TOKEN_VERSION, expiry, token_id, sig)


def verify_resume_token(token: bytes, client_ip: str) -> ResumeTokenParts | None:
    try:
        parts = parse_resume_token(token)
    except ValueError:
        return None

    if int(time.time()) > parts.expiry:
        return None

    keys_to_try = [ROTATION_STATE["current_key"]]
    if ROTATION_STATE["previous_key"]:
        keys_to_try.append(ROTATION_STATE["previous_key"])

    for key in keys_to_try:
        expected = _sign_resume_payload(key, parts.expiry, parts.token_id, client_ip)
        if hmac.compare_digest(parts.sig, expected):
            return parts

    return None
