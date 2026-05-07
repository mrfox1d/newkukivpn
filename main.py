from aiogram import Bot, Dispatcher, types
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

from dotenv import load_dotenv
import os

import asyncio
from handlers import get_handlers_router as ghr

from db.interaction import Database

load_dotenv()

bot = Bot(token=os.getenv("TOKEN"), 
    default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
db = Database()

@dp.startup()
async def on_startup():
    try:
        print("🟢 Бот запущен")
    except Exception as e:
        print(f"🔴 Ошибка при запуске бота: {e}")

async def main():
    await db.init_db()
    dp.include_routers(ghr())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())