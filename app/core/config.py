"""Settings, read from environment variables or the .env file.

If API_KEY or ID_SECRET is missing or too short the app refuses to start, so you can never run
the bot by accident with the front door unlocked.
"""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str = Field(min_length=16)
    # Secret ink for the user IDs (Layer 2). Changing it changes every ID, so keep it safe and never change it.
    id_secret: str = Field(min_length=32)
    max_body_bytes: int = Field(default=10_000, gt=0)

    # Layer 3 limits. These numbers are starting points, not measured values; change them in .env.
    max_message_chars: int = Field(default=500, gt=0)
    rate_limit_per_minute: int = Field(default=5, gt=0)
    user_daily_limit: int = Field(default=50, gt=0)
    global_daily_limit: int = Field(default=2000, gt=0)

    # Storage. SQLite is a single file. To use PostgreSQL later, only this line changes,
    # for example postgresql+psycopg://user:password@localhost/support
    database_url: str = "sqlite:///data/support.db"
    # Message texts older than this are erased. The rest of the row (time, outcome, counts) stays.
    retention_days: int = Field(default=30, gt=0)

    # Layer 6 (attack checks). Starting numbers measured on our small test set; see knowledge/ and EVIDENCE.md.
    attacks_path: str = "knowledge/attacks.json"
    attack_strong_margin: float = 0.25  # attack-library score minus best shop-chunk score; above this we block
    attack_weak_margin: float = 0.10    # above this (but below strong) we still answer, with stricter checks
    strike_limit: int = Field(default=3, gt=0)   # this many strong flags in a row pauses the person
    block_hours: int = Field(default=24, gt=0)

    # Layer 7 (search). English-only knowledge base, public chunks only.
    embedding_model: str = "BAAI/bge-m3"
    embedding_cache_dir: str = "models_cache"
    kb_path: str = "knowledge/kb.json"
    search_top_k: int = Field(default=3, gt=0)
    search_cutoff: float = 0.45  # best chunk score below this means "I couldn't find that" (no Gemini call)

    # A best score in this range is "maybe a typo": Gemini fixes the spelling once and we search again.
    spell_fix_low: float = 0.30
    spell_fix_high: float = 0.60

    # Layer 8 (Gemini). The key is optional so tests and the web page can run without it;
    # without a key every question that reaches this layer is handed to a human.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: int = Field(default=20, gt=0)
    llm_max_output_tokens: int = Field(default=500, gt=0)

    # Web chat page: how many messages one network address may send per minute (all sessions together).
    web_ip_per_minute: int = Field(default=20, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
