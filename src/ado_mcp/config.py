from typing import Annotated
from uuid import UUID

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ADO_API_VERSION = "7.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ADO_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    org: Annotated[str, Field(min_length=1)]
    project: Annotated[str, Field(min_length=1)]
    pat: Annotated[SecretStr, Field(min_length=1)]


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ENTRA_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    tenant_id: UUID
    client_id: UUID
    client_secret: Annotated[SecretStr, Field(min_length=1)]
    base_url: Annotated[str, Field(pattern=r"^https?://[^/]+$")] = (
        "http://localhost:8000"
    )
