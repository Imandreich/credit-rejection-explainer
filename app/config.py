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
    CORS_ORIGINS: str = "*"


settings = Settings()