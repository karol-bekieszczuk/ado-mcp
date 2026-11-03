from pydantic import BaseModel, ConfigDict


class AdoModel(BaseModel):
    # Validation errors end up in logs, so they must not carry ticket content.
    model_config = ConfigDict(hide_input_in_errors=True)


class UntrustedContent(AdoModel):
    title: str
    description: str | None
    tags: list[str]
    assigned_to: str | None


class WorkItem(AdoModel):
    id: int
    type: str
    state: str
    area_path: str
    iteration_path: str
    untrusted: UntrustedContent
