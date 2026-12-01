from typing import Any

from aiogram.client.default import Default
from aiogram.types import InputRichMessage, InputRichMessageMedia

from .attachment import cache_media_file, validate_types_attach, TYPES_ATTACH
from ..errors import InvalidTypeAttach
from ..utils import get_token


URL_TO_FILE_ID: str = "tg://{type}?id={id}"


async def get_rich_media_file_ids(core,
                                  attach: dict[str, list[tuple[str, str]]],
                                  ) -> dict[str, tuple[str, str]]:
    """
    Кэширует медиафайлы и возвращает словарь с путями и их идентификаторами.
    """
    validate_types_attach(core, attach)

    file_ids: dict[str, tuple[str, str]] = {}
    for _type, media_items in attach.items():
        for caption, path in media_items:
            file_id = core.attachment_cache.get(path)
            if file_id is None:
                cache_id = await cache_media_file(core, path, _type, caption)
                if cache_id is None:
                    raise InvalidTypeAttach(
                        f"Failed to cache media file: {path}\n"
                        "RichMarkdown cannot be processed without caching the file.\n"
                        "Please ensure that the source_chat_id is set and "
                        "the bot has permission to send messages in that chat."
                    )
                core.attachment_cache[path] = cache_id
                file_id = cache_id
            file_ids[path] = (_type, file_id)
    return file_ids


async def get_rich_message(core, markdown: str, parse_mode: str | Default | None,
                           attach: dict[str, list[tuple[str, str]]] | None,
                           ) -> InputRichMessage:
    """
    Преобразует markdown в InputRichMessage, 
    кэшируя медиафайлы и заменяя пути на tg:// ссылки.
    """

    if not attach:
        return InputRichMessage(markdown=markdown)

    file_ids = await get_rich_media_file_ids(core, attach)

    rich_media: list[InputRichMessageMedia] = []
    for path, (_type, file_id) in file_ids.items():
        token = get_token(8)
        media = TYPES_ATTACH[_type](media=file_id)
        url = URL_TO_FILE_ID.format(type=_type, id=token)
        markdown = markdown.replace(path, url)
        rich_media.append(InputRichMessageMedia(
            id=token, media=media))
    return InputRichMessage(markdown=markdown, media=rich_media)
