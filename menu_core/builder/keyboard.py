from typing import Any

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ..models import MenuButton
from ..callbacks import menu_cb
from ..utils import get_token


def get_keyboard_data(matrix_btns: list[list[MenuButton]],
                      context_cache: dict[str, dict[str, Any]],
                      **context: Any) -> tuple[InlineKeyboardMarkup, set]:
    new_tokens: set[str] = set()
    inline_keyboard: list[list[InlineKeyboardButton]] = []
    for line_btns in matrix_btns:
        line_keyboard: list[InlineKeyboardButton] = []
        for button in line_btns:
            __id = button.child_id
            __func = button.func
            context_id = get_token(length=8)
            context_cache[context_id] = {
                "__id": __id, "__func": __func, **context}
            new_tokens.add(context_id)
            data = menu_cb.pack(context_id=context_id)
            keyboard_button = InlineKeyboardButton(
                text=button.text, callback_data=data)
            line_keyboard.append(keyboard_button)
        inline_keyboard.append(line_keyboard)
    return InlineKeyboardMarkup(inline_keyboard=inline_keyboard), new_tokens
