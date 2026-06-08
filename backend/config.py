from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and root .env."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "twinmind"
    app_env: str = "local"

    database_url: str = "postgresql://twinmind:twinmind@localhost:5432/twinmind"

    redis_url: str = "redis://localhost:6379/0"
    celery_result_backend_url: str = "redis://localhost:6379/1"

    aws_default_region: str = "us-east-1"
    aws_access_key_id: str = "minioadmin"
    aws_secret_access_key: str = "minioadmin"
    s3_bucket: str = "twinmind-memory"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_force_path_style: bool = True

    use_fake_llm: bool = True
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-oss-120b:nitro"
    openrouter_app_url: str | None = None
    openrouter_app_title: str = "TwinMind"


@lru_cache
def get_settings() -> Settings:
    return Settings()
