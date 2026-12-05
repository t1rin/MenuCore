import logging
from typing import Any

from aiogram import Router, Bot, F
from aiogram.filters import ExceptionTypeFilter
from aiogram.types import Message, CallbackQuery
from pydantic import ValidationError

from .builder import build
from .builder.attachment import get_media_data, validate_types_attach
from .models import MenuRegistry, ControlRegistry, MenuMessage, ControlItem
from .control import activate_control, deactivate_control, command_handler
from .errors import RegisterError, MenuCoreError, InvalidTypeAttach, handle_errors
from .callback import callback_handler
from .utils import is_valid_args


logger = logging.getLogger(__name__)


class MenuCore:
    CORE_CALLBACK_PREFIX: str = "__mc"
    MAX_CONTEXT_ENTRIES: int = 2048
    MAX_BUTTONS_PER_COLUMN: int = 12
    MAX_BUTTONS_PER_ROW: int = 8
    PRELOAD_CONTEXT: bool = False
    LENGTH_TOKEN: int = 10

    def __init__(self, bot: Bot, 
                 source_chat_id: int | None = None,
                 cache_file_path: str | None = None) -> None:
        self.bot: Bot = bot
        self.router: Router = Router()

        self.menu_registry: MenuRegistry = {}
        self.control_registry: ControlRegistry | None = None
        self.message_tokens: dict[tuple[int, tuple[int, ...]], set[str]] = {}
        self.context_cache: dict[str, dict[str, Any]] = {}
        self.attachment_cache: dict[str, str] = {}

        self.source_chat_id: int | None = source_chat_id
        self.cache_file_path: str | None = cache_file_path

        self.__startup()


    async def register_menus(self,
                             source_menus: list[dict[str, Any]],
                             source_control: list[dict[str, Any]] | None = None,
                             ) -> None:
        """Подключает меню
        :code:`source_menus` - список для регистрации меню
        :code:`source_control` - список элементов выпадающего меню"""

        if self.menu_registry or self.control_registry:
            raise RegisterError("Cannot register menus: menu data is already initialized.")

        menu_registry: MenuRegistry = {}
        for i, source_menu in enumerate(source_menus):
            try:
                menu = MenuMessage.model_validate(source_menu)
            except ValidationError as e:
                raise RegisterError(f"source_menus[{i}]: invalid menu data\n{e}") from e

            if menu.id in menu_registry:
                raise RegisterError(f"Duplicate menu id: {repr(menu.id)}")

            menu_registry[menu.id] = menu

        for menu in menu_registry.values():
            for row in menu.buttons:
                if len(row) > self.MAX_BUTTONS_PER_ROW:
                    raise RegisterError(f"Menu {repr(menu.id)}: row has too many buttons "
                                        f"({len(row)} > {self.MAX_BUTTONS_PER_ROW})")
                for button in row:
                    if button.child_id is not None and button.child_id not in menu_registry:
                        raise RegisterError(f"Menu {repr(menu.id)}: button {repr(button.text)} "
                                            f"references unknown child_id {repr(button.child_id)}")
                    if button.link and (button.child_id is not None or button.func is not None):
                        raise RegisterError(f"Menu {repr(menu.id)}: button {repr(button.text)} "
                                            f"cannot have both link and child_id/func defined.")
            if menu.attach is not None:
                try:
                    if self.PRELOAD_CONTEXT:
                        await get_media_data(self, menu.attach)
                    else:
                        validate_types_attach(self, menu.attach)
                except InvalidTypeAttach as e:
                    raise RegisterError(f"Menu {repr(menu.id)}: {e}") from e

        self.menu_registry = menu_registry

        if source_control is None:
            await deactivate_control(self)
            return

        control_registry: ControlRegistry = {}
        for i, source_control_item in enumerate(source_control):
            try:
                item = ControlItem.model_validate(source_control_item)
            except ValidationError as e:
                raise RegisterError(f"source_control[{i}]: invalid control item data\n{e}") from e

            if item.command in control_registry:
                raise RegisterError(f"Duplicate control item command: {repr(item.command)}")

            target_menu = menu_registry.get(item.menu_id)
            if target_menu is None:
                raise RegisterError(f"Not found menu_id {repr(item.menu_id)} "
                                    f"for control item command {repr(item.command)}")

            if not is_valid_args(item.context, target_menu.need_args):
                raise RegisterError(f"Control item command {repr(item.command)} "
                                    f"has invalid args for menu {repr(item.menu_id)}")

            control_registry[item.command] = item

        self.control_registry = control_registry

        await activate_control(self)


    def prune_context(self) -> None:
        """Убирает самые старые токены, чтобы кэш контекста не рос бесконечно."""

        overflow = len(self.context_cache) - self.MAX_CONTEXT_ENTRIES
        if overflow > 0:
            for token in list(self.context_cache)[:overflow]:
                self.context_cache.pop(token, None)

        alive = self.context_cache.keys()
        for key, tokens in list(self.message_tokens.items()):
            if not tokens.intersection(alive):
                self.message_tokens.pop(key, None)


    async def start_menu(self, target: Bot | Message | CallbackQuery,
                         chat_id: int | None = None,
                         *, menu_id: str, **data: Any) -> None:
        """Показывает стартовое меню по переданным параметрам
        :code:`target` - для вызова через обработчик или напрямую через Bot
        :code:`chat_id` - id чата для отправки напрямую через Bot
        :code:`menu_id` - id начального меню
        :code:`**data` - контекст выполнения"""

        if not self.menu_registry:
            raise MenuCoreError(
                "Menu data is not initialized. "
                "Call 'register_menus()' before accessing menus.",
                user_message="Старт не удался"
            )
        menu_data = self.menu_registry.get(menu_id)
        if menu_data is None:
            raise MenuCoreError(
                f"Menu with ID {repr(menu_id)} was not found. "
                f"Available: {list(self.menu_registry.keys())}"
            )

        if not is_valid_args(data, menu_data.need_args):
            raise MenuCoreError("Invalid arguments were passed to this menu.")

        if isinstance(target, Bot):
            if chat_id is None:
                raise MenuCoreError("`chat_id` cannot be None when target is Bot.")
            event: Message | CallbackQuery = await target.send_message(
                chat_id=chat_id, text=". . .")
        elif isinstance(target, (Message, CallbackQuery)):
            event = target
        else:
            raise MenuCoreError("`target` must be a Bot, Message or CallbackQuery instance.")

        await build(
            self, event,
            menu_id=menu_id,
            title=menu_data.title,
            rich_markdown=menu_data.rich_markdown,
            parse_mode=menu_data.parse_mode,
            buttons=menu_data.buttons,
            attach=menu_data.attach,
            **data,
        )


    def __startup(self) -> None:
        self.__log_setup()

        logger.info(
            "MenuCore initialized. Bot ID: %s, Source Chat ID: %s",
            self.bot.id, self.source_chat_id
        )

        self.__load_cache()
        
        self.router.error()(handle_errors)
        if self.control_registry is not None:
            self.router.message(F.text.startswith("/"))(self.__command_handler)
        self.router.callback_query(F.data.startswith(
            f"{self.CORE_CALLBACK_PREFIX}:"))(self.__callback_handler)
        self.router.shutdown.register(self.__on_shutdown)

    
    def __log_setup(self) -> None:
        import pyfiglet
        print(pyfiglet.figlet_format("MenuCore", font="speed"))

        logging.getLogger("aiogram").setLevel(logging.WARNING)
        logging.basicConfig(
            level=logging.INFO,
            format="[%(levelname)s] - %(asctime)s - <%(name)s> - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )


    def __save_cache(self) -> None:
        if self.cache_file_path is None:
            return

        import json
        from datetime import datetime

        cache_data = {
            "version": 1.0,
            "bot_id": self.bot.id,
            "saved_at": datetime.utcnow().isoformat() + "Z",
            "attachments": self.attachment_cache,
        }

        with open(self.cache_file_path, "w", encoding="utf-8") as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=4)


    def __load_cache(self) -> None:
        if self.cache_file_path is None:
            return

        import json

        try:
            with open(self.cache_file_path, "r", encoding="utf-8") as f:
                cache_data = json.load(f)
                if cache_data.get("version") != 1 or cache_data.get("bot_id") != self.bot.id:
                    return
                self.attachment_cache = cache_data.get("attachments", {})
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, ValueError) as e:
            raise MenuCoreError(f"Failed to load cache from {self.cache_file_path}: {e}") from e


    async def __command_handler(self, message: Message) -> None:
        return await command_handler(self, message)


    async def __callback_handler(self, callback: CallbackQuery, 
                  **handler_data: Any) -> Any:
        return await callback_handler(self, callback, **handler_data)

    
    async def __on_shutdown(self) -> None:
        self.__save_cache()
