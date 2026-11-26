from typing import Literal, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # LLM Settings
    LLM_PROVIDER: Literal["openai", "gemini", "ollama"] = "openai"
    LLM_MODEL: str = "gpt-4o-mini"
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Embedding Settings
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    # Databases
    POSTGRES_URL: str = "postgresql://ops_admin:ops_secret@localhost:5432/enterprise_ops"
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "vendor_contracts_and_sops"

    # Security & Guardrails
    JWT_SECRET_KEY: str = "super-secret-dev-key-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    MAX_SQL_RETRIES: int = 3


settings = Settings()
