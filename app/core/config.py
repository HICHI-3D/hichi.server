"""환경 변수 기반 설정.

.env 파일을 자동으로 읽어 settings 객체로 노출한다.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """앱 설정. .env 파일에서 자동 로드."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 서버
    app_name: str = "hichi-server"
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # CORS
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://localhost:3000",
    ]

    # AI 서비스
    ai_service_url: str = "http://localhost:8001"
    gemini_api_key: str | None = None
    serpapi_api_key: str | None = None

    # JWT
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # 업로드
    upload_dir: Path = Path("./uploads")
    max_upload_size_mb: int = 20

    # DB
    database_url: str = "sqlite+aiosqlite:///./hichi.db"


settings = Settings()
