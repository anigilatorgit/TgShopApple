import asyncio

from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from yookassa import Configuration

import config
from handlers.user_private import user_router
from handlers.admin_private import admin_router
from middlewares.db import DataBaseSession
from middlewares.maintenance import MaintenanceMiddleware

from database.engine import create_db, session_maker, drop_db

bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

dp.include_router(admin_router)
dp.include_router(user_router)


async def on_startup():
    Configuration.account_id = config.SHOP_ID
    Configuration.secret_key = config.SECRET_KEY
    await create_db()


async def on_shutdown():
    print('bot leg')


async def main():
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    dp.update.middleware(MaintenanceMiddleware())
    dp.update.middleware(DataBaseSession(session_pool=session_maker))
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.delete_my_commands(scope=types.BotCommandScopeAllPrivateChats())
    await dp.start_polling(bot)


asyncio.run(main())
