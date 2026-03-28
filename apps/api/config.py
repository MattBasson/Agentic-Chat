"""
Application settings loaded from environment variables / .env file.

All configuration is centralised here. No other module should call
os.getenv() or read .env directly.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM provider ---
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen3:latest"
    ollama_temperature: float = 0.7

    # --- API server ---
    api_port: int = 8000
    cors_origin: str = "http://localhost:3000"

    # --- Tools ---
    # Resolved to an absolute path at startup
    data_dir: str = "./data"

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
