

from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext

from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ContentType

# =========================================================
# CONFIG
# =========================================================

# DATABASE_URL = "postgresql://postgres:1234@localhost:5433/barberdb"
# DB_DSN = "postgresql://postgres:1234@localhost:5433/postdb"


# =========================================================
# FILTER
# =========================================================


# =========================================================
# DB
# =========================================================


import json
import asyncio

from datetime import datetime
from typing import Optional

import asyncpg

import redis.asyncio as redis

from aiogram import Dispatcher, executor, types

from aiogram.utils.exceptions import BotBlocked, BotKicked, ChatNotFound, RetryAfter, TelegramAPIError



# =========================================================
# HELPERS
# =========================================================
def main_menu_kb():
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("➕ Yangi post", callback_data="menu_new_post"),
        InlineKeyboardButton("📨 Postlar", callback_data="menu_posts"),
    )
    kb.add(
        InlineKeyboardButton("📊 Statistika", callback_data="menu_stats"),
        InlineKeyboardButton("📁 Guruhlar", callback_data="menu_groups"),
    )
    kb.add(
        InlineKeyboardButton("⛔ Inactive guruhlar", callback_data="menu_inactive_groups"),
    )
    return kb


def cancel_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel_any"))
    return kb


def back_menu_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("⬅️ Menu", callback_data="back_menu"))
    return kb


def truncate_text(text: Optional[str], limit: int = 90) -> str:
    if not text:
        return "-"
    t = text.strip().replace("\n", " ")
    if len(t) <= limit:
        return t
    return t[:limit] + "..."


def post_actions_kb(post_id: int, is_active: bool):
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(InlineKeyboardButton("👁 Ko‘rish", callback_data=f"post_view:{post_id}"))

    if is_active:
        kb.insert(InlineKeyboardButton("⛔ To‘xtatish", callback_data=f"post_stop:{post_id}"))
    else:
        kb.insert(InlineKeyboardButton("✅ Yoqish", callback_data=f"post_start:{post_id}"))

    kb.add(InlineKeyboardButton("🗑 O‘chirish", callback_data=f"post_delete:{post_id}"))
    kb.add(InlineKeyboardButton("⬅️ Orqaga", callback_data="menu_posts"))
    return kb


def posts_list_kb(posts):
    kb = InlineKeyboardMarkup(row_width=1)
    for p in posts:
        mark = "✅" if p["is_active"] else "⛔"
        time_str = p["send_time"].strftime("%H:%M")
        kb.add(
            InlineKeyboardButton(
                f"{mark} ID {p['id']} | {time_str} | {p['content_type']}",
                callback_data=f"post_view:{p['id']}"
            )
        )
    kb.add(InlineKeyboardButton("⬅️ Menu", callback_data="back_menu"))
    return kb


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


# =========================================================
# COMMANDS
# =========================================================
@dp.message_handler(commands=["start"], is_admin=True)
async def start_cmd(message: types.Message):
    await message.answer(
        "Admin paneliga xush kelibsiz.\n\n"
        "Guruh qo‘shish uchun botni guruhga admin qiling.\n"
        "Bot guruh ichida biror xabar ko‘rsa, guruh DB ga saqlanadi.",
        reply_markup=main_menu_kb()
    )


@dp.message_handler(commands=["menu"], is_admin=True)
async def menu_cmd(message: types.Message):
    await message.answer("Menu:", reply_markup=main_menu_kb())


@dp.message_handler(commands=["stats"], is_admin=True)
async def stats_cmd(message: types.Message):
    stats = await db.get_global_stats()
    text = (
        f"<b>📊 Umumiy statistika</b>\n\n"
        f"<b>Guruhlar jami:</b> {stats['total_groups']}\n"
        f"<b>Aktiv guruhlar:</b> {stats['active_groups']}\n"
        f"<b>Postlar jami:</b> {stats['total_posts']}\n"
        f"<b>Aktiv postlar:</b> {stats['active_posts']}\n\n"
        f"<b>Bugun pending:</b> {stats['pending_today']}\n"
        f"<b>Bugun processing:</b> {stats['processing_today']}\n"
        f"<b>Bugun sent:</b> {stats['sent_today']}\n"
        f"<b>Bugun failed:</b> {stats['failed_today']}"
    )
    await message.answer(text, reply_markup=back_menu_kb())


@dp.message_handler(commands=["posts"], is_admin=True)
async def posts_cmd(message: types.Message):
    posts = await db.get_posts(limit=20)
    await message.answer(
        format_post_list_text(posts),
        reply_markup=posts_list_kb(posts)
    )


@dp.message_handler(commands=["newpost"], is_admin=True)
async def new_post_cmd(message: types.Message, state: FSMContext):
    await state.finish()
    await CreatePostState.waiting_content.set()
    await message.answer(
        "Post yuboring:\n"
        "- oddiy text\n"
        "- yoki photo\n"
        "- yoki video\n\n"
        "Bu post <b>barcha aktiv guruhlarga</b> yuboriladi.",
        reply_markup=cancel_kb()
    )


# =========================================================
# CALLBACK MENU
# =========================================================
@dp.callback_query_handler(lambda c: c.data == "back_menu", is_admin=True, state="*")
async def back_menu(call: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await safe_edit_text(call.message, "Menu:", reply_markup=main_menu_kb())
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data == "menu_new_post", is_admin=True, state="*")
async def menu_new_post(call: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await CreatePostState.waiting_content.set()
    await safe_edit_text(
        call.message,
        "Post yuboring:\n"
        "- oddiy text\n"
        "- yoki photo\n"
        "- yoki video\n\n"
        "Bu post <b>barcha aktiv guruhlarga</b> yuboriladi.",
        reply_markup=cancel_kb()
    )
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data == "menu_posts", is_admin=True)
async def menu_posts(call: types.CallbackQuery):
    posts = await db.get_posts(limit=20)
    await safe_edit_text(
        call.message,
        format_post_list_text(posts),
        reply_markup=posts_list_kb(posts)
    )
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data == "menu_stats", is_admin=True)
async def menu_stats(call: types.CallbackQuery):
    stats = await db.get_global_stats()
    text = (
        f"<b>📊 Umumiy statistika</b>\n\n"
        f"<b>Guruhlar jami:</b> {stats['total_groups']}\n"
        f"<b>Aktiv guruhlar:</b> {stats['active_groups']}\n"
        f"<b>Postlar jami:</b> {stats['total_posts']}\n"
        f"<b>Aktiv postlar:</b> {stats['active_posts']}\n\n"
        f"<b>Bugun pending:</b> {stats['pending_today']}\n"
        f"<b>Bugun processing:</b> {stats['processing_today']}\n"
        f"<b>Bugun sent:</b> {stats['sent_today']}\n"
        f"<b>Bugun failed:</b> {stats['failed_today']}"
    )
    await safe_edit_text(call.message, text, reply_markup=back_menu_kb())
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data == "menu_groups", is_admin=True)
async def menu_groups(call: types.CallbackQuery):
    counts = await db.get_groups_count()
    recent = await db.get_recent_groups(limit=10)

    lines = [
        "<b>📁 Guruhlar</b>\n",
        f"<b>Jami:</b> {counts['total_count']}",
        f"<b>Aktiv:</b> {counts['active_count']}",
        f"<b>Inactive:</b> {counts['inactive_count']}\n",
        "<b>So‘nggi 10 ta guruh:</b>"
    ]

    if not recent:
        lines.append("Hozircha guruh yo‘q.")
    else:
        for g in recent:
            status = "✅" if g["is_active"] else "⛔"
            lines.append(f"{status} {g['title']} | <code>{g['chat_id']}</code>")

    await safe_edit_text(call.message, "\n".join(lines), reply_markup=back_menu_kb())
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data == "cancel_any", is_admin=True, state="*")
async def cancel_any(call: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await safe_edit_text(call.message, "Bekor qilindi.", reply_markup=main_menu_kb())
    await safe_answer_callback(call)


# =========================================================
# CREATE POST FSM
# =========================================================
@dp.message_handler(
    state=CreatePostState.waiting_content,
    content_types=[ContentType.TEXT, ContentType.PHOTO, ContentType.VIDEO],
    is_admin=True
)
async def create_post_content(message: types.Message, state: FSMContext):
    if message.content_type == ContentType.TEXT:
        await state.update_data(
            content_type="text",
            text_content=message.text,
            file_id=None,
            caption=None
        )
    elif message.content_type == ContentType.PHOTO:
        await state.update_data(
            content_type="photo",
            text_content=None,
            file_id=message.photo[-1].file_id,
            caption=message.caption
        )
    elif message.content_type == ContentType.VIDEO:
        await state.update_data(
            content_type="video",
            text_content=None,
            file_id=message.video.file_id,
            caption=message.caption
        )
    else:
        await message.answer("Faqat text/photo/video yuboring.")
        return

    await CreatePostState.waiting_time.set()
    await message.answer(
        "Yuborish vaqtini kiriting.\n"
        "Masalan: <b>09:30</b>",
        reply_markup=cancel_kb()
    )


@dp.message_handler(state=CreatePostState.waiting_time, content_types=ContentType.TEXT, is_admin=True)
async def create_post_time(message: types.Message, state: FSMContext):
    raw = message.text.strip()

    try:
        send_time = datetime.strptime(raw, "%H:%M").time()
    except ValueError:
        await message.answer("Vaqt noto‘g‘ri. Masalan: 09:30")
        return

    data = await state.get_data()

    post_id = await db.create_post(
        content_type=data["content_type"],
        send_time=send_time,
        text_content=data.get("text_content"),
        file_id=data.get("file_id"),
        caption=data.get("caption"),
    )

    await state.finish()

    post = await db.get_post_by_id(post_id)

    await message.answer(
        "✅ Post saqlandi.\n\n"
        f"{format_post_preview(post)}\n\n"
        "<b>Nishon:</b> barcha aktiv guruhlar",
        reply_markup=post_actions_kb(post_id, True)
    )


# =========================================================
# POST CALLBACKS
# =========================================================
@dp.callback_query_handler(lambda c: c.data.startswith("post_view:"), is_admin=True)
async def post_view(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])

    post = await db.get_post_by_id(post_id)
    if not post:
        await call.answer("Post topilmadi", show_alert=True)
        return

    stats = await db.get_post_stats(post_id)

    text = (
        f"{format_post_preview(post)}\n\n"
        f"<b>Nishon:</b> barcha aktiv guruhlar\n\n"
        f"<b>Bugun pending:</b> {stats['pending_today']}\n"
        f"<b>Bugun processing:</b> {stats['processing_today']}\n"
        f"<b>Bugun sent:</b> {stats['sent_today']}\n"
        f"<b>Bugun failed:</b> {stats['failed_today']}"
    )

    await safe_edit_text(
        call.message,
        text,
        reply_markup=post_actions_kb(post_id, post["is_active"])
    )
    await safe_answer_callback(call)


@dp.callback_query_handler(lambda c: c.data.startswith("post_stop:"), is_admin=True)
async def post_stop(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])

    await db.set_post_status(post_id, False)
    post = await db.get_post_by_id(post_id)
    stats = await db.get_post_stats(post_id)

    text = (
        f"{format_post_preview(post)}\n\n"
        f"<b>Nishon:</b> barcha aktiv guruhlar\n\n"
        f"<b>Bugun pending:</b> {stats['pending_today']}\n"
        f"<b>Bugun processing:</b> {stats['processing_today']}\n"
        f"<b>Bugun sent:</b> {stats['sent_today']}\n"
        f"<b>Bugun failed:</b> {stats['failed_today']}"
    )

    await safe_edit_text(
        call.message,
        text,
        reply_markup=post_actions_kb(post_id, False)
    )
    await safe_answer_callback(call, "Post to‘xtatildi")


@dp.callback_query_handler(lambda c: c.data.startswith("post_start:"), is_admin=True)
async def post_start(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])

    await db.set_post_status(post_id, True)
    post = await db.get_post_by_id(post_id)
    stats = await db.get_post_stats(post_id)

    text = (
        f"{format_post_preview(post)}\n\n"
        f"<b>Nishon:</b> barcha aktiv guruhlar\n\n"
        f"<b>Bugun pending:</b> {stats['pending_today']}\n"
        f"<b>Bugun processing:</b> {stats['processing_today']}\n"
        f"<b>Bugun sent:</b> {stats['sent_today']}\n"
        f"<b>Bugun failed:</b> {stats['failed_today']}"
    )

    await safe_edit_text(
        call.message,
        text,
        reply_markup=post_actions_kb(post_id, True)
    )
    await safe_answer_callback(call, "Post yoqildi")


@dp.callback_query_handler(lambda c: c.data.startswith("post_delete:"), is_admin=True)
async def post_delete(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])

    await db.delete_post(post_id)
    posts = await db.get_posts(limit=20)

    await safe_edit_text(
        call.message,
        format_post_list_text(posts),
        reply_markup=posts_list_kb(posts)
    )
    await safe_answer_callback(call, "Post o‘chirildi")


@dp.callback_query_handler(lambda c: c.data == "menu_inactive_groups", is_admin=True)
async def menu_inactive_groups(call: types.CallbackQuery):
    groups = await db.get_inactive_groups(limit=50)

    if not groups:
        await safe_edit_text(
            call.message,
            "⛔ Inactive guruhlar yo‘q",
            reply_markup=back_menu_kb()
        )
        await safe_answer_callback(call)
        return

    lines = ["<b>⛔ Inactive guruhlar:</b>\n"]

    for g in groups:
        err = g["last_error"] or "Unknown"
        err = err[:50]

        lines.append(
            f"• {g['title']}\n"
            f"<code>{g['chat_id']}</code>\n"
            f"Error: {err}\n"
        )

    text = "\n".join(lines)

    await safe_edit_text(call.message, text, reply_markup=back_menu_kb())
    await safe_answer_callback(call)


# =========================================================
# AUTO SAVE GROUPS
# =========================================================
@dp.message_handler(content_types=ContentType.ANY)
async def auto_save_groups(message: types.Message):
    """
    Bot guruh/superguruh ichida biror xabar ko‘rsa,
    guruhni DB ga saqlaydi.
    """
    try:
        if message.chat.type in ["group", "supergroup"]:
            title = message.chat.title or "No title"
            username = message.chat.username
            chat_id = message.chat.id

            await db.upsert_group(chat_id=chat_id, title=title, username=username)
    except Exception as e:
        logger.exception("auto_save_groups error: %s", e)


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


# =========================================================
# STARTUP / SHUTDOWN
# =========================================================
async def on_startup(dp):
    await db.connect()
    await db.init()


async def on_startup(dispatcher: Dispatcher):
    await db.connect()
    await db.init()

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
