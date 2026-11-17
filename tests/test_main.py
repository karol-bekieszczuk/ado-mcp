from uuid import UUID

import pytest
from pydantic import ValidationError

from ado_mcp import server

FAKE_AUTH = object()


class FakeServer:
    def __init__(self):
        self.create_calls = []
        self.run_calls = []

    def run(self, **kwargs):
        self.run_calls.append(kwargs)


@pytest.fixture
def fake_server(monkeypatch):
    fake = FakeServer()

    def fake_create_server(**kwargs):
        fake.create_calls.append(kwargs)
        return fake

    monkeypatch.setattr(server, "create_server", fake_create_server)
    return fake


@pytest.fixture
def build_auth_calls(monkeypatch):
    calls = []

    def fake_build_auth(settings):
        calls.append(settings)
        return FAKE_AUTH

    monkeypatch.setattr(server, "build_auth", fake_build_auth)
    return calls


def test_main_stdio_runs_without_auth(monkeypatch, fake_server, build_auth_calls):
    monkeypatch.delenv("MCP_TRANSPORT", raising=False)
    server.main()
    assert build_auth_calls == []
    assert fake_server.create_calls == [{"auth": None}]
    assert fake_server.run_calls == [{}]


def test_main_http_binds_to_localhost_with_auth(
    monkeypatch, entra_env, fake_server, build_auth_calls
):
    monkeypatch.setenv("MCP_TRANSPORT", "http")
    server.main()
    assert len(build_auth_calls) == 1
    assert build_auth_calls[0].client_id == UUID("22222222-2222-2222-2222-222222222222")
    assert fake_server.create_calls == [{"auth": FAKE_AUTH}]
    assert fake_server.run_calls == [
        {
            "transport": "http",
            "host": "127.0.0.1",
            "port": 8000,
            "host_origin_protection": True,
        }
    ]


def test_main_http_without_entra_settings_fails_before_start(
    monkeypatch, fake_server, build_auth_calls
):
    monkeypatch.setenv("MCP_TRANSPORT", "http")
    with pytest.raises(ValidationError) as exc_info:
        server.main()
    assert "test-secret" not in str(exc_info.value)
    assert build_auth_calls == []
    assert fake_server.create_calls == []
    assert fake_server.run_calls == []


def test_main_rejects_unknown_transport(monkeypatch, fake_server, build_auth_calls):
    monkeypatch.setenv("MCP_TRANSPORT", "htp")
    with pytest.raises(SystemExit, match="Unknown MCP_TRANSPORT='htp'"):
        server.main()
    assert build_auth_calls == []
    assert fake_server.create_calls == []
