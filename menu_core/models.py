from typing import Callable, Any
from pydantic import BaseModel, ConfigDict, Field


class MenuButton(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str
    child_id: str | None = None
    func: Callable[..., Any] | None = None


class MenuMessage(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    title: str
    buttons: list[list[MenuButton]] = Field(default_factory=list)
    attach: dict[str, list[tuple[str, str]]] | None = None  # {type: [(caption, url), ...], ...}
    need_args: list[str] = Field(default_factory=list)


MenuRegistry = dict[str, MenuMessage]
