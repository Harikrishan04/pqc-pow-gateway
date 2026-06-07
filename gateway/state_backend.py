from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import asyncio
import hashlib
import time
from typing import Protocol

from pybloom_live import BloomFilter

from .config import settings
from .resume_tokens import issue_resume_token, parse_resume_token, verify_resume_token

try:
    from redis import asyncio as redis_async
except ImportError:  # pragma: no cover - exercised through fallback backend in this environment
    redis_async = None


ROTATION_LOCK_TTL_SECONDS = 30
ROTATION_HASH_KEY_SUFFIX = "rotation"
DIFFICULTY_KEY_SUFFIX = "difficulty"
REPUTATION_KEY_SUFFIX = "reputation"
RESUME_TOKEN_KEY_SUFFIX = "resume"
BLOOM_KEY_SUFFIX = "replay_bloom"


class ResumeTokenStatus(str, Enum):
    ACCEPTED = "accepted"
    INVALID = "invalid"
    REPLAYED = "replayed"
    EXPIRED = "expired"


@dataclass(frozen=True)
class ResumeTokenResult:
    status: ResumeTokenStatus
    replacement_token: bytes | None = None


@dataclass(frozen=True)
class RotationSnapshot:
    current_key: bytes
    previous_key: bytes | None
    last_rotation: float


class DistributedStateBackend(Protocol):
    async def startup(self, initial_diff_bits: int, rotation_snapshot: RotationSnapshot) -> int: ...
    async def shutdown(self) -> None: ...
    async def get_difficulty(self) -> int: ...
    async def set_difficulty(self, diff_bits: int) -> int: ...
    async def get_reputation(self, client_ip: str) -> int: ...
    async def update_reputation(self, client_ip: str, delta: int) -> int: ...
    async def issue_resume_token(self, client_ip: str) -> bytes: ...
    async def consume_resume_token(self, client_ip: str, token: bytes) -> ResumeTokenResult: ...
    async def sync_rotation_state(self, snapshot: RotationSnapshot) -> RotationSnapshot: ...
    async def rotate_keys_if_due(
        self,
        snapshot: RotationSnapshot,
        interval_seconds: int,
        new_current_key: bytes,
    ) -> RotationSnapshot: ...


def _resume_signature_key(sig: bytes) -> str:
    return sig.hex()


def _rotation_snapshot_from_mapping(mapping: dict[str, str]) -> RotationSnapshot | None:
    current = mapping.get("current_key")
    if not current:
        return None
    previous = mapping.get("previous_key") or None
    last_rotation = float(mapping.get("last_rotation", "0") or 0)
    return RotationSnapshot(
        current_key=bytes.fromhex(current),
        previous_key=bytes.fromhex(previous) if previous else None,
        last_rotation=last_rotation,
    )


class LocalReplayBloom:
    def __init__(self) -> None:
        self._filter = BloomFilter(capacity=100000, error_rate=0.001)

    async def contains(self, sig: bytes, _expiry: int) -> bool:
        return sig in self._filter

    async def add(self, sig: bytes, _expiry: int) -> None:
        self._filter.add(sig)


class RedisReplayBloom:
    def __init__(self, redis_client) -> None:
        self.redis = redis_client

    def _bucket_seconds(self) -> int:
        return max(1, settings.resume_token_ttl)

    def _bucket_ids(self, now: float | None = None) -> tuple[int, int]:
        now = time.time() if now is None else now
        current = int(now // self._bucket_seconds())
        return current, max(0, current - 1)

    def _bucket_key(self, bucket_id: int) -> str:
        return f"{settings.redis_key_prefix}:{BLOOM_KEY_SUFFIX}:{bucket_id}"

    def _indexes(self, sig: bytes) -> list[int]:
        indexes: list[int] = []
        bits = max(8, settings.bloom_filter_bits)
        for seed in range(settings.bloom_filter_hashes):
            digest = hashlib.blake2b(sig, digest_size=8, person=f"bf{seed:02d}".encode())
            indexes.append(int.from_bytes(digest.digest(), "big") % bits)
        return indexes

    async def contains(self, sig: bytes, _expiry: int) -> bool:
        current_bucket, previous_bucket = self._bucket_ids()
        indexes = self._indexes(sig)

        for bucket_id in (current_bucket, previous_bucket):
            key = self._bucket_key(bucket_id)
            pipe = self.redis.pipeline()
            for index in indexes:
                pipe.getbit(key, index)
            bits = await pipe.execute()
            if all(int(bit) == 1 for bit in bits):
                return True
        return False

    async def add(self, sig: bytes, _expiry: int) -> None:
        bucket_id, _ = self._bucket_ids()
        key = self._bucket_key(bucket_id)
        pipe = self.redis.pipeline()
        for index in self._indexes(sig):
            pipe.setbit(key, index, 1)
        pipe.expire(key, self._bucket_seconds() * 2)
        await pipe.execute()


class InMemoryStateBackend:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._difficulty = settings.diff_bits
        self._reputation: dict[str, tuple[int, float]] = {}
        self._resume_tokens: dict[str, float] = {}
        self._bloom = LocalReplayBloom()
        self._rotation = RotationSnapshot(
            current_key=settings.hmac_secret.encode(),
            previous_key=None,
            last_rotation=time.time(),
        )

    async def startup(self, initial_diff_bits: int, rotation_snapshot: RotationSnapshot) -> int:
        async with self._lock:
            self._difficulty = initial_diff_bits
            self._rotation = rotation_snapshot
            return self._difficulty

    async def shutdown(self) -> None:
        return None

    async def get_difficulty(self) -> int:
        async with self._lock:
            return self._difficulty

    async def set_difficulty(self, diff_bits: int) -> int:
        async with self._lock:
            self._difficulty = diff_bits
            return self._difficulty

    async def get_reputation(self, client_ip: str) -> int:
        async with self._lock:
            score, expiry = self._reputation.get(client_ip, (0, 0.0))
            if expiry < time.time():
                self._reputation.pop(client_ip, None)
                return 0
            return score

    async def update_reputation(self, client_ip: str, delta: int) -> int:
        async with self._lock:
            score, expiry = self._reputation.get(client_ip, (0, 0.0))
            if expiry < time.time():
                score = 0
            score += delta
            self._reputation[client_ip] = (
                score,
                time.time() + settings.reputation_ttl_seconds,
            )
            return score

    async def issue_resume_token(self, client_ip: str) -> bytes:
        async with self._lock:
            token = issue_resume_token(client_ip)
            parts = parse_resume_token(token)
            self._resume_tokens[_resume_signature_key(parts.sig)] = parts.expiry
            return token

    async def consume_resume_token(self, client_ip: str, token: bytes) -> ResumeTokenResult:
        parts = verify_resume_token(token, client_ip)
        if parts is None:
            try:
                parsed = parse_resume_token(token)
            except ValueError:
                return ResumeTokenResult(status=ResumeTokenStatus.INVALID)
            if int(time.time()) > parsed.expiry:
                return ResumeTokenResult(status=ResumeTokenStatus.EXPIRED)
            return ResumeTokenResult(status=ResumeTokenStatus.INVALID)

        key = _resume_signature_key(parts.sig)
        async with self._lock:
            expiry = self._resume_tokens.get(key)
            seen_before = await self._bloom.contains(parts.sig, parts.expiry)

            if expiry is None or expiry < time.time():
                self._resume_tokens.pop(key, None)
                await self._bloom.add(parts.sig, parts.expiry)
                return ResumeTokenResult(status=ResumeTokenStatus.REPLAYED)

            if seen_before:
                self._resume_tokens.pop(key, None)
                await self._bloom.add(parts.sig, parts.expiry)
                return ResumeTokenResult(status=ResumeTokenStatus.REPLAYED)

            self._resume_tokens.pop(key, None)
            await self._bloom.add(parts.sig, parts.expiry)
            replacement = issue_resume_token(client_ip)
            replacement_parts = parse_resume_token(replacement)
            self._resume_tokens[_resume_signature_key(replacement_parts.sig)] = replacement_parts.expiry
            return ResumeTokenResult(
                status=ResumeTokenStatus.ACCEPTED,
                replacement_token=replacement,
            )

    async def sync_rotation_state(self, snapshot: RotationSnapshot) -> RotationSnapshot:
        async with self._lock:
            self._rotation = snapshot
            return self._rotation

    async def rotate_keys_if_due(
        self,
        snapshot: RotationSnapshot,
        interval_seconds: int,
        new_current_key: bytes,
    ) -> RotationSnapshot:
        async with self._lock:
            if interval_seconds <= 0:
                self._rotation = snapshot
                return self._rotation
            if (time.time() - self._rotation.last_rotation) < interval_seconds:
                return self._rotation

            self._rotation = RotationSnapshot(
                current_key=new_current_key,
                previous_key=self._rotation.current_key,
                last_rotation=time.time(),
            )
            return self._rotation


class RedisStateBackend:
    def __init__(self) -> None:
        self.redis = redis_async.from_url(settings.redis_url, decode_responses=True)
        self._bloom = RedisReplayBloom(self.redis)

    def _key(self, suffix: str, name: str | None = None) -> str:
        base = f"{settings.redis_key_prefix}:{suffix}"
        return base if name is None else f"{base}:{name}"

    async def startup(self, initial_diff_bits: int, rotation_snapshot: RotationSnapshot) -> int:
        await self.redis.setnx(self._key(DIFFICULTY_KEY_SUFFIX), initial_diff_bits)
        await self.sync_rotation_state(rotation_snapshot)
        diff_bits = await self.redis.get(self._key(DIFFICULTY_KEY_SUFFIX))
        return int(diff_bits or initial_diff_bits)

    async def shutdown(self) -> None:
        await self.redis.aclose()

    async def get_difficulty(self) -> int:
        value = await self.redis.get(self._key(DIFFICULTY_KEY_SUFFIX))
        return int(value or settings.diff_bits)

    async def set_difficulty(self, diff_bits: int) -> int:
        await self.redis.set(self._key(DIFFICULTY_KEY_SUFFIX), diff_bits)
        return diff_bits

    async def get_reputation(self, client_ip: str) -> int:
        value = await self.redis.get(self._key(REPUTATION_KEY_SUFFIX, client_ip))
        return int(value or 0)

    async def update_reputation(self, client_ip: str, delta: int) -> int:
        key = self._key(REPUTATION_KEY_SUFFIX, client_ip)
        pipe = self.redis.pipeline()
        pipe.incrby(key, delta)
        pipe.expire(key, settings.reputation_ttl_seconds)
        result = await pipe.execute()
        return int(result[0])

    async def issue_resume_token(self, client_ip: str) -> bytes:
        token = issue_resume_token(client_ip)
        parts = parse_resume_token(token)
        await self.redis.setex(
            self._key(RESUME_TOKEN_KEY_SUFFIX, _resume_signature_key(parts.sig)),
            settings.resume_token_ttl,
            client_ip,
        )
        return token

    async def _consume_token_key(self, sig_hex: str) -> bool:
        script = """
        local value = redis.call('GET', KEYS[1])
        if not value then
            return 0
        end
        redis.call('DEL', KEYS[1])
        return 1
        """
        result = await self.redis.eval(
            script,
            1,
            self._key(RESUME_TOKEN_KEY_SUFFIX, sig_hex),
        )
        return bool(result)

    async def consume_resume_token(self, client_ip: str, token: bytes) -> ResumeTokenResult:
        parts = verify_resume_token(token, client_ip)
        if parts is None:
            try:
                parsed = parse_resume_token(token)
            except ValueError:
                return ResumeTokenResult(status=ResumeTokenStatus.INVALID)
            if int(time.time()) > parsed.expiry:
                return ResumeTokenResult(status=ResumeTokenStatus.EXPIRED)
            return ResumeTokenResult(status=ResumeTokenStatus.INVALID)

        seen_before = await self._bloom.contains(parts.sig, parts.expiry)
        if seen_before:
            return ResumeTokenResult(status=ResumeTokenStatus.REPLAYED)

        sig_hex = _resume_signature_key(parts.sig)
        consumed = await self._consume_token_key(sig_hex)
        if not consumed:
            await self._bloom.add(parts.sig, parts.expiry)
            return ResumeTokenResult(status=ResumeTokenStatus.REPLAYED)

        await self._bloom.add(parts.sig, parts.expiry)
        replacement = await self.issue_resume_token(client_ip)
        return ResumeTokenResult(
            status=ResumeTokenStatus.ACCEPTED,
            replacement_token=replacement,
        )

    async def sync_rotation_state(self, snapshot: RotationSnapshot) -> RotationSnapshot:
        rotation_key = self._key(ROTATION_HASH_KEY_SUFFIX)
        mapping = {
            "current_key": snapshot.current_key.hex(),
            "previous_key": snapshot.previous_key.hex() if snapshot.previous_key else "",
            "last_rotation": str(snapshot.last_rotation),
        }

        if not await self.redis.exists(rotation_key):
            await self.redis.hset(rotation_key, mapping=mapping)

        current = await self.redis.hgetall(rotation_key)
        parsed = _rotation_snapshot_from_mapping(current)
        return parsed or snapshot

    async def rotate_keys_if_due(
        self,
        snapshot: RotationSnapshot,
        interval_seconds: int,
        new_current_key: bytes,
    ) -> RotationSnapshot:
        if interval_seconds <= 0:
            return await self.sync_rotation_state(snapshot)

        current = await self.sync_rotation_state(snapshot)
        if (time.time() - current.last_rotation) < interval_seconds:
            return current

        lock_key = self._key(ROTATION_HASH_KEY_SUFFIX, "lock")
        acquired = await self.redis.set(lock_key, "1", ex=ROTATION_LOCK_TTL_SECONDS, nx=True)
        if not acquired:
            return await self.sync_rotation_state(current)

        try:
            refreshed = await self.sync_rotation_state(current)
            if (time.time() - refreshed.last_rotation) < interval_seconds:
                return refreshed

            updated = RotationSnapshot(
                current_key=new_current_key,
                previous_key=refreshed.current_key,
                last_rotation=time.time(),
            )
            await self.redis.hset(
                self._key(ROTATION_HASH_KEY_SUFFIX),
                mapping={
                    "current_key": updated.current_key.hex(),
                    "previous_key": updated.previous_key.hex() if updated.previous_key else "",
                    "last_rotation": str(updated.last_rotation),
                },
            )
            return updated
        finally:
            await self.redis.delete(lock_key)


_STATE_BACKEND: DistributedStateBackend = InMemoryStateBackend()


def _create_backend() -> DistributedStateBackend:
    if settings.redis_url and redis_async is not None:
        return RedisStateBackend()
    return InMemoryStateBackend()


def get_state_backend() -> DistributedStateBackend:
    return _STATE_BACKEND


async def initialize_state_backend(
    initial_diff_bits: int,
    rotation_snapshot: RotationSnapshot,
) -> int:
    global _STATE_BACKEND
    _STATE_BACKEND = _create_backend()
    return await _STATE_BACKEND.startup(initial_diff_bits, rotation_snapshot)


async def shutdown_state_backend() -> None:
    await _STATE_BACKEND.shutdown()
