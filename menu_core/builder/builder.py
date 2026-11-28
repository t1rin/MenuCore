import logging
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message
from aiogram.types import InlineKeyboardMarkup
from aiogram.types import (InputMediaDocument, InputMediaPhoto,
                           InputMediaVideo, InputMediaAudio,
                           InputMedia)

from ..models import MenuButton
from .attachment import get_media_data
from .keyboard import get_keyboard_data


__SEND_METHOD_BY_CLASS: dict[type, str] = {
    InputMediaDocument: "answer_document",
    InputMediaPhoto: "answer_photo",
    InputMediaVideo: "answer_video",
    InputMediaAudio: "answer_audio",
}

__logger = logging.getLogger(__name__)
context_cache: dict[str, dict[str, Any]] = {}
message_tokens: dict[tuple[int, tuple[int, ...]], set[str]] = {}


def __format(text: str, **data: Any) -> str:
    try:
        return text.format(**data)
    except KeyError:
        return text


async def __invalidate_message(bot: Bot, chat_id: int, message_id: int) -> None:
    key = None
    for (c_id, msg_ids) in message_tokens.keys():
        if c_id == chat_id and message_id in msg_ids:
            key = (c_id, msg_ids)
            break

    if not key:
        return

    old_tokens = message_tokens.pop(key, None)
    if old_tokens:
        for token in old_tokens:
            context_cache.pop(token, None)

    _, msg_ids = key
    for mid in msg_ids:
        if mid == message_id:
            continue
        try:
            await bot.delete_message(chat_id, mid)
        except TelegramBadRequest as e:
            __logger.debug(f"Could not delete message {mid}: {e}")


def __register_messages(chat_id: int,
                        message_ids: tuple[int, ...],
                        tokens: set[str]) -> None:
    if tokens:
        message_tokens[(chat_id, message_ids)] = tokens


async def __try_edit_message(own_message: Message, text: str, media: list[Any] | None,
                             keyboard: InlineKeyboardMarkup | None) -> bool:
    try:
        if not media:
            await own_message.edit_text(text, reply_markup=keyboard)
            return True
        elif len(media) == 1:
            await own_message.edit_media(media=media[0], reply_markup=keyboard)
            return True
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return True
        else:
            __logger.debug(f"Could not edit message: {e}")
    return False


async def __send_new_message(target: Message, own_message: Message | None,
                             text: str, media: list[Any] | None,
                             keyboard: InlineKeyboardMarkup | None,
                             ) -> list[Message] | None:
    if own_message is not None:
        await target.delete()

    messages: list[Message] = []
    if media and len(media) > 1:
        messages.extend(await target.answer_media_group(media=media))
        if keyboard is not None:
            messages.append(await target.answer(text, reply_markup=keyboard))
    elif media:
        method = getattr(target, __SEND_METHOD_BY_CLASS[type(media[0])])
        messages.append(await method(
            media[0].media, caption=media[0].caption, reply_markup=keyboard))
    else:
        messages.append(await target.answer(text, reply_markup=keyboard))
    return messages if messages else None


async def build(event: CallbackQuery | Message,
                *, title: str | None = None,
                buttons: list[list[MenuButton]] | None = None, 
                attach: dict[str, list[tuple[str, str]]] | None = None,
                **data: Any) -> None:
    """Показывает сообщение с переданными параметрами:
    :code:`title` - текст сообщения
    :code:`buttons` - матрица объектов MenuButton
    :code:`attach` - прикрепления (фото, видео, документы и тд)
    :code:`**data` - параметры форматирования title;
    контекст для обработки нажатия"""
    
    message = event.message if isinstance(event, CallbackQuery) else event

    text = __format(title, **data) if title else ". . ."
    media = get_media_data(attach) if attach else None
    keyboard, new_tokens = (get_keyboard_data(buttons, context_cache, **data)
                            if buttons is not None else (None, set()))
        
    bot: Bot | None = None
    own_message: Message | None = None
    if isinstance(message, Message):
        bot = message.bot
        if (
            bot is not None and
            message.from_user is not None
            and message.from_user.id == bot.id
        ):
            own_message = message
        else:
            bot = None

    if own_message is not None and bot is not None:
        await __invalidate_message(bot, own_message.chat.id,
                                   own_message.message_id)

    edited = False
    if own_message is not None:
        edited = await __try_edit_message(own_message, text, media, keyboard)

    final_messages: list[Message] | None = None
    if edited and own_message is not None:
        final_messages = [own_message]

    if not edited:
        target = own_message if own_message is not None else (
            event if isinstance(event, Message) else None)
        if target is not None:
            final_messages = await __send_new_message(
                target, own_message, text, media, keyboard)

    if final_messages is not None and new_tokens:
        message_ids = tuple(msg.message_id for msg in final_messages)
        __register_messages(final_messages[0].chat.id, message_ids, new_tokens)

    if isinstance(event, CallbackQuery):
        await event.answer()
