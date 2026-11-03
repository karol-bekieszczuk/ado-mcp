import base64
import json
from pathlib import Path

import httpx2
import pytest

from ado_mcp.ado.client import AdoClient, build_http_client
from ado_mcp.ado.errors import (
    AdoAuthError,
    AdoError,
    AdoNotFoundError,
    AdoPermissionError,
    AdoThrottledError,
    AdoUnavailableError,
)
from ado_mcp.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def settings():
    return Settings(org="test_org", project="test_project", pat="test_pat")


async def test_client_builds_ado_request(settings):
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={})

    async with build_http_client(
        settings, transport=httpx2.MockTransport(handler)
    ) as client:
        await client.get("wit/workitems/1")

    request = seen[0]
    assert request.url.path == "/test_org/test_project/_apis/wit/workitems/1"
    assert request.url.params["api-version"] == "7.1"
    expected = base64.b64encode(b":test_pat").decode()
    assert request.headers["Authorization"] == f"Basic {expected}"


async def test_api_version_overriden_in_request(settings):
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={})

    async with build_http_client(
        settings, transport=httpx2.MockTransport(handler)
    ) as client:
        await client.get("wit/workitems/1", params={"api-version": "6.0"})

    request = seen[0]
    assert request.url.params["api-version"] == "6.0"


async def test_302_from_handler_is_not_followed(settings):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "https://example.com"})

    async with build_http_client(
        settings, transport=httpx2.MockTransport(handler)
    ) as client:
        response = await client.get("wit/workitems/1")

    assert response.status_code == 302
    assert response.headers["Location"] == "https://example.com"


async def test_get_work_item_returns_work_item(settings):
    work_item = load_fixture("work_item_1.json")
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=work_item)

    async with build_http_client(
        settings, transport=httpx2.MockTransport(handler)
    ) as client:
        result = await AdoClient(client).get_work_item(1)

    assert result == work_item
    request = seen[0]
    assert request.url.path == "/test_org/test_project/_apis/wit/workitems/1"
    assert request.url.params["$expand"] == "relations"
    assert request.url.params["api-version"] == "7.1"


async def fetch_work_item(settings, handler, work_item_id=4444):
    async with build_http_client(
        settings, transport=httpx2.MockTransport(handler)
    ) as client:
        return await AdoClient(client).get_work_item(work_item_id)


@pytest.mark.parametrize(
    ("status", "headers", "expected"),
    [
        (401, {}, AdoAuthError),
        (
            302,
            {"Location": "https://spsprodweu5.vssps.visualstudio.com/_signin"},
            AdoAuthError,
        ),
        (403, {}, AdoPermissionError),
        (404, {}, AdoNotFoundError),
        (429, {}, AdoThrottledError),
        (500, {}, AdoUnavailableError),
        (503, {}, AdoUnavailableError),
        (400, {}, AdoError),
    ],
    ids=[
        "unauthorized",
        "signin_redirect",
        "forbidden",
        "not_found",
        "throttled",
        "server_error",
        "service_unavailable",
        "unexpected_status",
    ],
)
async def test_get_work_item_maps_error_status(settings, status, headers, expected):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, headers=headers, text="LEAK-MARKER")

    with pytest.raises(AdoError) as exc_info:
        await fetch_work_item(settings, handler)

    error = exc_info.value
    assert type(error) is expected
    assert error.status_code == status
    assert "LEAK-MARKER" not in str(error)


async def test_not_found_does_not_pass_through_ado_message(settings):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(404, json=load_fixture("non_existing_work_item.json"))

    with pytest.raises(AdoNotFoundError) as exc_info:
        await fetch_work_item(settings, handler)

    assert "TF401232" not in str(exc_info.value)


async def test_get_work_item_raises_auth_error_on_html_success(settings):
    html = (FIXTURES / "sing_in_redirect.html").read_text(encoding="utf-8")

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, html=html)

    with pytest.raises(AdoAuthError) as exc_info:
        await fetch_work_item(settings, handler)

    assert exc_info.value.status_code == 200
    assert "_signin" not in str(exc_info.value)


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Retry-After": "30"}, 30.0),
        ({}, None),
        ({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
    ],
    ids=["seconds", "missing", "http_date"],
)
async def test_throttled_error_carries_retry_after(settings, headers, expected):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, headers=headers)

    with pytest.raises(AdoThrottledError) as exc_info:
        await fetch_work_item(settings, handler)

    assert exc_info.value.retry_after == expected


@pytest.mark.parametrize(
    "transport_error",
    [httpx2.ReadTimeout, httpx2.ConnectError],
    ids=["timeout", "connect"],
)
async def test_get_work_item_maps_transport_errors(settings, transport_error):
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise transport_error("network failure", request=request)

    with pytest.raises(AdoUnavailableError) as exc_info:
        await fetch_work_item(settings, handler)

    assert exc_info.value.status_code is None
    assert isinstance(exc_info.value.__cause__, transport_error)
