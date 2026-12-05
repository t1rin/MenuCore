from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import BotCommand, Message


async def activate_control(core) -> None:
    """Активирует элемент управления по команде"""
    
    commands: list[BotCommand] = []
    for item in core.control_registry.values():
        command = BotCommand(command=item.command, description=item.title)
        commands.append(command)

    await core.bot.set_my_commands(commands, scope=None, language_code=None)


async def deactivate_control(core) -> None:
    """Деактивирует элемент управления по команде"""
    
    await core.bot.delete_my_commands()


async def command_handler(core, message: Message) -> None:
    """Обработчик команды из меню управления"""
    
    if message.text is None:
        raise SkipHandler
    command = message.text.lstrip("/").split()[0]
    item = core.control_registry.get(command)
    if item is None:
        raise SkipHandler

    menu_id = item.menu_id
    context_data = item.context or {}

    await core.start_menu(message, menu_id=menu_id, **context_data)
