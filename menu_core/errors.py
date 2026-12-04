"""Единая точка обработки ошибок aiogram.

Пользователь сразу видит, что пошло не так:

* ошибка в callback-кнопке -> всплывающее окно (alert);
* ошибка при обработке сообщения -> ответ в этот же чат.

Пользователю показывается только понятный текст, полный traceback всегда
уходит в лог.
"""

from __future__ import annotations

import html
import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, ErrorEvent, Message

logger = logging.getLogger(__name__)

DEFAULT_ERROR_TEXT = "Что-то пошло не так. Попробуйте ещё раз."

ALERT_LIMIT = 190
MESSAGE_LIMIT = 4000


class MenuCoreError(Exception):
    """Ошибка, текст которой можно показать пользователю.

    Пользователь видит ``str(exc)``. Если текст технический, задайте
    ``user_message`` — тогда покажется он::

        raise MenuCoreError(f"cache: {error}", user_message="Не удалось кэшировать")
    """

    user_message: str | None = None

    def __init__(self, message: str = "", *, user_message: str | None = None) -> None:
        super().__init__(message)
        if user_message is not None:
            self.user_message = user_message


class InvalidTypeAttach(MenuCoreError):
    """Файл неподдерживаемого типа.

    Текст исключения попадает пользователю, поэтому пишите его для человека::

        raise InvalidTypeAttach(f"{file.name}: принимаются mp3 и ogg")
    """


class RegisterError(MenuCoreError):
    """Не удалось зарегистрировать элемент меню."""


def _user_text(exc: BaseException) -> str:
    """Короткий текст для пользователя."""
    if isinstance(exc, MenuCoreError):
        return exc.user_message or str(exc) or DEFAULT_ERROR_TEXT
    return DEFAULT_ERROR_TEXT


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


async def _send_reply(message: Message, exc: BaseException) -> None:
    text = _clip(f"<b>{html.escape(_user_text(exc))}</b>", MESSAGE_LIMIT)
    try:
        await message.answer(text, parse_mode="HTML")
    except TelegramAPIError as error:
        logger.error("Не удалось отправить сообщение об ошибке: %s", error)


async def _answer_callback(query: CallbackQuery, exc: BaseException) -> None:
    try:
        await query.answer(_clip(_user_text(exc), ALERT_LIMIT), show_alert=True)
        return
    except TelegramAPIError as error:
        logger.warning("Не удалось показать alert с ошибкой: %s", error)

    if isinstance(query.message, Message):
        await _send_reply(query.message, exc)


async def handle_errors(event: ErrorEvent) -> None:
    """Обработчик, который вешается на ``router.error()``."""
    exc = event.exception
    update = event.update

    logger.error(
        "Ошибка при обработке апдейта %s",
        type(update).__name__,
        exc_info=exc,
    )

    if update.callback_query is not None:
        await _answer_callback(update.callback_query, exc)
    elif update.message is not None:
        await _send_reply(update.message, exc)
    elif update.edited_message is not None:
        await _send_reply(update.edited_message, exc)
