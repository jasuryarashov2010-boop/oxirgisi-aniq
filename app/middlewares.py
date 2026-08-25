from aiogram import BaseMiddleware
from typing import Any, Awaitable, Callable, Dict
from app.db import SessionLocal, User
from app.services.core import get_or_create_user
from sqlalchemy import select

class DatabaseMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]], event: Any, data: Dict[str, Any]):
        async with SessionLocal() as session:
            data['session'] = session
            if getattr(event, 'from_user', None):
                data['db_user'] = await get_or_create_user(session, event.from_user)
            return await handler(event, data)
