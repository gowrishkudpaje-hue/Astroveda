from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All secrets come from the environment (or a local, git-ignored .env).
    Nothing here has a real default secret."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    cors_origins: str = "http://localhost:3000"

    # PostgreSQL (Supabase "Session pooler" or direct connection string).
    database_url: str | None = None

    # Supabase Auth. The backend verifies the user's access token.
    supabase_url: str | None = None  # e.g. https://xyzcompany.supabase.co
    # Legacy projects sign JWTs with HS256 and this secret. Projects using the
    # newer asymmetric signing keys are verified via the project's JWKS instead.
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"

    # Geocoding (OpenStreetMap Nominatim by default). Their usage policy requires
    # an identifying User-Agent and at most 1 request/second.
    geocoder_url: str = "https://nominatim.openstreetmap.org/search"
    geocoder_user_agent: str | None = None
    geocoder_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def auth_configured(self) -> bool:
        return bool(self.supabase_url or self.supabase_jwt_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
