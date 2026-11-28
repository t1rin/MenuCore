import logging
import inspect
from typing import Any, Callable

from aiogram import Router, Bot, F
from aiogram.types import Message, CallbackQuery
from pydantic import ValidationError

from .builder import build
from .models import MenuRegistry, MenuMessage, MenuButton
from .errors import RegisterError, MenuCoreError
from .utils import get_token, is_valid_args


__logger = logging.getLogger(__name__)


async def callback_handler(core, callback: CallbackQuery, **handler_data: Any) -> None:
    callback_data = core.menu_cb.unpack(callback.data or "")
    context_id = callback_data.get("context_id") if callback_data else None
    context_data = core.context_cache.get(context_id) if isinstance(context_id, str) else None
    if context_data is None:
        raise MenuCoreError("Failed to unpack callback data")
    
    menu_id = context_data.pop("__id", None)
    func = context_data.pop("__func", None)
    
    menu = None
    if core.registry is not None:
        menu = core.registry.get(menu_id) if menu_id else None

    if menu and not is_valid_args(context_data, menu.need_args):
        raise MenuCoreError("Invalid arguments were passed to this menu.")

    _config_keys = ["title", "buttons", "attach"]
    config: dict | None = {
        k: getattr(menu, k)
        for k in _config_keys
    } if menu else None

    if func is not None:
        if inspect.iscoroutinefunction(func):
            await func(context_data, config, handler_data)
        else:
            func(context_data, config, handler_data)

    if config is not None and set(_config_keys) != set(config.keys()):
        missing_or_extra = set(_config_keys) ^ set(config.keys())
        raise MenuCoreError(
            f"Menu config was corrupted by handler function. "
            f"Expected keys: {_config_keys}, got: {list(config.keys())}. "
            f"Mismatched keys: {list(missing_or_extra)}"
        )

    if config is not None:
        await build(core, callback, **config, **context_data)
    else:
        await callback.answer()
            
    context_data["__id"] = menu_id
    context_data["__func"] = func

    if __logger.isEnabledFor(logging.DEBUG):
        __logger.debug("current context: %r", core.context_cache)
        __logger.debug("current messages: %r", core.message_tokens)
