from pydantic import BaseModel, Field
from typing import Annotated, Any, Literal


class PromptRequest(BaseModel):
    table: Annotated[str | None, Field(min_length=1, max_length=63)] = None
    prompt: Annotated[str, Field(description="Natural language query from the user", min_length=1)]


class ChatTitle(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=100)]


class TablePreview(BaseModel):
    table: Annotated[str, Field(min_length=1, max_length=63)]
    offset: Annotated[int, Field(ge=0, le=10000000)] = 0
    sort: Annotated[str | None, Field(max_length=63)] = None
    descending: bool = False
    search: Annotated[str, Field(max_length=120)] = ""


class DataSummaryRequest(BaseModel):
    type: Literal["table", "graph"]
    starter: Annotated[str, Field(max_length=300)] = ""
    data: dict[str, Any]


class ConfirmOperationRequest(BaseModel):
    token: Annotated[str, Field(min_length=32, max_length=128)]
    code: Annotated[str | None, Field(pattern=r"^\d{6}$")] = None


class OperationCodeRequest(BaseModel):
    token: Annotated[str, Field(min_length=32, max_length=128)]


class ProcedureDraftRequest(BaseModel):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{2,62}$")]
    description: Annotated[str, Field(min_length=5, max_length=500)]
    request: Annotated[str, Field(min_length=5, max_length=2000)]


# ── The three output shapes ──────────────────────────────────────────────────

class TextResponse(BaseModel):
    type: Literal["text"]
    response: str


class TablePayload(BaseModel):
    columns: list[str]
    rows: list[list[Any]]


class TableResponse(BaseModel):
    type: Literal["table"]
    response: TablePayload


class GraphPayload(BaseModel):
    x: list[Any]
    y: list[Any]
    x_label: str = ""
    y_label: str = ""


class GraphResponse(BaseModel):
    type: Literal["graph"]
    response: GraphPayload


# Union used as the route's response_model
PromptResponse = TextResponse | TableResponse | GraphResponse
