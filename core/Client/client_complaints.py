# Client/client_complaints.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from database import (
    add_complaint,
    get_complaints_by_user,
    get_complaint_by_id,
    get_setting,
    get_user,
)

from shared.moderation import guard_text, REJECTION_MSG
from Anonymous.registration import RegistrationStates
from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.main_menu import send_main_menu_to_user

router = Router()

STATUS_AR = {
    "pending_approval": "⏳ بانتظار الموافقة",
    "new": "🆕 جديدة",
    "in_progress": "⏳ قيد المعالجة",
    "resolved": "✅ محلولة",
    "rejected": "❌ مرفوضة",
}


class ComplaintStates(StatesGroup):
    waiting_for_text = State()


OPEN_STATUSES = ('pending_approval', 'new', 'in_progress')


# ═══════════════════════════════════════════════════
#  Complaints Menu
# ═══════════════════════════════════════════════════
async def show_client_complaints(event, edit: bool = False):
    user_id = event.from_user.id
    all_complaints = [c for c in get_complaints_by_user(user_id) if c['status'] != 'rejected']
    open_count = sum(1 for c in all_complaints if c['status'] in OPEN_STATUSES)
    resolved_count = sum(1 for c in all_complaints if c['status'] == 'resolved')

    text = (
        "📝 <b>الشكاوى</b>\n\n"
        "تابع شكاويك السابقة أو افتح شكوى جديدة.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>إجمالي شكاويك:</b> {len(all_complaints)}\n"
        f"   • 🆕 مفتوحة: {open_count}\n"
        f"   • ✅ محلولة: {resolved_count}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🆕 شكاوى مفتوحة", callback_data="client_complaints_open:0"),
            InlineKeyboardButton(text="✅ شكاوى محلولة", callback_data="client_complaints_resolved:0"),
        ],
        [InlineKeyboardButton(text="➕ إضافة شكوى جديدة", callback_data="client_complaint_add")],
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")],
    ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            try:
                await event.message.edit_text(to_rtl(text), reply_markup=kb, parse_mode="HTML")
            except Exception:
                await event.message.answer(to_rtl(text), reply_markup=kb, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=kb, parse_mode="HTML")
        

# ═══════════════════════════════════════════════════
#  Complaints List by Status
# ═══════════════════════════════════════════════════
async def _show_complaints_sublist(event, kind: str, page: int = 0, edit: bool = False):
    user_id = event.from_user.id
    all_complaints = [c for c in get_complaints_by_user(user_id) if c['status'] != 'rejected']

    if kind == 'open':
        complaints = [c for c in all_complaints if c['status'] in OPEN_STATUSES]
        title = "🆕 شكاوى مفتوحة"
        intro = "الشكاوى المفتوحة اللي جاري مراجعتها أو لسه محتاجة رد."
    else:
        complaints = [c for c in all_complaints if c['status'] == 'resolved']
        title = "✅ شكاوى محلولة"
        intro = "الشكاوى اللي تم حلها بنجاح."

    PER_PAGE = 5
    total_pages = ceil(len(complaints) / PER_PAGE) if complaints else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = complaints[start:start + PER_PAGE]

    text = f"{title}\n\n{intro}\n\n━━━━━━━━━━━━━━━━━━━━\n📊 <b>العدد:</b> {len(complaints)}"

    item_buttons = [
        (f"#{comp['id']} - {STATUS_AR.get(comp['status'], comp['status'])}",
         f"client_complaint_view:{comp['id']}")
        for comp in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"client_complaints_{kind}_page:{page-1}" if page > 0 else None,
        next_cb=f"client_complaints_{kind}_page:{page+1}" if page < total_pages - 1 else None,
        extra_rows=[[("➕ إضافة شكوى جديدة", "client_complaint_add")]],
        back_cb="client_complaints_menu",
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ إضافة شكوى جديدة", callback_data="client_complaint_add")],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="client_complaints_menu")],
    ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "client_complaints_menu")
async def client_complaints_menu(callback: types.CallbackQuery):
    await show_client_complaints(callback, edit=True)


@router.callback_query(F.data.startswith("client_complaints_open:"))
async def client_complaints_open(callback: types.CallbackQuery):
    page = int(callback.data.split(":")[1])
    await _show_complaints_sublist(callback, 'open', page=page, edit=True)


@router.callback_query(F.data.startswith("client_complaints_resolved:"))
async def client_complaints_resolved(callback: types.CallbackQuery):
    page = int(callback.data.split(":")[1])
    await _show_complaints_sublist(callback, 'resolved', page=page, edit=True)


@router.callback_query(F.data.startswith("client_complaints_open_page:"))
async def client_complaints_open_page(callback: types.CallbackQuery):
    await _show_complaints_sublist(callback, 'open', page=int(callback.data.split(":")[1]), edit=True)


@router.callback_query(F.data.startswith("client_complaints_resolved_page:"))
async def client_complaints_resolved_page(callback: types.CallbackQuery):
    await _show_complaints_sublist(callback, 'resolved', page=int(callback.data.split(":")[1]), edit=True)


@router.callback_query(F.data == "client_complaints_back_to_main")
async def client_complaints_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        callback.bot,
        callback.from_user.id,
        name=callback.from_user.first_name,
        edit_message=callback.message,
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Add Complaint
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_complaint_add")
async def start_add_complaint(callback: types.CallbackQuery, state: FSMContext):
    user = get_user(callback.from_user.id)

    if not user or not user.get('name') or not user.get('phone'):
        await state.update_data(next_action='complaint')
        await state.set_state(RegistrationStates.waiting_for_name)
        await callback.message.edit_text(
            "📝 <b>قبل إرسال الشكوى، محتاجين نسجل بياناتك الأساسية.</b>\n\n"
            "👤 <b>الخطوة 1/4: أرسل اسمك الكامل:</b>",
            parse_mode="HTML"
        )
        await callback.answer()
        return

    await state.set_state(ComplaintStates.waiting_for_text)
    await callback.message.edit_text(
        "✍️ <b>أرسل نص الشكوى وسيتم إرسالها للإدارة للمراجعة.</b>\n"
        "يمكنك كتابة التفاصيل بحرية.",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(ComplaintStates.waiting_for_text)
async def receive_complaint_text(message: types.Message, state: FSMContext):
    text = message.text.strip()
    if not text:
        await message.answer("⚠️ نص الشكوى لا يمكن أن يكون فارغًا، أرسل مرة أخرى.")
        return

    if not await guard_text(message.bot, message.from_user.id, text, "الشكاوى"):
        await message.answer(REJECTION_MSG)
        return

    user_id = message.from_user.id
    user = get_user(user_id)

    complaint_id = add_complaint(user_id, text, status='pending_approval', client_message_id=message.message_id)

    await state.clear()
    await message.answer(
        f"✅ <b>تم إرسال شكواك للإدارة بنجاح.</b>\n"
        f"رقم الشكوى: #{complaint_id}\n"
        f"سيتم مراجعتها وسيظهر حالتها في قائمة شكاويك.",
        parse_mode="HTML"
    )

    admin_group_id_str = get_setting('admin_group_id')
    if admin_group_id_str:
        complaint = get_complaint_by_id(complaint_id)
        if complaint:
            if user:
                user_details = (
                    f"👤 <b>الاسم:</b> {user.get('name', 'غير محدد')}\n"
                    f"📞 <b>الهاتف:</b> {user.get('phone', 'غير محدد')}\n"
                    f"📍 <b>الموقع:</b> {user.get('location', 'غير محدد')}\n"
                    f"⚧ <b>الجنس:</b> {user.get('gender', 'غير محدد')}\n"
                    f"💰 <b>الرصيد:</b> {user.get('credit_balance', 0)}\n"
                    f"🎁 <b>المكافآت:</b> {user.get('rewards', 0)}\n"
                    f"🕒 <b>آخر نشاط:</b> {user.get('last_activity', 'غير محدد')}\n"
                    f"📅 <b>تاريخ التسجيل:</b> {user.get('created_at', 'غير محدد')}\n"
                )
            else:
                user_details = "👤 <b>بيانات العميل غير متوفرة</b>\n"

            admin_text = to_rtl(
                f"🆕 <b>شكوى جديدة بانتظار الموافقة #{complaint_id}</b>\n\n"
                f"{user_details}\n"
                f"📅 <b>تاريخ الشكوى:</b> {complaint['created_at']}\n\n"
                f"<b>📄 نص الشكوى:</b>\n{complaint['text']}"
            )

            kb = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ الموافقة", callback_data=f"approve_complaint:{complaint_id}"),
                    InlineKeyboardButton(text="❌ رفض", callback_data=f"reject_complaint:{complaint_id}")
                ]
            ])

            try:
                await message.bot.send_message(chat_id=int(admin_group_id_str), text=admin_text, reply_markup=kb, parse_mode="HTML")
            except Exception as e:
                print(f"Could not send complaint to admin group: {e}")

    await show_client_complaints(message)

# ═══════════════════════════════════════════════════
#  View Complaint
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_complaint_view:"))
async def view_client_complaint(callback: types.CallbackQuery):
    complaint_id = int(callback.data.split(":")[1])
    complaint = get_complaint_by_id(complaint_id)

    if not complaint or complaint['status'] == 'rejected':
        await callback.answer("الشكوى غير موجودة.", show_alert=True)
        return

    status = STATUS_AR.get(complaint['status'], complaint['status'])
    text = (
        f"📝 <b>تفاصيل الشكوى #{complaint['id']}</b>\n\n"
        f"📌 <b>الحالة:</b> {status}\n"
        f"📅 <b>التاريخ:</b> {complaint['created_at']}\n\n"
        f"<b>📄 نص الشكوى:</b>\n{complaint['text']}"
    )

    kb = InlineKeyboardBuilder()
    if complaint['status'] not in ('rejected', 'resolved'):
        kb.button(text="💬 فتح محادثة مع الإدارة", callback_data=f"chat_open:complaint:{complaint_id}")
    kb.button(text="🔙 رجوع", callback_data="client_complaints_back")
    kb.adjust(1)

    await callback.message.edit_text(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "client_complaints_back")
async def client_complaints_back(callback: types.CallbackQuery):
    await show_client_complaints(callback, page=0)


