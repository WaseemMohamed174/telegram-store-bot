# Admin/complaints.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from database import (
    get_complaints_by_status,
    get_complaint_by_id,
    update_complaint_status,
    delete_complaint,
    get_user,
    update_complaint_tracking,
)
from shared.permissions import require_perm
from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, sort_by_date, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.fuzzy import fuzzy_filter

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:الشكاوى 📝"
DEFAULT_SORT = "newest"

STATUS_AR = {
    "new": "🆕 جديدة",
    "in_progress": "⏳ قيد المعالجة",
    "resolved": "✅ محلولة",
}

COMPLAINTS_INTRO = {
    "new": (
        "🆕 <b>الشكاوى الجديدة</b>\n\n"
        "الشكاوى الجديدة اللتي لسه محتاجة مراجعة ورد من الإدارة."
    ),
    "in_progress": (
        "⏳ <b>الشكاوى قيد المعالجة</b>\n\n"
        "الشكاوى اللتي جاري العمل عليها حاليًا."
    ),
    "resolved": (
        "✅ <b>الشكاوى المحلولة</b>\n\n"
        "الشكاوى اللتي تم حلها بنجاح."
    ),
}


class ComplaintActions(StatesGroup):
    waiting_for_search = State()


# ═══════════════════════════════════════════════════
#  Complaints List
# ═══════════════════════════════════════════════════
async def show_complaints_list(event, status: str, page: int = 0, edit: bool = True,
                                sort_by: str = DEFAULT_SORT, query: str = None):
    complaints = get_complaints_by_status(status)

    if query:
        complaints = fuzzy_filter(
            complaints,
            query,
            ['id', 'user_name', 'user_phone', 'text'],
        )

    complaints = sort_by_date(complaints, sort_by, date_key='created_at')

    total_pages = ceil(len(complaints) / PER_PAGE) if complaints else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = complaints[start:start + PER_PAGE]

    intro = COMPLAINTS_INTRO.get(status, "📋 <b>الشكاوى</b>")

    if query:
        text = intro + f"\n\n🔍 <b>بحث:</b> <code>{query}</code>\n📊 <b>النتائج:</b> {len(complaints)}"
    elif not complaints:
        text = intro + "\n\n📭 <i>لا توجد شكاوى في هذه القائمة حالياً.</i>"
    else:
        text = intro + f"\n\n📊 <b>إجمالي الشكاوى:</b> {len(complaints)}"

    item_buttons = [
        (f"#{c['id']} - {c.get('user_name') or 'غير معروف'}", f"complaint_view:{c['id']}")
        for c in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"complaints_page:{status}:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"complaints_page:{status}:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb=f"complaints_search:{status}",
        sort_cb=f"complaints_sort:{status}",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 بحث", callback_data=f"complaints_search:{status}"),
            InlineKeyboardButton(text="🔽 فرز", callback_data=f"complaints_sort:{status}"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)]
    ])

    await safe_render_or_edit(event, text, markup, edit=edit)


@router.callback_query(F.data.startswith("complaints_page:"))
async def complaints_page(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    status = parts[1]
    if len(parts) == 4:
        sort_by = parts[2]
        page = int(parts[3])
    else:
        sort_by = DEFAULT_SORT
        page = int(parts[2])
    await show_complaints_list(callback, status, page=page, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("complaints_search:"))
async def complaints_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    status = callback.data.split(":", 1)[1]
    await state.update_data(search_status=status)
    await state.set_state(ComplaintActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل رقم الشكوى أو اسم العميل أو هاتفه أو نص الشكوى:",
        cancel_cb=f"complaints_search_cancel:{status}",
    )


@router.message(ComplaintActions.waiting_for_search)
async def complaints_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    data = await state.get_data()
    status = data.get('search_status', 'new')
    await state.clear()

    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_complaints_list(message, status, page=0, edit=False)
        return
    await show_complaints_list(message, status, page=0, edit=False, query=query)


@router.callback_query(F.data.startswith("complaints_search_cancel:"))
async def complaints_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    status = callback.data.split(":", 1)[1]
    await state.clear()
    await show_complaints_list(callback, status, page=0, edit=True)


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("complaints_sort:"))
async def complaints_sort_handler(callback: types.CallbackQuery):
    status = callback.data.split(":", 1)[1]
    kb = build_sort_keyboard(SORT_DATE, f"complaints_sort_by:{status}", f"complaints_back_to_list:{status}")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("complaints_back_to_list:"))
async def complaints_back_to_list(callback: types.CallbackQuery):
    status = callback.data.split(":", 1)[1]
    await show_complaints_list(callback, status, page=0, edit=True)


@router.callback_query(F.data.startswith("complaints_sort_by:"))
async def complaints_sort_by_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    status = parts[1]
    sort_by = parts[2]
    await show_complaints_list(callback, status, page=0, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Complaint Details
# ═══════════════════════════════════════════════════
async def show_complaint_details(callback: types.CallbackQuery, complaint_id: int):
    complaint = get_complaint_by_id(complaint_id)
    if not complaint:
        await callback.answer("الشكوى غير موجودة.", show_alert=True)
        return

    status = complaint['status']
    status_ar = STATUS_AR.get(status, status)

    user = get_user(complaint['user_id'])
    user_name = user.get('name', 'غير معروف') if user else 'غير معروف'
    user_phone = user.get('phone', 'غير محدد') if user else 'غير محدد'

    text = (
        f"<b>📝 تفاصيل الشكوى #{complaint['id']}</b>\n\n"
        f"👤 <b>العميل:</b> {user_name}\n"
        f"📞 <b>الهاتف:</b> {user_phone}\n"
        f"📅 <b>التاريخ:</b> {complaint['created_at']}\n"
        f"📌 <b>الحالة:</b> {status_ar}\n\n"
        f"<b>📄 نص الشكوى:</b>\n{complaint['text']}"
    )

    kb = InlineKeyboardBuilder()

    if status != "resolved":
        kb.button(
            text="💬 فتح محادثة وسيطة",
            callback_data=f"chat_open:complaint:{complaint_id}"
        )

    if status == "new":
        kb.button(text="⏳ تحويل إلى قيد المعالجة", callback_data=f"complaint_set_status:{complaint_id}:in_progress")
        kb.button(text="✅ تحويل إلى محلولة", callback_data=f"complaint_set_status:{complaint_id}:resolved")
    elif status == "in_progress":
        kb.button(text="✅ تحويل إلى محلولة", callback_data=f"complaint_set_status:{complaint_id}:resolved")

    kb.button(text="🔙 رجوع للشكاوى", callback_data=f"complaints_back_to_list:{status}")
    kb.adjust(1)

    await callback.message.edit_text(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Status Filter Entries
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "جديدة 🆕:A")
@require_perm("complaints")
async def complaints_new_handler(callback: types.CallbackQuery):
    await show_complaints_list(callback, "new", page=0)


@router.callback_query(F.data == "قيد المعالجة ⏳:A")
@require_perm("complaints")
async def complaints_in_progress_handler(callback: types.CallbackQuery):
    await show_complaints_list(callback, "in_progress", page=0)


@router.callback_query(F.data == "محلولة ✅:A")
@require_perm("complaints")
async def complaints_resolved_handler(callback: types.CallbackQuery):
    await show_complaints_list(callback, "resolved", page=0)


# ═══════════════════════════════════════════════════
#  Complaint Actions
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("complaint_view:"))
async def complaint_view(callback: types.CallbackQuery):
    await show_complaint_details(callback, int(callback.data.split(":")[1]))


@router.callback_query(F.data.startswith("complaint_set_status:"))
async def complaint_set_status(callback: types.CallbackQuery):
    _, complaint_id_str, new_status = callback.data.split(":")
    complaint_id = int(complaint_id_str)

    update_complaint_status(complaint_id, new_status)
    if new_status == 'in_progress':
        update_complaint_tracking(complaint_id, 'processed_by_user_id', callback.from_user.id)
    elif new_status == 'resolved':
        update_complaint_tracking(complaint_id, 'resolved_by_user_id', callback.from_user.id)

    await callback.answer(f"✅ تم تحويل الشكوى إلى {STATUS_AR.get(new_status, new_status)}")
    await show_complaint_details(callback, complaint_id)


# ═══════════════════════════════════════════════════
#  Approve / Reject (from admin group)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("approve_complaint:"))
async def approve_complaint(callback: types.CallbackQuery):
    complaint_id = int(callback.data.split(":")[1])
    complaint = get_complaint_by_id(complaint_id)
    if not complaint:
        await callback.answer("الشكوى غير موجودة.", show_alert=True)
        return

    user_id = callback.from_user.id

    update_complaint_status(complaint_id, 'new')
    update_complaint_tracking(complaint_id, 'processed_by_user_id', user_id)

    try:
        await callback.bot.send_message(
            chat_id=complaint['user_id'],
            text=(
                f"✅ <b>تمت الموافقة على شكواك رقم #{complaint_id}</b>\n"
                f"حالتها الآن: 🆕 جديدة\n"
                f"سيتم مراجعتها من قبل الإدارة."
            ),
            parse_mode="HTML",
            reply_to_message_id=complaint.get('client_message_id'),
        )
    except Exception as e:
        print(f"Could not notify client {complaint['user_id']} about approval: {e}")

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'
    try:
        await callback.message.edit_text(
            callback.message.text + f"\n\n✅ <b>تمت الموافقة بواسطة:</b> {admin_name}",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not edit admin group message: {e}")

    open_chat_btn = InlineKeyboardButton(
        text="💬 فتح محادثة مع العميل",
        callback_data=f"chat_open:complaint:{complaint_id}"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[[open_chat_btn]])
    try:
        await callback.bot.send_message(
            chat_id=user_id,
            text=f"✅ تمت الموافقة على الشكوى #{complaint_id}.",
            reply_markup=markup,
        )
    except Exception as e:
        print(f"Could not DM admin {user_id} about approval: {e}")

    await callback.answer("تمت الموافقة على الشكوى ✅")


@router.callback_query(F.data.startswith("reject_complaint:"))
async def reject_complaint(callback: types.CallbackQuery):
    complaint_id = int(callback.data.split(":")[1])
    complaint = get_complaint_by_id(complaint_id)
    if not complaint:
        await callback.answer("الشكوى غير موجودة.", show_alert=True)
        return

    user_id = callback.from_user.id

    delete_complaint(complaint_id)

    try:
        await callback.bot.send_message(
            chat_id=complaint['user_id'],
            text=(
                f"❌ <b>تم رفض شكواك رقم #{complaint_id}</b>\n"
                f"نأسف لإزعاجك. إذا كان لديك استفسار آخر يمكنك التواصل معنا."
            ),
            parse_mode="HTML",
            reply_to_message_id=complaint.get('client_message_id'),
        )
    except Exception as e:
        print(f"Could not notify client {complaint['user_id']} about rejection: {e}")

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'
    try:
        await callback.message.edit_text(
            callback.message.text + f"\n\n❌ <b>تم رفض الشكوى بواسطة:</b> {admin_name}",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not edit admin group message: {e}")

    open_chat_btn = InlineKeyboardButton(
        text="💬 فتح محادثة مع العميل",
        callback_data=f"chat_open:complaint:{complaint_id}"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[[open_chat_btn]])
    try:
        await callback.bot.send_message(
            chat_id=user_id,
            text=f"❌ تم رفض الشكوى #{complaint_id}.",
            reply_markup=markup,
        )
    except Exception as e:
        print(f"Could not DM admin {user_id} about rejection: {e}")

    await callback.answer("تم رفض الشكوى ❌")