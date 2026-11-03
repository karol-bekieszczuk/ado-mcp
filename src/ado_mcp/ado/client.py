import httpx2

from ado_mcp.ado.errors import (
    AdoAuthError,
    AdoError,
    AdoNotFoundError,
    AdoPermissionError,
    AdoThrottledError,
    AdoUnavailableError,
)
from ado_mcp.config import ADO_API_VERSION, Settings

ADO_TIMEOUT = httpx2.Timeout(10.0, connect=5.0)

AUTH_ERROR_MESSAGE = (
    "Azure DevOps did not accept the credentials. "
    "Sign in again or check the configured credentials."
)


def build_http_client(
    settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=f"https://dev.azure.com/{settings.org}/{settings.project}/_apis/",
        auth=httpx2.BasicAuth("", settings.pat.get_secret_value()),
        params={"api-version": ADO_API_VERSION},
        timeout=ADO_TIMEOUT,
        follow_redirects=False,
        transport=transport,
    )


def _parse_retry_after(response: httpx2.Response) -> float | None:
    # Retry-After is either delay-seconds ("30") or an HTTP date.
    # ADO uses seconds; an HTTP date is not parsed and gives None.
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _raise_for_status(response: httpx2.Response) -> None:
    status = response.status_code
    if 200 <= status < 300:
        return
    if 300 <= status < 400 or status == 401:
        raise AdoAuthError(AUTH_ERROR_MESSAGE, status)
    if status == 403:
        raise AdoPermissionError(
            "You do not have permission to do this in Azure DevOps.", status
        )
    if status == 404:
        raise AdoNotFoundError(
            "The resource does not exist or you do not have access to it.", status
        )
    if status == 429:
        raise AdoThrottledError(
            "Azure DevOps is throttling requests. Try again later.",
            status,
            retry_after=_parse_retry_after(response),
        )
    if status >= 500:
        raise AdoUnavailableError(
            f"Azure DevOps is unavailable (HTTP {status}). Try again later.", status
        )
    raise AdoError(
        f"Azure DevOps returned an unexpected status (HTTP {status}).", status
    )


def _is_json(response: httpx2.Response) -> bool:
    content_type = response.headers.get("Content-Type", "")
    return content_type.split(";")[0].strip().lower() == "application/json"


class AdoClient:
    def __init__(self, client: httpx2.AsyncClient):
        self.client = client

    async def get_work_item(self, work_item_id: int) -> dict:
        return await self._get(
            f"wit/workitems/{work_item_id}", params={"$expand": "relations"}
        )

    async def _get(self, path: str, params: dict | None = None) -> dict:
        try:
            response = await self.client.get(path, params=params)
        except httpx2.TransportError as exc:
            raise AdoUnavailableError("Could not reach Azure DevOps.") from exc
        _raise_for_status(response)
        # A successful ADO REST call returns JSON. A non-JSON body on 2xx is in
        # practice the sign-in page, so treat it as an auth error.
        if not _is_json(response):
            raise AdoAuthError(AUTH_ERROR_MESSAGE, response.status_code)
        return response.json()
