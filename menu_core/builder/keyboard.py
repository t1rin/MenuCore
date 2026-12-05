from typing import Any

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ..models import MenuButton
from ..utils import get_token


def get_context_id(core, context_cache: dict[str, dict[str, Any]], new_tokens: set) -> str:
    """Генерирует уникальный токен для контекста"""
    context_id: str | None = None
    while not context_id or context_id in context_cache or context_id in new_tokens:
        context_id = get_token(length=core.LENGTH_TOKEN)
    return context_id


def get_callback_data(core,
                      context_cache: dict[str, dict[str, Any]],
                      new_tokens: set, **context_data: Any,
                      ) -> str:
    context_id = get_context_id(core, context_cache, new_tokens)
    context_cache[context_id] = context_data
    new_tokens.add(context_id)
    return f"{core.CORE_CALLBACK_PREFIX}:{context_id}"


def get_keyboard_data(core, menu_id: str, matrix_btns: list[list[MenuButton]],
                      context_cache: dict[str, dict[str, Any]],
                      **context: Any) -> tuple[InlineKeyboardMarkup, set]:
    quantity_rows = len(matrix_btns)
    quantity_buttons = sum(map(len, matrix_btns))
    quantity_pages = ((quantity_rows + core.MAX_BUTTONS_PER_COLUMN - 1)
                      // core.MAX_BUTTONS_PER_COLUMN)
    current_page = context.get("__current_page", 0)

    new_tokens: set[str] = set()
    inline_keyboard: list[list[InlineKeyboardButton]] = []
    for line_btns in matrix_btns[current_page * core.MAX_BUTTONS_PER_COLUMN:
                                 (current_page + 1) * core.MAX_BUTTONS_PER_COLUMN]:
        line_keyboard: list[InlineKeyboardButton] = []
        for button in line_btns:
            if button.link:
                keyboard_button = InlineKeyboardButton(
                    text=button.text, url=button.link)
                line_keyboard.append(keyboard_button)
                continue
            callback_data = get_callback_data(
                core, context_cache, new_tokens,
                __id=button.child_id,
                __func=button.func,
                __parent_id=menu_id,
                **context
            )
            keyboard_button = InlineKeyboardButton(
                text=button.text, callback_data=callback_data)
            line_keyboard.append(keyboard_button)
        inline_keyboard.append(line_keyboard)

    if quantity_rows > core.MAX_BUTTONS_PER_COLUMN:
        callback_datas: dict[str, str | None] = {
            k: None for k in ["prev_page", "next_page", "current_page", "begin_page", "end_page"]}
        for action in callback_datas.keys():
            auxiliary = {
                "__action": action,
                "__current_page": current_page,
                "__quantity_pages": quantity_pages,
                "__quantity_buttons": quantity_buttons,
                "__quantity_rows": quantity_rows,
                "__parent_id": menu_id,
            }
            context.update(auxiliary)
            callback_datas[action] = get_callback_data(
                core, context_cache, new_tokens, **context)
        
        count_text = f"{current_page + 1}/{quantity_pages}"
        inline_keyboard.append([
            InlineKeyboardButton(text="«", callback_data=callback_datas["begin_page"]),
            InlineKeyboardButton(text="❮", callback_data=callback_datas["prev_page"]),
            InlineKeyboardButton(text=count_text, callback_data=callback_datas["current_page"]),
            InlineKeyboardButton(text="❯", callback_data=callback_datas["next_page"]),
            InlineKeyboardButton(text="»", callback_data=callback_datas["end_page"]),
        ])

    core.prune_context()
    return InlineKeyboardMarkup(inline_keyboard=inline_keyboard), new_tokens
