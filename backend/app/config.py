from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    debug: bool = True
    database_url: str = "sqlite:///./audit.db"
    scorer_mode: str = "mock"
    scoring_timeout_sec: float = 5.0
    gigachat_mode: str = "mock"
    gigachat_auth_key: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat"
    gigachat_timeout_sec: float = 10.0
    gigachat_max_retries: int = 1
    police_max_regenerations: int = 2
    llm_stage_deadline_sec: float = 20.0
    rate_limit_per_session: int = 20
    rate_limit_per_ip: int = 60
    rate_limit_window_sec: int = 3600
    eval_mode: bool = False
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self):
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

@lru_cache
def get_settings():
    return Settings()

settings = get_settings()
