"""Application settings, read from environment variables (or a .env file in development).

The list of variables is in docs/plan/architecture.md §10. Policy numbers (marks, bands, penalties, team sizes) are not
settings here: they live in the database and are edited by a super admin.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split(value: object) -> object:
    """Accepts "a,b" so comma-separated environment variables work."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "staging", "production"] = "production"
    # Set by the image build (the release version or commit); shown by /api/health and checked by the updater.
    app_version: str = "dev"

    # The API and worker connect as kpp_app. The developer console uses its own two roles (Phase 5).
    database_url: str = "postgresql+psycopg://kpp_app:kpp_app@localhost:5432/kpp_dev"
    database_url_console_ro: str = ""
    database_url_console_rw: str = ""

    # Signs our own session tokens (HS256). At least 32 random characters; changing it signs everyone out.
    session_secret: str = ""
    # Google OAuth client IDs whose ID tokens are accepted at sign-in.
    google_client_ids: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # ID tokens must carry this "hd" claim, which proves the account belongs to KIET's Google Workspace.
    kiet_google_domain: str = "kiet.edu"
    # Exact Google accounts outside KIET's Workspace that may sign in anyway: the development team named in the IT
    # department's authorization of 8 December 2026 (Developer Administrators). Like DEVELOPER_EMAILS, the list lives
    # here, never in the database. Each must still be a person in the portal with roles given through `kpp admin add`
    # (logged); nobody is created at sign-in, and these accounts can never self-register.
    external_sign_in_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    public_url: str = "https://projects.kiet.edu"
    # Session lengths (architecture §2): students mostly on their own phones, staff on shared lab and office machines.
    # Both are refreshed on use (POST /api/auth/refresh).
    student_session_days: int = 30
    staff_session_hours: int = 8

    # Uploaded files, stored by content hash (architecture §6).
    files_dir: str = "/srv/kpp/files"
    max_upload_mb: int = 25

    # "log" writes emails to the log instead of sending them (development and staging).
    email_backend: Literal["smtp", "log"] = "log"
    email_sender: str = "KIET Projects <no-reply@kiet.edu>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # Developers reach the developer console. This list lives here, never in the database.
    developer_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # In production the console also wants Cloudflare Access in front (its verified email header must match). Set to
    # false only while the site is not behind Cloudflare (AWS without it): then a developer's own sign-in is the check.
    # Everything done in the console is in the activity log either way.
    console_requires_cloudflare_access: bool = True

    # Used for a room without its own geofence (open question C15: one campus geofence, radius 500 m).
    geofence_default_lat: float | None = None
    geofence_default_lng: float | None = None
    geofence_default_radius_m: int = 500

    # The daily activity-log fingerprint is emailed here (architecture §4).
    log_anchor_email: str = ""
    # Failed background jobs are reported here (deployment §7), in addition to the log.
    alert_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    sentry_dsn: str = ""

    # Development only: sign in as any seeded person without Google.
    dev_sign_in: bool = False
    # Development only: the web dev server (localhost:3000) calling the API (localhost:8000). Deployed, the site and the
    # API share one hostname, so there is no CORS at all (architecture §1).
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("google_client_ids", "developer_emails", "cors_origins", "alert_emails", "external_sign_in_emails", mode="before")
    @classmethod
    def split_lists(cls, value: object) -> object:
        return _split(value)

    @field_validator("developer_emails", "external_sign_in_emails")
    @classmethod
    def lower_emails(cls, value: list[str]) -> list[str]:
        return [email.strip().lower() for email in value]

    @model_validator(mode="after")
    def check_safe(self) -> "Settings":
        deployed = self.environment in ("staging", "production")
        if self.dev_sign_in and self.environment != "development":
            raise ValueError("DEV_SIGN_IN is only allowed when ENVIRONMENT=development.")
        if self.cors_origins and self.environment != "development":
            raise ValueError("CORS_ORIGINS is only allowed when ENVIRONMENT=development: the deployed site and API share one hostname.")
        if deployed:
            if len(self.session_secret) < 32:
                raise ValueError("SESSION_SECRET must be at least 32 characters outside development.")
            if not self.google_client_ids:
                raise ValueError("GOOGLE_CLIENT_IDS is required outside development.")
        if self.environment == "production" and "email_backend" not in self.model_fields_set:
            # A forgotten EMAIL_BACKEND would silently turn every email into a log line.
            raise ValueError('EMAIL_BACKEND must be set explicitly in production ("smtp", or "log" until SMTP is ready).')
        if self.email_backend == "smtp" and not self.smtp_host:
            raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp.")
        if not self.session_secret and not deployed:
            # Development and tests only: a fixed secret so tokens survive restarts.
            self.session_secret = "development-only-session-secret-not-for-production"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
