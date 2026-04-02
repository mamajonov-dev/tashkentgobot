from aiogram import types
from aiogram.dispatcher.filters.builtin import CommandStart

from keyboards.inline.inlinekeyboards import main_menu_kb
from loader import dp




@dp.message_handler(commands=["start"], is_admin=True)
async def start_cmd(message: types.Message):
    await message.answer(
        "Admin paneliga xush kelibsiz.\n\n"
        "Guruh qo‘shish uchun botni guruhga admin qiling.\n"
        "Bot guruh ichida biror xabar ko‘rsa, guruh DB ga saqlanadi.",
        reply_markup=main_menu_kb()
    )
@dp.message_handler(commands=["menu"], is_admin=True)
async def menu_cmd(message: types.Message):
    await message.answer("Menu:", reply_markup=main_menu_kb())