# Client/client_orders.py

from aiogram import Router, F, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext

from database import (
    get_order,
    get_user,
    get_user_orders,
    update_order_status,
    get_payment_method_by_id,
    get_setting,
    update_order_tracking,
    format_credits,
)

from Admin.order_handling import _send_review_requests
from shared.order_utils import build_order_message
from shared.constants import ORDER_STATUS_EMOJI
from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.main_menu import send_main_menu_to_user

router = Router()

ORDER_CATEGORIES = {
    'active': {'title': 'الطلبات النشطة', 'statuses': ['pending', 'approved', 'cancellation_requested']},
    'completed': {'title': 'الطلبات المكتملة', 'statuses': ['completed']},
    'cancelled': {'title': 'الطلبات الملغاة', 'statuses': ['cancelled']}
}


def chunk_list(items, chunk_size=1):
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


# ═══════════════════════════════════════════════════
#  ORDERS MENU
# ═══════════════════════════════════════════════════
async def show_client_orders_menu(event, edit: bool = False):
    user_id = event.from_user.id
    user_orders = get_user_orders(user_id)

    total = len(user_orders)
    active_count = sum(1 for o in user_orders if o['status'] in ORDER_CATEGORIES['active']['statuses'])
    completed_count = sum(1 for o in user_orders if o['status'] in ORDER_CATEGORIES['completed']['statuses'])
    cancelled_count = sum(1 for o in user_orders if o['status'] in ORDER_CATEGORIES['cancelled']['statuses'])

    text = (
        "📦 <b>طلباتي</b>\n\n"
        "تابع حالة طلباتك السابقة والحالية من هنا.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>إجمالي طلباتك:</b> {total}\n"
        f"   • 🔄 نشطة: {active_count}\n"
        f"   • ✅ مكتملة: {completed_count}\n"
        f"   • ❌ ملغاة: {cancelled_count}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔄 نشطة", callback_data="client_orders_active"),
            InlineKeyboardButton(text="✅ مكتملة", callback_data="client_orders_completed"),
            InlineKeyboardButton(text="❌ ملغاة", callback_data="client_orders_cancelled"),
        ],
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


@router.callback_query(F.data == "client_orders_back_to_main")
async def client_orders_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        callback.bot,
        callback.from_user.id,
        name=callback.from_user.first_name,
        edit_message=callback.message,
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ORDERS LIST
# ═══════════════════════════════════════════════════
async def show_client_orders_list(event, category: str, page: int = 0, edit: bool = False):
    user_id = event.from_user.id
    user_orders = get_user_orders(user_id)

    allowed_statuses = ORDER_CATEGORIES[category]['statuses']
    filtered_orders = [o for o in user_orders if o['status'] in allowed_statuses]
    title = ORDER_CATEGORIES[category]['title']

    per_page = 5
    total_pages = (len(filtered_orders) + per_page - 1) // per_page if filtered_orders else 1
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    items = filtered_orders[start:start + per_page]

    if not filtered_orders:
        text = f"📭 <b>لا توجد {title}</b>"
    else:
        text = f"📋 <b>{title}</b>"
        if total_pages > 1:
            text += f"\n(صفحة {page+1}/{total_pages})"

    item_buttons = [
        (f"#{order['id']} {ORDER_STATUS_EMOJI.get(order['status'], '')}", f"client_show_order:{order['id']}")
        for order in items
    ]

    prev_cb = f"client_orders_page:{category}:{page-1}" if page > 0 else None
    next_cb = f"client_orders_page:{category}:{page+1}" if page < total_pages - 1 else None

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=prev_cb,
        next_cb=next_cb,
        back_cb="client_orders_menu",
    )

    if markup is None:
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع لقائمة الطلبات", callback_data="client_orders_menu")]
        ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  LIST HANDLERS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_orders_menu")
async def process_client_orders_menu(callback: types.CallbackQuery):
    await show_client_orders_menu(callback, edit=True)


@router.callback_query(F.data == "client_orders_active")
async def show_active_orders(callback: types.CallbackQuery):
    await show_client_orders_list(callback, 'active', edit=True)


@router.callback_query(F.data == "client_orders_completed")
async def show_completed_orders(callback: types.CallbackQuery):
    await show_client_orders_list(callback, 'completed', edit=True)


@router.callback_query(F.data == "client_orders_cancelled")
async def show_cancelled_orders(callback: types.CallbackQuery):
    await show_client_orders_list(callback, 'cancelled', edit=True)


@router.callback_query(F.data.startswith("client_orders_page:"))
async def client_orders_page(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    await show_client_orders_list(callback, parts[1], page=int(parts[2]), edit=True)


# ═══════════════════════════════════════════════════
#  ORDER DETAILS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_show_order:"))
async def client_show_order(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)

    if not order:
        await callback.answer("الطلب غير موجود.", show_alert=True)
        return

    if order['user_id'] != callback.from_user.id:
        await callback.answer("هذا الطلب لا يخصك.", show_alert=True)
        return

    user = get_user(order['user_id'])
    payment_method = get_payment_method_by_id(order['payment_method_id']) if order.get('payment_method_id') else None
    if not payment_method:
        payment_method = {"name": "غير محدد", "category": "cash", "account_details": {}, "notes": ""}

    discount_amount = order.get('discount_amount', 0) or 0

    order_text = build_order_message(
        user=user,
        cart=order['items'],
        payment_method=payment_method,
        order_id=order_id,
        show_personal=False,
        delivery_location=order.get('delivery_location', ''),
        discount_amount=discount_amount,
    )

    status_ar = ORDER_STATUS_EMOJI.get(order['status'], order['status'])
    order_text += to_rtl(f"\n\n<b>الحالة:</b> {status_ar}")

    buttons = []

    if order['status'] == 'pending':
        buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order_id}"))
    elif order['status'] == 'approved':
        buttons.append(InlineKeyboardButton(text="✅ استلمت الطلب", callback_data=f"client_confirm_receipt:{order_id}"))
        buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order_id}"))
        buttons.append(InlineKeyboardButton(text="❌ طلب إلغاء الطلب", callback_data=f"client_request_cancel:{order_id}"))
    elif order['status'] == 'completed':
        buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order_id}"))
        buttons.append(InlineKeyboardButton(text="🔄 إعادة تفعيل الطلب", callback_data=f"client_reactivate:{order_id}"))
    elif order['status'] == 'cancellation_requested':
        buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order_id}"))
        buttons.append(InlineKeyboardButton(text="⏳ طلب الإلغاء قيد المراجعة", callback_data="noop"))
    elif order['status'] == 'cancelled':
        buttons.append(InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order_id}"))

    if order['status'] in ('pending', 'approved', 'cancellation_requested'):
        back_filter = 'active'
    elif order['status'] == 'completed':
        back_filter = 'completed'
    else:
        back_filter = 'cancelled'

    buttons.append(InlineKeyboardButton(text="🔙 رجوع للقائمة", callback_data=f"back_to_client_orders:{back_filter}"))

    markup = InlineKeyboardMarkup(inline_keyboard=chunk_list(buttons, 1))

    await callback.message.edit_text(order_text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("back_to_client_orders:"))
async def back_to_client_orders(callback: types.CallbackQuery):
    await show_client_orders_list(callback, callback.data.split(":")[1], edit=True)


# ═══════════════════════════════════════════════════
#  CANCEL REQUEST
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_request_cancel:"))
async def client_request_cancel(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)

    if not order or order['user_id'] != callback.from_user.id:
        await callback.answer("طلب غير صالح", show_alert=True)
        return

    if order['status'] != 'approved':
        await callback.answer("لا يمكن إلغاء هذا الطلب حالياً.", show_alert=True)
        return

    update_order_status(order_id, 'cancellation_requested')

    admin_group_id_str = get_setting('admin_group_id')
    if admin_group_id_str:
        user = get_user(order['user_id'])
        payment_method = get_payment_method_by_id(order['payment_method_id']) if order.get('payment_method_id') else None
        if not payment_method:
            payment_method = {"name": "غير محدد", "category": "cash", "account_details": {}, "notes": ""}

        order_text = build_order_message(
            user=user,
            cart=order['items'],
            payment_method=payment_method,
            order_id=order_id,
            show_personal=True,
            delivery_location=order.get('delivery_location', '')
        )
        order_text += to_rtl("\n\n⚠️ <b>العميل يطلب إلغاء هذا الطلب</b>")
        order_text += to_rtl(f"\n\n💳 <b>الكريدت المتبقي:</b> <code>({format_credits()})</code>")

        approve_btn = InlineKeyboardButton(text="✅ الموافقة على الإلغاء", callback_data=f"approve_cancellation:{order_id}")
        reject_btn = InlineKeyboardButton(text="↩️ رفض الإلغاء", callback_data=f"reject_cancellation:{order_id}")
        markup = InlineKeyboardMarkup(inline_keyboard=[[approve_btn, reject_btn]])

        try:
            await callback.bot.send_message(chat_id=int(admin_group_id_str), text=order_text, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            print(f"Could not send cancellation request to admin group: {e}")

    await callback.message.edit_text(
        to_rtl(f"⏳ <b>تم إرسال طلب إلغاء الطلب #{order_id} للمراجعة.</b>"),
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════
#  REACTIVATE COMPLETED ORDER
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_reactivate:"))
async def client_reactivate(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)

    if not order or order['user_id'] != callback.from_user.id:
        await callback.answer("طلب غير صالح", show_alert=True)
        return

    if order['status'] != 'completed':
        await callback.answer("لا يمكن إعادة تفعيل هذا الطلب.", show_alert=True)
        return

    update_order_status(order_id, 'pending')

    admin_group_id_str = get_setting('admin_group_id')
    if admin_group_id_str:
        user = get_user(order['user_id'])
        payment_method = get_payment_method_by_id(order['payment_method_id']) if order.get('payment_method_id') else None
        if not payment_method:
            payment_method = {"name": "غير محدد", "category": "cash", "account_details": {}, "notes": ""}

        order_text = build_order_message(
            user=user,
            cart=order['items'],
            payment_method=payment_method,
            order_id=order_id,
            show_personal=True,
            delivery_location=order.get('delivery_location', '')
        )
        order_text += to_rtl("\n\n🔄 <b>طلب مُعاد تفعيله من قبل العميل</b>")
        order_text += to_rtl(f"\n\n💳 <b>الكريدت المتبقي:</b> <code>({format_credits()})</code>")

        approve_btn = InlineKeyboardButton(text="✅ الموافقة", callback_data=f"approve_order:{order_id}")
        cancel_btn = InlineKeyboardButton(text="❌ إلغاء", callback_data=f"cancel_order:{order_id}")
        markup = InlineKeyboardMarkup(inline_keyboard=[[approve_btn, cancel_btn]])

        try:
            await callback.bot.send_message(chat_id=int(admin_group_id_str), text=order_text, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            print(f"Could not send reactivation request to admin group: {e}")

    await callback.message.edit_text(
        to_rtl(f"⏳ <b>تم إرسال طلبك #{order_id} للإدارة مرة أخرى.</b>"),
        parse_mode="HTML"
    )
    

# ═══════════════════════════════════════════════════
#  ENTRY FROM MAIN MENU
# ═══════════════════════════════════════════════════
async def show_orders_from_message(message: types.Message):
    await show_client_orders_menu(message)


# ═══════════════════════════════════════════════════
#  CONFIRM RECEIPT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_confirm_receipt:"))
async def client_confirm_receipt(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)

    if not order or order['user_id'] != callback.from_user.id:
        await callback.answer("طلب غير صالح", show_alert=True)
        return

    if order['status'] != 'approved':
        await callback.answer("لا يمكن تأكيد هذا الطلب.", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، استلمت الطلب", callback_data=f"client_confirm_receipt_final:{order_id}")],
        [InlineKeyboardButton(text="❌ لا", callback_data=f"client_show_order:{order_id}")],
    ])
    await callback.message.edit_text(
        to_rtl(
            f"⚠️ <b>تأكيد استلام الطلب #{order_id}</b>\n\n"
            f"هل أنت متأكد من استلام الطلب؟"
        ),
        reply_markup=kb,
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_confirm_receipt_final:"))
async def client_confirm_receipt_final(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = get_order(order_id)

    if not order or order['user_id'] != callback.from_user.id:
        await callback.answer("طلب غير صالح", show_alert=True)
        return

    if order['status'] != 'approved':
        await callback.answer("لا يمكن تأكيد هذا الطلب.", show_alert=True)
        return

    update_order_status(order_id, 'completed')

    approver_id = order.get('approved_by_user_id')
    if approver_id:
        update_order_tracking(order_id, 'delivered_by_user_id', approver_id)
        try:
            await callback.bot.send_message(
                approver_id,
                to_rtl(
                    f"✅ <b>تأكيد استلام الطلب #{order_id}</b>\n\n"
                    f"العميل أكد استلام الطلب بنجاح."
                ),
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"⚠️ failed to notify approver {approver_id}: {e}")

    text = to_rtl(f"✅ <b>تم تأكيد استلام الطلب #{order_id}</b>\n\nشكراً لتعاملك معنا!")

    await callback.message.edit_text(text, parse_mode="HTML")
    await callback.answer("تم تأكيد الاستلام ✅", show_alert=True)

    try:
        await _send_review_requests(callback.bot, order_id, order['user_id'])
    except Exception as e:
        print(f"⚠️ review requests error: {e}")
