from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "OneBasket Backend"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    API_V1_PREFIX: str = "/api/v1"

    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DATABASE: str = "onebasket_dev"
    MONGODB_TEST_DATABASE: str = "onebasket_test"

    JWT_SECRET_KEY: str = "dev-only-local-secret-key-do-not-use-in-production-123456"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "onebasket-api"
    JWT_AUDIENCE: str = "onebasket-mobile"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    OTP_EXPIRE_MINUTES: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 30
    OTP_MAX_ATTEMPTS: int = 3
    OTP_LOCKOUT_MINUTES: int = 15
    OTP_RATE_LIMIT_WINDOW_MINUTES: int = 15
    OTP_RATE_LIMIT_MAX_REQUESTS: int = 5
    TEST_MASTER_OTP_ENABLED: bool = True
    TEST_MASTER_OTP: str = "070707"

    DEFAULT_ADMIN_NAME: str = "System Admin"
    DEFAULT_ADMIN_PHONE: str = "9999999999"

    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    CLOUDINARY_URL: str = ""

    @property
    def OTP_EXPIRE_SECONDS(self) -> int:
        return self.OTP_EXPIRE_MINUTES * 60

    @property
    def MASTER_OTP(self) -> str:
        return self.TEST_MASTER_OTP

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
