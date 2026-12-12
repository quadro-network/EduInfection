from aiogram.filters import Filter
from aiogram.types import TelegramObject


class HasAccess(Filter):
    def __init__(self, value: bool = True) -> None:
        self.value = value

    async def __call__(self, event: TelegramObject, has_access: bool = False) -> bool:
        return has_access is self.value
