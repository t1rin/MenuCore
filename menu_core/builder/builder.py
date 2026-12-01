import logging
from typing import Any

from aiogram.client.default import Default
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InaccessibleMessage, Message
from aiogram.types import InlineKeyboardMarkup, CallbackQuery
from aiogram.types import (InputMediaDocument, InputMediaPhoto,
                           InputMediaVideo, InputMediaAudio)

from ..errors import InvalidTypeAttach, MenuCoreError
from ..utils import format
from ..models import MenuButton
from .attachment import get_media_data
from .rich_message import get_rich_message
from .keyboard import get_keyboard_data


__SEND_METHOD_BY_CLASS: dict[type, str] = {
    InputMediaDocument: "answer_document",
    InputMediaPhoto: "answer_photo",
    InputMediaVideo: "answer_video",
    InputMediaAudio: "answer_audio",
}

__MEDIA_GROUP_LIMIT = 10

__logger = logging.getLogger(__name__)


async def __invalidate_message(core, chat_id: int, message_id: int) -> None:
    key = None
    for (c_id, msg_ids) in core.message_tokens.keys():
        if c_id == chat_id and message_id in msg_ids:
            key = (c_id, msg_ids)
            break

    if not key:
        return

    old_tokens = core.message_tokens.pop(key, None)
    if old_tokens:
        for token in old_tokens:
            core.context_cache.pop(token, None)

    _, msg_ids = key
    for mid in msg_ids:
        if mid == message_id:
            continue
        try:
            await core.bot.delete_message(chat_id, mid)
        except TelegramBadRequest as e:
            __logger.debug("Could not delete message %s: %s", mid, e)


async def __try_edit_message(own_message: Message, text: str, parse_mode: str | Default | None, 
                             media: list[Any] | None, keyboard: InlineKeyboardMarkup | None,
                             ) -> bool:
    try:
        if not media:
            await own_message.edit_text(text, parse_mode=parse_mode, reply_markup=keyboard)
            return True
        elif len(media) == 1:
            media[0] = media[0].model_copy(update={"caption": text})
            await own_message.edit_media(media=media[0], reply_markup=keyboard)
            return True
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return True
        else:
            __logger.debug("Could not edit message: %s", e)
    return False


async def __send_media(target: Message, media: Any, parse_mode: Any,
                       keyboard: InlineKeyboardMarkup | None) -> Message:
    method_name = __SEND_METHOD_BY_CLASS.get(type(media))
    if method_name is None:
        raise InvalidTypeAttach(f"Unsupported attach type: {type(media)!r}")
    method = getattr(target, method_name)
    return await method(media.media, caption=media.caption,
                        parse_mode=parse_mode, reply_markup=keyboard)


async def __send_new_message(target: Message, own_message: Message | None,
                             text: str, parse_mode: str | Default | None,
                             media: list[Any] | None,
                             keyboard: InlineKeyboardMarkup | None,
                             ) -> list[Message] | None:
    messages: list[Message] = []
    if media and len(media) > 1:
        for start in range(0, len(media), __MEDIA_GROUP_LIMIT):
            chunk = media[start:start + __MEDIA_GROUP_LIMIT]
            if len(chunk) == 1:
                messages.append(await __send_media(target, chunk[0], parse_mode, None))
            else:
                messages.extend(await target.answer_media_group(media=chunk))
        if keyboard is not None:
            messages.append(await target.answer(text, parse_mode=parse_mode, reply_markup=keyboard))
    elif media:
        media[0] = media[0].model_copy(update={"caption": text})
        messages.append(await __send_media(target, media[0], parse_mode, keyboard))
    else:
        messages.append(await target.answer(text, parse_mode=parse_mode, reply_markup=keyboard))

    if own_message is not None:
        try:
            await own_message.delete()
        except TelegramBadRequest as e:
            __logger.debug("Could not delete message %s: %s", own_message.message_id, e)

    return messages if messages else None


async def __send_rich_message(core, event: CallbackQuery | Message,
                              message: Message | InaccessibleMessage | None,
                              text: str, attach: dict[str, list[tuple[str, str]]] | None,
                              keyboard: InlineKeyboardMarkup | None) -> list[Message] | None:
    if message is None:
        raise MenuCoreError("Rich messages require a Message or CallbackQuery context.")

    rich_message = await get_rich_message(core, text, parse_mode, attach)

    messages = [
        await core.bot.send_rich_message(
            chat_id=message.chat.id,
            rich_message=rich_message,
            reply_markup=keyboard,
        )
    ]

    if isinstance(event, CallbackQuery) and isinstance(event.message, Message):
        try:
            await event.message.delete()
        except TelegramBadRequest as e:
            __logger.debug("Could not delete message %s: %s", message.message_id, e)

    return messages


async def build(core, event: CallbackQuery | Message,
                *,
                menu_id: str,
                title: str | None = None,
                rich_markdown: str | None = None,
                parse_mode: str | Default | None = Default("parse_mode"),
                buttons: list[list[MenuButton]] | None = None, 
                attach: dict[str, list[tuple[str, str]]] | None = None,
                **data: Any) -> None:
    """Составляет сообщение с переданными параметрами"""

    message = event.message if isinstance(event, CallbackQuery) else event

    text = (format(rich_markdown, **data) if rich_markdown
            else format(title, **data) if title else ". . .")
    media = await get_media_data(core, attach, parse_mode) if attach else None
    keyboard, new_tokens = (get_keyboard_data(core, menu_id, buttons, 
                                              core.context_cache, **data)
                            if buttons is not None else (None, set()))

    final_messages: list[Message] | None = None
    if rich_markdown is None:
        own_message: Message | None = None
        if isinstance(message, Message):
            if (
                message.from_user is not None
                and message.from_user.id == core.bot.id
            ):
                own_message = message

        if own_message is not None:
            await __invalidate_message(core, own_message.chat.id,
                                    own_message.message_id)

        edited = False
        if own_message is not None:
            edited = await __try_edit_message(own_message, text, parse_mode, media, keyboard)

        if edited and own_message is not None:
            final_messages = [own_message]

        if not edited:
            target = own_message if own_message is not None else (
                event if isinstance(event, Message) else None)
            if target is not None:
                final_messages = await __send_new_message(
                    target, own_message, text, parse_mode, media, keyboard)
    else:
        final_messages = await __send_rich_message(core, event, 
            message, text, attach, keyboard)

    if final_messages is not None and new_tokens:
        message_ids = tuple(msg.message_id for msg in final_messages)
        chat_id = final_messages[0].chat.id
        core.message_tokens[(chat_id, message_ids)] = new_tokens
        core.prune_context()

    if isinstance(event, CallbackQuery):
        try:
            await event.answer()
        except TelegramBadRequest:
            pass
