from aiogram import executor
import asyncio
from functions.helpers import (
    enqueue_loop, reset_stuck_loop, cleanup_loop,
    logger, sender_worker,
    WORKER_COUNT, WORKER_BATCH_SIZE
)
from loader import dp, Dispatcher
from functions.redis import redis_client, redis_worker, enqueue_due_posts_to_redis
import middlewares, filters, handlers
from utils.notify_admins import on_startup_notify
from utils.set_bot_commands import set_default_commands
from db import db


# =========================================================
# STARTUP / SHUTDOWN
# =========================================================



async def on_startup(dispatcher: Dispatcher):
    await db.connect()
    await db.init()
    # Устанавливаем дефолтные команды
    await set_default_commands(dispatcher)

    # Уведомляет про запуск
    await on_startup_notify(dispatcher)

    asyncio.create_task(enqueue_loop())
    asyncio.create_task(reset_stuck_loop())
    asyncio.create_task(cleanup_loop())

    asyncio.create_task(enqueue_due_posts_to_redis())

    for i in range(20):
        asyncio.create_task(redis_worker(f"worker-{i + 1}"))

    logger.info("Started with Redis queue")
    for i in range(WORKER_COUNT):
        asyncio.create_task(sender_worker(worker_name=f"worker-{i + 1}", batch_size=WORKER_BATCH_SIZE))

    logger.info("Bot started successfully")


async def on_shutdown(dispatcher: Dispatcher):
    await db.close()
    await redis_client.close()
    logger.info("Bot stopped")


# =========================================================
# RUN
# =========================================================
if __name__ == "__main__":
    executor.start_polling(
        dp,
        skip_updates=True,
        on_startup=on_startup,
        on_shutdown=on_shutdown
    )
