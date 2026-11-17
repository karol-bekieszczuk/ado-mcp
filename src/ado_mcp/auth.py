from fastmcp.server.auth.providers.azure import AzureProvider
from key_value.aio.protocols import AsyncKeyValue

from ado_mcp.config import AuthSettings

REQUIRED_SCOPES = ("mcp.access",)
ALLOWED_CLIENT_REDIRECT_URIS = ("http://localhost:*", "http://127.0.0.1:*")


def build_auth(
    settings: AuthSettings, client_storage: AsyncKeyValue | None = None
) -> AzureProvider:
    return AzureProvider(
        tenant_id=str(settings.tenant_id),
        client_id=str(settings.client_id),
        client_secret=settings.client_secret.get_secret_value(),
        base_url=settings.base_url,
        required_scopes=list(REQUIRED_SCOPES),
        allowed_client_redirect_uris=list(ALLOWED_CLIENT_REDIRECT_URIS),
        client_storage=client_storage,
    )
