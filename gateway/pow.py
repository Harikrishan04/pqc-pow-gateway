from __future__ import annotations

from dataclasses import dataclass
import struct
import time

from argon2 import low_level

from .config import settings

TOKEN_LEN = 32
SIG_LEN = 8
CHALLENGE_META_STRUCT = struct.Struct(">IBI")
CHALLENGE_LEN = TOKEN_LEN + SIG_LEN + CHALLENGE_META_STRUCT.size
ARGON2_SALT = b"pqc_gateway_salt"


@dataclass(frozen=True)
class ChallengeParts:
    token: bytes
    sig: bytes
    expiry: int
    diff: int
    issued_bucket: int


def pack_challenge(
    token: bytes,
    sig: bytes,
    expiry: int,
    diff: int,
    issued_bucket: int,
) -> bytes:
    """
    Packs the puzzle parameters into a compact binary format to send to the client over TCP.
    """
    return token + sig + CHALLENGE_META_STRUCT.pack(expiry, diff, issued_bucket)


def unpack_challenge(challenge: bytes) -> ChallengeParts:
    """
    Unpacks the binary puzzle payload received from the client back into its constituent parts.
    """
    if len(challenge) != CHALLENGE_LEN:
        raise ValueError("bad challenge length")

    expiry, diff, issued_bucket = CHALLENGE_META_STRUCT.unpack(
        challenge[TOKEN_LEN + SIG_LEN:]
    )
    return ChallengeParts(
        token=challenge[:TOKEN_LEN],
        sig=challenge[TOKEN_LEN : TOKEN_LEN + SIG_LEN],
        expiry=expiry,
        diff=diff,
        issued_bucket=issued_bucket,
    )


def hash_nonce(token: bytes, nonce: bytes) -> bytes:
    """
    Computes the Argon2id memory-hard hash. 
    This is computationally expensive for the client, but fast for the server to verify.
    """
    return low_level.hash_secret_raw(
        secret=token + nonce,
        salt=ARGON2_SALT,
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
        hash_len=settings.argon2_hash_len,
        type=low_level.Type.ID,
    )


def satisfies_difficulty(digest: bytes, diff: int) -> bool:
    """
    Checks if the resulting hash satisfies the required difficulty by ensuring 
    it starts with the specified number of zero bits.
    """
    required_zero_bytes = diff // 8
    remaining_bits = diff % 8
    if digest[:required_zero_bytes] != b"\x00" * required_zero_bytes:
        return False
    if remaining_bits > 0 and (
        digest[required_zero_bytes] >> (8 - remaining_bits)
    ) != 0:
        return False
    return True


def solve_challenge(
    challenge: bytes,
    *,
    max_nonce: int | None = None,
    deadline_seconds: float | None = 10.0,
) -> bytes:
    """
    Client-side solver. Brute forces nonces until the resulting hash satisfies the required difficulty.
    """
    parts = unpack_challenge(challenge)
    nonce = 0
    start = time.perf_counter()

    while max_nonce is None or nonce <= max_nonce:
        nonce_b = struct.pack(">Q", nonce)
        digest = hash_nonce(parts.token, nonce_b)
        if satisfies_difficulty(digest, parts.diff):
            return nonce_b

        nonce += 1
        if deadline_seconds is not None and (time.perf_counter() - start) > deadline_seconds:
            raise TimeoutError("PoW took too long")

    raise TimeoutError("PoW solution not found")
