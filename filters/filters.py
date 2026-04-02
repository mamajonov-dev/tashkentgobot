from aiogram import types
from aiogram.dispatcher.filters import BoundFilter
from data.config import ADMINS


class IsAdminFilter(BoundFilter):
    key = "is_admin"

    def __init__(self, is_admin):
        self.is_admin = is_admin

    async def check(self, obj):
        user = None

        if isinstance(obj, types.Message):
            user = obj.from_user
        elif isinstance(obj, types.CallbackQuery):
            user = obj.from_user

        if not user:
            return False

        return user.id in ADMINS

