import json
from pathlib import Path

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from ado_mcp.server import create_server

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def server_answering(response: httpx2.Response, seen: list | None = None):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return response

    return create_server(transport=httpx2.MockTransport(handler))


async def test_returns_shaped_work_item():
    seen = []
    response = httpx2.Response(200, json=load_fixture("work_item_1.json"))

    async with Client(server_answering(response, seen)) as client:
        result = await client.call_tool("get_work_item", {"id": 1})

    data = result.structured_content
    assert seen[0].url.path == "/myorg/myproject/_apis/wit/workitems/1"
    assert data["id"] == 1
    assert data["type"] == "Epic"
    assert data["state"] == "To Do"
    assert data["untrusted"]["title"] == "FastAPI-Based API Platform Implementation"
    assert data["untrusted"]["tags"] == ["DoD required", "UAT_first"]
    assert data["untrusted"]["assigned_to"] == "Karol Osiacki"
    assert "**Goal**" in data["untrusted"]["description"]
    assert "<p" not in data["untrusted"]["description"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (404, "Work item 42 does not exist or you do not have access to it"),
        (403, "You do not have permission to read work item 42"),
        (401, "Azure DevOps did not accept the credentials"),
        (429, "Azure DevOps is throttling requests"),
        (503, "Azure DevOps is unavailable (HTTP 503)"),
    ],
    ids=["not_found", "forbidden", "unauthorized", "throttled", "unavailable"],
)
async def test_ado_errors_become_actionable_tool_errors(status, expected):
    response = httpx2.Response(status, text="RAW ADO BODY")

    async with Client(server_answering(response)) as client:
        with pytest.raises(ToolError) as exc_info:
            await client.call_tool("get_work_item", {"id": 42})

    assert expected in str(exc_info.value)
    assert "RAW ADO BODY" not in str(exc_info.value)


async def test_invalid_id_never_reaches_azure_devops():
    seen = []
    response = httpx2.Response(200, json={})

    async with Client(server_answering(response, seen)) as client:
        with pytest.raises(ToolError, match="greater than or equal to 1"):
            await client.call_tool("get_work_item", {"id": 0})

    assert seen == []


async def test_unexpected_response_shape_is_masked():
    body = {"id": 1, "fields": {"System.Description": "<p>SECRET BODY</p>"}}
    response = httpx2.Response(200, json=body)

    async with Client(server_answering(response)) as client:
        with pytest.raises(ToolError) as exc_info:
            await client.call_tool("get_work_item", {"id": 1})

    assert str(exc_info.value) == "Error calling tool 'get_work_item'"


async def test_tool_metadata():
    response = httpx2.Response(200, json={})

    async with Client(server_answering(response)) as client:
        tools = await client.list_tools()

    tool = next(t for t in tools if t.name == "get_work_item")
    assert tool.annotations.read_only_hint is True
    assert tool.input_schema["properties"]["id"]["minimum"] == 1
    assert "ctx" not in tool.input_schema["properties"]
    assert "untrusted" in tool.output_schema["properties"]
    assert "untrusted" in tool.description
