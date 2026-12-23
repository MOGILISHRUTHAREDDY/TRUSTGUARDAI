from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRUTHLENS_", env_file=".env", env_ignore_empty=True,
                                      extra="ignore", hide_input_in_errors=True)

    artifacts: Path = Path("artifacts")
    full_models: bool = False
    max_image_bytes: Annotated[int, Field(ge=65536, le=10 * 1024 * 1024)] = 5 * 1024 * 1024
    timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 15
    request_limit: Annotated[int, Field(ge=1, le=600)] = 45
    workers: Annotated[int, Field(ge=1, le=8)] = 2
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str | None = None
    history_token: Annotated[str | None, Field(min_length=24)] = None
    frontend_dist: Path | None = None
    review_threshold: Annotated[float, Field(gt=0, lt=1)] = 0.35
    high_threshold: Annotated[float, Field(gt=0, lt=1)] = 0.75

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.review_threshold >= self.high_threshold:
            raise ValueError("The review threshold must be below the high threshold.")
        return self
