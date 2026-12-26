# Admin/employees.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from keyboards import build_list_keyboard
from database import (
    ALL_EMPLOYEE_PERMISSIONS,
    get_all_employees,
    get_user,
    remove_employee,
    get_employee_permissions,
    toggle_employee_permission,
    promote_employee_to_admin,
    check_admin_password,
)

from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, sort_by_date, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.fuzzy import fuzzy_filter

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:إدارة الفريق و العملاء 👥"
DEFAULT_SORT = "newest"

PERM_LABELS = {
    "products":   "🛍️ المنتجات",
    "orders":     "📦 الطلبات",
    "offers":     "🎁 العروض",
    "complaints": "📝 الشكاوى",
    "reports":    "📊 التقارير",
}


class PromoteStates(StatesGroup):
    waiting_for_password = State()


class EmployeeActions(StatesGroup):
    waiting_for_search = State()


# ═══════════════════════════════════════════════════
#  Employees List
# ═══════════════════════════════════════════════════
async def show_employees_list(event, page: int = 0, sort_by: str = DEFAULT_SORT, query: str = None):
    employees = get_all_employees()

    if query:
        employees = fuzzy_filter(employees, query, ['name', 'user_id', 'phone'])

    employees = sort_by_date(employees, sort_by, date_key='created_at')

    total_pages = ceil(len(employees) / PER_PAGE) if employees else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = employees[start:start + PER_PAGE]

    if query:
        text = (
            "👤 <b>الموظفون</b>\n\n"
            f"🔍 <b>نتائج البحث عن:</b> <code>{query}</code>\n"
            f"📊 <b>العدد:</b> {len(employees)}"
        )
    elif not employees:
        text = (
            "👤 <b>الموظفون</b>\n\n"
            "من هنا تتابع موظفيك وتدير صلاحياتهم.\n\n"
            "📭 <i>لا يوجد موظفون حاليًا.</i>\n"
            "يمكنك توظيف عملاء من قائمة العملاء."
        )
    else:
        text = (
            "👤 <b>الموظفون</b>\n\n"
            "من هنا تتابع موظفيك وتدير صلاحياتهم.\n\n"
            f"📊 <b>العدد:</b> {len(employees)}"
        )

    item_buttons = [
        (f"{e.get('name') or 'غير معروف'} (ID: {e['user_id']})", f"employee_profile:{e['user_id']}")
        for e in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"employees_page:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"employees_page:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="employees_search",
        sort_cb="employees_sort",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 بحث", callback_data="employees_search"),
            InlineKeyboardButton(text="🔽 فرز", callback_data="employees_sort"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)],
    ])

    await safe_render_or_edit(event, text, markup, edit=isinstance(event, types.CallbackQuery))


@router.callback_query(F.data == "الموظفون 👤:A")
async def employees_handler(callback: types.CallbackQuery):
    await show_employees_list(callback, page=0, sort_by=DEFAULT_SORT)


@router.callback_query(F.data.startswith("employees_page:"))
async def employees_page_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    sort_by = parts[1] if len(parts) > 1 else DEFAULT_SORT
    page = int(parts[2]) if len(parts) > 2 else 0
    await show_employees_list(callback, page=page, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "employees_search")
async def employees_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(EmployeeActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل اسم الموظف أو الـ ID أو رقم الهاتف:",
        cancel_cb="employees_search_cancel",
    )


@router.message(EmployeeActions.waiting_for_search)
async def employees_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    await state.clear()
    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_employees_list(message, page=0)
        return
    await show_employees_list(message, page=0, query=query)


@router.callback_query(F.data == "employees_search_cancel")
async def employees_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_employees_list(callback, page=0)


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "employees_sort")
async def employees_sort_handler(callback: types.CallbackQuery):
    kb = build_sort_keyboard(SORT_DATE, "employees_sort_by", "employees_back_to_list")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "employees_back_to_list")
async def employees_back_to_list(callback: types.CallbackQuery):
    await show_employees_list(callback, page=0)


@router.callback_query(F.data.startswith("employees_sort_by:"))
async def employees_sort_by_handler(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_employees_list(callback, page=0, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Employee Profile
# ═══════════════════════════════════════════════════
async def show_employee_profile(event, user_id: int):
    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        msg = "الموظف غير موجود."
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    perms = get_employee_permissions(user_id)
    perms_count = len(perms)

    if perms_count == 0:
        perms_text = "⚠️ <i>لا توجد أدوات مفعّلة — الموظف مش هيشوف أي قسم.</i>"
    else:
        labels = [PERM_LABELS[p].split(" ", 1)[1] for p in perms if p in PERM_LABELS]
        perms_text = " • ".join(labels)

    text = (
        f"<b>👤 ملف الموظف</b>\n\n"
        f"<b>الاسم:</b> {user.get('name') or 'غير معروف'}\n"
        f"<b>الهاتف:</b> {user.get('phone') or 'غير محدد'}\n"
        f"<b>الموقع:</b> {user.get('location') or 'غير محدد'}\n"
        f"<b>الجنس:</b> {user.get('gender') or 'غير محدد'}\n"
        f"<b>تاريخ التسجيل:</b> {user.get('created_at') or 'غير محدد'}\n\n"
        f"<b>🔓 الأدوات المفعّلة ({perms_count}/{len(ALL_EMPLOYEE_PERMISSIONS)}):</b>\n"
        f"{perms_text}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"⚙️ <b>تخصيص أدوات الموظف</b>\n"
        f"فعّل أو عطّل الأقسام اللي الموظف يقدر يوصلها.\n\n"
        f"👑 <b>تعيين كأدمن</b>\n"
        f"رقّي الموظف لأدمن بكل الصلاحيات (يحتاج كلمة مرور).\n\n"
        f"🔄 <b>إزالة من العمل</b>\n"
        f"شيل الموظف من الفريق — هيرجع عميل عادي.\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="⚙️ تخصيص أدوات الموظف", callback_data=f"emp_perms_menu:{user_id}")
    kb.button(text="👑 تعيين كأدمن", callback_data=f"emp_promote:{user_id}")
    kb.button(text="🔄 إزالة من العمل", callback_data=f"employee_remove:{user_id}")
    kb.button(text="🔙 رجوع لقائمة الموظفين", callback_data="employees_back_to_list")
    kb.adjust(1)

    await safe_render_or_edit(event, text, kb.as_markup())


@router.callback_query(F.data.startswith("employee_profile:"))
async def employee_profile_handler(callback: types.CallbackQuery):
    await show_employee_profile(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  Permissions Menu
# ═══════════════════════════════════════════════════
async def show_permissions_menu(event, user_id: int):
    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        if isinstance(event, types.CallbackQuery):
            await event.answer("الموظف غير موجود.", show_alert=True)
        return

    perms = get_employee_permissions(user_id)

    text = (
        f"⚙️ <b>تخصيص أدوات الموظف</b>\n"
        f"👤 <b>{user.get('name', 'الموظف')}</b>\n\n"
        f"اضغط على أي أداة لتفعيلها أو تعطيلها.\n"
        f"الأدوات المفعّلة: <b>{len(perms)}/{len(ALL_EMPLOYEE_PERMISSIONS)}</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💡 <i>الأدوات المفعّلة بس هي اللي هتظهر للموظف في قائمته الرئيسية.</i>"
    )

    kb = InlineKeyboardBuilder()
    for perm_key in ALL_EMPLOYEE_PERMISSIONS:
        prefix = "✅" if perm_key in perms else "❌"
        kb.button(
            text=f"{prefix} {PERM_LABELS.get(perm_key, perm_key)}",
            callback_data=f"emp_perm_toggle:{user_id}:{perm_key}",
        )
    kb.button(text="🔙 رجوع لملف الموظف", callback_data=f"employee_profile:{user_id}")
    kb.adjust(1)

    await safe_render_or_edit(event, text, kb.as_markup())


@router.callback_query(F.data.startswith("emp_perms_menu:"))
async def emp_perms_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_permissions_menu(callback, int(callback.data.split(":")[1]))


@router.callback_query(F.data.startswith("emp_perm_toggle:"))
async def emp_perm_toggle(callback: types.CallbackQuery):
    _, user_id_str, perm_key = callback.data.split(":")
    user_id = int(user_id_str)

    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        await callback.answer("الموظف غير موجود.", show_alert=True)
        return

    enabled = toggle_employee_permission(user_id, perm_key)
    label = PERM_LABELS.get(perm_key, perm_key)
    status = "مفعّلة ✅" if enabled else "معطّلة ❌"
    await callback.answer(f"{label}: {status}", show_alert=False)

    await show_permissions_menu(callback, user_id)


# ═══════════════════════════════════════════════════
#  Remove Employee
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("employee_remove:"))
async def employee_remove(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        await callback.answer("الموظف غير موجود.", show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ نعم، إزالة", callback_data=f"employee_remove_confirm:{user_id}")
    kb.button(text="❌ إلغاء", callback_data=f"employee_profile:{user_id}")
    kb.adjust(1)

    await callback.message.edit_text(
        f"⚠️ هل أنت متأكد من إزالة <b>{user.get('name', 'غير معروف')}</b> من العمل؟",
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("employee_remove_confirm:"))
async def employee_remove_confirm(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    name = user.get('name', 'الموظف') if user else 'الموظف'

    remove_employee(user_id)

    try:
        await callback.bot.send_message(
            user_id,
            "ℹ️ <b>تم إزالتك من العمل كموظف في المتجر.</b>\n\n"
            "من فضلك اضغط على /start لتحديث القائمة الرئيسية.",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار الموظف المُزال {user_id}: {e}")

    await callback.answer(f"تمت إزالة {name} ✅", show_alert=True)
    await show_employees_list(callback, page=0)


# ═══════════════════════════════════════════════════
#  Promote to Admin
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("emp_promote:"))
async def emp_promote_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    if not user or user.get('role') != 'employee':
        await callback.answer("الموظف غير موجود.", show_alert=True)
        return

    await state.set_state(PromoteStates.waiting_for_password)
    await state.update_data(promote_user_id=user_id)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"emp_promote_cancel:{user_id}")]
    ])
    await callback.message.edit_text(
        f"👑 <b>ترقية الموظف إلى أدمن</b>\n\n"
        f"👤 <b>{user.get('name', 'الموظف')}</b>\n\n"
        f"⚠️ <b>تنبيه:</b> الأدمن عنده وصول كامل لكل الأقسام "
        f"(المنتجات، الطلبات، العروض، الشكاوى، التقارير، الحظر، الكوبونات، سجل المحادثات...).\n\n"
        f"🔐 أدخل <b>كلمة مرور الأدمن</b> للتأكيد:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(PromoteStates.waiting_for_password)
async def emp_promote_password(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user_id = data.get('promote_user_id')
    password = (message.text or "").strip()

    try:
        await message.delete()
    except Exception:
        pass

    if not user_id:
        await state.clear()
        await message.answer("⚠️ حدث خطأ، حاول مرة أخرى من البداية.")
        return

    if not check_admin_password(password):
        await message.answer(
            "❌ <b>كلمة المرور غير صحيحة.</b>\nحاول مرة أخرى أو أرسل /start للإلغاء.",
            parse_mode="HTML",
        )
        return

    ok = promote_employee_to_admin(user_id)
    await state.clear()

    if not ok:
        await message.answer("⚠️ فشلت الترقية، قد يكون المستخدم لم يعد موظفًا.")
        return

    user = get_user(user_id)
    name = user.get('name', 'الموظف') if user else 'الموظف'

    try:
        await message.bot.send_message(
            user_id,
            "👑 <b>تمت ترقيتك إلى أدمن!</b>\n\n"
            "من فضلك اضغط على /start لتحديث القائمة الرئيسية والبدء في استخدام صلاحياتك الكاملة.",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار الأدمن الجديد {user_id}: {e}")

    await message.answer(
        f"✅ <b>تمت ترقية {name} إلى أدمن بنجاح!</b>\n\n"
        f"👑 سيظهر له الآن القائمة الرئيسية للأدمن بالكامل عند فتح البوت (بعد /start).",
        parse_mode="HTML",
    )
    await show_employees_list(message, page=0)


@router.callback_query(F.data.startswith("emp_promote_cancel:"))
async def emp_promote_cancel(callback: types.CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[1])
    await state.clear()
    await show_employee_profile(callback, user_id)