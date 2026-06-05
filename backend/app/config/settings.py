from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    log_level: str = "info"
    grpc_port: int = 50051
    health_port: int = 8080

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/catholic_ai"

    embedding_model: str = "text-embedding-3-small"
    router_model: str = "router-slm"
    verifier_model: str = "verifier-slm"


settings = Settings()
