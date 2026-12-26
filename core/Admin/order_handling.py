# Admin/order_handling.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import (
    get_order,
    get_user,
    update_order_status,
    get_stock_shortages,
    is_staff,
    get_payment_method_by_id,
    get_orders_by_status,
    get_active_orders,
    update_order_tracking,
    revert_coupon_usage,
    get_unreviewed_products_in_order,
    try_deduct_credit,
    format_credits,
)

from shared.order_utils import build_order_message
from shared.constants import ORDER_STATUS_AR
from shared.permissions import require_perm
from shared.fuzzy import fuzzy_filter
from keyboards import build_list_keyboard
from shared.search_sort import build_sort_keyboard, SORT_ORDER, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.rtl import to_rtl

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:الطلبات 📦"
DEFAULT_SORT = "newest"


class OrderActions(StatesGroup):
    waiting_for_search = State()


def chunk_list(items, chunk_size=1):
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


# ═══════════════════════════════════════════════════
#  COUPON REFUND
# ═══════════════════════════════════════════════════
def _refund_coupon(order: dict, order_id: int) -> None:
    if order.get('coupon_id'):
        revert_coupon_usage(order['coupon_id'], order_id)


async def _alert_if_short(callback: types.CallbackQuery, order: dict) -> bool:
    shortages = get_stock_shortages(order['items'])
    if not shortages:
        return False
    text = "⚠️ المخزون مش كفاية:\n" + "\n".join(shortages)
    await callback.answer(to_rtl(text[:190]), show_alert=True)
    return True


# ═══════════════════════════════════════════════════
#  APPROVE / CANCEL (PENDING)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("approve_order:"))
async def approve_order_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order:
        await callback.answer("الطلب غير موجود.", show_alert=True)
        return

    if order['status'] != 'pending':
        await callback.answer("هذا الطلب ليس قيد الانتظار.", show_alert=True)
        return

    if await _alert_if_short(callback, order):
        return

    if not order.get('approved_by_user_id'):
        if not try_deduct_credit():
            await callback.answer(
                to_rtl("⚠️ عدد الكريدت المتبقي انتهى!\nالرجاء إعادة الشراء لتجديد الكريدت."),
                show_alert=True,
            )
            return

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'

    update_order_status(order_id, 'approved')
    update_order_tracking(order_id, 'approved_by_user_id', user_id)

    client_user = get_user(order['user_id'])
    payment_method = get_payment_method_by_id(order['payment_method_id']) if order.get('payment_method_id') else None
    if not payment_method:
        payment_method = {"name": "غير محدد", "category": "cash", "account_details": {}, "notes": ""}

    discount_amount = order.get('discount_amount', 0) or 0

    full_order_text = build_order_message(
        user=client_user,
        cart=order['items'],
        payment_method=payment_method,
        order_id=order_id,
        show_personal=True,
        delivery_location=order.get('delivery_location', ''),
        discount_amount=discount_amount,
    )
    full_order_text += to_rtl(f"\n\n✅ <b>تمت الموافقة بواسطة:</b> {admin_name}")
    full_order_text += to_rtl(f"\n💳 <b>الكريدت المتبقي:</b> <code>({format_credits()})</code>")

    try:
        await callback.message.edit_text(full_order_text, parse_mode="HTML", reply_markup=None)
    except Exception as e:
        print(f"Could not edit group message: {e}")

    open_chat_btn = InlineKeyboardButton(
        text="💬 فتح محادثة مع العميل عبر البوت",
        callback_data=f"chat_open:{order_id}"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[[open_chat_btn]])
    await callback.bot.send_message(
        chat_id=user_id,
        text=to_rtl(f"✅ تمت الموافقة على الطلب #{order_id} وإضافته إلى الطلبات النشطة."),
        reply_markup=markup,
        parse_mode="HTML",
    )

    client_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ استلمت الطلب", callback_data=f"client_confirm_receipt:{order_id}")],
    ])
    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(
                f"✅ <b>تمت الموافقة على طلبك رقم #{order_id}</b>\n\n"
                f"سيتم التوصيل في أقرب وقت.\n"
                f"عند استلام الطلب، اضغط زر <b>✅ استلمت الطلب</b> لتأكيده."
            ),
            reply_markup=client_kb,
            parse_mode="HTML",
            reply_to_message_id=order.get('client_order_message_id'),
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await callback.answer()

@router.callback_query(F.data.startswith("cancel_order:"))
async def cancel_order_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order:
        await callback.answer("الطلب غير موجود.", show_alert=True)
        return

    if order['status'] != 'pending':
        await callback.answer("هذا الطلب ليس قيد الانتظار.", show_alert=True)
        return

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'

    update_order_status(order_id, 'cancelled')
    _refund_coupon(order, order_id)

    original_text = callback.message.text or callback.message.caption or ""
    try:
        await callback.message.edit_text(
            original_text + to_rtl(f"\n\n❌ <b>تم إلغاء الطلب بواسطة:</b> {admin_name}"),
            parse_mode="HTML", reply_markup=None,
        )
    except Exception as e:
        print(f"Could not edit group message: {e}")

    open_chat_btn = InlineKeyboardButton(
        text="💬 فتح محادثة مع العميل عبر البوت",
        callback_data=f"chat_open:{order_id}"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[[open_chat_btn]])
    await callback.bot.send_message(
        chat_id=user_id,
        text=to_rtl(f"❌ تم إلغاء الطلب #{order_id}."),
        reply_markup=markup,
        parse_mode="HTML",
    )

    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(f"❌ <b>تم إلغاء طلبك رقم #{order_id}</b>"),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADMIN CANCEL (APPROVED → CANCELLED)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("admin_cancel_order:"))
async def admin_cancel_order_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order or order['status'] != 'approved':
        await callback.answer("لا يمكن إلغاء هذا الطلب", show_alert=True)
        return

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'

    update_order_status(order_id, 'cancelled')
    update_order_tracking(order_id, 'cancelled_by_user_id', user_id)
    _refund_coupon(order, order_id)

    original_text = callback.message.text or callback.message.caption or ""
    try:
        await callback.message.edit_text(
            original_text + to_rtl(f"\n\n❌ <b>تم إلغاء الطلب بواسطة:</b> {admin_name}"),
            parse_mode="HTML", reply_markup=None,
        )
    except Exception:
        pass

    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(f"❌ <b>تم إلغاء طلبك رقم #{order_id}</b>"),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await callback.answer("تم إلغاء الطلب.", show_alert=True)


# ═══════════════════════════════════════════════════
#  ORDERS LIST
# ═══════════════════════════════════════════════════
def _filter_orders_by_query(orders: list, query: str) -> list:
    return fuzzy_filter(
        orders,
        query,
        [
            lambda o: o.get('id'),
            lambda o: (get_user(o['user_id']) or {}).get('name') or '',
            lambda o: o.get('user_id'),
        ],
    )


def _sort_orders(orders: list, sort_by: str) -> list:
    if sort_by == 'price_high':
        return sorted(orders, key=lambda x: x.get('total_price') or 0, reverse=True)
    if sort_by == 'price_low':
        return sorted(orders, key=lambda x: x.get('total_price') or 0)
    if sort_by == 'oldest':
        return sorted(orders, key=lambda x: x.get('created_at') or '')
    return sorted(orders, key=lambda x: x.get('created_at') or '', reverse=True)


async def show_orders_list(event, status_filter: str, page: int = 0, edit: bool = False,
                            sort_by: str = DEFAULT_SORT, query: str = None):
    all_orders = get_active_orders() + get_orders_by_status('completed') + get_orders_by_status('cancelled')

    counts = {
        'pending': sum(1 for o in all_orders if o['status'] == 'pending'),
        'approved': sum(1 for o in all_orders if o['status'] == 'approved'),
        'cancellation_requested': sum(1 for o in all_orders if o['status'] == 'cancellation_requested'),
        'completed': sum(1 for o in all_orders if o['status'] == 'completed'),
        'cancelled': sum(1 for o in all_orders if o['status'] == 'cancelled'),
    }
    active_total = counts['pending'] + counts['approved'] + counts['cancellation_requested']

    if status_filter == 'active':
        orders = [o for o in all_orders if o['status'] in ('pending', 'approved', 'cancellation_requested')]
        text = (
            "📋 <b>الطلبات النشطة</b>\n\n"
            f"⏳ <b>بانتظار الموافقة:</b> {counts['pending']}\n"
            f"🔄 <b>قيد التنفيذ:</b> {counts['approved']}\n"
            f"⚠️ <b>طلب إلغاء معلق:</b> {counts['cancellation_requested']}\n\n"
            f"📊 <b>الإجمالي:</b> {active_total}"
        )
    elif status_filter == 'completed':
        orders = [o for o in all_orders if o['status'] == 'completed']
        text = (
            "✅ <b>الطلبات المكتملة</b>\n\n"
            f"📊 <b>الإجمالي:</b> {counts['completed']}"
        )
    elif status_filter == 'cancelled':
        orders = [o for o in all_orders if o['status'] == 'cancelled']
        text = (
            "❌ <b>الطلبات الملغاة</b>\n\n"
            f"📊 <b>الإجمالي:</b> {counts['cancelled']}"
        )
    else:
        orders = all_orders
        text = "📋 <b>الطلبات</b>"

    orders = _filter_orders_by_query(orders, query)
    orders = _sort_orders(orders, sort_by)

    if query:
        text += f"\n\n🔍 <b>بحث:</b> <code>{query}</code>\n📊 <b>النتائج:</b> {len(orders)}"
    elif not orders:
        text += "\n\n📭 <i>لا توجد طلبات في هذه القائمة حالياً.</i>"

    total_pages = (len(orders) + PER_PAGE - 1) // PER_PAGE if orders else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = orders[start:start + PER_PAGE]

    item_buttons = []
    for order in items:
        client = get_user(order['user_id'])
        client_name = client.get('name', 'عميل') if client else 'عميل'
        status_indicator = " ⚠️" if order['status'] == 'cancellation_requested' else ""
        item_buttons.append((f"{client_name} #{order['id']}{status_indicator}", f"show_order:{order['id']}"))

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"orders_page:{status_filter}:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"orders_page:{status_filter}:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb=f"orders_search:{status_filter}",
        sort_cb=f"orders_sort:{status_filter}",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 بحث", callback_data=f"orders_search:{status_filter}"),
            InlineKeyboardButton(text="🔽 فرز", callback_data=f"orders_sort:{status_filter}"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)]
    ])

    await safe_render_or_edit(event, text, markup, edit=edit, rtl=True)


@router.callback_query(F.data == "نشطة 🔄:A")
@require_perm("orders")
async def show_active_orders(callback: types.CallbackQuery):
    await show_orders_list(callback, "active", edit=True)


@router.callback_query(F.data == "مكتملة ✅:A")
@require_perm("orders")
async def show_completed_orders(callback: types.CallbackQuery):
    await show_orders_list(callback, "completed", edit=True)


@router.callback_query(F.data == "ملغاة ❌:A")
@require_perm("orders")
async def show_cancelled_orders(callback: types.CallbackQuery):
    await show_orders_list(callback, "cancelled", edit=True)


@router.callback_query(F.data.startswith("orders_page:"))
async def orders_page_callback(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    status_filter = parts[1]
    if len(parts) == 4:
        sort_by = parts[2]
        page = int(parts[3])
    else:
        sort_by = DEFAULT_SORT
        page = int(parts[2])
    await show_orders_list(callback, status_filter, page=page, edit=True, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  SEARCH
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("orders_search:"))
async def orders_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    status = callback.data.split(":", 1)[1]
    await state.update_data(search_status=status)
    await state.set_state(OrderActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل رقم الطلب أو اسم العميل أو الـ ID:",
        cancel_cb=f"orders_search_cancel:{status}",
    )


@router.message(OrderActions.waiting_for_search)
async def orders_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    data = await state.get_data()
    status = data.get('search_status', 'active')
    await state.clear()

    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_orders_list(message, status, page=0, edit=False)
        return
    await show_orders_list(message, status, page=0, edit=False, query=query)


@router.callback_query(F.data.startswith("orders_search_cancel:"))
async def orders_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    status = callback.data.split(":", 1)[1]
    await state.clear()
    await show_orders_list(callback, status, page=0, edit=True)


# ═══════════════════════════════════════════════════
#  SORT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("orders_sort:"))
async def orders_sort_handler(callback: types.CallbackQuery):
    status = callback.data.split(":", 1)[1]
    kb = build_sort_keyboard(SORT_ORDER, f"orders_sort_by:{status}", f"orders_back_to_list:{status}")
    await callback.message.edit_text(to_rtl("⏬ <b>اختر طريقة الفرز:</b>"), reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("orders_back_to_list:"))
async def orders_back_to_list(callback: types.CallbackQuery):
    status = callback.data.split(":", 1)[1]
    await show_orders_list(callback, status, page=0, edit=True)


@router.callback_query(F.data.startswith("orders_sort_by:"))
async def orders_sort_by_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    status = parts[1]
    sort_by = parts[2]
    await show_orders_list(callback, status, page=0, edit=True, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  ORDER DETAILS
# ═══════════════════════════════════════════════════
def _build_order_detail_buttons(order_id: int, status: str) -> list:
    buttons = []

    if status == 'pending':
        buttons.append(InlineKeyboardButton(text="✅ الموافقة", callback_data=f"approve_order:{order_id}"))
        buttons.append(InlineKeyboardButton(text="❌ إلغاء", callback_data=f"cancel_order:{order_id}"))
    elif status == 'approved':
        buttons.append(InlineKeyboardButton(text="✅ تسليم الطلب", callback_data=f"deliver_order:{order_id}"))
        buttons.append(InlineKeyboardButton(text="❌ إلغاء نهائي", callback_data=f"admin_cancel_order:{order_id}"))
    elif status == 'cancellation_requested':
        buttons.append(InlineKeyboardButton(text="✅ الموافقة على الإلغاء", callback_data=f"approve_cancellation:{order_id}"))
        buttons.append(InlineKeyboardButton(text="↩️ رفض الإلغاء", callback_data=f"reject_cancellation:{order_id}"))
    elif status == 'completed':
        buttons.append(InlineKeyboardButton(text="🔄 تنشيط الطلب", callback_data=f"reactivate_order:{order_id}"))
    elif status == 'cancelled':
        buttons.append(InlineKeyboardButton(text="🔄 إرجاع إلى نشط", callback_data=f"reactivate_order:{order_id}"))

    buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع العميل", callback_data=f"chat_open:{order_id}"))
    buttons.append(InlineKeyboardButton(text="🔙 رجوع للقائمة", callback_data=f"back_to_orders:{status}"))
    return buttons


@router.callback_query(F.data.startswith("show_order:"))
async def show_order_details(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order:
        await callback.answer("الطلب غير موجود.", show_alert=True)
        return

    client_user = get_user(order['user_id'])
    payment_method = get_payment_method_by_id(order['payment_method_id']) if order.get('payment_method_id') else None
    if not payment_method:
        payment_method = {"name": "غير محدد", "category": "cash", "account_details": {}, "notes": ""}

    discount_amount = order.get('discount_amount', 0) or 0

    order_text = build_order_message(
        user=client_user,
        cart=order['items'],
        payment_method=payment_method,
        order_id=order_id,
        show_personal=True,
        delivery_location=order.get('delivery_location', ''),
        discount_amount=discount_amount,
    )

    order_text += to_rtl(f"\n\n<b>الحالة الحالية:</b> {ORDER_STATUS_AR.get(order['status'], order['status'])}")

    buttons = _build_order_detail_buttons(order_id, order['status'])
    markup = InlineKeyboardMarkup(inline_keyboard=chunk_list(buttons, 2))

    await callback.message.edit_text(order_text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  REVIEW REQUESTS
# ═══════════════════════════════════════════════════
async def _send_review_requests(bot, order_id: int, client_id: int):
    try:
        pending = get_unreviewed_products_in_order(client_id, order_id)
    except Exception as e:
        print(f"⚠️ _send_review_requests fetch: {e}")
        return

    if not pending:
        return

    rows = [
        [InlineKeyboardButton(
            text=f"⭐ {p['name']}",
            callback_data=f"review_rate:{order_id}:{p['product_id']}"
        )]
        for p in pending
    ]
    rows.append([InlineKeyboardButton(
        text="⏭️ لاحقًا",
        callback_data=f"review_skip:{order_id}"
    )])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    text = to_rtl(
        f"📝 <b>رأيك يهمنا!</b>\n\n"
        f"كيف كانت تجربتك مع منتجات الطلب <b>#{order_id}</b>؟\n"
        f"اختر منتج لتقييمه 👇"
    )

    try:
        await bot.send_message(chat_id=client_id, text=text, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        print(f"⚠️ failed to send review requests for order {order_id}: {e}")


# ═══════════════════════════════════════════════════
#  DELIVER ORDER
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("deliver_order:"))
async def deliver_order_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order or order['status'] != 'approved':
        await callback.answer("هذا الطلب ليس نشطًا", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تأكيد التسليم", callback_data=f"deliver_order_confirm:{order_id}")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"show_order:{order_id}")],
    ])
    await callback.message.edit_text(
        to_rtl(
            f"⚠️ <b>تأكيد تسليم الطلب #{order_id}</b>\n\n"
            f"هل تم تسليم الطلب للعميل بالفعل؟"
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("deliver_order_confirm:"))
async def deliver_order_confirm_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order or order['status'] != 'approved':
        await callback.answer("هذا الطلب ليس نشطًا", show_alert=True)
        return

    update_order_status(order_id, 'completed')
    update_order_tracking(order_id, 'delivered_by_user_id', user_id)

    client_id = order['user_id']
    try:
        client_text = to_rtl(f"✅ <b>تم تسليم طلبك رقم #{order_id}</b>\nشكراً لتعاملك معنا!")
        await callback.bot.send_message(chat_id=client_id, text=client_text, parse_mode="HTML")
    except Exception as e:
        print(f"Could not notify client {client_id}: {e}")

    await _send_review_requests(callback.bot, order_id, client_id)

    await callback.answer("✅ تم تسليم الطلب", show_alert=True)
    await show_orders_list(callback, "active", edit=True)


# ═══════════════════════════════════════════════════
#  CANCELLATION REQUEST (CLIENT → ADMIN)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("approve_cancellation:"))
async def approve_cancellation_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order or order['status'] != 'cancellation_requested':
        await callback.answer("لا يوجد طلب إلغاء معلق", show_alert=True)
        return

    update_order_status(order_id, 'cancelled')
    update_order_tracking(order_id, 'cancelled_by_user_id', user_id)
    _refund_coupon(order, order_id)

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'
    original_text = callback.message.text or callback.message.caption or ""
    try:
        await callback.message.edit_text(
            original_text + to_rtl(f"\n\n✅ <b>تمت الموافقة على الإلغاء بواسطة:</b> {admin_name}"),
            parse_mode="HTML", reply_markup=None,
        )
    except Exception:
        pass

    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(f"✅ <b>تم إلغاء طلبك رقم #{order_id} بنجاح</b>"),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await callback.answer("تم الإلغاء.", show_alert=True)


@router.callback_query(F.data.startswith("reject_cancellation:"))
async def reject_cancellation_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order or order['status'] != 'cancellation_requested':
        await callback.answer("لا يوجد طلب إلغاء معلق", show_alert=True)
        return

    update_order_status(order_id, 'approved')

    admin = get_user(user_id)
    admin_name = admin.get('name', 'أدمن') if admin else 'أدمن'
    original_text = callback.message.text or callback.message.caption or ""
    try:
        await callback.message.edit_text(
            original_text + to_rtl(f"\n\n↩️ <b>تم رفض طلب الإلغاء بواسطة:</b> {admin_name}"),
            parse_mode="HTML", reply_markup=None,
        )
    except Exception:
        pass

    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(f"↩️ <b>تم رفض طلب الإلغاء للطلب #{order_id}</b>\nسيبقى الطلب نشطًا."),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await callback.answer("تم رفض الإلغاء.", show_alert=True)


# ═══════════════════════════════════════════════════
#  REACTIVATE ORDER
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("reactivate_order:"))
async def reactivate_order_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not is_staff(user_id):
        await callback.answer("ليس لديك صلاحية", show_alert=True)
        return

    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)
    if not order:
        await callback.answer("الطلب غير موجود", show_alert=True)
        return
    if order['status'] not in ('completed', 'cancelled'):
        await callback.answer("لا يمكن تنشيط هذا الطلب", show_alert=True)
        return

    if order['status'] == 'cancelled' and await _alert_if_short(callback, order):
        return

    if not order.get('approved_by_user_id'):
        if not try_deduct_credit():
            await callback.answer(
                to_rtl("⚠️ عدد الكريدت المتبقي انتهى!"),
                show_alert=True,
            )
            return
        update_order_tracking(order_id, 'approved_by_user_id', user_id)

    update_order_status(order_id, 'approved')

    try:
        await callback.bot.send_message(
            chat_id=order['user_id'],
            text=to_rtl(f"🔄 <b>تم إعادة تنشيط طلبك رقم #{order_id}</b>"),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Could not notify client {order['user_id']}: {e}")

    await show_orders_list(callback, "active", edit=True)

# ═══════════════════════════════════════════════════
#  BACK TO ORDERS LIST
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("back_to_orders:"))
async def back_to_orders(callback: types.CallbackQuery):
    status = callback.data.split(":")[1]
    filter_status = 'active' if status in ('pending', 'approved', 'cancellation_requested') else status
    await show_orders_list(callback, filter_status, edit=True)
