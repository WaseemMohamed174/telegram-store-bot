# Admin/clients.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from Admin.employees import show_employees_list
from Admin.blocked import show_blocked_profile

from keyboards import build_list_keyboard
from database import (
    get_all_clients_with_stats,
    search_clients,
    get_user,
    block_user,
    unblock_user,
    check_admin_password,
    update_user_field,
)

from shared.rtl import to_rtl

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:إدارة الفريق و العملاء 👥"


class ClientActions(StatesGroup):
    waiting_for_admin_password = State()
    waiting_for_search = State()


cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="❌ إلغاء", callback_data="cancel_action")]
])


# ═══════════════════════════════════════════════════
#  Clients List
# ═══════════════════════════════════════════════════
async def show_clients_list(event, page: int = 0, sort_by: str = 'newest'):
    clients = get_all_clients_with_stats(sort_by=sort_by)
    total_pages = ceil(len(clients) / PER_PAGE) if clients else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = clients[start:start + PER_PAGE]

    if not clients:
        text = (
            "👥 <b>العملاء</b>\n\n"
            "من هنا تتابع كل عملاء المتجر مع إحصائيات طلباتهم وإنفاقهم.\n\n"
            "📭 <i>لا يوجد عملاء حاليًا.</i>"
        )
    else:
        text = (
            "👥 <b>العملاء</b>\n\n"
            "من هنا تتابع كل عملاء المتجر مع إحصائيات طلباتهم وإنفاقهم.\n\n"
            f"📊 <b>العدد:</b> {len(clients)}"
        )

    item_buttons = [
        (
            f"{c.get('name') or 'غير معروف'} (ID: {c['user_id']}) | طلبات: {c.get('order_count', 0)}",
            f"client_profile:{c['user_id']}",
        )
        for c in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"clients_page:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"clients_page:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="client_search",
        sort_cb="client_sort",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)]
    ])

    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        

@router.callback_query(F.data == "العملاء 👥:A")
async def clients_handler(callback: types.CallbackQuery):
    await show_clients_list(callback, page=0)


@router.callback_query(F.data.startswith("clients_page:"))
async def clients_page_handler(callback: types.CallbackQuery):
    _, sort_by, page_str = callback.data.split(":")
    await show_clients_list(callback, page=int(page_str), sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search")
async def client_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(ClientActions.waiting_for_search)
    await callback.message.edit_text(
        "🔍 <b>أدخل اسم العميل أو رقم الهاتف أو معرف المستخدم:</b>",
        parse_mode="HTML",
        reply_markup=cancel_kb,
    )
    await callback.answer()


@router.callback_query(F.data == "cancel_action")
async def cancel_action(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_clients_list(callback, page=0)
    await callback.answer("تم الإلغاء")


@router.message(ClientActions.waiting_for_search)
async def process_search(message: types.Message, state: FSMContext):
    query = message.text.strip()
    if not query:
        await message.answer("⚠️ أرسل نصًا للبحث.")
        return

    results = search_clients(query)
    await state.clear()

    if not results:
        await message.answer("⚠️ لا توجد نتائج مطابقة.")
        await show_clients_list(message, page=0)
        return

    kb = InlineKeyboardBuilder()
    for client in results[:20]:
        name = client.get('name') or 'غير معروف'
        kb.button(text=f"{name} (ID: {client['user_id']})", callback_data=f"client_profile:{client['user_id']}")
    kb.adjust(1)
    kb.row(InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB))

    await message.answer("🔍 <b>نتائج البحث:</b>", reply_markup=kb.as_markup(), parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_sort")
async def client_sort(callback: types.CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕒 الأحدث تسجيلاً", callback_data="client_sort_by:newest")],
        [InlineKeyboardButton(text="🕰️ الأقدم تسجيلاً", callback_data="client_sort_by:oldest")],
        [InlineKeyboardButton(text="📦 الأكثر طلبات", callback_data="client_sort_by:most_orders")],
        [InlineKeyboardButton(text="💰 الأعلى إنفاقًا", callback_data="client_sort_by:highest_total")],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)],
    ])
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("client_sort_by:"))
async def client_sort_by(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_clients_list(callback, page=0, sort_by=sort_by)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Client Profile
# ═══════════════════════════════════════════════════
async def show_client_profile(event, user_id: int):
    message = event.message if isinstance(event, types.CallbackQuery) else event
    callback = event if isinstance(event, types.CallbackQuery) else None

    user = get_user(user_id)
    if not user or user.get('role') != 'client':
        if callback:
            await callback.answer("العميل غير موجود.", show_alert=True)
        else:
            await message.answer("العميل غير موجود.")
        return

    stats = next((c for c in get_all_clients_with_stats(sort_by='newest') if c['user_id'] == user_id), None)

    name = user.get('name') or 'غير معروف'
    blocked = user.get('is_blocked', 0) == 1

    text = (
        f"<b>👤 ملف العميل</b>\n\n"
        f"<b>الاسم:</b> {name}\n"
        f"<b>الهاتف:</b> {user.get('phone') or 'غير محدد'}\n"
        f"<b>الموقع:</b> {user.get('location') or 'غير محدد'}\n"
        f"<b>الجنس:</b> {user.get('gender') or 'غير محدد'}\n"
        f"<b>تاريخ التسجيل:</b> {user.get('created_at') or 'غير محدد'}\n"
        f"<b>آخر نشاط:</b> {user.get('last_activity') or 'غير محدد'}\n"
        f"<b>الحالة:</b> {'🚫 محظور' if blocked else '✅ نشط'}\n\n"
    )

    if stats:
        text += (
            f"📊 <b>إحصائيات:</b>\n"
            f"عدد الطلبات: {stats.get('order_count', 0)}\n"
            f"إجمالي المبالغ: {stats.get('total_spent', 0)}\n"
            f"متوسط قيمة الطلب: {stats.get('avg_order_value', 0):.2f}\n"
        )

    kb = InlineKeyboardBuilder()
    if blocked:
        kb.button(text="✅ فك الحظر", callback_data=f"client_unblock:{user_id}")
    else:
        kb.button(text="🚫 حظر", callback_data=f"client_block:{user_id}")
        kb.button(text="💼 توظيف", callback_data=f"client_employ:{user_id}")
    kb.button(text="🔙 رجوع", callback_data=BACK_CB)
    kb.adjust(1)

    if callback:
        await message.edit_text(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")
        await callback.answer()
    else:
        await message.answer(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("client_profile:"))
async def client_profile_handler(callback: types.CallbackQuery):
    await show_client_profile(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  Block / Unblock
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_block:"))
async def client_block(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    if not user:
        await callback.answer("العميل غير موجود.", show_alert=True)
        return

    if user.get('role') in ('admin', 'employee'):
        await callback.answer("لا يمكن حظر الأدمن أو الموظف.", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ نعم، احظر", callback_data=f"client_block_confirm:{user_id}"),
            InlineKeyboardButton(text="❌ إلغاء", callback_data=f"client_profile:{user_id}")
        ]
    ])
    await callback.message.edit_text(
        f"⚠️ هل أنت متأكد من حظر العميل <b>{user.get('name', 'غير معروف')}</b>؟\n"
        f"لن يتمكن من استخدام البوت بعد الحظر.",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_block_confirm:"))
async def client_block_confirm(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    name = user.get('name', 'غير معروف') if user else 'غير معروف'
    block_user(user_id)
    await callback.answer(f"تم حظر العميل {name} ✅", show_alert=True)
    await show_blocked_profile(callback, user_id)


@router.callback_query(F.data.startswith("client_unblock:"))
async def client_unblock(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    unblock_user(user_id)
    await callback.answer("تم فك الحظر ✅", show_alert=True)
    await show_client_profile(callback, user_id)


# ═══════════════════════════════════════════════════
#  Employ
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_employ:"))
async def client_employ(callback: types.CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    if not user:
        await callback.answer("العميل غير موجود.", show_alert=True)
        return

    if user.get('role') == 'employee':
        await callback.answer("العميل موظف بالفعل.", show_alert=True)
        return

    await state.update_data(
        employ_user_id=user_id,
        prompt_message_id=callback.message.message_id,
        prompt_chat_id=callback.message.chat.id,
    )
    await state.set_state(ClientActions.waiting_for_admin_password)
    await callback.message.edit_text(
        "🔐 <b>أدخل كلمة مرور الأدمن لتأكيد التوظيف:</b>",
        parse_mode="HTML",
        reply_markup=cancel_kb,
    )
    await callback.answer()


@router.message(ClientActions.waiting_for_admin_password)
async def process_employ_password(message: types.Message, state: FSMContext):
    password = message.text.strip()
    data = await state.get_data()
    user_id = data.get('employ_user_id')
    prompt_message_id = data.get('prompt_message_id')
    prompt_chat_id = data.get('prompt_chat_id')
    await state.clear()

    try:
        await message.delete()
    except Exception as e:
        print(f"Could not delete password message: {e}")

    if check_admin_password(password):
        update_user_field(user_id, 'role', 'employee')
        user = get_user(user_id)
        emp_name = user.get('name', 'غير معروف') if user else 'غير معروف'
        success_text = f"✅ تم توظيف العميل {emp_name} بنجاح."
        try:
            await message.bot.edit_message_text(
                chat_id=prompt_chat_id,
                message_id=prompt_message_id,
                text=success_text,
                parse_mode="HTML",
            )
        except Exception as e:
            print(f"Could not edit prompt message: {e}")

        try:
            await message.bot.send_message(
                user_id,
                "🎉 <b>تم توظيفك كموظف في المتجر!</b>\n\n"
                "من فضلك اضغط على /start لتحديث القائمة الرئيسية والبدء في استخدام صلاحياتك.",
                parse_mode="HTML",
            )
        except Exception as e:
            print(f"⚠️ فشل إشعار الموظف الجديد {user_id}: {e}")

        await show_employees_list(message, page=0)
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع لملف العميل", callback_data=f"client_profile:{user_id}")]
        ])
        try:
            await message.bot.edit_message_text(
                chat_id=prompt_chat_id,
                message_id=prompt_message_id,
                text="❌ كلمة المرور غير صحيحة.",
                reply_markup=kb,
                parse_mode="HTML",
            )
        except Exception as e:
            print(f"Could not edit prompt message: {e}")
