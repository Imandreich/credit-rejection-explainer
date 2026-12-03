from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DEBUG: bool = False
    EVAL_MODE: bool = False
    USE_MOCKS: bool = True          # true = моки; false = реальная ML (когда будет)
    AUDIT_DB_PATH: str = "audit.db"

    SCORING_TIMEOUT_SEC: float = 5.0
    GIGACHAT_TIMEOUT_SEC: float = 10.0
    GIGACHAT_MAX_RETRIES: int = 1
    POLICE_MAX_REGENERATIONS: int = 2
    LLM_STAGE_DEADLINE_SEC: float = 20.0
    CONSISTENCY_THRESHOLD: float = 0.8

    RATE_LIMIT_MAX: int = 30
    RATE_LIMIT_WINDOW_SEC: int = 60
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    GIGACHAT_CREDENTIALS: SecretStr = SecretStr("")
    GIGACHAT_SCOPE: str = "GIGACHAT_API_PERS"
    GIGACHAT_MODEL: str = "GigaChat-2"
    GIGACHAT_CA_BUNDLE_FILE: str = ""


settings = Settings()
