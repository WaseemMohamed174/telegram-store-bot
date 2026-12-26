# Admin/chat_logs.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
import os

from database import (
    get_all_chat_sessions,
    get_chat_sessions_count_by_status,
    get_chat_session,
    get_user,
    get_session_subject_ar,
)

from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.fuzzy import fuzzy_filter

router = Router()

BACK_CB = "MainList:التقارير 📊"
PER_PAGE_SESSIONS = 8
DEFAULT_SORT = "newest"
DEFAULT_STATUS = "all"

STATUS_AR = {
    'pending': '⏳ بانتظار الموافقة',
    'active': '🟢 نشطة',
    'paused': '⏸️ معلقة',
    'postponed': '⏸️ مؤجلة',
    'awaiting_both': '⏰ في انتظار الطرفين',
    'ended': '🛑 منتهية',
    'cancelled': '❌ ملغاة',
    'timeout_alerted': '⚠️ انتهت (عدم رد)',
    'stuck_alerted': '⚠️ انتهت (عدم اتفاق)',
}

STATUS_EMOJI = {
    'pending': '⏳',
    'active': '🟢',
    'paused': '⏸️',
    'postponed': '⏸️',
    'awaiting_both': '⏰',
    'ended': '🛑',
    'cancelled': '❌',
    'timeout_alerted': '⚠️',
    'stuck_alerted': '⚠️',
}


class ChatLogsActions(StatesGroup):
    waiting_for_search = State()


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
def _safe_name(user) -> str:
    if not user:
        return 'مجهول'
    return user.get('name') or ('مجهولة' if user.get('gender') == 'امرأة' else 'مجهول')


def _client_name_of(session) -> str:
    user = get_user(session['client_user_id'])
    return (user.get('name') if user else '') or ''


def _staff_name_of(session) -> str:
    user = get_user(session['staff_user_id'])
    return (user.get('name') if user else '') or ''


def _filter_sessions(sessions, query: str) -> list:
    return fuzzy_filter(
        sessions,
        query,
        [
            lambda s: s.get('id'),
            _client_name_of,
            _staff_name_of,
            lambda s: get_session_subject_ar(s),
        ],
    )


def _build_filter_rows(status_filter: str, sort_by: str) -> list:
    def _fbtn(label, key, active):
        prefix = "🟢 " if active else ""
        return (f"{prefix}{label}", f"chat_logs_filter:{key}:{sort_by}:0")

    return [
        [
            _fbtn("الكل", "all", status_filter == 'all'),
            _fbtn("نشطة", "active", status_filter == 'active'),
            _fbtn("بانتظار الموافقة", "pending", status_filter == 'pending'),
        ],
        [
            _fbtn("معلقة", "paused", status_filter == 'paused'),
            _fbtn("منتهية", "ended", status_filter == 'ended'),
            _fbtn("ملغاة", "cancelled", status_filter == 'cancelled'),
        ],
    ]


# ═══════════════════════════════════════════════════
#  Chat Logs List
# ═══════════════════════════════════════════════════
async def show_chat_logs_list(event, status_filter: str = 'all',
                              page: int = 0, edit: bool = False,
                              sort_by: str = DEFAULT_SORT, query: str = None):
    sessions, _ = get_all_chat_sessions(
        status_filter=status_filter, page=0, per_page=100000
    )
    sessions = _filter_sessions(sessions, query)

    if sort_by == 'newest':
        sessions = sorted(sessions, key=lambda x: x.get('updated_at') or '', reverse=True)
    elif sort_by == 'oldest':
        sessions = sorted(sessions, key=lambda x: x.get('updated_at') or '')

    total = len(sessions)
    counts = get_chat_sessions_count_by_status()

    total_pages = max(1, (total + PER_PAGE_SESSIONS - 1) // PER_PAGE_SESSIONS)
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE_SESSIONS
    page_sessions = sessions[start:start + PER_PAGE_SESSIONS]

    active = counts.get('active', 0)
    pending = counts.get('pending', 0)
    paused = counts.get('paused', 0) + counts.get('postponed', 0)
    awaiting = counts.get('awaiting_both', 0)
    ended = counts.get('ended', 0) + counts.get('cancelled', 0)
    total_all = counts.get('all', 0)

    text = (
        "📬 <b>سجل المحادثات</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🟢 <b>نشطة:</b> {active}\n"
        f"⏳ <b>بانتظار الموافقة:</b> {pending}\n"
        f"⏸️ <b>معلقة/مؤجلة:</b> {paused}\n"
        f"⏰ <b>انتظار الطرفين:</b> {awaiting}\n"
        f"🛑 <b>منتهية/ملغاة:</b> {ended}\n\n"
        f"📊 <b>الإجمالي:</b> {total_all}\n"
    )
    if query:
        text += f"\n🔍 <b>بحث:</b> <code>{query}</code>\n📊 <b>النتائج:</b> {total}"
    text += "\n\n💡 <i>اختر جلسة من الأزرار أدناه لعرض تفاصيلها.</i>"

    item_buttons = [
        (f"{STATUS_EMOJI.get(s['status'], '❔')} جلسة #{s['id']} ({get_session_subject_ar(s)})",
         f"chat_logs_view:{s['id']}:0")
        for s in page_sessions
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"chat_logs_filter:{status_filter}:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"chat_logs_filter:{status_filter}:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="chat_logs_search",
        sort_cb="chat_logs_sort",
        extra_rows=_build_filter_rows(status_filter, sort_by),
        home_cb="main:home",
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")]
    ])

    await safe_render_or_edit(event, text, markup, edit=edit, rtl=True)


# ═══════════════════════════════════════════════════
#  Chat Session Log
# ═══════════════════════════════════════════════════
async def show_chat_session_log(event, session_id: int, page: int = 0, edit: bool = False):
    session = get_chat_session(session_id)
    if not session:
        if isinstance(event, types.CallbackQuery):
            await event.answer("⚠️ الجلسة غير موجودة.", show_alert=True)
        return

    client_name = _safe_name(get_user(session['client_user_id']))
    staff_name = _safe_name(get_user(session['staff_user_id']))
    subject = get_session_subject_ar(session)

    text = (
        f"💬 <b>جلسة #{session_id}</b>\n"
        f"📦 {subject}\n"
        f"👤 العميل: {client_name}\n"
        f"👨‍💼 الموظف: {staff_name}\n"
        f"📌 الحالة: {STATUS_AR.get(session['status'], session['status'])}\n"
        f"🕐 بدأت: {(session.get('created_at') or '')[:16].replace('T', ' ')}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📥 <b>تصدير HTML</b>\n"
        f"صدّر كل محادثات الطلب في ملف HTML واحد (يشمل الصور والفيديو والصوت).\n"
        f"لو الحجم كبير، هيتحوّل تلقائياً إلى ZIP.\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 تصدير HTML", callback_data=f"chat_logs_export:{session_id}")],
        [InlineKeyboardButton(text="🔙 رجوع للسجل", callback_data="chat_logs_back_to_list")],
    ])

    await safe_render_or_edit(event, text, markup, edit=edit)


# ═══════════════════════════════════════════════════
#  Handlers
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "chat_logs_open")
async def chat_logs_open_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_chat_logs_list(callback, 'all', 0, edit=False)


@router.callback_query(F.data.startswith("chat_logs_filter:"))
async def chat_logs_filter_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    status = parts[1]
    if len(parts) == 4:
        sort_by = parts[2]
        page = int(parts[3])
    else:
        sort_by = DEFAULT_SORT
        page = int(parts[2])
    await show_chat_logs_list(callback, status, page, edit=True, sort_by=sort_by)


@router.callback_query(F.data == "chat_logs_back_to_list")
async def chat_logs_back_to_list(callback: types.CallbackQuery):
    await show_chat_logs_list(callback, DEFAULT_STATUS, 0, edit=True, sort_by=DEFAULT_SORT)


@router.callback_query(F.data.startswith("chat_logs_view:"))
async def chat_logs_view_handler(callback: types.CallbackQuery):
    _, session_id_str, page_str = callback.data.split(":")
    await show_chat_session_log(callback, int(session_id_str), int(page_str), edit=True)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "chat_logs_search")
async def chat_logs_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(ChatLogsActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل رقم الجلسة أو اسم العميل أو الموظف:",
        cancel_cb="chat_logs_search_cancel",
    )


@router.message(ChatLogsActions.waiting_for_search)
async def chat_logs_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    await state.clear()
    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_chat_logs_list(message, DEFAULT_STATUS, 0, edit=False)
        return
    await show_chat_logs_list(message, DEFAULT_STATUS, 0, edit=False, query=query)


@router.callback_query(F.data == "chat_logs_search_cancel")
async def chat_logs_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_chat_logs_list(callback, DEFAULT_STATUS, 0, edit=True)


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "chat_logs_sort")
async def chat_logs_sort_handler(callback: types.CallbackQuery):
    kb = build_sort_keyboard(SORT_DATE, "chat_logs_sort_by", "chat_logs_back_to_list")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chat_logs_sort_by:"))
async def chat_logs_sort_by_handler(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_chat_logs_list(callback, DEFAULT_STATUS, 0, edit=True, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Export to HTML
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_logs_export:"))
async def chat_logs_export_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer("⚠️ الجلسة غير موجودة.", show_alert=True)
        return

    order_id = session.get('order_id')
    await callback.answer("⏳ جاري التجهيز...", show_alert=False)

    loading_msg = await callback.message.answer(
        "⏳ <b>جاري تجهيز ملف التصدير...</b>\n"
        "هيتم تصدير <b>كل محادثات الطلب</b> في ملف واحد.\n"
        "قد يستغرق بعض الوقت حسب حجم الوسائط (صور/فيديو/صوت).",
        parse_mode="HTML",
    )

    file_path = None
    file_name = None
    is_zip = False

    try:
        if order_id:
            from Admin.chat_html_exporter import export_order_chat_to_html
            file_path, file_name, is_zip = await export_order_chat_to_html(callback.bot, order_id)
        else:
            from Admin.chat_html_exporter import export_chat_to_html
            file_path, file_name, is_zip = await export_chat_to_html(callback.bot, session_id)
    except Exception as e:
        print(f"⚠️ export error: {e}")
        try:
            await loading_msg.edit_text(f"⚠️ حدث خطأ أثناء التصدير:\n<code>{e}</code>", parse_mode="HTML")
        except Exception:
            pass
        return

    if not file_path or not os.path.exists(file_path):
        try:
            await loading_msg.edit_text("⚠️ تعذر إنشاء ملف التصدير.")
        except Exception:
            pass
        return

    try:
        await loading_msg.delete()
    except Exception:
        pass

    caption = (
        f"📥 <b>سجل محادثات الطلب #{order_id}</b>\n" if order_id
        else f"📥 <b>سجل المحادثة #{session_id}</b>\n"
    )
    caption += (
        "📎 ملف ZIP — فك الضغط ثم افتح ملف HTML في المتصفح."
        if is_zip
        else "📄 افتح الملف في المتصفح لرؤية الصور والفيديو والصوت."
    )

    try:
        await callback.message.answer_document(
            document=FSInputFile(file_path, filename=file_name),
            caption=caption,
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ send error: {e}")
        try:
            await callback.message.answer(f"⚠️ فشل إرسال الملف: <code>{e}</code>", parse_mode="HTML")
        except Exception:
            pass
    finally:
        try:
            os.remove(file_path)
        except Exception:
            pass

    await show_chat_session_log(callback, session_id, 0, edit=False)