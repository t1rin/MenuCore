from typing import Any
from secrets import token_urlsafe


def get_token(length: int) -> str:
    return token_urlsafe(length)[:length]


def format(text: str, **data: Any) -> str:
    """Подставляет данные в шаблон, не падая на кривой строке формата."""
    try:
        return text.format(**data)
    except (KeyError, IndexError, ValueError):
        return text


def is_valid_args(data: dict[str, Any], need_args: list[str]) -> bool:
    return set(need_args) <= set(data.keys())
