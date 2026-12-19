from aiogram.fsm.state import State, StatesGroup


class AddWord(StatesGroup):
    term = State()
    manual_translation = State()


class EditTranslation(StatesGroup):
    waiting = State()


class CustomTopic(StatesGroup):
    waiting = State()


class DialogTopic(StatesGroup):
    waiting = State()


class Cards(StatesGroup):
    playing = State()


class FolderCreate(StatesGroup):
    title = State()


class FolderRename(StatesGroup):
    title = State()
