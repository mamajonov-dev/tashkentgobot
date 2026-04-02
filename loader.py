from aiogram import Dispatcher, types
from aiogram import Bot
from aiogram.contrib.fsm_storage.memory import MemoryStorage

from data import config
from filters.filters import IsAdminFilter

bot = Bot(token=config.BOT_TOKEN, parse_mode=types.ParseMode.HTML)
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)
dp.filters_factory.bind(IsAdminFilter)




