from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "sqlite:///./sitecheck.db"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""  # empty = text rules only
    llm_model: str = ""
    llm_daily_limit: int = 200  # model calls a day across all visitors, then text rules
    workspace_message_limit: int = 100
    workspace_days: int = 7

    @property
    def sqlalchemy_url(self) -> str:
        # Hosts such as Render hand out postgres:// URLs; SQLAlchemy needs the driver named.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url.removeprefix(prefix)
        return self.database_url


settings = Settings()
