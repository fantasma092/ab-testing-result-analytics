from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SECRET_KEY: str = "ab-testing-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    DATABASE_URL: str = "sqlite:///./ab_testing.db"


settings = Settings()
