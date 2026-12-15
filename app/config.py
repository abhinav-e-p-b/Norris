"""Application configuration loaded from environment variables or .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the HL7 Integration Gateway."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    database_url: str = "sqlite:///./norris_hl7_dev.db"

    mllp_host: str = "0.0.0.0"
    mllp_port: int = 2575
    mllp_tls_enabled: bool = False
    mllp_read_timeout: float = 30.0
    mllp_max_frame_bytes: int = 1_048_576

    outbound_mllp_host: str = "127.0.0.1"
    outbound_mllp_port: int = 2576

    hl7_version: str = "2.5"
    hl7_processing_id: str = "P"
    hl7_sending_app: str = "SNCS"
    hl7_sending_facility: str = "HOSP"

    fhir_base_url: str = "http://localhost:8080/fhir"
    fhir_enabled: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
