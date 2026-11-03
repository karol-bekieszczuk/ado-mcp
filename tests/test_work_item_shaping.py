import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from ado_mcp.ado.models import UntrustedContent
from ado_mcp.ado.shaping import (
    HIDDEN_MARKER,
    INVISIBLE_MARKER,
    shape_work_item,
)


def load_fixture(name: str) -> dict:
    return json.loads(
        (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")
    )


def make_raw(**fields) -> dict:
    return {
        "id": 7,
        "fields": {
            "System.Title": "Title",
            "System.WorkItemType": "Task",
            "System.State": "To Do",
            "System.AreaPath": "Area",
            "System.IterationPath": "Iteration",
            **fields,
        },
    }


def test_full_work_item():
    item = shape_work_item(load_fixture("work_item_1.json"))

    assert item.id == 1
    assert item.type == "Epic"
    assert item.state == "To Do"
    assert item.area_path == "myTicketProject"
    assert item.iteration_path == "myTicketProject\\Sprint 1"
    assert item.untrusted.title == "FastAPI-Based API Platform Implementation"
    assert item.untrusted.description.startswith("**Goal**")
    assert item.untrusted.tags == ["DoD required", "UAT_first"]
    assert item.untrusted.assigned_to == "Karol Osiacki"


def test_empty_description_and_no_tags():
    item = shape_work_item(load_fixture("work_item_2.json"))

    assert item.untrusted.description is None
    assert item.untrusted.tags == []


def test_missing_optional_fields():
    item = shape_work_item(load_fixture("work_item_4.json"))

    assert item.untrusted.title == "wybrakowany epic"
    assert item.untrusted.description is None
    assert item.untrusted.tags == []
    assert item.untrusted.assigned_to is None


def test_user_authored_text_is_only_under_untrusted():
    dumped = shape_work_item(load_fixture("work_item_1.json")).model_dump()

    assert set(dumped) == {
        "id",
        "type",
        "state",
        "area_path",
        "iteration_path",
        "untrusted",
    }
    assert set(dumped["untrusted"]) == {
        "title",
        "description",
        "tags",
        "assigned_to",
    }


def test_output_has_no_email_or_raw_identity():
    dumped = shape_work_item(load_fixture("work_item_1.json")).model_dump_json()

    assert "@" not in dumped
    assert "uniqueName" not in dumped


def test_markdown_description_is_not_converted():
    raw = make_raw(**{"System.Description": "**x** get_work_item List<T> <!-- y -->"})
    raw["multilineFieldsFormat"] = {"System.Description": "markdown"}

    item = shape_work_item(raw)

    assert item.untrusted.description == f"**x** get_work_item List<T> {HIDDEN_MARKER}"


def test_description_without_format_is_treated_as_html():
    raw = make_raw(**{"System.Description": "<p>Text</p>"})

    assert shape_work_item(raw).untrusted.description == "Text"


def test_tags_ignore_empty_parts_and_spaces():
    item = shape_work_item(make_raw(**{"System.Tags": " a b ;; c; "}))

    assert item.untrusted.tags == ["a b", "c"]


def test_invisible_characters_are_neutralized_in_every_text_field():
    item = shape_work_item(
        make_raw(
            **{
                "System.Title": f"ti{chr(0x200B)}tle",
                "System.Tags": f"ta{chr(0x200B)}g",
                "System.AssignedTo": {"displayName": f"na{chr(0x200B)}me"},
            }
        )
    )

    assert item.untrusted.title == f"ti{INVISIBLE_MARKER}tle"
    assert item.untrusted.tags == [f"ta{INVISIBLE_MARKER}g"]
    assert item.untrusted.assigned_to == f"na{INVISIBLE_MARKER}me"


def test_missing_title_raises_validation_error():
    raw = make_raw(**{"System.Description": "<p>SECRET</p>"})
    del raw["fields"]["System.Title"]

    with pytest.raises(ValidationError) as exc_info:
        shape_work_item(raw)

    with pytest.raises(ValidationError) as exc_info:
        shape_work_item(raw)

    assert "title" in str(exc_info.value)
    assert "SECRET" not in str(exc_info.value)


def test_validation_error_message_hides_input():
    with pytest.raises(ValidationError) as exc_info:
        UntrustedContent.model_validate({"description": "SECRET"})

    assert "SECRET" not in str(exc_info.value)
