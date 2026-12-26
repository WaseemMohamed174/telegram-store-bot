# Client/chat_utils.py

from aiogram import types
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton,
)
from datetime import datetime, timedelta


# ═══════════════════════════════════════════════════
#  Reply Keyboard Texts
# ═══════════════════════════════════════════════════
CHAT_END_BTN = "🛑 إنهاء المحادثة"
CHAT_PAUSE_BTN = "⏸️ تعليق المحادثة"
CHAT_RESUME_BTN = "▶️ استئناف المحادثة"


# ═══════════════════════════════════════════════════
#  Reply Keyboards
# ═══════════════════════════════════════════════════
def get_active_chat_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CHAT_PAUSE_BTN), KeyboardButton(text=CHAT_END_BTN)]],
        resize_keyboard=True,
    )


def get_paused_chat_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CHAT_RESUME_BTN), KeyboardButton(text=CHAT_END_BTN)]],
        resize_keyboard=True,
    )


# ═══════════════════════════════════════════════════
#  Message Extraction
# ═══════════════════════════════════════════════════
def extract_message_data(message: types.Message) -> tuple:
    if message.text:
        return ('text', {'text': message.text}, '')
    if message.photo:
        return ('photo', {'file_id': message.photo[-1].file_id}, message.caption or '')
    if message.video:
        return ('video', {'file_id': message.video.file_id}, message.caption or '')
    if message.voice:
        return ('voice', {'file_id': message.voice.file_id}, message.caption or '')
    if message.audio:
        return ('audio', {'file_id': message.audio.file_id}, message.caption or '')
    if message.document:
        return (
            'document',
            {'file_id': message.document.file_id, 'file_name': message.document.file_name or ''},
            message.caption or '',
        )
    if message.sticker:
        return ('sticker', {'file_id': message.sticker.file_id}, '')
    if message.animation:
        return ('animation', {'file_id': message.animation.file_id}, message.caption or '')
    if message.location:
        return ('location', {
            'latitude': message.location.latitude,
            'longitude': message.location.longitude,
        }, '')
    if message.contact:
        return ('contact', {
            'phone_number': message.contact.phone_number,
            'first_name': message.contact.first_name or '',
        }, '')
    return (None, None, '')


# ═══════════════════════════════════════════════════
#  Relay Message
# ═══════════════════════════════════════════════════
async def relay_message(bot, target_chat_id: int, message_type: str,
                        content: dict, caption: str = '', sender_name: str = None) -> bool:
    try:
        prefix = f"<b>{sender_name}:</b>\n" if sender_name else ""
        new_caption = (prefix + caption) if caption else (prefix.rstrip() or None)

        if message_type == 'text':
            await bot.send_message(target_chat_id, prefix + content.get('text', ''), parse_mode="HTML")
        elif message_type == 'photo':
            await bot.send_photo(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'video':
            await bot.send_video(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'voice':
            await bot.send_voice(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'audio':
            await bot.send_audio(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'document':
            await bot.send_document(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'sticker':
            await bot.send_sticker(target_chat_id, content['file_id'])
        elif message_type == 'animation':
            await bot.send_animation(target_chat_id, content['file_id'], caption=new_caption, parse_mode="HTML")
        elif message_type == 'location':
            if sender_name:
                await bot.send_message(target_chat_id, prefix.rstrip(), parse_mode="HTML")
            await bot.send_location(target_chat_id,
                                     latitude=content['latitude'],
                                     longitude=content['longitude'])
        elif message_type == 'contact':
            if sender_name:
                await bot.send_message(target_chat_id, prefix.rstrip(), parse_mode="HTML")
            await bot.send_contact(target_chat_id,
                                    phone_number=content['phone_number'],
                                    first_name=content['first_name'])
        else:
            return False
        return True
    except Exception as e:
        print(f"⚠️ relay_message failed: {e}")
        return False


# ═══════════════════════════════════════════════════
#  Chat Keyboards
# ═══════════════════════════════════════════════════
def get_active_chat_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⏸️ تعليق", callback_data=f"chat_pause:{session_id}"),
            InlineKeyboardButton(text="🛑 إنهاء المحادثة", callback_data=f"chat_end:{session_id}"),
        ]
    ])


def get_paused_chat_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ استئناف", callback_data=f"chat_resume:{session_id}"),
            InlineKeyboardButton(text="🛑 إنهاء المحادثة", callback_data=f"chat_end:{session_id}"),
        ]
    ])


def get_pending_accept_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ موافقة", callback_data=f"chat_accept:{session_id}")],
        [InlineKeyboardButton(text="⏸️ تأجيل", callback_data=f"chat_postpone:{session_id}")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"chat_reject:{session_id}")],
    ])


def get_postpone_durations_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="15 دقيقة", callback_data=f"chat_postpone_set:{session_id}:15"),
            InlineKeyboardButton(text="30 دقيقة", callback_data=f"chat_postpone_set:{session_id}:30"),
        ],
        [
            InlineKeyboardButton(text="1 ساعة", callback_data=f"chat_postpone_set:{session_id}:60"),
            InlineKeyboardButton(text="3 ساعات", callback_data=f"chat_postpone_set:{session_id}:180"),
        ],
        [
            InlineKeyboardButton(text="6 ساعات", callback_data=f"chat_postpone_set:{session_id}:360"),
            InlineKeyboardButton(text="غدًا (24 س)", callback_data=f"chat_postpone_set:{session_id}:1440"),
        ],
        [InlineKeyboardButton(text="🔙 إلغاء", callback_data=f"chat_cancel_postpone:{session_id}")],
    ])


def get_resume_accept_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ جاهز أستأنف", callback_data=f"chat_resume_accept:{session_id}")],
        [InlineKeyboardButton(text="⏸️ تأجيل تاني", callback_data=f"chat_postpone:{session_id}")],
    ])


def get_notify_other_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ أيوه، بلّغه", callback_data=f"chat_notify_other:{session_id}")],
        [InlineKeyboardButton(text="❌ لا", callback_data=f"chat_cancel_notify:{session_id}")],
    ])


def get_new_session_keyboard(order_id: int = None,
                             complaint_id: int = None) -> InlineKeyboardMarkup:
    if order_id:
        cb = f"chat_open:{order_id}"
    elif complaint_id:
        cb = f"chat_open:complaint:{complaint_id}"
    else:
        cb = "chat_cancel_new"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💬 فتح محادثة جديدة", callback_data=cb)],
        [InlineKeyboardButton(text="❌ لا", callback_data="chat_cancel_new")],
    ])


def get_resume_request_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ موافقة على الاستئناف", callback_data=f"chat_resume_approve:{session_id}")],
        [InlineKeyboardButton(text="❌ رفض", callback_data=f"chat_resume_reject:{session_id}")],
    ])


# ═══════════════════════════════════════════════════
#  Date Helpers
# ═══════════════════════════════════════════════════
def now_iso() -> str:
    return datetime.now().isoformat()


def hours_later_iso(hours: int) -> str:
    return (datetime.now() + timedelta(hours=hours)).isoformat()


def minutes_later_iso(minutes: int) -> str:
    return (datetime.now() + timedelta(minutes=minutes)).isoformat()


def format_duration_ar(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} دقيقة"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} ساعة"
    days = hours // 24
    return f"{days} يوم"
