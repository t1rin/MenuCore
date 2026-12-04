from typing import Any

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ..models import MenuButton
from ..utils import get_token


def get_keyboard_data(core, menu_id: str, matrix_btns: list[list[MenuButton]],
                      context_cache: dict[str, dict[str, Any]],
                      **context: Any) -> tuple[InlineKeyboardMarkup, set]:
    new_tokens: set[str] = set()
    inline_keyboard: list[list[InlineKeyboardButton]] = []
    for line_btns in matrix_btns:
        line_keyboard: list[InlineKeyboardButton] = []
        for button in line_btns:
            if button.link:
                keyboard_button = InlineKeyboardButton(
                    text=button.text, url=button.link)
                line_keyboard.append(keyboard_button)
                continue
            context_id = get_token(length=8)
            while context_id in context_cache or context_id in new_tokens:
                context_id = get_token(length=8)
            context_cache[context_id] = {
                **context,
                "__id": button.child_id,
                "__func": button.func,
                "__parent_id": menu_id,
            }
            new_tokens.add(context_id)
            data = f"{core.CORE_CALLBACK_PREFIX}:{context_id}"
            keyboard_button = InlineKeyboardButton(
                text=button.text, callback_data=data)
            line_keyboard.append(keyboard_button)
        inline_keyboard.append(line_keyboard)
    core.prune_context()
    return InlineKeyboardMarkup(inline_keyboard=inline_keyboard), new_tokens
