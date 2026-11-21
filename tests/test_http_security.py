from contextlib import asynccontextmanager

import httpx2
import pytest
from key_value.aio.stores.memory import MemoryStore

from ado_mcp import server
from ado_mcp.auth import build_auth
from ado_mcp.config import AuthSettings

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "0"},
    },
}
ACCEPT = {"Accept": "application/json, text/event-stream"}
PUBLIC_URL = "http://localhost:8000"
PRM_PATH = "/.well-known/oauth-protected-resource/mcp"
AS_METADATA_PATH = "/.well-known/oauth-authorization-server"


@asynccontextmanager
async def http_client(auth=None):
    app = server.create_server(auth=auth).http_app(**server.HTTP_SECURITY)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as c,
    ):
        yield c


@pytest.fixture
def azure_auth(entra_env):
    return build_auth(AuthSettings(), client_storage=MemoryStore())


def registration(redirect_uri):
    return {
        "client_name": "pytest",
        "redirect_uris": [redirect_uri],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
    }


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        pytest.param({}, 200, id="no-origin-allowed"),
        pytest.param(
            {"Origin": "http://localhost:8000"}, 200, id="local-origin-allowed"
        ),
        pytest.param(
            {"Origin": "http://evil.example"}, 403, id="foreign-origin-rejected"
        ),
        pytest.param({"Origin": "null"}, 403, id="null-origin-rejected"),
        pytest.param({"Host": "evil.example:8000"}, 421, id="foreign-host-rejected"),
    ],
)
async def test_host_and_origin_validation(headers, expected_status):
    async with http_client() as client:
        response = await client.post(
            "/mcp", json=INITIALIZE, headers={**ACCEPT, **headers}
        )
    assert response.status_code == expected_status


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        pytest.param({}, 401, id="no-origin-reaches-auth"),
        pytest.param(
            {"Origin": "http://localhost:8000"}, 401, id="local-origin-reaches-auth"
        ),
        pytest.param({"Host": "localhost:8000"}, 401, id="localhost-host-reaches-auth"),
        pytest.param(
            {"Origin": "http://evil.example"}, 403, id="foreign-origin-rejected"
        ),
        pytest.param({"Origin": "null"}, 403, id="null-origin-rejected"),
        pytest.param({"Host": "evil.example:8000"}, 421, id="foreign-host-rejected"),
    ],
)
async def test_host_and_origin_guard_runs_before_auth(
    azure_auth, headers, expected_status
):
    async with http_client(azure_auth) as client:
        response = await client.post(
            "/mcp", json=INITIALIZE, headers={**ACCEPT, **headers}
        )
    assert response.status_code == expected_status


async def test_request_without_token_gets_auth_challenge(azure_auth):
    async with http_client(azure_auth) as client:
        response = await client.post("/mcp", json=INITIALIZE, headers=ACCEPT)
    assert response.status_code == 401
    challenge = response.headers["WWW-Authenticate"]
    assert challenge.startswith("Bearer ")
    assert 'scope="mcp.access"' in challenge
    assert f'resource_metadata="{PUBLIC_URL}{PRM_PATH}"' in challenge


async def test_invalid_token_is_rejected(azure_auth):
    async with http_client(azure_auth) as client:
        response = await client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**ACCEPT, "Authorization": "Bearer not-a-real-token"},
        )
    assert response.status_code == 401
    assert 'error="invalid_token"' in response.headers["WWW-Authenticate"]


async def test_protected_resource_metadata_names_the_proxy(azure_auth):
    async with http_client(azure_auth) as client:
        response = await client.get(PRM_PATH)
    assert response.status_code == 200
    metadata = response.json()
    assert metadata["resource"] == f"{PUBLIC_URL}/mcp"
    assert metadata["authorization_servers"] == [f"{PUBLIC_URL}/"]
    assert metadata["scopes_supported"] == ["mcp.access"]


async def test_authorization_server_metadata_lists_endpoints(azure_auth):
    async with http_client(azure_auth) as client:
        response = await client.get(AS_METADATA_PATH)
    assert response.status_code == 200
    metadata = response.json()
    assert metadata["issuer"] == f"{PUBLIC_URL}/"
    assert metadata["authorization_endpoint"] == f"{PUBLIC_URL}/authorize"
    assert metadata["token_endpoint"] == f"{PUBLIC_URL}/token"
    assert metadata["registration_endpoint"] == f"{PUBLIC_URL}/register"
    assert metadata["code_challenge_methods_supported"] == ["S256"]


@pytest.mark.parametrize(
    "redirect_uri",
    ["http://localhost:51234/callback", "http://127.0.0.1:51234/callback"],
)
async def test_registration_accepts_loopback_redirect(azure_auth, redirect_uri):
    async with http_client(azure_auth) as client:
        response = await client.post("/register", json=registration(redirect_uri))
    assert response.status_code == 201
    assert response.json()["redirect_uris"] == [redirect_uri]


@pytest.mark.parametrize(
    "redirect_uri",
    [
        "https://evil.example/callback",
        "http://localhost.evil.example:51234/callback",
        "http://localhost:51234@evil.example/callback",
        "https://localhost:51234/callback",
    ],
)
async def test_registration_rejects_foreign_redirect(azure_auth, redirect_uri):
    async with http_client(azure_auth) as client:
        response = await client.post("/register", json=registration(redirect_uri))
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_redirect_uri"
