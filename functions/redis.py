
from loader import  bot
from db import db
from functions.helpers import QUEUE_NAME, TZ, logger

import json
import asyncio

from datetime import datetime


import redis.asyncio as redis


from aiogram.utils.exceptions import BotBlocked, BotKicked, ChatNotFound, RetryAfter, TelegramAPIError


REDIS_URL = "redis://localhost:6379/0"
redis_client = redis.from_url(REDIS_URL, decode_responses=True)


async def enqueue_due_posts_to_redis():
    while True:
        try:
            now = datetime.now(TZ)
            today = now.date()
            now_time = now.time().replace(second=0, microsecond=0)

            due_posts = await db.claim_due_posts(today=today, now_time=now_time, limit=20)

            for post in due_posts:
                last_id = 0
                total_pushed = 0

                while True:
                    groups = await db.get_active_groups_batch(last_id=last_id, limit=5000)
                    if not groups:
                        break

                    pipe = redis_client.pipeline()

                    for g in groups:
                        payload = {
                            "post_id": post["id"],
                            "group_id": g["id"],
                            "chat_id": g["chat_id"],
                            "content_type": post["content_type"],
                            "text_content": post["text_content"],
                            "file_id": post["file_id"],
                            "caption": post["caption"],
                            "scheduled_date": str(today),
                        }
                        pipe.lpush(QUEUE_NAME, json.dumps(payload))
                        total_pushed += 1

                    await pipe.execute()
                    last_id = groups[-1]["id"]

                logger.info("Queued post_id=%s total=%s", post["id"], total_pushed)

        except Exception as e:
            logger.exception("enqueue_due_posts_to_redis error: %s", e)

        await asyncio.sleep(20)



async def send_payload(payload: dict):
    if payload["content_type"] == "text":
        await bot.send_message(
            chat_id=payload["chat_id"],
            text=payload["text_content"] or ""
        )
    elif payload["content_type"] == "photo":
        await bot.send_photo(
            chat_id=payload["chat_id"],
            photo=payload["file_id"],
            caption=payload["caption"] or ""
        )
    elif payload["content_type"] == "video":
        await bot.send_video(
            chat_id=payload["chat_id"],
            video=payload["file_id"],
            caption=payload["caption"] or ""
        )


async def redis_worker(worker_name: str):
    while True:
        try:
            item = await redis_client.brpop(QUEUE_NAME, timeout=5)

            if not item:
                await asyncio.sleep(0.2)
                continue

            _, raw_payload = item
            payload = json.loads(raw_payload)

            dedup_key = f"sent:{payload['post_id']}:{payload['group_id']}:{payload['scheduled_date']}"
            was_set = await redis_client.set(dedup_key, "1", ex=172800, nx=True)

            if not was_set:
                continue

            scheduled_date = datetime.strptime(
                payload["scheduled_date"], "%Y-%m-%d"
            ).date()

            try:
                await send_payload(payload)

                await db.log_sent(
                    post_id=payload["post_id"],
                    group_id=payload["group_id"],
                    scheduled_date=scheduled_date
                )

            except (BotBlocked, BotKicked, ChatNotFound) as e:
                await db.log_failed(
                    post_id=payload["post_id"],
                    group_id=payload["group_id"],
                    scheduled_date=scheduled_date,
                    error_text=str(e)
                )
                await db.deactivate_group(payload["group_id"], str(e))

            except RetryAfter as e:
                # dedup_key ni o‘chirib, qayta queue qilamiz
                await redis_client.delete(dedup_key)

                timeout = int(getattr(e, "timeout", 3))
                await asyncio.sleep(timeout)
                await redis_client.lpush(QUEUE_NAME, raw_payload)

            except TelegramAPIError as e:
                await db.log_failed(
                    post_id=payload["post_id"],
                    group_id=payload["group_id"],
                    scheduled_date=scheduled_date,
                    error_text=str(e)
                )

            except Exception as e:
                await db.log_failed(
                    post_id=payload["post_id"],
                    group_id=payload["group_id"],
                    scheduled_date=scheduled_date,
                    error_text=str(e)
                )
                logger.exception("worker=%s error=%s", worker_name, e)

        except Exception as e:
            logger.exception("redis_worker=%s crashed: %s", worker_name, e)
            await asyncio.sleep(1)


