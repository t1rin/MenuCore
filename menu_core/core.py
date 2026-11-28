import logging
import inspect
from typing import Any, Callable, Coroutine

from aiogram import Router, Bot, F
from aiogram.types import Message, CallbackQuery
from pydantic import ValidationError

from .callbacks import CallbackData
from .errors import RegisterError, MenuCoreError
from .models import MenuRegistry, MenuMessage, MenuButton
from .handler import callback_handler
from .utils import is_valid_args
from .builder import build


__logger = logging.getLogger(__name__)


class MenuCore:
    def __init__(self, bot: Bot):
        self.bot: Bot = bot
        self.router: Router = Router()

        self.registry: MenuRegistry = {}
        self.message_tokens: dict[tuple[int, tuple[int, ...]], set[str]] = {}
        self.context_cache: dict[str, dict[str, Any]] = {}
        self.menu_cb: CallbackData = CallbackData("__mc")

        self.router.callback_query(F.data.startswith("__mc:"))(self.__handler)


    def register_menus(self, source_menus: list[dict[str, Any]]) -> None:
        """Подключает меню
        :code:`source_menus` - список для регистрации меню"""

        if self.registry:
            raise RegisterError("Cannot register menus: menu data is already initialized.")

        for i, source_menu in enumerate(source_menus):
            try:
                menu = MenuMessage.model_validate(source_menu)
            except ValidationError as e:
                raise RegisterError(f"source_menus[{i}]: invalid menu data\n{e}") from e

            if menu.id in self.registry:
                raise RegisterError(f"Duplicate menu id: {repr(menu.id)}")

            self.registry[menu.id] = menu

        for menu in self.registry.values():
            for row in menu.buttons:
                for button in row:
                    if button.child_id is not None and button.child_id not in self.registry:
                        raise RegisterError(f"Menu {repr(menu.id)}: button {repr(button.text)} "
                                            f"references unknown child_id {repr(button.child_id)}")


    async def start_menu(self, target: Bot | Message | CallbackQuery,
                         chat_id: int | None = None,
                         *, menu_id: str, **data: Any) -> None:
        """Показывает стартовое меню по переданным параметрам
        :code:`target` - для вызова через обработчик или напрямую через Bot
        :code:`chat_id` - id чата для отправки напрямую через Bot
        :code:`menu_id` - id начального меню
        :code:`**data` - контекст выполнения"""

        if not self.registry:
            raise MenuCoreError("Menu data is not initialized. Call 'register_menus()' before accessing menus.")
        if menu_id not in self.registry:
            raise MenuCoreError(f"Menu with ID {repr(menu_id)} was not found. Available: {list(self.registry.keys())}")
        menu_data = self.registry[menu_id]

        if not is_valid_args(data, menu_data.need_args):
            raise MenuCoreError("Invalid arguments were passed to this menu.")

        event = target
        if isinstance(target, Bot):
            if chat_id is None:
                raise MenuCoreError("`chat_id` cannot be None when target is Bot.")
            event = await target.send_message(chat_id=chat_id, text=". . .")
        if not isinstance(event, Bot):
            await build(
                self, event,
                title=menu_data.title,
                buttons=menu_data.buttons,
                attach=menu_data.attach,
                **data,
            )

    
    async def __handler(self, callback: CallbackQuery, 
                  **handler_data: Any) -> Any:
        return await callback_handler(self, callback, **handler_data)
