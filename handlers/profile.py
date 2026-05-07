from db.interaction import Database
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from utils.utils import conv

router = Router()

db = Database()

@router.message(F.data == "profile")
async def profile(message: Message):
    user = await db.get_user(user_id=message.from_user.id)

    if not user:
        await db.add_user(user_id=message.from_user.id)

    referrals_count = await db.get_referrals_count(user_id=message.from_user.id)

    await message.delete()
    await message.answer(text=f"<b>{conv(emoji_id=5879770735999717115, original="👤")} Профиль</b>\n\n"
                              f"{conv(emoji_id=5927169041595634481, original="💳")} Баланс: <b>{user['balance']}</b> {conv(emoji_id=5897792062291449826, original="⭐️")}\n\n"
                              f"{conv(emoji_id=6028171274939797252, original="🔗")} Реферальная ссылка: https://t.me/kukivpnbot?start={user['ref_code']}\n"
                              f"{conv(emoji_id=5877530150345641603, original="👤")} Кол-во приглашенных: <b>{referrals_count}</b>",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="menu", icon_custom_emoji_id="5877629862306385808")]]))