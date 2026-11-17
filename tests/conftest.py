import pytest

from ado_mcp.config import AuthSettings, Settings


@pytest.fixture(autouse=True)
def ado_env(monkeypatch):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setitem(AuthSettings.model_config, "env_file", None)
    monkeypatch.setenv("ADO_ORG", "myorg")
    monkeypatch.setenv("ADO_PROJECT", "myproject")
    monkeypatch.setenv("ADO_PAT", "mypat")
    for name in ("ENTRA_TENANT_ID", "ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def entra_env(monkeypatch):
    monkeypatch.setenv("ENTRA_TENANT_ID", "11111111-1111-1111-1111-111111111111")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "22222222-2222-2222-2222-222222222222")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "test-secret")
