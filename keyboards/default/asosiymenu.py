from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def asosiymenubutton():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(
        KeyboardButton('Tashkent')
    )
    return markup