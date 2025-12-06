from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator
from typing import Literal, Optional

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Flask
    FLASK_HOST: str = "127.0.0.1"
    FLASK_PORT: int = 5000
    DEBUG: bool = True
    SECRET_KEY: str = "dev-secret-change-me"

    # DB
    DB_URL: str = Field(..., min_length=10)

    # YouTube
    YT_API_KEY: str = Field(..., min_length=10)
    YT_REGION_CODE: str = "VN"
    YT_MAX_VIDEOS: int = 20
    YT_COMMENT_PAGE_SIZE: int = 100
    YT_MAX_COMMENT_PAGES: int = 3
    REQUEST_TIMEOUT_SECONDS: int = 20

    # Scheduler
    FETCH_INTERVAL_MINUTES: int = 30

    # Buckets / keyword
    BUCKET_HOURS: str = "12,24"
    STATS_RECALC_BUCKETS: int = 14
    MIN_KEYWORD_FREQ: int = 3
    KEYWORD_MAX_NGRAM: int = 3
    KEYWORD_ALLOWED_POS: str = "N,V,A,Np"
    KEYWORD_MIN_TOKEN_LEN: int = 2

    KEYWORD_SCORE_A: float = 1.0
    KEYWORD_SCORE_B: float = 2.0
    KEYWORD_SCORE_C: float = 1.0

    # LLM
    LLM_PROVIDER: Literal["none", "openai", "gemini"] = "none"
    LLM_CACHE_TTL_HOURS: int = 168
    LLM_RATE_LIMIT_PER_MINUTE: int = 10

    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4.1-mini"

    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "models/gemini-1.5-flash"

    @field_validator("YT_COMMENT_PAGE_SIZE")
    @classmethod
    def _validate_page_size(cls, v: int) -> int:
        if not (1 <= v <= 100):
            raise ValueError("YT_COMMENT_PAGE_SIZE must be 1..100")
        return v

    @field_validator("BUCKET_HOURS")
    @classmethod
    def _validate_bucket_hours(cls, v: str) -> str:
        parts = [p.strip() for p in v.split(",") if p.strip()]
        if not parts:
            raise ValueError("BUCKET_HOURS must contain at least one value, e.g. '12,24'")
        hours = []
        for p in parts:
            try:
                h = int(p)
            except ValueError:
                raise ValueError(f"Invalid BUCKET_HOURS entry: {p}")
            if h <= 0:
                raise ValueError("Bucket hour must be > 0")
            hours.append(h)
        return ",".join(str(h) for h in sorted(set(hours)))

    def bucket_hours_list(self) -> list[int]:
        return [int(x) for x in self.BUCKET_HOURS.split(",") if x.strip()]
