import logging
import inspect
from typing import Any

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from .builder import build
from .errors import MenuCoreError
from .utils import is_valid_args


__logger = logging.getLogger(__name__)


async def callback_handler(core, callback: CallbackQuery, **handler_data: Any) -> None:
    callback_data = core.menu_cb.unpack(callback.data or "")
    context_id = callback_data.get("context_id") if callback_data else None
    context_data = core.context_cache.get(context_id) if isinstance(context_id, str) else None
    if context_data is None:
        __logger.debug("Unknown or expired callback token: %r", callback.data)
        try:
            await callback.answer()
        except TelegramBadRequest:
            pass
        return

    menu_id = context_data.pop("__id", None)
    func = context_data.pop("__func", None)
    try:
        menu = core.registry.get(menu_id) if menu_id else None

        if menu and not is_valid_args(context_data, menu.need_args):
            raise MenuCoreError("Invalid arguments were passed to this menu.")

        _config_keys = ["title", "parse_mode", "buttons", "attach"]
        config: dict | None = {
            k: getattr(menu, k)
            for k in _config_keys
        } if menu else None

        if func is not None:
            result = func(context_data, config, handler_data)
            if inspect.isawaitable(result):
                await result

        if config is not None and set(_config_keys) != set(config.keys()):
            missing_or_extra = set(_config_keys) ^ set(config.keys())
            raise MenuCoreError(
                f"Menu config was corrupted by handler function. "
                f"Expected keys: {_config_keys}, got: {list(config.keys())}. "
                f"Mismatched keys: {list(missing_or_extra)}"
            )

        if config is not None:
            extra = {k: v for k, v in context_data.items() if k not in _config_keys}
            await build(core, callback, **config, **extra)
        else:
            await callback.answer()
    finally:
        context_data["__id"] = menu_id
        context_data["__func"] = func

        if __logger.isEnabledFor(logging.DEBUG):
            __logger.debug("current context: %r", core.context_cache)
            __logger.debug("current messages: %r", core.message_tokens)
