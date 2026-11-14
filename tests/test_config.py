from uuid import UUID

import pytest
from pydantic import ValidationError

from ado_mcp import config


def test_settings_from_kwargs(monkeypatch):
    settings = config.Settings(
        _env_file=None, org="test_org", project="test_project", pat="test_pat"
    )

    assert settings.org == "test_org"
    assert settings.project == "test_project"
    assert settings.pat.get_secret_value() == "test_pat"


def test_pat_does_not_expose_pat():
    settings = config.Settings(
        _env_file=None, org="test_org", project="test_project", pat="secret123"
    )
    assert "secret123" not in str(settings)
    assert "secret123" not in repr(settings)
    assert "secret123" not in str(settings.model_dump_json())


def test_config_from_env_vars(monkeypatch):
    monkeypatch.setenv("ADO_ORG", "env_org")
    monkeypatch.setenv("ADO_PROJECT", "env_project")
    monkeypatch.setenv("ADO_PAT", "env_pat")

    settings = config.Settings(_env_file=None)

    assert settings.org == "env_org"
    assert settings.project == "env_project"
    assert settings.pat.get_secret_value() == "env_pat"


def test_config_validation(monkeypatch):
    monkeypatch.setenv("ADO_ORG", "")
    monkeypatch.setenv("ADO_PROJECT", "")
    monkeypatch.setenv("ADO_PAT", "")

    with pytest.raises(ValidationError) as exc:
        config.Settings(_env_file=None)

    error = str(exc.value)
    assert "org" in error
    assert "project" in error
    assert "pat" in error
    assert "String should have at least 1 character" in error


def test_required_config_fields(monkeypatch):
    for name in ("ADO_ORG", "ADO_PROJECT", "ADO_PAT"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError, match="org"):
        config.Settings(_env_file=None, project="p", pat="test_pat")

    with pytest.raises(ValidationError, match="project"):
        config.Settings(_env_file=None, org="o", pat="test_pat")

    with pytest.raises(ValidationError, match="pat"):
        config.Settings(_env_file=None, org="o", project="p")


def test_validation_error_does_not_leak_pat(monkeypatch):
    monkeypatch.setenv("ADO_ORG", "")
    monkeypatch.setenv("ADO_PROJECT", "test_project")
    monkeypatch.setenv("ADO_PAT", "pat-value-that-must-not-leak")

    with pytest.raises(ValidationError) as exc_info:
        config.Settings(_env_file=None)

    error = str(exc_info.value)
    assert "input_value" not in error
    assert "pat-value-that-must-not-leak" not in error


TENANT_ID = "11111111-1111-1111-1111-111111111111"
CLIENT_ID = "22222222-2222-2222-2222-222222222222"
ENTRA_SECRET = "entra-secret-that-must-not-leak"


@pytest.fixture
def entra_env(monkeypatch):
    monkeypatch.setenv("ENTRA_TENANT_ID", TENANT_ID)
    monkeypatch.setenv("ENTRA_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", ENTRA_SECRET)
    monkeypatch.delenv("ENTRA_BASE_URL", raising=False)


def test_auth_settings_from_env(entra_env):
    settings = config.AuthSettings(_env_file=None)

    assert settings.tenant_id == UUID(TENANT_ID)
    assert str(settings.client_id) == CLIENT_ID
    assert settings.client_secret.get_secret_value() == ENTRA_SECRET
    assert settings.base_url == "http://localhost:8000"


def test_auth_settings_do_not_expose_secret(entra_env):
    settings = config.AuthSettings(_env_file=None)

    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert ENTRA_SECRET not in text


def test_auth_settings_reject_non_uuid_client_id(entra_env, monkeypatch):
    monkeypatch.setenv("ENTRA_CLIENT_ID", "not-a-guid")

    with pytest.raises(ValidationError, match="client_id"):
        config.AuthSettings(_env_file=None)


@pytest.mark.parametrize(
    "base_url",
    ["http://localhost:8000/", "http://localhost:8000/mcp", "localhost:8000"],
    ids=["trailing_slash", "path", "no_scheme"],
)
def test_auth_settings_reject_base_url_that_is_not_an_origin(
    entra_env, monkeypatch, base_url
):
    monkeypatch.setenv("ENTRA_BASE_URL", base_url)

    with pytest.raises(ValidationError, match="base_url"):
        config.AuthSettings(_env_file=None)


def test_auth_settings_missing_field_does_not_leak_secret(entra_env, monkeypatch):
    monkeypatch.delenv("ENTRA_TENANT_ID")

    with pytest.raises(ValidationError) as exc_info:
        config.AuthSettings(_env_file=None)

    error = str(exc_info.value)
    assert "tenant_id" in error
    assert "input_value" not in error
    assert ENTRA_SECRET not in error


def test_settings_missing_field_does_not_leak_pat(monkeypatch):
    monkeypatch.delenv("ADO_ORG")
    monkeypatch.setenv("ADO_PAT", "pat-value-that-must-not-leak")

    with pytest.raises(ValidationError) as exc_info:
        config.Settings(_env_file=None)

    error = str(exc_info.value)
    assert "input_value" not in error
    assert "pat-value-that-must-not-leak" not in error
