from typing import Any
from secrets import token_urlsafe
from urllib.parse import urlparse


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


def is_url(value: str) -> bool:
    """True, если строка похожа на абсолютный http(s)-URL."""
    if not isinstance(value, str) or not value:
        return False
    try:
        parts = urlparse(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)
