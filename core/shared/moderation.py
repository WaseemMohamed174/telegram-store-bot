# shared/moderation.py

from datetime import datetime

from database import (
    get_user,
    block_user,
    get_setting,
    log_violation,
    count_violations,
)

from shared.text_firewall import is_text_safe


# ═══════════════════════════════════════════════════
#  ثابت الرسالة الموحدة للرفض
# ═══════════════════════════════════════════════════
REJECTION_MSG = "🚫 المحتوى المرفوع مخالف لسياسات البوت. يرجى الالتزام بالآداب."


# ═══════════════════════════════════════════════════
#  Text Checker
# ═══════════════════════════════════════════════════
def check_text(text: str) -> bool:
    if not text:
        return True
    try:
        return is_text_safe(text)
    except Exception as e:
        print(f"⚠️ text check failed: {e}")
        return True


# ═══════════════════════════════════════════════════
#  Developer Notification
# ═══════════════════════════════════════════════════
async def notify_developer(bot, user_id: int, violation_type: str, place: str):
    dev_id = get_setting('developer_user_id')
    if not dev_id:
        return

    user = get_user(user_id)
    name = (user.get('name') if user else None) or f"ID:{user_id}"
    text = (
        f"🚨 <b>محاولة محتوى مخالف</b>\n\n"
        f"👤 <b>المستخدم:</b> {name}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"📌 <b>نوع المخالفة:</b> {violation_type}\n"
        f"📍 <b>المكان:</b> {place}\n"
        f"🕐 <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    try:
        await bot.send_message(int(dev_id), text, parse_mode="HTML")
    except Exception as e:
        print(f"⚠️ developer notify failed: {e}")


# ═══════════════════════════════════════════════════
#  Violation Logger + Auto-Ban
# ═══════════════════════════════════════════════════
async def log_and_notify(bot, user_id: int, violation_type: str, place: str):
    try:
        log_violation(user_id, violation_type, place)
    except Exception as e:
        print(f"⚠️ log_violation failed: {e}")

    await notify_developer(bot, user_id, violation_type, place)

    try:
        threshold = int(get_setting('moderation_ban_threshold') or 5)
    except (ValueError, TypeError):
        threshold = 5

    if threshold <= 0:
        return

    try:
        if count_violations(user_id) >= threshold:
            block_user(user_id)
            try:
                await bot.send_message(
                    user_id,
                    "⛔ تم حظرك من استخدام البوت بسبب تكرار مخالفة سياسات المحتوى.",
                )
            except Exception:
                pass
    except Exception as e:
        print(f"⚠️ auto-ban failed: {e}")


# ═══════════════════════════════════════════════════
#  Guard Helpers
# ═══════════════════════════════════════════════════
async def guard_text(bot, user_id: int, text: str, place: str) -> bool:
    if check_text(text):
        return True
    await log_and_notify(bot, user_id, "نص بذيء", place)
    return False