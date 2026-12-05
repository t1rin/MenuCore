import logging
import inspect
from typing import Any

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from .builder import build
from .errors import MenuCoreError
from .utils import is_valid_args


__logger = logging.getLogger(__name__)

_CONFIG_KEYS = ("title", "rich_markdown", "parse_mode", "buttons", "attach")


def get_menu_config(core, context_data: dict, menu_id: str) -> dict:
    menu = core.menu_registry.get(menu_id) if menu_id else None

    if menu and not is_valid_args(context_data, menu.need_args):
        raise MenuCoreError("Invalid arguments were passed to this menu. "
                            f"Needed: {menu.need_args}")

    return {
        k: getattr(menu, k)
        for k in _CONFIG_KEYS
    }


async def callback_handler(core, callback: CallbackQuery, **handler_data: Any) -> None:
    context_id = callback.data.split(":")[-1] if callback.data else None
    context_data = core.context_cache.get(context_id) if isinstance(context_id, str) else None
    if context_data is None:
        __logger.debug("Unknown or expired callback token: %r", callback.data)
        try:
            await callback.answer()
        except TelegramBadRequest:
            pass
        return

    func = context_data.pop("__func", None)
    menu_id = context_data.pop("__id", None)
    parent_id = context_data.pop("__parent_id", None)
    try:
        if menu_id is None:
            menu_id = parent_id
        config = get_menu_config(core, context_data, menu_id)

        result: str | bool | None = None
        if func is not None:
            try:
                result = func(context_data, config, handler_data)
            except Exception as e:
                raise MenuCoreError(
                    f"Ошибка в обработчике меню, переданной func: {e!r}",
                    user_message="Не удалось выполнить действие",
                ) from e
            if inspect.isawaitable(result):
                await result

        if set(_CONFIG_KEYS) != set(config.keys()):
            missing_or_extra = set(_CONFIG_KEYS) ^ set(config.keys())
            raise MenuCoreError(
                f"Menu config was corrupted by handler function. "
                f"Expected keys: {_CONFIG_KEYS}, got: {list(config.keys())}. "
                f"Mismatched keys: {list(missing_or_extra)}",
                user_message="Не удалось сформировать меню"
            )

        rebuild = True
        match result:
            case str():
                if result in core.registry:
                    menu_id = result
                    config = get_menu_config(core, context_data, menu_id)
            case bool():
                rebuild = result
            case _:
                rebuild = (menu_id is not None)
        if rebuild:
            extra = {k: v for k, v in context_data.items() if k not in _CONFIG_KEYS}
            await build(core, callback, menu_id=menu_id, **config, **extra)
    finally:
        context_data["__id"] = menu_id
        context_data["__func"] = func

        if __logger.isEnabledFor(logging.DEBUG):
            __logger.debug("current context: %r", core.context_cache)
            __logger.debug("current messages: %r", core.message_tokens)
