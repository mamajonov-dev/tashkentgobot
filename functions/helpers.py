
import asyncio
from datetime import datetime

from aiogram.utils.exceptions import BotBlocked, BotKicked, ChatNotFound, RetryAfter, TelegramAPIError
from db import db


from typing import Optional
from loader import bot
def truncate_text(text: Optional[str], limit: int = 90) -> str:
    if not text:
        return "-"
    t = text.strip().replace("\n", " ")
    if len(t) <= limit:
        return t
    return t[:limit] + "..."
def format_post_preview(post) -> str:
    if post["content_type"] == "text":
        preview = truncate_text(post["text_content"], 200)
    else:
        preview = truncate_text(post["caption"], 200)

    status = "✅ Aktiv" if post["is_active"] else "⛔ To‘xtatilgan"

    return (
        f"<b>ID:</b> {post['id']}\n"
        f"<b>Turi:</b> {post['content_type']}\n"
        f"<b>Vaqti:</b> {post['send_time'].strftime('%H:%M')}\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Preview:</b> {preview}\n"
        f"<b>Yaratilgan:</b> {post['created_at'].strftime('%Y-%m-%d %H:%M:%S')}"
    )


def format_post_list_text(posts) -> str:
    if not posts:
        return "Hozircha postlar yo‘q."

    lines = ["<b>📨 So‘nggi postlar:</b>\n"]
    for p in posts:
        status = "✅" if p["is_active"] else "⛔"
        time_str = p["send_time"].strftime("%H:%M")

        if p["content_type"] == "text":
            preview = truncate_text(p["text_content"], 60)
        else:
            preview = truncate_text(p["caption"], 60)

        lines.append(
            f"{status} <b>ID {p['id']}</b> | {time_str} | {p['content_type']}\n"
            f"{preview}\n"
        )
    return "\n".join(lines)


async def send_post_to_chat(chat_id: int, row):
    if row["content_type"] == "text":
        await bot.send_message(
            chat_id=chat_id,
            text=row["text_content"] or ""
        )
    elif row["content_type"] == "photo":
        await bot.send_photo(
            chat_id=chat_id,
            photo=row["file_id"],
            caption=row["caption"] or ""
        )
    elif row["content_type"] == "video":
        await bot.send_video(
            chat_id=chat_id,
            video=row["file_id"],
            caption=row["caption"] or ""
        )


import pytz

TIMEZONE = "Asia/Tashkent"
TZ = pytz.timezone(TIMEZONE)

# Enqueue tekshirish
ENQUEUE_INTERVAL_SECONDS = 20

# Workerlar soni
WORKER_COUNT = 10

# Har worker nechta delivery claim qiladi
WORKER_BATCH_SIZE = 50

# stuck processing larni qayta pending qilish
RESET_STUCK_MINUTES = 10

# eski delivery loglarni o‘chirish
DELETE_SENT_OLDER_THAN_DAYS = 15

import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("broadcast")

QUEUE_NAME = "broadcast_queue"


# =========================================================
# SCHEDULER / WORKERS
# =========================================================
async def enqueue_loop():
    while True:
        try:
            now = datetime.now(TZ)
            today = now.date()
            now_time = now.time().replace(second=0, microsecond=0)

            inserted = await db.enqueue_due_posts(today=today, now_time=now_time)
            if inserted:
                logger.info("Enqueued deliveries: %s", inserted)

        except Exception as e:
            logger.exception("enqueue_loop error: %s", e)

        await asyncio.sleep(ENQUEUE_INTERVAL_SECONDS)


async def reset_stuck_loop():
    while True:
        try:
            count = await db.reset_stuck_deliveries(minutes=RESET_STUCK_MINUTES)
            if count:
                logger.warning("Reset stuck deliveries: %s", count)
        except Exception as e:
            logger.exception("reset_stuck_loop error: %s", e)

        await asyncio.sleep(60)


async def cleanup_loop():
    while True:
        try:
            count = await db.cleanup_old_sent_deliveries(days=DELETE_SENT_OLDER_THAN_DAYS)
            if count:
                logger.info("Deleted old sent deliveries: %s", count)
        except Exception as e:
            logger.exception("cleanup_loop error: %s", e)

        await asyncio.sleep(3600)


async def sender_worker(worker_name: str, batch_size: int = 50):
    while True:
        try:
            claimed = await db.claim_deliveries(limit=batch_size)

            if not claimed:
                await asyncio.sleep(1)
                continue

            delivery_ids = [row["id"] for row in claimed]
            rows = await db.get_delivery_payloads(delivery_ids)

            for row in rows:
                try:
                    await send_post_to_chat(row["chat_id"], row)
                    await db.mark_delivery_sent(row["delivery_id"])

                except (BotBlocked, BotKicked, ChatNotFound) as e:
                    await db.mark_delivery_failed(row["delivery_id"], str(e))
                    await db.deactivate_group_by_internal_id(row["group_id"], str(e))

                except RetryAfter as e:
                    # flood bo‘lsa vaqtincha kutamiz, keyin failed bo‘ladi
                    timeout = int(getattr(e, "timeout", 5))
                    await asyncio.sleep(timeout)
                    await db.mark_delivery_failed(row["delivery_id"], f"RetryAfter: {timeout}")

                except TelegramAPIError as e:
                    await db.mark_delivery_failed(row["delivery_id"], str(e))

                except Exception as e:
                    await db.mark_delivery_failed(row["delivery_id"], str(e))
                    logger.exception(
                        "Worker=%s delivery_id=%s error=%s",
                        worker_name, row["delivery_id"], e
                    )

        except Exception as e:
            logger.exception("Worker %s crashed: %s", worker_name, e)
            await asyncio.sleep(2)