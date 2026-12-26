# Admin/admins.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from keyboards import build_list_keyboard
from database import (
    get_all_admins,
    get_default_admin_id,
    get_user,
    update_user_field,
)

from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, sort_by_date, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.fuzzy import fuzzy_filter

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:إدارة الفريق و العملاء 👥"
DEFAULT_SORT = "newest"


class AdminActions(StatesGroup):
    waiting_for_search = State()


# ═══════════════════════════════════════════════════
#  Admins List
# ═══════════════════════════════════════════════════
async def show_admins_list(event, page: int = 0, sort_by: str = DEFAULT_SORT, query: str = None):
    admins = get_all_admins()
    default_id = get_default_admin_id()

    default_admin = next((a for a in admins if a['user_id'] == default_id), None)
    other_admins = [a for a in admins if a['user_id'] != default_id]

    if query:
        other_admins = fuzzy_filter(other_admins, query, ['name', 'user_id', 'phone'])

    other_admins = sort_by_date(other_admins, sort_by, date_key='created_at')

    lines = ["🛡️ <b>قائمة الأدمن</b>", "━━━━━━━━━━━━━━━━━━━━"]

    if default_admin:
        name = default_admin.get('name') or 'غير معروف'
        lines.append(f"<b>{name}</b> 👑")
        lines.append(f"   └ 🆔 <code>{default_admin['user_id']}</code>")
        lines.append("   └ ⚠️ <i>الأدمن الافتراضي لا يمكن إزالته من البوت.</i>")
        lines.append("")
        lines.append("━━━━━━━━━━━━━━━━━━━━")

    if query:
        lines.append(f"\n🔍 <b>نتائج البحث عن:</b> <code>{query}</code>")
        lines.append(f"📊 <b>العدد:</b> {len(other_admins)}")
    elif other_admins:
        lines.append(f"\n📋 <b>باقي الأدمنز ({len(other_admins)}):</b>")
    else:
        lines.append("\n📭 <i>لا يوجد أدمنز آخرون.</i>")

    text = "\n".join(lines)

    total = len(other_admins)
    total_pages = ceil(total / PER_PAGE) if total else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = other_admins[start:start + PER_PAGE]

    item_buttons = [
        (f"{a.get('name') or 'غير معروف'}", f"admin_profile:{a['user_id']}")
        for a in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"admins_page:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"admins_page:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="admins_search",
        sort_cb="admins_sort",
        back_cb=BACK_CB,
    )
    if markup is None:
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🔍 بحث", callback_data="admins_search"),
                InlineKeyboardButton(text="🔽 فرز", callback_data="admins_sort"),
            ],
            [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)],
        ])

    await safe_render_or_edit(event, text, markup, edit=isinstance(event, types.CallbackQuery))


@router.callback_query(F.data == "الأدمن 👑:A")
async def admins_handler(callback: types.CallbackQuery):
    await show_admins_list(callback, page=0, sort_by=DEFAULT_SORT)


@router.callback_query(F.data.startswith("admins_page:"))
async def admins_page_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    sort_by = parts[1] if len(parts) > 1 else DEFAULT_SORT
    page = int(parts[2]) if len(parts) > 2 else 0
    await show_admins_list(callback, page=page, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "admins_search")
async def admins_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AdminActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل اسم الأدمن أو الـ ID أو رقم الهاتف:",
        cancel_cb="admins_search_cancel",
    )


@router.message(AdminActions.waiting_for_search)
async def admins_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    await state.clear()
    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_admins_list(message, page=0)
        return
    await show_admins_list(message, page=0, query=query)


@router.callback_query(F.data == "admins_search_cancel")
async def admins_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_admins_list(callback, page=0)


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "admins_sort")
async def admins_sort_handler(callback: types.CallbackQuery):
    kb = build_sort_keyboard(SORT_DATE, "admins_sort_by", "admins_back_to_list")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admins_back_to_list")
async def admins_back_to_list(callback: types.CallbackQuery):
    await show_admins_list(callback, page=0)


@router.callback_query(F.data.startswith("admins_sort_by:"))
async def admins_sort_by_handler(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_admins_list(callback, page=0, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Admin Profile
# ═══════════════════════════════════════════════════
async def show_admin_profile(event, user_id: int):
    user = get_user(user_id)
    if not user or user.get('role') != 'admin':
        msg = "الأدمن غير موجود."
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    if user_id == get_default_admin_id():
        msg = "⚠️ الأدمن الافتراضي لا يمكن تعديله."
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    text = (
        f"<b>👑 ملف الأدمن</b>\n\n"
        f"<b>الاسم:</b> {user.get('name') or 'غير معروف'}\n"
        f"<b>الهاتف:</b> {user.get('phone') or 'غير محدد'}\n"
        f"<b>الموقع:</b> {user.get('location') or 'غير محدد'}\n"
        f"<b>الجنس:</b> {user.get('gender') or 'غير محدد'}\n"
        f"<b>تاريخ التسجيل:</b> {user.get('created_at') or 'غير محدد'}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔄 <b>تحويل إلى موظف</b>\n"
        f"يفقد صلاحيات الأدمن وتبقى له صلاحيات محدودة كموظف.\n\n"
        f"👤 <b>تحويل إلى عميل</b>\n"
        f"يفقد كل الصلاحيات ويرجع عميلًا عاديًا.\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 تحويل إلى موظف", callback_data=f"admin_demote_employee:{user_id}")
    kb.button(text="👤 تحويل إلى عميل", callback_data=f"admin_demote_client:{user_id}")
    kb.button(text="🔙 رجوع لقائمة الأدمن", callback_data="الأدمن 👑:A")
    kb.adjust(1)

    await safe_render_or_edit(event, text, kb.as_markup())


@router.callback_query(F.data.startswith("admin_profile:"))
async def admin_profile_handler(callback: types.CallbackQuery):
    await show_admin_profile(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  Demote to Employee
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("admin_demote_employee:"))
async def admin_demote_employee(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])

    if user_id == get_default_admin_id():
        await callback.answer("⚠️ لا يمكن إزالة الأدمن الافتراضي.", show_alert=True)
        return

    user = get_user(user_id)
    if not user or user.get('role') != 'admin':
        await callback.answer("الأدمن غير موجود.", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، حوّله لموظف", callback_data=f"admin_demote_employee_confirm:{user_id}")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"admin_profile:{user_id}")],
    ])
    await callback.message.edit_text(
        f"⚠️ <b>تأكيد التحويل</b>\n\n"
        f"سيتم تحويل <b>{user.get('name', 'غير معروف')}</b> إلى موظف عادي.",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_demote_employee_confirm:"))
async def admin_demote_employee_confirm(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])

    if user_id == get_default_admin_id():
        await callback.answer("⚠️ لا يمكن إزالة الأدمن الافتراضي.", show_alert=True)
        return

    user = get_user(user_id)
    if not user:
        await callback.answer("المستخدم غير موجود.", show_alert=True)
        return

    update_user_field(user_id, 'role', 'employee')

    try:
        await callback.bot.send_message(
            user_id,
            "ℹ️ <b>تم تغيير دورك إلى موظف عادي.</b>\n\n"
            "من فضلك اضغط على /start لتحديث القائمة الرئيسية.",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار {user_id}: {e}")

    await callback.answer(f"✅ تم تحويل {user.get('name', 'الأدمن')} إلى موظف.", show_alert=True)
    await show_admins_list(callback, page=0)


# ═══════════════════════════════════════════════════
#  Demote to Client
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("admin_demote_client:"))
async def admin_demote_client(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])

    if user_id == get_default_admin_id():
        await callback.answer("⚠️ لا يمكن إزالة الأدمن الافتراضي.", show_alert=True)
        return

    user = get_user(user_id)
    if not user or user.get('role') != 'admin':
        await callback.answer("الأدمن غير موجود.", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، حوّله لعميل", callback_data=f"admin_demote_client_confirm:{user_id}")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"admin_profile:{user_id}")],
    ])
    await callback.message.edit_text(
        f"⚠️ <b>تأكيد التحويل</b>\n\n"
        f"سيتم تحويل <b>{user.get('name', 'غير معروف')}</b> إلى عميل عادي.",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_demote_client_confirm:"))
async def admin_demote_client_confirm(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])

    if user_id == get_default_admin_id():
        await callback.answer("⚠️ لا يمكن إزالة الأدمن الافتراضي.", show_alert=True)
        return

    user = get_user(user_id)
    if not user:
        await callback.answer("المستخدم غير موجود.", show_alert=True)
        return

    update_user_field(user_id, 'role', 'client')

    try:
        await callback.bot.send_message(
            user_id,
            "ℹ️ <b>تم تغيير دورك إلى عميل عادي.</b>\n\n"
            "من فضلك اضغط على /start لتحديث القائمة الرئيسية.",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار {user_id}: {e}")

    await callback.answer(f"✅ تم تحويل {user.get('name', 'الأدمن')} إلى عميل.", show_alert=True)
    await show_admins_list(callback, page=0)