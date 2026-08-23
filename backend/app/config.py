from functools import lru_cache
from typing import ClassVar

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
    #
    # otp_debug_echo defaults to False: echoing a live OTP back to whoever
    # asked for it hands over any account by phone number alone, so it has to
    # be switched on deliberately rather than switched off deliberately.
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_length: int = 6
    otp_debug_echo: bool = False

    # Every user gets this many free mocks so they can experience the core
    # loop before hitting the paywall.
    free_mock_credits: int = 1

    admin_token: str = "dev-admin-token"

    # --- OTP abuse limits (see app/ratelimit.py) ---
    # Generous on purpose: Uzbek mobile networks are heavily CGNAT'd, so one IP
    # can legitimately front many real users. This is a ceiling on SMS-pumping
    # cost, not a per-user quota.
    otp_requests_per_ip: int = 20
    otp_requests_window_seconds: int = 3600
    otp_verifications_per_ip: int = 60
    otp_verifications_window_seconds: int = 3600
    # Only enable behind a proxy that actually sets X-Forwarded-For. Trusting
    # it otherwise lets any caller forge a fresh identity per request and
    # bypass the limiter entirely.
    trust_forwarded_for: bool = False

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

    # Values that are fine on a laptop and dangerous anywhere else.
    # ClassVar so pydantic treats these as constants rather than settings.
    DEV_JWT_SECRET: ClassVar[str] = "dev-insecure-secret-change-me"
    DEV_ADMIN_TOKEN: ClassVar[str] = "dev-admin-token"
    # Anything not on this list is treated as a real deployment. Deliberately
    # an allow-list: a typo like ENVIRONMENT=prod must fail closed, not sail
    # through because it merely isn't the string "production".
    DEV_ENVIRONMENTS: ClassVar[frozenset[str]] = frozenset(
        {"local", "test", "dev", "development"}
    )

    @property
    def is_development(self) -> bool:
        return self.environment.strip().lower() in self.DEV_ENVIRONMENTS

    def unsafe_settings(self) -> list[str]:
        """Settings that must not survive into a real deployment."""
        if self.is_development:
            return []
        problems = []
        if self.jwt_secret == self.DEV_JWT_SECRET:
            problems.append(
                "TAYYOR_JWT_SECRET is still the shipped default — anyone can forge a "
                "token for any user"
            )
        if self.admin_token == self.DEV_ADMIN_TOKEN:
            problems.append("TAYYOR_ADMIN_TOKEN is still the shipped default")
        if self.otp_debug_echo:
            problems.append(
                "TAYYOR_OTP_DEBUG_ECHO returns live OTP codes in the API response — "
                "this hands over any account by phone number alone"
            )
        return problems


class InsecureConfiguration(RuntimeError):
    pass


@lru_cache
def get_settings() -> Settings:
    return Settings()
