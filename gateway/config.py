from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Tuple
import os
import yaml

class Settings(BaseSettings):
    listen_host: str = "0.0.0.0"
    listen_port: int = 8443
    backend_host: str = Field(
        default="127.0.0.1",
        validation_alias=AliasChoices("PQC_BACKEND_HOST", "BACKEND_HOST"),
    )
    backend_port: int = Field(
        default=9443,
        validation_alias=AliasChoices("PQC_BACKEND_PORT", "BACKEND_PORT"),
    )
    ui_port: int = 8001
    token_ttl: int = 30
    diff_bits: int = 4
    hmac_secret: str = os.urandom(32).hex()
    target_cpu: float = 70.0
    diff_schedule: List[Tuple[int, int]] = [(0, 4), (40, 8), (70, 12), (90, 16)]
    challenge_bucket_seconds: int = 15
    argon2_time_cost: int = 1
    argon2_memory_cost_kib: int = 65536
    argon2_parallelism: int = 1
    argon2_hash_len: int = 32
    backend_connect_timeout: float = 5.0
    backend_latency_window_seconds: int = 10
    circuit_breaker_latency_threshold_ms: float = 500.0
    circuit_breaker_timeout_threshold: int = 5
    circuit_breaker_reset_seconds: int = 30
    redis_url: str = ""
    redis_key_prefix: str = "pqc_gateway"
    reputation_ttl_seconds: int = 3600
    resume_token_ttl: int = 300
    bloom_filter_bits: int = 524288
    bloom_filter_hashes: int = 4
    difficulty_sync_interval_seconds: float = 1.0
    secret_rotation_interval_seconds: int = 86400
    benchmark_attack_rates: List[int] = [10, 50, 100, 250, 500, 1000]
    benchmark_stage_seconds: int = 10

    model_config = SettingsConfigDict(env_prefix="PQC_", populate_by_name=True)

    @classmethod
    def load_from_yaml(cls, yaml_file: str):
        yaml_data = {}
        if os.path.exists(yaml_file):
            with open(yaml_file, "r") as f:
                yaml_data = yaml.safe_load(f) or {}

        env_settings = cls()
        env_overrides = {
            field_name: getattr(env_settings, field_name)
            for field_name in env_settings.model_fields_set
        }
        merged = dict(yaml_data)
        merged.update(env_overrides)
        return cls(**merged)

settings = Settings.load_from_yaml("config.yaml")
