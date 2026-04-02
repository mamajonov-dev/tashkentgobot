from aiogram.types import ContentType

from datetime import datetime

from aiogram import types
from aiogram.dispatcher import FSMContext
from loader import dp
from db import db
from functions.helpers import format_post_list_text, format_post_preview, logger
from states.post import CreatePostState
from functions.messagemidfyfunc import safe_edit_text, safe_answer_callback
from keyboards.inline.inlinekeyboards import (
    post_actions_kb,
    posts_list_kb,
    main_menu_kb,
    cancel_kb,
    back_menu_kb,
)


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
