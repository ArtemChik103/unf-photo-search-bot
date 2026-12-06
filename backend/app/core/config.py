from pathlib import Path
from functools import lru_cache
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


def load_env() -> None:
    """Explicitly load environment variables from .env files using python-dotenv."""
    for candidate in (ROOT_DIR / ".env", Path.cwd() / ".env", ROOT_DIR / "backend" / ".env"):
        if candidate.exists():
            load_dotenv(dotenv_path=candidate, override=False)


load_env()


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "1C-UNF Photo Search Bot"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/unf_bot"

    onec_base_url: str = "http://localhost:8081/unf_bot/hs/bot_api"
    onec_username: str = ""
    onec_password: str = ""
    onec_timeout_seconds: float = 20.0

    gigachat_auth_key: str = ""
    gigachat_client_id: str = ""
    gigachat_client_secret: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat-Pro"
    gigachat_verify_ssl: bool = False
    gigachat_oauth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    gigachat_api_url: str = "https://gigachat.devices.sberbank.ru/api/v1"
    gigachat_timeout_seconds: float = 45.0

    max_bot_token: str = ""
    max_api_base_url: str = "https://platform-api2.max.ru"
    max_root_ca_path: str = ""
    max_webhook_secret: str = ""
    max_use_polling: bool = False
    max_poll_timeout_seconds: int = 30

    vision_fallback_enabled: bool = True
    easyocr_languages: str = "ru,en"
    easyocr_gpu: bool = False
    vision_retry_attempts: int = 2
    onec_retry_attempts: int = 2
    max_retry_attempts: int = 3
    min_image_side_px: int = 24
    blur_edge_std_threshold: float = 3.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_env()
    return Settings()
