from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TAYYOR_", extra="ignore")

    app_name: str = "Tayyor API"
    environment: str = "local"

    # SQLite locally; set to a postgresql+psycopg:// URL for staging/production.
    # Kept as a single opaque URL so the datastore can be moved onto an Uzbek
    # host (data-residency) without touching application code.
    database_url: str = "sqlite:///./tayyor.db"

    jwt_secret: str = "dev-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_ttl_minutes: int = 60 * 24 * 30

    # OTP delivery. In local/dev the code is returned in the API response and
    # logged instead of being sent over SMS.
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_length: int = 6
    otp_debug_echo: bool = True

    # Every user gets this many free mocks so they can experience the core
    # loop before hitting the paywall.
    free_mock_credits: int = 1

    admin_token: str = "dev-admin-token"

    # --- Payme Merchant API ---
    payme_merchant_id: str = ""
    payme_key: str = ""  # the "Paycom" password used for Basic auth
    payme_checkout_url: str = "https://checkout.paycom.uz"

    # --- Click Shop API ---
    click_service_id: str = ""
    click_merchant_id: str = ""
    click_secret_key: str = ""
    click_checkout_url: str = "https://my.click.uz/services/pay"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
