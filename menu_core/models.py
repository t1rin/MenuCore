from typing import Callable, Any
from pydantic import BaseModel, ConfigDict, Field

from aiogram.client.default import Default


class MenuButton(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str
    child_id: str | None = None
    func: Callable[..., Any] | None = None
    link: str | None = None


class MenuMessage(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    title: str | None = None
    rich_markdown: str | None = None
    parse_mode: str | Default | None = Default("parse_mode")
    buttons: list[list[MenuButton]] = Field(default_factory=list)
    attach: dict[str, list[tuple[str, str]]] | None = None  # {type: [(caption, url), ...], ...}
    need_args: list[str] = Field(default_factory=list)


MenuRegistry = dict[str, MenuMessage]


class ControlItem(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    command: str
    title: str
    menu_id: str
    context: dict[str, Any] = Field(default_factory=dict)


ControlRegistry = dict[str, ControlItem]

