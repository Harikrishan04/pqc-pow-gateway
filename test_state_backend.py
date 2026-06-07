import pytest

from gateway.metrics import ROTATION_STATE
from gateway.resume_tokens import parse_resume_token
from gateway.state_backend import (
    InMemoryStateBackend,
    ResumeTokenStatus,
    RotationSnapshot,
)


@pytest.mark.asyncio
async def test_inmemory_resume_token_accepts_once_and_replays():
    backend = InMemoryStateBackend()
    await backend.startup(
        initial_diff_bits=4,
        rotation_snapshot=RotationSnapshot(
            current_key=ROTATION_STATE["current_key"],
            previous_key=ROTATION_STATE["previous_key"],
            last_rotation=ROTATION_STATE["last_rotation"],
        ),
    )

    token = await backend.issue_resume_token("127.0.0.1")

    first = await backend.consume_resume_token("127.0.0.1", token)
    second = await backend.consume_resume_token("127.0.0.1", token)

    assert first.status is ResumeTokenStatus.ACCEPTED
    assert first.replacement_token is not None
    assert second.status is ResumeTokenStatus.REPLAYED


@pytest.mark.asyncio
async def test_inmemory_resume_token_is_bound_to_client_ip():
    backend = InMemoryStateBackend()
    await backend.startup(
        initial_diff_bits=4,
        rotation_snapshot=RotationSnapshot(
            current_key=ROTATION_STATE["current_key"],
            previous_key=ROTATION_STATE["previous_key"],
            last_rotation=ROTATION_STATE["last_rotation"],
        ),
    )

    token = await backend.issue_resume_token("127.0.0.1")
    result = await backend.consume_resume_token("127.0.0.2", token)

    assert result.status is ResumeTokenStatus.INVALID


@pytest.mark.asyncio
async def test_difficulty_and_reputation_round_trip():
    backend = InMemoryStateBackend()
    await backend.startup(
        initial_diff_bits=4,
        rotation_snapshot=RotationSnapshot(
            current_key=ROTATION_STATE["current_key"],
            previous_key=ROTATION_STATE["previous_key"],
            last_rotation=ROTATION_STATE["last_rotation"],
        ),
    )

    await backend.set_difficulty(9)
    reputation = await backend.update_reputation("203.0.113.7", 2)
    parsed = parse_resume_token(await backend.issue_resume_token("203.0.113.7"))

    assert await backend.get_difficulty() == 9
    assert reputation == 2
    assert parsed.sig
