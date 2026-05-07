from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

def conv(emoji_id: int | str, original: str):
    return f"<tg-emoji emoji_id='{emoji_id}'>{original}</tg-emoji>"

router = Router()

class WaitForEmoji(StatesGroup):
    emoji = State()

@router.message(Command("getidemoji"))
async def start(message: Message, state: FSMContext):
    await message.answer("<b>Слушаю ID-шники...</b>")
    await state.set_state(WaitForEmoji.emoji)

@router.message(WaitForEmoji.emoji)
async def get_emoji_id(message: Message):
    if message.entities:
        for entity in message.entities:
            if entity.type == "custom_emoji":
                emoji_id = entity.custom_emoji_id
                await message.reply(f"ID эмодзи: `{emoji_id}`")
                print(f"ID эмодзи: <code>{emoji_id}</code>")