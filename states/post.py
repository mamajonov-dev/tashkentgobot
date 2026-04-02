from aiogram.dispatcher.filters.state import State, StatesGroup

class CreatePostState(StatesGroup):
    waiting_content = State()
    waiting_time = State()

