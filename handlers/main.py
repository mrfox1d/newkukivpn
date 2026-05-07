from aiogram import Router, F, types
from aiogram.types import Message, FSInputFile
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton as button
from aiogram.types import InlineKeyboardMarkup as markup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from utils.utils import conv

import datetime

from db.interaction import Database

router = Router()
db = Database()

def get_greeting(name: str = "Пользователь") -> str:
    hour = datetime.datetime.now().hour
    
    if 5 <= hour < 12:
        greeting = f"Доброе утро, {name}! 🌄"
    elif 12 <= hour < 18:
        greeting = f"Добрый день, {name}! ☀"
    elif 18 <= hour < 23:
        greeting = f"Добрый вечер, {name}! 🌇"
    else:
        greeting = f"Доброй ночи, {name}! 🌙"
        
    return greeting

@router.message(CommandStart())
async def start_menu(message: Message):
    gr = get_greeting(name=message.from_user.first_name)

    user = await db.get_user(user_id=message.from_user.id)
    devices = await db.get_devices(owner_id=message.from_user.id)

    image = FSInputFile(path="images/kukivpnbanner.jpg")

    description = ""

    builder = InlineKeyboardBuilder()

    if not user or not devices and user:
        await db.add_user(user_id=message.from_user.id)
        builder.add(button(text="Подключиться!", icon_custom_emoji_id="5980930633298350051", callback_data="new_device"))
        description = f"<b>Добро пожаловать</b> в наш VPN—сервис!"
    elif user:
        builder.add(button(text="Устройства", icon_custom_emoji_id="5877318502947229960", callback_data="devices"))
        description = f"<b>Рады видеть тебя снова</b>!"

    builder.row(button(text="Профиль", icon_custom_emoji_id="5879770735999717115", callback_data="profile"))
    builder.row(button(text="Наш канал", icon_custom_emoji_id="6028171274939797252", url="https://t.me/vpnkuki"))

    mk = builder.as_markup()

    await message.answer_photo(photo=image, caption=f"{gr}\n\n"
                              f"{description}\n"
                              f"Выберите действие ниже:", reply_markup=mk)