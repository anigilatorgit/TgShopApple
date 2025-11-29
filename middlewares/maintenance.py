from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery, Update
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import Settings
import config
from database.engine import session_maker


class MaintenanceMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        message = None
        callback_query = None
        
        if isinstance(event, Update):
            message = event.message
            callback_query = event.callback_query
        elif isinstance(event, (Message, CallbackQuery)):
            if isinstance(event, Message):
                message = event
            else:
                callback_query = event
        
        if not message and not callback_query:
            return await handler(event, data)
        
        session: AsyncSession = data.get('session')
        
        if not session:
            async with session_maker() as own_session:
                return await self._check_maintenance(own_session, message, callback_query, handler, event, data)
        else:
            return await self._check_maintenance(session, message, callback_query, handler, event, data)
    
    async def _check_maintenance(
        self,
        session: AsyncSession,
        message: Message | None,
        callback_query: CallbackQuery | None,
        handler: Callable,
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        try:
            result = await session.execute(
                select(Settings).where(Settings.key == "maintenance_mode")
            )
            maintenance_setting = result.scalar_one_or_none()
            
            is_maintenance = False
            if maintenance_setting:
                value = maintenance_setting.value.lower().strip()
                is_maintenance = value == "true"
            
            if is_maintenance:
                user_id = None
                target_event = message or callback_query
                
                if target_event and target_event.from_user:
                    user_id = target_event.from_user.id
                
                if user_id is not None:
                    is_admin = user_id in config.ADMIN_ID
                    if not is_admin:
                        bot = data.get('bot')
                        if bot:
                            text = "🔧 <b>Ведутся технические работы</b>\n\nПожалуйста, попробуйте позже."
                            try:
                                if message:
                                    await message.answer(text, parse_mode="HTML")
                                elif callback_query:
                                    await callback_query.answer(text, show_alert=True)
                            except Exception:
                                pass
                        return None
        except Exception:
            pass
        
        return await handler(event, data)

