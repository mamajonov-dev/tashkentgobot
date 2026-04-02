from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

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