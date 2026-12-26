# Admin/chat_html_exporter.py

import os
import io
import base64
import json
import zipfile
import html as html_module
from datetime import datetime
from aiogram import Bot

from database import (
    get_chat_session,
    get_chat_messages,
    get_user,
    get_order,
    get_all_chat_sessions_by_order,
)


MAX_HTML_SIZE = 45 * 1024 * 1024


# ═══════════════════════════════════════════════════
#  Constants
# ═══════════════════════════════════════════════════
STATUS_AR_MAP = {
    'pending': '⏳ بانتظار الموافقة',
    'active': '🟢 نشطة',
    'paused': '⏸️ معلقة',
    'postponed': '⏸️ مؤجلة',
    'awaiting_both': '⏰ انتظار الطرفين',
    'ended': '🛑 منتهية',
    'cancelled': '❌ ملغاة',
    'timeout_alerted': '⚠️ انتهت (عدم رد)',
    'stuck_alerted': '⚠️ انتهت (عدم اتفاق)',
}

COMMON_CSS = """
    * { box-sizing: border-box; }
    body {
        font-family: 'Segoe UI', Tahoma, Arial, sans-serif;
        background: #0e1621; color: #e6e6e6;
        margin: 0; padding: 20px; direction: rtl;
    }
    .container { max-width: 900px; margin: 0 auto; }
    .header {
        background: #17212b; border-radius: 12px;
        padding: 20px; margin-bottom: 20px;
        border: 1px solid #2b3a4a;
    }
    .header h1 { margin: 0 0 12px 0; color: #5eb5f7; font-size: 22px; }
    .header-info { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 14px; }
    .header-info div { padding: 4px 0; }
    .header-info b { color: #8fa8c0; }
    .messages { display: flex; flex-direction: column; gap: 12px; }
    .msg {
        max-width: 78%; padding: 10px 14px;
        border-radius: 12px; word-wrap: break-word;
        position: relative;
    }
    .msg-client { align-self: flex-start; background: #182533; border-right: 3px solid #5eb5f7; }
    .msg-staff { align-self: flex-end; background: #2b5278; border-left: 3px solid #7ab8e8; }
    .msg-sender { font-size: 12px; color: #8fa8c0; margin-bottom: 4px; font-weight: bold; }
    .msg-time { font-size: 11px; color: #7a8b9a; margin-top: 6px; text-align: left; }
    .msg-content { font-size: 14px; line-height: 1.5; white-space: pre-wrap; }
    .msg-content img { max-width: 100%; border-radius: 8px; margin-top: 6px; display: block; }
    .msg-content video { max-width: 100%; border-radius: 8px; margin-top: 6px; display: block; }
    .msg-content audio { margin-top: 6px; width: 100%; }
    .msg-content a.file-link {
        display: inline-block; background: rgba(255,255,255,0.1);
        color: #5eb5f7; padding: 8px 14px; border-radius: 6px;
        text-decoration: none; margin-top: 6px;
    }
    .msg-content a.file-link:hover { background: rgba(255,255,255,0.2); }
    .msg-caption { font-size: 13px; color: #c9d6e2; margin-top: 4px; }
    .msg-meta { font-size: 11px; color: #d49b3b; margin-top: 6px; font-style: italic; }
    .empty { text-align: center; color: #7a8b9a; padding: 40px; }
    .footer { text-align: center; color: #5a6a7a; font-size: 12px; margin-top: 30px; padding: 20px; }
    .session-section {
        background: #131c26; border-radius: 12px;
        padding: 18px; margin-bottom: 24px;
        border: 1px solid #1e2d3d;
        border-right: 4px solid #5eb5f7;
    }
    .session-header {
        background: #1a2733; border-radius: 8px;
        padding: 12px 16px; margin-bottom: 16px;
        border: 1px dashed #2b3a4a;
    }
    .session-header h2 { margin: 0 0 8px 0; color: #7ab8e8; font-size: 18px; }
    .session-meta {
        display: grid; grid-template-columns: 1fr 1fr 1fr;
        gap: 8px; font-size: 13px;
    }
    .session-meta b { color: #8fa8c0; }
    .empty-session { text-align: center; color: #7a8b9a; padding: 20px; font-style: italic; }
    .session-divider {
        text-align: center; color: #5a6a7a;
        font-size: 12px; margin: 20px 0;
        font-weight: bold;
    }
"""


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
def _escape(text) -> str:
    return html_module.escape(str(text or ''), quote=True)


def _format_dt(iso_str) -> str:
    return str(iso_str)[:16].replace('T', ' ') if iso_str else ''


def _safe_name(user) -> str:
    if not user:
        return 'مجهول'
    return user.get('name') or ('مجهولة' if user.get('gender') == 'امرأة' else 'مجهول')


async def _download_as_base64(bot: Bot, file_id: str):
    if not file_id:
        return None, 0
    try:
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        data = buf.getvalue()
        return base64.b64encode(data).decode('ascii'), len(data)
    except Exception as e:
        print(f"⚠️ download error for {file_id}: {e}")
        return None, 0


def _html_header(title: str, inner_html: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>{_escape(title)}</title>
<style>{COMMON_CSS}</style>
</head>
<body>
<div class="container">
{inner_html}
"""


def _html_footer(extra: str = "") -> str:
    extra_html = f"{extra}<br>" if extra else ""
    return f"""
<div class="footer">
    {extra_html}تم إنشاء هذا الملف تلقائيًا من بوت التليجرام 🛍️
</div>
</div>
</body>
</html>
"""


# ═══════════════════════════════════════════════════
#  Message Renderers
# ═══════════════════════════════════════════════════
async def _render_text(content, bot):
    return f'<div class="msg-content">{_escape(content.get("text", ""))}</div>'


async def _render_photo(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">📷 [تعذر تحميل الصورة]</div>'
    return f'<div class="msg-content"><img src="data:image/jpeg;base64,{b64}" alt="صورة"></div>'


async def _render_video(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">🎥 [تعذر تحميل الفيديو]</div>'
    return (
        f'<div class="msg-content"><video controls preload="metadata">'
        f'<source src="data:video/mp4;base64,{b64}" type="video/mp4"></video></div>'
    )


async def _render_voice(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">🎤 [تعذر تحميل الصوت]</div>'
    return (
        f'<div class="msg-content"><audio controls preload="metadata">'
        f'<source src="data:audio/ogg;base64,{b64}" type="audio/ogg"></audio></div>'
    )


async def _render_audio(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">🎵 [تعذر تحميل الملف الصوتي]</div>'
    return (
        f'<div class="msg-content"><audio controls preload="metadata">'
        f'<source src="data:audio/mpeg;base64,{b64}" type="audio/mpeg"></audio></div>'
    )


async def _render_document(content, bot):
    file_name = content.get('file_name', 'ملف')
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return f'<div class="msg-content">📄 [تعذر تحميل الملف: {_escape(file_name)}]</div>'
    return (
        f'<div class="msg-content"><a class="file-link" '
        f'download="{_escape(file_name)}" '
        f'href="data:application/octet-stream;base64,{b64}">📄 {_escape(file_name)}</a></div>'
    )


async def _render_sticker(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">🌟 [ملصق]</div>'
    return f'<div class="msg-content"><img src="data:image/webp;base64,{b64}" alt="ملصق" style="max-width:150px;"></div>'


async def _render_animation(content, bot):
    b64, _ = await _download_as_base64(bot, content.get('file_id', ''))
    if not b64:
        return '<div class="msg-content">🎞️ [GIF]</div>'
    return (
        f'<div class="msg-content"><video controls autoplay loop muted preload="metadata">'
        f'<source src="data:video/mp4;base64,{b64}" type="video/mp4"></video></div>'
    )


async def _render_location(content, bot):
    lat = content.get('latitude', 0)
    lon = content.get('longitude', 0)
    return (
        f'<div class="msg-content">📍 موقع: '
        f'<a href="https://maps.google.com/?q={lat},{lon}" target="_blank">{lat}, {lon}</a></div>'
    )


async def _render_contact(content, bot):
    phone = content.get('phone_number', '')
    cname = content.get('first_name', '')
    return f'<div class="msg-content">📞 جهة اتصال: {_escape(cname)} — {_escape(phone)}</div>'


async def _render_default(content, bot, msg_type):
    return f'<div class="msg-content">[{_escape(msg_type)}]</div>'


_MESSAGE_RENDERERS = {
    'text': _render_text,
    'photo': _render_photo,
    'video': _render_video,
    'voice': _render_voice,
    'audio': _render_audio,
    'document': _render_document,
    'sticker': _render_sticker,
    'animation': _render_animation,
    'location': _render_location,
    'contact': _render_contact,
}


async def _build_message_html(bot: Bot, m: dict, client_name: str, staff_name: str) -> str:
    sender_role = m['sender_role']
    sender_name = client_name if sender_role == 'client' else staff_name
    role_icon = '👤' if sender_role == 'client' else '👨‍💼'
    msg_class = 'msg-client' if sender_role == 'client' else 'msg-staff'
    msg_type = m['message_type']

    try:
        content = json.loads(m['content']) if m['content'] else {}
    except Exception:
        content = {}

    renderer = _MESSAGE_RENDERERS.get(msg_type)
    if renderer:
        inner_html = await renderer(content, bot)
    else:
        inner_html = await _render_default(content, bot, msg_type)

    caption_html = f'<div class="msg-caption">{_escape(m["caption"])}</div>' if m.get('caption') else ''
    meta_html = '<div class="msg-meta">⏳ لم تُسلَّم بعد (كانت معلقة)</div>' if m.get('delivered') == 0 else ''

    return f"""
<div class="msg {msg_class}">
    <div class="msg-sender">{role_icon} {_escape(sender_name)}</div>
    {inner_html}
    {caption_html}
    <div class="msg-time">{_format_dt(m.get('created_at'))}</div>
    {meta_html}
</div>"""


# ═══════════════════════════════════════════════════
#  Save HTML / Zip
# ═══════════════════════════════════════════════════
def _save_html_and_maybe_zip(html_content: str, base_name: str):
    export_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'exports')
    os.makedirs(export_dir, exist_ok=True)

    ts_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    file_name = f"{base_name}_{ts_str}.html"
    file_path = os.path.join(export_dir, file_name)

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    if os.path.getsize(file_path) > MAX_HTML_SIZE:
        zip_name = file_name.replace('.html', '.zip')
        zip_path = os.path.join(export_dir, zip_name)
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(file_path, arcname=file_name)
        try:
            os.remove(file_path)
        except Exception:
            pass
        return zip_path, zip_name, True

    return file_path, file_name, False


# ═══════════════════════════════════════════════════
#  Export: Single Session
# ═══════════════════════════════════════════════════
async def export_chat_to_html(bot: Bot, session_id: int):
    session = get_chat_session(session_id)
    if not session:
        return None, None, False

    messages, _ = get_chat_messages(session_id, page=0, per_page=100000)

    client_name = _safe_name(get_user(session['client_user_id']))
    staff_name = _safe_name(get_user(session['staff_user_id']))

    status_ar = STATUS_AR_MAP.get(session['status'], session['status'])

    if session.get('order_id'):
        subject_html = f"<div><b>📦 الطلب:</b> #{session['order_id']}</div>"
    elif session.get('complaint_id'):
        subject_html = f"<div><b>📝 الشكوى:</b> #{session['complaint_id']}</div>"
    else:
        subject_html = "<div><b>📦 الموضوع:</b> محادثة عامة</div>"

    header_html = f"""
<div class="header">
    <h1>💬 سجل محادثة #{session_id}</h1>
    <div class="header-info">
        {subject_html}
        <div><b>📌 الحالة:</b> {_escape(status_ar)}</div>
        <div><b>👤 العميل:</b> {_escape(client_name)} (ID: {session['client_user_id']})</div>
        <div><b>👨‍💼 الموظف:</b> {_escape(staff_name)} (ID: {session['staff_user_id']})</div>
        <div><b>🕐 بدأت:</b> {_format_dt(session.get('created_at'))}</div>
        <div><b>🔄 آخر تحديث:</b> {_format_dt(session.get('updated_at'))}</div>
        <div><b>📨 عدد الرسائل:</b> {len(messages)}</div>
        <div><b>📅 تم التصدير:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
    </div>
</div>
<div class="messages">
"""

    parts = [_html_header(f"سجل محادثة #{session_id}", header_html)]

    if not messages:
        parts.append('<div class="empty">لا توجد رسائل في هذه الجلسة</div>')
    else:
        for m in messages:
            parts.append(await _build_message_html(bot, m, client_name, staff_name))

    parts.append('</div>')
    parts.append(_html_footer())

    return _save_html_and_maybe_zip(''.join(parts), base_name=f"chat_session_{session_id}")


# ═══════════════════════════════════════════════════
#  Export: All Sessions of an Order
# ═══════════════════════════════════════════════════
async def export_order_chat_to_html(bot: Bot, order_id: int):
    sessions = get_all_chat_sessions_by_order(order_id)
    if not sessions:
        return None, None, False

    order = get_order(order_id)
    client_id = sessions[0]['client_user_id']
    staff_id = sessions[0]['staff_user_id']

    client_name = (get_user(client_id) or {}).get('name') or f"ID:{client_id}"
    staff_name = (get_user(staff_id) or {}).get('name') or f"ID:{staff_id}"

    total_messages = 0

    header_html = f"""
<div class="header">
    <h1>💬 سجل محادثات الطلب #{order_id}</h1>
    <div class="header-info">
        <div><b>📦 الطلب:</b> #{order_id}</div>
        <div><b>💵 الإجمالي:</b> {order.get('total_price', 0) if order else 0}</div>
        <div><b>👤 العميل:</b> {_escape(client_name)} (ID: {client_id})</div>
        <div><b>👨‍💼 الموظف:</b> {_escape(staff_name)} (ID: {staff_id})</div>
        <div><b>🔢 عدد الجلسات:</b> {len(sessions)}</div>
        <div><b>📅 تم التصدير:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
    </div>
</div>
"""

    parts = [_html_header(f"سجل محادثات الطلب #{order_id}", header_html)]

    for idx, session in enumerate(sessions, 1):
        session_id = session['id']
        status_ar = STATUS_AR_MAP.get(session['status'], session['status'])
        messages, _ = get_chat_messages(session_id, page=0, per_page=100000)
        total_messages += len(messages)

        parts.append(f"""
<div class="session-section">
    <div class="session-header">
        <h2>💬 المحادثة #{idx} — جلسة ID: {session_id}</h2>
        <div class="session-meta">
            <div><b>📌 الحالة:</b> {_escape(status_ar)}</div>
            <div><b>🕐 بدأت:</b> {_format_dt(session.get('created_at'))}</div>
            <div><b>🔄 آخر تحديث:</b> {_format_dt(session.get('updated_at'))}</div>
            <div><b>🎬 بدأها:</b> {'العميل' if session.get('initiator') == 'client' else 'الموظف'}</div>
            <div><b>📨 عدد الرسائل:</b> {len(messages)}</div>
            <div><b>⏸️ معلّقة بواسطة:</b> {_escape(session.get('pause_by') or 'لا أحد')}</div>
        </div>
    </div>
    <div class="messages">
""")

        if not messages:
            parts.append('<div class="empty-session">لا توجد رسائل في هذه المحادثة</div>')
        else:
            for m in messages:
                parts.append(await _build_message_html(bot, m, client_name, staff_name))

        parts.append('</div></div>')

        if idx < len(sessions):
            parts.append('<div class="session-divider">━━━━━━ ⬇️ المحادثة التالية ⬇️ ━━━━━━</div>')

    parts.append(_html_footer(
        extra=f"إجمالي الجلسات: {len(sessions)} | إجمالي الرسائل: {total_messages}"
    ))

    return _save_html_and_maybe_zip(''.join(parts), base_name=f"order_{order_id}_chat")
