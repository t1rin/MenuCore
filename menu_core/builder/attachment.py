import logging
from typing import Any
from pathlib import Path

from aiogram.client.default import Default
from aiogram.types import (InputMediaDocument, InputMediaPhoto,
                           InputMediaVideo, InputMediaAudio,
                           FSInputFile, URLInputFile)

from ..errors import InvalidTypeAttach
from ..utils import is_url


__logger = logging.getLogger(__name__)

TYPES_ATTACH: dict[str, type] = {
    "document": InputMediaDocument,
    "photo": InputMediaPhoto,
    "video": InputMediaVideo,
    "audio": InputMediaAudio,
}


def get_input_file(path: str) -> FSInputFile | URLInputFile:
    if is_url(path):
        return URLInputFile(path)
    file = FSInputFile(path)
    if not Path(path).is_file():
        raise InvalidTypeAttach(
            f"Media file not found: {path!r} "
            f"(resolved: {Path(path).resolve()}, cwd: {Path.cwd()})"
        )
    return file


async def cache_media_file(core, path: str, media_type: str,
                           caption: str = "") -> str | None:
    """
    Отправляет файл в указанный чат и возвращает его file_id.
    media_type: 'photo', 'video', 'document', 'audio'
    """
    media = get_input_file(path)
    chat_id = core.source_chat_id
    
    if chat_id is None:
        return None

    if media_type == "photo":
        sent_message = await core.bot.send_photo(chat_id=chat_id, photo=media, caption=caption)
        file_id = sent_message.photo[-1].file_id
    elif media_type == "video":
        sent_message = await core.bot.send_video(chat_id=chat_id, video=media, caption=caption)
        file_id = sent_message.video.file_id
    elif media_type == "document":
        sent_message = await core.bot.send_document(chat_id=chat_id, document=media, 
                                                    caption=caption)
        file_id = sent_message.document.file_id
    elif media_type == "audio":
        sent_message = await core.bot.send_audio(chat_id=chat_id, audio=media, caption=caption)
        file_id = sent_message.audio.file_id
    else:
        raise ValueError(f"Неподдерживаемый тип медиа: {media_type}")

    __logger.info("Cached media file %s in chat %s", path, chat_id)
    
    return file_id


def is_valid_types_attach(types_attach: list[str]) -> bool:
    _type: Any = None
    for type_attach in types_attach:
        if type_attach not in ["document", "photo", "video", "audio"]:
            return False
        if _type is None:
            _type = type_attach
            continue
        if _type == type_attach:
            continue
        permissions = [("photo", "video"), ("video", "photo")]
        if (_type, type_attach) not in permissions:
            return False
    return True


def validate_types_attach(core, attach: dict[str, list[tuple[str, str]]]) -> None:
    if not is_valid_types_attach(list(attach.keys())):
        raise InvalidTypeAttach("Attachment type is not valid")

    for _type, media_items in attach.items():
        if _type not in TYPES_ATTACH:
            raise InvalidTypeAttach(f"Unsupported attachment type: {_type}")
        for caption, path in media_items:
            if not isinstance(path, str):
                raise InvalidTypeAttach(f"path must be a string, got {type(path).__name__}")


async def get_media_data(core, attach: dict[str, list[tuple[str, str]]],
                         parse_mode: Any = Default) -> list[Any]:
    validate_types_attach(core, attach)

    media_data: list[Any] = []
    for _type, media_items in attach.items():
        for caption, path in media_items:
            file_id = core.attachment_cache.get(path)
            if file_id is None:
                cache_id = await cache_media_file(core, path, _type, caption)
                if cache_id is not None:
                    core.attachment_cache[path] = cache_id
                    file_id = cache_id
                else:
                    file_id = get_input_file(path)
            media_data.append(TYPES_ATTACH[_type](
                media=file_id, caption=caption, parse_mode=parse_mode))
    return media_data
