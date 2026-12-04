"""Configuration: everything that changes between environments lives here, not in code."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from assistant_core.errors import ConfigError

DEFAULT_MIN_SCORES: dict[str, float] = {
    "bm25": 2.0,
    "tfidf": 0.15,
    "hybrid": 2.0,
}


class Settings(BaseModel):
    data_dir: Path = Path("data")
    llm_provider: str = "stub"  # "stub" needs no key
    llm_api_key: str | None = Field(default=None, repr=False)  # never printed
    llm_timeout_s: float = 5.0
    credit_rate_vnd: int = 450_000
    retake_multiplier: float = 1.5
    max_credits: int = 30
    log_level: str = "INFO"
    # Lab 6 — AI services
    llm_model: str = "llama3.2"
    llm_base_url: str | None = None
    kb_dir: Path = Path("data/kb")
    retrieval_kind: str = "bm25"  # bm25 | tfidf | hybrid
    retrieval_min_score: float = 2.0  # below this score we abstain (index-aware default via model_post_init)
    prompt_version: str = "answer_v1"
    # Lab 4 — API
    api_admin_key: str | None = Field(default=None, repr=False)
    weather_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_timeout_s: float = 3.0
    campus_lat: float = 10.7626  # University of Science, HCMC (Nguyen Van Cu campus)
    campus_lon: float = 106.6822
    rate_limit_per_min: int = 30
    # Lab 5 — persistence
    database_url: str = "sqlite:///assistant.db"
    session_salt: str = Field(default="dev-salt", repr=False)

    def model_post_init(self, __context: Any) -> None:
        if "retrieval_min_score" not in self.model_fields_set and self.retrieval_kind in DEFAULT_MIN_SCORES:
            self.retrieval_min_score = DEFAULT_MIN_SCORES[self.retrieval_kind]

    def effective_min_score(self) -> float:
        """Return a valid score cutoff for the active index (prevents BM25 cutoffs breaking TF-IDF)."""
        if self.retrieval_kind == "tfidf" and self.retrieval_min_score >= 1.0:
            return DEFAULT_MIN_SCORES["tfidf"]
        return self.retrieval_min_score


def load_settings(env_file: str | None = ".env") -> Settings:
    """Read settings from environment variables (and an optional .env file)."""
    if env_file:
        load_dotenv(env_file, override=False)
    retrieval_kind = os.getenv("RETRIEVAL_KIND", "bm25")
    min_score_env = os.getenv("RETRIEVAL_MIN_SCORE")
    extra: dict[str, Any] = {}
    if min_score_env is not None and min_score_env != "":
        extra["retrieval_min_score"] = float(min_score_env)
    s = Settings(
        data_dir=Path(os.getenv("ASSISTANT_DATA_DIR", "data")),
        llm_provider=os.getenv("LLM_PROVIDER", "stub"),
        llm_api_key=os.getenv("LLM_API_KEY") or None,
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "5")),
        credit_rate_vnd=int(os.getenv("CREDIT_RATE_VND", "450000")),
        retake_multiplier=float(os.getenv("RETAKE_MULTIPLIER", "1.5")),
        max_credits=int(os.getenv("MAX_CREDITS", "30")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        llm_model=os.getenv("LLM_MODEL", "llama3.2"),
        llm_base_url=os.getenv("LLM_BASE_URL") or None,
        kb_dir=Path(os.getenv("KB_DIR", "data/kb")),
        retrieval_kind=retrieval_kind,
        prompt_version=os.getenv("PROMPT_VERSION", "answer_v1"),
        api_admin_key=os.getenv("API_ADMIN_KEY") or None,
        weather_url=os.getenv("WEATHER_URL", "https://api.open-meteo.com/v1/forecast"),
        weather_timeout_s=float(os.getenv("WEATHER_TIMEOUT_S", "3")),
        campus_lat=float(os.getenv("CAMPUS_LAT", "10.7626")),
        campus_lon=float(os.getenv("CAMPUS_LON", "106.6822")),
        rate_limit_per_min=int(os.getenv("RATE_LIMIT_PER_MIN", "30")),
        database_url=os.getenv("DATABASE_URL", "sqlite:///assistant.db"),
        session_salt=os.getenv("SESSION_SALT", "dev-salt"),
        **extra,
    )
    if s.llm_provider == "openai" and not s.llm_api_key:
        raise ConfigError(f"LLM_API_KEY is required when LLM_PROVIDER={s.llm_provider!r}")
    return s
