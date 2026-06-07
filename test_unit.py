import pytest
from gateway import puzzle as puzzle_module
from gateway.puzzle import make_challenge, verify_solution
from gateway.config import Settings, settings
from gateway.pow import solve_challenge
from gateway.metrics import ROTATION_STATE
from gateway import proxy as proxy_module

def test_config_loading():
    """Verify that settings are loaded correctly from defaults or yaml."""
    assert settings.listen_port == 8443
    assert settings.ui_port == 8001
    assert settings.diff_bits >= 2

def test_backward_compatible_backend_env_alias(monkeypatch):
    """Legacy BACKEND_* env vars should still work during deployment transitions."""
    monkeypatch.setenv("BACKEND_HOST", "backend.internal")
    monkeypatch.setenv("BACKEND_PORT", "9555")

    dynamic_settings = Settings()

    assert dynamic_settings.backend_host == "backend.internal"
    assert dynamic_settings.backend_port == 9555

def test_prefixed_env_overrides_yaml(monkeypatch):
    """PQC_* env vars should override values loaded from config.yaml."""
    monkeypatch.setenv("PQC_LISTEN_PORT", "18443")
    dynamic_settings = Settings.load_from_yaml("config.yaml")
    assert dynamic_settings.listen_port == 18443

def test_puzzle_cycle():
    """Verify that the shared client/server solver path stays in sync."""
    client_ip = "127.0.0.1"
    diff = 4
    challenge = make_challenge(client_ip, diff)

    nonce = solve_challenge(challenge, deadline_seconds=None, max_nonce=20000)

    assert verify_solution(challenge, nonce, client_ip) is True

def test_bucket_rollover_keeps_valid_challenge(monkeypatch):
    """A challenge issued before a bucket boundary should still verify after rollover."""
    client_ip = "127.0.0.1"
    monkeypatch.setattr(puzzle_module.time, "time", lambda: 14.0)
    challenge = make_challenge(client_ip, 1)

    nonce = solve_challenge(challenge, deadline_seconds=None, max_nonce=20000)

    monkeypatch.setattr(puzzle_module.time, "time", lambda: 16.0)
    assert verify_solution(challenge, nonce, client_ip) is True

def test_invalid_solution():
    """Verify that incorrect nonces are rejected."""
    challenge = make_challenge("1.2.3.4", 8)
    garbage_nonce = b"\xff" * 8
    assert verify_solution(challenge, garbage_nonce, "1.2.3.4") is False

def test_expired_challenge():
    """Verify that challenges expire."""
    # Temporarily set TTL to 0
    old_ttl = settings.token_ttl
    settings.token_ttl = -1
    challenge = make_challenge("1.2.3.4", 4)
    settings.token_ttl = old_ttl # Restore
    
    nonce = b"\x00" * 8
    assert verify_solution(challenge, nonce, "1.2.3.4") is False

def test_verify_solution_uses_explicit_key_snapshot(monkeypatch):
    """Verification should not depend on whatever key globals a worker last imported."""
    client_ip = "127.0.0.1"
    original_current = ROTATION_STATE["current_key"]
    original_previous = ROTATION_STATE["previous_key"]
    challenge = make_challenge(client_ip, 1)
    nonce = solve_challenge(challenge, deadline_seconds=None, max_nonce=20000)

    monkeypatch.setitem(ROTATION_STATE, "current_key", b"z" * 32)
    monkeypatch.setitem(ROTATION_STATE, "previous_key", None)

    assert verify_solution(
        challenge,
        nonce,
        client_ip,
        current_key=original_current,
        previous_key=original_previous,
    ) is True
    assert verify_solution(challenge, nonce, client_ip) is False

@pytest.mark.asyncio
async def test_open_backend_connection_uses_configured_timeout(monkeypatch):
    """Backend dials should honor the configured connect timeout."""
    recorded = {}

    async def fake_open_connection(host, port):
        recorded["target"] = (host, port)
        return "reader", "writer"

    async def fake_wait_for(awaitable, timeout):
        recorded["timeout"] = timeout
        return await awaitable

    monkeypatch.setattr(proxy_module.asyncio, "open_connection", fake_open_connection)
    monkeypatch.setattr(proxy_module.asyncio, "wait_for", fake_wait_for)

    reader, writer = await proxy_module.open_backend_connection()

    assert (reader, writer) == ("reader", "writer")
    assert recorded["target"] == (settings.backend_host, settings.backend_port)
    assert recorded["timeout"] == settings.backend_connect_timeout
