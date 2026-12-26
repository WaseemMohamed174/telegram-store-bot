# Client/client_products.py

from typing import Optional

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    get_all_categories,
    get_products_by_category,
    get_product,
    get_or_create_default_cart,
    create_cart,
    get_user_carts,
    get_cart_by_id,
    rename_cart,
    delete_cart,
    add_to_cart_v2,
    remove_from_cart_v2,
    get_cart_items_v2,
    clear_cart_v2,
    get_cart_item_v2,
    get_product_total_qty_in_user_carts,
    set_cart_as_used,
    get_payment_methods,
    get_payment_method_by_id,
    update_order_client_message_id,
    get_user,
    get_setting,
    create_order,
    get_stock_shortages,
    validate_coupon,
    record_coupon_usage,
    get_product_by_id,
    toggle_cart_reminders,
    is_in_wishlist,
    add_to_wishlist,
    remove_from_wishlist,
    get_user_wishlist,
    get_cart_suggestions,
    get_media,
    has_credits,
    format_credits,
)

from shared.order_utils import build_order_message, CATEGORY_AR
from Anonymous.registration import RegistrationStates
from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.main_menu import send_main_menu_to_user

router = Router()


# ═══════════════════════════════════════════════════
#  STATES
# ═══════════════════════════════════════════════════
class CartStates(StatesGroup):
    waiting_for_new_cart_name = State()
    waiting_for_rename_cart_name = State()


class CheckoutStates(StatesGroup):
    waiting_for_delivery_location = State()
    waiting_for_coupon_code = State()


# ═══════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════
def chunk_list(items, chunk_size=2):
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


def get_product_id_by_cat_name(cat: str, pro: str) -> Optional[int]:
    products = get_products_by_category(cat)
    data = products.get(pro)
    return data.get('id') if data else None


def get_active_products(cat: str):
    return {name: data for name, data in get_products_by_category(cat).items() if data.get('is_active', True)}


def _make_input_file(media_row: dict) -> BufferedInputFile:
    file_name = media_row.get('file_name') or f"media_{media_row['id']}"
    if not any(file_name.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.mp4', '.webm', '.gif')):
        ext = '.mp4' if media_row.get('media_type') == 'video' else '.jpg'
        file_name = f"{file_name}{ext}"
    return BufferedInputFile(file=media_row['data'], filename=file_name)


# ═══════════════════════════════════════════════════
#  CATEGORIES LIST
# ═══════════════════════════════════════════════════
async def show_client_categories(event, edit=False):
    cats = get_all_categories()
    if not cats:
        msg = to_rtl("⚠️ لا توجد فئات حالياً.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg, parse_mode="HTML")
        return

    msg = to_rtl(
        "🛍️ <b>قسم المنتجات</b>\n\n"
        "تصفح فئات المنتجات واختر ما يناسبك.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📂 <b>الفئات المتاحة ({len(cats)}):</b>"
    )

    rows = [[InlineKeyboardButton(text="❤️ المنتجات المفضلة", callback_data="client_wishlist_view:0")]]
    cat_buttons = [
        InlineKeyboardButton(text=f"📁 {cat}", callback_data=f"client_show_category:{cat}")
        for cat in cats
    ]
    rows += chunk_list(cat_buttons, 2)
    rows.append([InlineKeyboardButton(text="🔍 بحث عن منتج", callback_data="client_search_start")])
    rows.append([InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")])

    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(msg, reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(msg, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(msg, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "client_products_back_to_main")
async def client_products_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        callback.bot,
        callback.from_user.id,
        name=callback.from_user.first_name,
        edit_message=callback.message,
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  CATEGORY PRODUCTS LIST
# ═══════════════════════════════════════════════════
async def show_client_product_list(event, cat: str, page: int = 0, edit: bool = False):
    products = get_active_products(cat)
    if not products:
        msg = to_rtl("⚠️ لا توجد منتجات في هذه الفئة.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg, parse_mode="HTML")
        return

    PER_PAGE = 10
    total_pages = (len(products) + PER_PAGE - 1) // PER_PAGE
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = list(products.items())[start:start + PER_PAGE]

    msg = f"<b>📋 منتجات فئة:</b> <i>{cat}</i>"
    if total_pages > 1:
        msg += f"\n(صفحة {page + 1}/{total_pages})"
    msg = to_rtl(msg)

    item_buttons = []
    for idx, (pro, data) in enumerate(items, start=start + 1):
        pid = data.get('id')
        cb = f"client_show_product_id:{pid}" if pid else f"client_show_product:{cat}:{pro}"
        item_buttons.append((f"{idx}. {pro}", cb))

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=2,
        prev_cb=f"client_cat_page:{cat}:{page - 1}" if page > 0 else None,
        next_cb=f"client_cat_page:{cat}:{page + 1}" if page < total_pages - 1 else None,
        back_cb="client_show_categories",
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 الرجوع للفئات", callback_data="client_show_categories")]
    ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(msg, reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(msg, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(msg, reply_markup=markup, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  DISPLAY SINGLE PRODUCT
# ═══════════════════════════════════════════════════
async def display_client_product(event, cat: str, pro: str, media_index: int = 0, media_type: str = "photo"):
    product = get_product(cat, pro)
    if not product or not product.get('is_active', True):
        msg = to_rtl("⚠️ هذا المنتج غير متاح حاليًا.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg, parse_mode="HTML")
        return

    images = product['images']
    videos = product['videos']
    products_in_cat = get_active_products(cat)
    products_list = list(products_in_cat.keys())
    len_products = len(products_in_cat)
    current_index = products_list.index(pro)

    is_callback = isinstance(event, types.CallbackQuery)
    callback = event if is_callback else None
    msg = event.message if is_callback else event

    if media_type == "video" and videos:
        media_list = videos
        input_media_class = types.InputMediaVideo
        media_type_arabic = "فيديو"
    else:
        media_list = images
        input_media_class = types.InputMediaPhoto
        media_type_arabic = "صورة"

    current_media = get_media(media_list[media_index]) if 0 <= media_index < len(media_list) else None

    qty_in_carts = get_product_total_qty_in_user_carts(msg.chat.id, cat, pro)

    lines = [
        "<b>📦 المنتج</b>",
        f"<b>📌 الاسم:</b> <i>{pro}</i>",
        f"<b>💰 السعر:</b> <code>{product['price']}</code>",
        f"<b>📊 الكمية المتوفرة:</b> <code>{product['quantity']}</code>",
        "",
    ]

    if qty_in_carts > 0:
        lines.append("━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"🛒 <b>لديك في سلتك:</b> <b>{qty_in_carts}</b> قطعة من هذا المنتج ✅")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
        lines.append("")

    lines.append(f"<b>📝 الوصف:</b>\n{product['description']}")
    lines.append("")
    lines.append(f"<b>🔢 رقم المنتج:</b> ({current_index + 1}/{len_products})")

    if current_media:
        lines.append(f"<b>🔢 رقم {media_type_arabic}:</b> ({media_index + 1}/{len(media_list)})")
    else:
        lines.append(f"<b>⚠️ لا توجد {media_type_arabic} لعرضها</b>")

    description = to_rtl("\n".join(lines))

    rows = []

    if current_media and len(media_list) > 1:
        total = len(media_list)
        prev_idx = (media_index - 1) % total
        next_idx = (media_index + 1) % total
        media_label = "🖼️" if media_type == "photo" else "🎥"
        rows.append([
            InlineKeyboardButton(text="◀️", callback_data=f"client_prev_media:{cat}:{pro}:{prev_idx}:{media_type}"),
            InlineKeyboardButton(text=f"{media_label} ({media_index + 1}/{total})", callback_data="ignore"),
            InlineKeyboardButton(text="▶️", callback_data=f"client_next_media:{cat}:{pro}:{next_idx}:{media_type}"),
        ])

    prev_prod_idx = (current_index - 1) % len_products
    next_prod_idx = (current_index + 1) % len_products
    rows.append([
        InlineKeyboardButton(text="◀️", callback_data=f"client_prev_product:{cat}:{prev_prod_idx}"),
        InlineKeyboardButton(text=f"📄 ({current_index + 1}/{len_products})", callback_data="ignore"),
        InlineKeyboardButton(text="▶️", callback_data=f"client_next_product:{cat}:{next_prod_idx}"),
    ])

    if media_type == "photo" and videos:
        rows.append([InlineKeyboardButton(text="🎥 عرض الفيديو", callback_data=f"client_show_video:{cat}:{pro}")])
    elif media_type == "video" and images:
        rows.append([InlineKeyboardButton(text="🖼️ عرض الصور", callback_data=f"client_show_photo:{cat}:{pro}")])

    rows.append([
        InlineKeyboardButton(text="➕5", callback_data=f"cart_add:{cat}:{pro}:5"),
        InlineKeyboardButton(text="➕1", callback_data=f"cart_add:{cat}:{pro}:1"),
        InlineKeyboardButton(text="➖1", callback_data=f"cart_remove:{cat}:{pro}:1"),
        InlineKeyboardButton(text="➖5", callback_data=f"cart_remove:{cat}:{pro}:5"),
    ])

    rows.append([InlineKeyboardButton(
        text="🛒 إتمام الطلب",
        callback_data=f"client_carts_list:{cat}:{pro}",
    )])

    product_data = products_in_cat.get(pro, {})
    real_pid = product_data.get('id')

    if real_pid:
        in_wishlist = is_in_wishlist(msg.chat.id, real_pid)
        wishlist_btn = InlineKeyboardButton(
            text="💔 إزالة من المفضلة" if in_wishlist else "❤️ إضافة للمفضلة",
            callback_data=f"wishlist_toggle:{real_pid}",
        )
        rows.append([wishlist_btn])

    rows.append([InlineKeyboardButton(text="🔙 الرجوع للفئة", callback_data=f"client_show_category_delete:{cat}")])

    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    if not current_media:
        if is_callback:
            if msg.photo or msg.video:
                await msg.delete()
                await msg.answer(description, reply_markup=markup, parse_mode="HTML")
            else:
                await msg.edit_text(description, reply_markup=markup, parse_mode="HTML")
            await callback.answer()
        else:
            await msg.answer(description, reply_markup=markup, parse_mode="HTML")
        return

    if not is_callback:
        if media_type == "video":
            await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
        else:
            await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
        return

    if msg.photo or msg.video:
        try:
            media = input_media_class(media=_make_input_file(current_media), caption=description, parse_mode="HTML")
            await msg.edit_media(media=media, reply_markup=markup)
        except Exception:
            await msg.delete()
            if media_type == "video":
                await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
            else:
                await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
    else:
        await msg.delete()
        if media_type == "video":
            await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
        else:
            await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  CARTS LIST
# ═══════════════════════════════════════════════════
async def show_client_carts(event, state: FSMContext = None, edit: bool = False):
    user_id = event.from_user.id
    get_or_create_default_cart(user_id)
    carts = get_user_carts(user_id)

    last_product = None
    if state is not None:
        try:
            last_product = (await state.get_data()).get('last_viewed_product')
        except Exception:
            last_product = None

    lines = [
        "🛒 <b>سلاتك</b>\n",
        "⭐ <b>السلة الرئيسية</b> هي سلتك الافتراضية اللي بتُضاف لها المنتجات تلقائيًا.",
        "💡 لو عايز تجمع منتجات في مجموعات مختلفة (زي: سلة العطور، سلة الهدايا)، اضغط على <b>➕ إنشاء سلة جديدة</b>.",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📊 <b>لديك {len(carts)} سلة:</b>",
    ]
    for c in carts:
        default_mark = " ⭐" if c['is_default'] else ""
        lines.append(
            f"<b>🛒 {c['cart_name']}</b>{default_mark}\n"
            f"   └ 📦 {c['items_count']} منتج، {c['total_quantity']} قطعة\n"
            f"   └ 💰 الإجمالي: <b>{c['total_value']:.2f}</b>"
        )
    text = to_rtl("\n".join(lines))

    rows = [
        [InlineKeyboardButton(
            text=f"🛒 {c['cart_name']}{' ⭐' if c['is_default'] else ''}  ({c['items_count']})",
            callback_data=f"cart_view:{c['id']}",
        )]
        for c in carts
    ]

    rows.append([InlineKeyboardButton(text="➕ إنشاء سلة جديدة", callback_data="cart_create_new")])

    if last_product and last_product.get('cat') and last_product.get('pro'):
        rows.append([InlineKeyboardButton(
            text="🔙 رجوع للمنتج",
            callback_data=f"client_show_product:{last_product['cat']}:{last_product['pro']}",
        )])
    else:
        rows.append([InlineKeyboardButton(text="🛍️ عرض الفئات", callback_data="client_show_categories")])

    rows.append([InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")])

    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    if isinstance(event, types.CallbackQuery):
        if edit:
            try:
                await event.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
            except Exception:
                await event.message.answer(text, reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(text, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML")


async def show_cart_from_message(message: types.Message, state: FSMContext = None):
    if state is not None:
        await state.update_data(last_viewed_product=None)
    await show_client_carts(message, state, edit=False)


# ═══════════════════════════════════════════════════
#  VIEW SPECIFIC CART
# ═══════════════════════════════════════════════════
async def view_specific_cart(event, cart_id: int, state: FSMContext = None, edit: bool = False):
    cart = get_cart_by_id(cart_id)
    if not cart:
        if isinstance(event, types.CallbackQuery):
            await event.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        else:
            await event.answer(to_rtl("⚠️ السلة غير موجودة."), parse_mode="HTML")
        return

    user_id = event.from_user.id
    if cart['user_id'] != user_id:
        if isinstance(event, types.CallbackQuery):
            await event.answer(to_rtl("⚠️ هذه السلة ليست لك."), show_alert=True)
        return

    cart_items = get_cart_items_v2(cart_id)

    if not cart_items:
        text = to_rtl(
            f"🛒 <b>{cart['cart_name']}</b>\n\n"
            "📭 <i>هذه السلة فارغة.</i>\n\n"
            "تصفح المنتجات وأضف ما تريد."
        )
        rows = [
            [
                InlineKeyboardButton(text="🛍️ تصفح المنتجات", callback_data="client_show_categories"),
                InlineKeyboardButton(text="✏️ تعديل اسم السلة", callback_data=f"cart_rename:{cart_id}"),
            ],
            [InlineKeyboardButton(text="🔙 رجوع للسلات", callback_data="client_carts_list")],
        ]
        markup = InlineKeyboardMarkup(inline_keyboard=rows)
        await _render_cart_message(event, text, markup, edit=edit)
        return

    totals = await calculate_cart_totals(user_id, cart_id, state)

    lines = [f"<b>🛒 {cart['cart_name']}</b>\n"]
    total_items = 0
    for cat, products in cart_items.items():
        for pro, data in products.items():
            qty = data['quantity']
            price = data['price']
            item_total = qty * price
            total_items += qty
            lines.append(f"📦 <b>{pro}</b>")
            lines.append(f"   └ الفئة: {cat}")
            lines.append(f"   └ الكمية: {qty} × {price} = <b>{item_total}</b>")
            lines.append("")

    lines.append("━━━━━━━━━━━━━━━━")
    lines.append(f"🧾 <b>إجمالي القطع:</b> {total_items}")
    lines.append(f"💰 <b>الإجمالي الفرعي:</b> {totals['subtotal']:.2f}")

    if totals['coupon_discount'] > 0:
        lines.append(f"🎟️ <b>خصم كوبون ({totals['coupon_info']['code']}):</b> -{totals['coupon_discount']:.2f}")
    if totals['coupon_error']:
        lines.append(f"⚠️ <i>الكوبون لم يعد صالحًا: {totals['coupon_error']}</i>")

    if totals['coupon_discount'] > 0:
        lines.append(f"💰 <b>الإجمالي النهائي:</b> {totals['final_total']:.2f}")
    else:
        lines.append(f"💰 <b>الإجمالي الكلي:</b> {totals['final_total']:.2f}")

    text = to_rtl("\n".join(lines))
    kb = await build_cart_keyboard(cart_items, cart_id, user_id, state)
    await _render_cart_message(event, text, kb, edit=edit)


async def _render_cart_message(event, text: str, markup, edit: bool):
    if isinstance(event, types.CallbackQuery):
        msg = event.message
        has_media = bool(msg.photo or msg.video or msg.document
                         or msg.animation or msg.audio or msg.voice or msg.sticker)
        if has_media:
            try:
                await msg.delete()
            except Exception:
                pass
            await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        else:
            if edit:
                try:
                    await msg.edit_text(text, reply_markup=markup, parse_mode="HTML")
                except Exception:
                    await msg.answer(text, reply_markup=markup, parse_mode="HTML")
            else:
                await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML")


async def build_cart_keyboard(cart_items, cart_id: int, user_id: int, state: FSMContext = None):
    kb = InlineKeyboardBuilder()
    for cat, products in cart_items.items():
        for pro in products:
            kb.button(text=f"➕ {pro}", callback_data=f"cart_inc:{cart_id}:{cat}:{pro}")
            kb.button(text=f"➖ {pro}", callback_data=f"cart_dec:{cart_id}:{cat}:{pro}")
    kb.adjust(2)

    coupon_btn = None

    if state is not None:
        data = await state.get_data()
        has_coupon = bool(data.get('applied_coupon_code'))

        coupon_btn = (
            InlineKeyboardButton(text="❌ إزالة الكوبون", callback_data="cart_remove_coupon")
            if has_coupon
            else InlineKeyboardButton(text="🎟️ تطبيق كوبون", callback_data="cart_apply_coupon")
        )

    kb.row(InlineKeyboardButton(text="✅ إتمام الطلب", callback_data=f"cart_checkout:{cart_id}"))

    if coupon_btn:
        kb.row(
            InlineKeyboardButton(text="🔥 اقتراحات ذكية", callback_data=f"cart_suggestions:{cart_id}"),
            coupon_btn,
        )
    else:
        kb.row(InlineKeyboardButton(text="🔥 اقتراحات ذكية", callback_data=f"cart_suggestions:{cart_id}"))

    kb.row(InlineKeyboardButton(text="🗑️ إفراغ السلة", callback_data=f"cart_clear:{cart_id}"))
    kb.row(InlineKeyboardButton(text="✏️ تعديل اسم السلة", callback_data=f"cart_rename:{cart_id}"))
    kb.row(InlineKeyboardButton(text="🔙 رجوع للسلات", callback_data="client_carts_list"))

    return kb.as_markup()


# ═══════════════════════════════════════════════════
#  CALCULATE CART TOTALS
# ═══════════════════════════════════════════════════
async def calculate_cart_totals(user_id: int, cart_id: int, state: FSMContext = None) -> dict:
    cart_items = get_cart_items_v2(cart_id)
    subtotal = sum(
        data['quantity'] * data['price']
        for products in cart_items.values()
        for data in products.values()
    )

    result = {
        'subtotal': subtotal,
        'coupon_info': None,
        'coupon_discount': 0.0,
        'coupon_error': None,
        'final_total': subtotal,
    }

    if not state:
        return result

    data = await state.get_data()

    coupon_code = data.get('applied_coupon_code')
    if coupon_code:
        v = validate_coupon(coupon_code, user_id, subtotal)
        if v['valid']:
            result['coupon_info'] = v['coupon']
            result['coupon_discount'] = v['discount']
        else:
            result['coupon_error'] = v['error']
            await state.update_data(applied_coupon_code=None)

    result['final_total'] = max(0, subtotal - result['coupon_discount'])
    return result


# ═══════════════════════════════════════════════════
#  CARTS LIST CALLBACK
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_carts_list"))
async def show_carts_list_callback(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    if len(parts) >= 3:
        await state.update_data(last_viewed_product={'cat': parts[1], 'pro': parts[2]})
    await show_client_carts(callback, state, edit=True)


# ═══════════════════════════════════════════════════
#  CREATE NEW CART
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "cart_create_new")
async def cart_create_new_start(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(CartStates.waiting_for_new_cart_name)
    await callback.message.edit_text(
        to_rtl(
            "✏️ <b>أرسل اسم السلة الجديدة:</b>\n\n"
            "مثال: <code>سلة العطور</code> أو <code>سلة الهدايا</code>"
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="cart_create_cancel")]
        ]),
    )
    await callback.answer()


@router.callback_query(F.data == "cart_create_cancel")
async def cart_create_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_client_carts(callback, state, edit=True)


@router.message(CartStates.waiting_for_new_cart_name)
async def cart_new_name_received(message: types.Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا، أرسل اسمًا صحيحًا."), parse_mode="HTML")
        return
    if len(name) > 40:
        await message.answer(to_rtl("⚠️ الاسم طويل جدًا (40 حرف كحد أقصى)."), parse_mode="HTML")
        return

    user_id = message.from_user.id
    existing = get_user_carts(user_id)
    if any(c['cart_name'].lower() == name.lower() for c in existing):
        await message.answer(to_rtl("⚠️ عندك سلة بنفس الاسم بالفعل. اختر اسمًا آخر."), parse_mode="HTML")
        return

    cart_id = create_cart(user_id, name)
    await state.clear()

    if not cart_id:
        await message.answer(to_rtl("⚠️ حدث خطأ أثناء إنشاء السلة، حاول مرة أخرى."), parse_mode="HTML")
        return

    await message.answer(to_rtl(f"✅ تم إنشاء سلة <b>{name}</b> بنجاح."), parse_mode="HTML")
    await show_client_carts(message, state, edit=False)


# ═══════════════════════════════════════════════════
#  VIEW CART CALLBACK
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_view:"))
async def cart_view_callback(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    await view_specific_cart(callback, cart_id, state, edit=True)


# ═══════════════════════════════════════════════════
#  RENAME CART
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_rename:"))
async def cart_rename_start(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    await state.update_data(rename_cart_id=cart_id)
    await state.set_state(CartStates.waiting_for_rename_cart_name)
    await callback.message.edit_text(
        to_rtl(
            f"✏️ <b>الاسم الحالي:</b> {cart['cart_name']}\n\n"
            f"أرسل الاسم الجديد:"
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"cart_view:{cart_id}")]
        ]),
    )
    await callback.answer()


@router.message(CartStates.waiting_for_rename_cart_name)
async def cart_rename_name_received(message: types.Message, state: FSMContext):
    new_name = message.text.strip()
    if not new_name:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    if len(new_name) > 40:
        await message.answer(to_rtl("⚠️ الاسم طويل جدًا (40 حرف كحد أقصى)."), parse_mode="HTML")
        return

    data = await state.get_data()
    cart_id = data.get('rename_cart_id')
    if not cart_id:
        await state.clear()
        await message.answer(to_rtl("⚠️ حدث خطأ، حاول مرة أخرى."), parse_mode="HTML")
        return

    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != message.from_user.id:
        await state.clear()
        await message.answer(to_rtl("⚠️ السلة غير موجودة."), parse_mode="HTML")
        return

    existing = get_user_carts(message.from_user.id)
    if any(c['cart_name'].lower() == new_name.lower() and c['id'] != cart_id for c in existing):
        await message.answer(to_rtl("⚠️ عندك سلة بنفس الاسم بالفعل."), parse_mode="HTML")
        return

    rename_cart(cart_id, new_name)
    await state.clear()
    await message.answer(to_rtl(f"✅ تم تعديل الاسم إلى <b>{new_name}</b>."), parse_mode="HTML")
    await view_specific_cart(message, cart_id, state, edit=False)


# ═══════════════════════════════════════════════════
#  DELETE CART
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_delete:"))
async def cart_delete_confirm(callback: types.CallbackQuery):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    if cart['is_default']:
        await callback.answer(to_rtl("⚠️ لا يمكن حذف السلة الافتراضية."), show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ نعم، احذف", callback_data=f"cart_delete_confirm:{cart_id}"),
            InlineKeyboardButton(text="❌ إلغاء", callback_data=f"cart_view:{cart_id}"),
        ]
    ])
    await callback.message.edit_text(
        to_rtl(
            f"⚠️ <b>تأكيد حذف السلة</b>\n\n"
            f"السلة: <b>{cart['cart_name']}</b>\n"
            f"سيتم حذف كل المنتجات اللي جواها. هل أنت متأكد؟"
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cart_delete_confirm:"))
async def cart_delete_execute(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    if delete_cart(cart_id):
        await callback.answer(to_rtl("✅ تم حذف السلة."), show_alert=False)
        await show_client_carts(callback, state, edit=True)
    else:
        await callback.answer(to_rtl("⚠️ لا يمكن حذف السلة الافتراضية."), show_alert=True)


# ═══════════════════════════════════════════════════
#  CART ADD (FROM PRODUCT PAGE)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_add:"))
async def cart_add_start(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro, qty_str = callback.data.split(":")
    qty = int(qty_str)

    user_id = callback.from_user.id
    get_or_create_default_cart(user_id)
    carts = get_user_carts(user_id)

    if len(carts) == 1:
        add_to_cart_v2(carts[0]['id'], cat, pro, qty)
        await callback.answer(to_rtl(f"✅ تمت إضافة {qty} إلى «{carts[0]['cart_name']}»"), show_alert=False)
        await display_client_product(callback, cat, pro)
        return

    await state.update_data(pending_cart_add={'cat': cat, 'pro': pro, 'qty': qty})

    rows = [
        [InlineKeyboardButton(
            text=f"🛒 {c['cart_name']}{' ⭐' if c['is_default'] else ''}  ({c['items_count']})",
            callback_data=f"cart_add_choose:{c['id']}",
        )]
        for c in carts
    ]
    rows.append([InlineKeyboardButton(text="➕ إنشاء سلة جديدة", callback_data="cart_add_new")])
    rows.append([InlineKeyboardButton(text="❌ إلغاء", callback_data=f"cart_add_cancel:{cat}:{pro}")])

    await callback.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.message.answer(
        to_rtl(
            f"🛒 <b>اختر السلة اللي تريد إضافة المنتج إليها:</b>\n\n"
            f"📦 المنتج: <b>{pro}</b>\n"
            f"🔢 الكمية: {qty}"
        ),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cart_add_choose:"))
async def cart_add_choose(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    pending = (await state.get_data()).get('pending_cart_add')
    if not pending:
        await callback.answer(to_rtl("⚠️ انتهت الجلسة، حاول مرة أخرى."), show_alert=True)
        return

    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    add_to_cart_v2(cart_id, pending['cat'], pending['pro'], pending['qty'])
    await state.update_data(pending_cart_add=None)

    await callback.answer(to_rtl(f"✅ تمت الإضافة إلى «{cart['cart_name']}»"), show_alert=False)
    await display_client_product(callback, pending['cat'], pending['pro'])


@router.callback_query(F.data == "cart_add_new")
async def cart_add_new_start(callback: types.CallbackQuery, state: FSMContext):
    if not (await state.get_data()).get('pending_cart_add'):
        await callback.answer(to_rtl("⚠️ انتهت الجلسة."), show_alert=True)
        return
    await state.set_state(CartStates.waiting_for_new_cart_name)
    await callback.message.answer(
        to_rtl("✏️ <b>أرسل اسم السلة الجديدة:</b>"),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="cart_add_cancel_new")]
        ]),
    )
    await callback.answer()


@router.callback_query(F.data == "cart_add_cancel_new")
async def cart_add_cancel_new(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer(to_rtl("تم الإلغاء."), show_alert=False)


@router.callback_query(F.data.startswith("cart_add_cancel:"))
async def cart_add_cancel(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.update_data(pending_cart_add=None)
    await display_client_product(callback, cat, pro)


# ═══════════════════════════════════════════════════
#  CART REMOVE (FROM PRODUCT PAGE)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_remove:"))
async def cart_remove_from_product(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro, qty_str = callback.data.split(":")
    qty = int(qty_str)

    target_cart = next(
        (c for c in get_user_carts(callback.from_user.id) if get_cart_item_v2(c['id'], cat, pro)),
        None,
    )
    if not target_cart:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود في أي سلة."), show_alert=True)
        return

    deleted = remove_from_cart_v2(target_cart['id'], cat, pro, qty)
    if deleted:
        await callback.answer(to_rtl(f"✅ تم حذف المنتج من «{target_cart['cart_name']}»"), show_alert=False)
    else:
        await callback.answer(to_rtl(f"✅ تم إنقاص {qty} من «{target_cart['cart_name']}»"), show_alert=False)
    await display_client_product(callback, cat, pro)


# ═══════════════════════════════════════════════════
#  CART INCREASE / DECREASE (INSIDE CART VIEW)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_inc:"))
async def cart_item_inc(callback: types.CallbackQuery, state: FSMContext):
    _, cart_id_str, cat, pro = callback.data.split(":")
    cart_id = int(cart_id_str)

    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    add_to_cart_v2(cart_id, cat, pro, 1)
    await view_specific_cart(callback, cart_id, state, edit=True)


@router.callback_query(F.data.startswith("cart_dec:"))
async def cart_item_dec(callback: types.CallbackQuery, state: FSMContext):
    _, cart_id_str, cat, pro = callback.data.split(":")
    cart_id = int(cart_id_str)

    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    remove_from_cart_v2(cart_id, cat, pro, 1)
    await view_specific_cart(callback, cart_id, state, edit=True)


# ═══════════════════════════════════════════════════
#  CLEAR CART
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_clear:"))
async def cart_clear_action(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    clear_cart_v2(cart_id)
    await state.update_data(applied_coupon_code=None)
    await callback.answer(to_rtl("🗑️ تم إفراغ السلة."), show_alert=False)
    await view_specific_cart(callback, cart_id, state, edit=True)


# ═══════════════════════════════════════════════════
#  CHECKOUT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_checkout:"))
async def cart_checkout(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    if not get_cart_items_v2(cart_id):
        await callback.answer(to_rtl("🛒 السلة فارغة."), show_alert=True)
        return

    await state.update_data(current_cart_id=cart_id)

    user = get_user(callback.from_user.id)
    if not user or not user.get('name') or not user.get('phone'):
        await state.update_data(next_action='checkout')
        await state.set_state(RegistrationStates.waiting_for_name)
        await callback.message.edit_text(
            to_rtl(
                "📝 <b>قبل إتمام الطلب، محتاجين نسجل بياناتك الأساسية.</b>\n\n"
                "من فضلك ادخل اسمك ✍️"
            ),
            parse_mode="HTML",
        )
        await callback.answer()
        return

    await show_payment_methods_for_checkout(callback)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  PAYMENT METHODS
# ═══════════════════════════════════════════════════
def build_payment_methods_keyboard():
    methods = get_payment_methods(active_only=True)
    if not methods:
        return None

    kb = InlineKeyboardBuilder()
    for m in methods:
        cat_ar = CATEGORY_AR.get(m['category'], m['category'])
        kb.button(text=f"{cat_ar}: {m['name']}", callback_data=f"client_select_payment:{m['id']}")
    kb.button(text="🔙 رجوع للسلة", callback_data="client_back_to_current_cart")
    kb.adjust(1)
    return kb.as_markup()


async def show_payment_methods_for_checkout(callback: types.CallbackQuery):
    markup = build_payment_methods_keyboard()
    if markup is None:
        await callback.answer(to_rtl("لا توجد طرق دفع متاحة حالياً."), show_alert=True)
        return
    await callback.message.edit_text(to_rtl("💳 <b>اختر طريقة الدفع:</b>"), reply_markup=markup, parse_mode="HTML")


async def show_payment_methods_for_checkout_message(message: types.Message):
    markup = build_payment_methods_keyboard()
    if markup is None:
        await message.answer(to_rtl("⚠️ لا توجد طرق دفع متاحة حالياً."), parse_mode="HTML")
        return
    await message.answer(to_rtl("💳 <b>اختر طريقة الدفع:</b>"), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "client_back_to_current_cart")
async def back_to_current_cart(callback: types.CallbackQuery, state: FSMContext):
    cart_id = (await state.get_data()).get('current_cart_id')
    if not cart_id:
        await callback.answer(to_rtl("⚠️ لم يتم تحديد السلة."), show_alert=True)
        return
    await view_specific_cart(callback, cart_id, state, edit=True)


# ═══════════════════════════════════════════════════
#  PAYMENT SELECTION → DELIVERY LOCATION
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_select_payment:"))
async def client_payment_selected(callback: types.CallbackQuery, state: FSMContext):
    method_id = int(callback.data.split(":")[1])
    if not get_payment_method_by_id(method_id):
        await callback.answer(to_rtl("طريقة الدفع غير موجودة."), show_alert=True)
        return

    cart_id = (await state.get_data()).get('current_cart_id')
    if not cart_id:
        await callback.answer(to_rtl("⚠️ لم يتم تحديد السلة."), show_alert=True)
        return

    if not get_cart_items_v2(cart_id):
        await callback.answer(to_rtl("السلة فارغة."), show_alert=True)
        return

    await state.update_data(payment_method_id=method_id)
    await state.set_state(CheckoutStates.waiting_for_delivery_location)

    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ إلغاء الطلب", callback_data="checkout_cancel")]
    ])
    await callback.message.edit_text(
        to_rtl(
            "📍 <b>من فضلك أرسل عنوان التوصيل</b>\n\n"
            "يمكنك إرسال:\n"
            "• نص بالعنوان بالتفصيل\n"
            "• أو مشاركة موقعك الحالي من تيليجرام\n\n"
            "هذا إجباري لإتمام الطلب."
        ),
        reply_markup=cancel_kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(CheckoutStates.waiting_for_delivery_location, F.content_type.in_({'text', 'location'}))
async def process_delivery_location(message: types.Message, state: FSMContext):
    if message.location:
        lat = message.location.latitude
        lon = message.location.longitude
        location_str = f"https://maps.google.com/?q={lat},{lon}"
    else:
        location_str = message.text.strip()
        if not location_str:
            await message.answer(to_rtl("⚠️ من فضلك أرسل عنوان صحيح أو موقع."), parse_mode="HTML")
            return

    data = await state.get_data()
    payment_method_id = data.get('payment_method_id')
    cart_id = data.get('current_cart_id')
    if not payment_method_id or not cart_id:
        await message.answer(to_rtl("⚠️ حدث خطأ، حاول مرة أخرى من البداية."), parse_mode="HTML")
        await state.clear()
        return

    await complete_order_after_location(message, state, payment_method_id, location_str, cart_id)


@router.callback_query(F.data == "checkout_cancel", CheckoutStates.waiting_for_delivery_location)
async def cancel_checkout(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(to_rtl("❌ تم إلغاء الطلب."), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  COMPLETE ORDER
# ═══════════════════════════════════════════════════
async def complete_order_after_location(message: types.Message, state: FSMContext,
                                        payment_method_id: int, delivery_location: str,
                                        cart_id: int):
    user_id = message.from_user.id
    user = get_user(user_id)
    if not user:
        await message.answer(to_rtl("⚠️ حدث خطأ في حسابك، من فضلك اضغط /start ثم حاول مرة أخرى."), parse_mode="HTML")
        await state.clear()
        return

    cart_items = get_cart_items_v2(cart_id)
    if not cart_items:
        await message.answer(to_rtl("🛒 السلة فارغة."), parse_mode="HTML")
        await state.clear()
        return

    method = get_payment_method_by_id(payment_method_id)
    if not method:
        await message.answer(to_rtl("⚠️ طريقة الدفع غير موجودة."), parse_mode="HTML")
        await state.clear()
        return

    shortages = get_stock_shortages(cart_items)
    if shortages:
        await message.answer(
            to_rtl("⚠️ الكمية المطلوبة مش متاحة:\n" + "\n".join(shortages) + "\n\nعدّل السلة وحاول تاني."),
        )
        await state.clear()
        return

    totals = await calculate_cart_totals(user_id, cart_id, state)
    if totals['coupon_error']:
        await message.answer(to_rtl(f"⚠️ مشكلة في الكوبون: {totals['coupon_error']}"), parse_mode="HTML")
        await state.clear()
        return

    if not has_credits():
        admin_group_id_str = get_setting('admin_group_id')
        if admin_group_id_str:
            attempted_text = build_order_message(
                user=user,
                cart=cart_items,
                payment_method=method,
                order_id=None,
                show_personal=True,
                delivery_location=delivery_location,
                discount_amount=totals['coupon_discount'],
                header="⚠️ <b>محاولة شراء مرفوضة - الكريدت خلص</b>\n",
            )
            attempted_text += to_rtl(
                f"\n\n━━━━━━━━━━━━━━━━━━━━\n"
                f"💳 <b>الكريدت المتبقي:</b> <code>({format_credits()})</code>\n"
                f"⚠️ <b>الخدمة متوقفة - الرجاء إعادة الشراء لتجديد الكريدت.</b>"
            )
            try:
                await message.bot.send_message(
                    int(admin_group_id_str),
                    attempted_text,
                    parse_mode="HTML",
                )
            except Exception as e:
                print(f"Failed to notify admin group: {e}")

        await message.answer(
            to_rtl("⚠️ <b>خدمة الشراء متوقفة الآن.</b>\nيرجى التواصل مع الإدارة لإعادة تفعيل الخدمة."),
            parse_mode="HTML",
        )
        await state.clear()
        return

    final_total = totals['final_total']
    coupon_id = totals['coupon_info']['id'] if totals['coupon_info'] else None
    discount_amount = totals['coupon_discount']

    order_id = create_order(
        user_id=user_id,
        items=cart_items,
        total_price=final_total,
        payment_method_id=payment_method_id,
        delivery_location=delivery_location,
        coupon_id=coupon_id,
        discount_amount=discount_amount,
    )

    if coupon_id and discount_amount > 0:
        record_coupon_usage(coupon_id, user_id, order_id, discount_amount)

    order_text_admin = build_order_message(
        user=user,
        cart=cart_items,
        payment_method=method,
        order_id=order_id,
        show_personal=True,
        delivery_location=delivery_location,
        discount_amount=discount_amount,
    )
    order_text_admin += to_rtl(
        f"\n\n━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>الكريدت المتبقي:</b> <code>({format_credits()})</code>"
    )

    admin_group_id_str = get_setting('admin_group_id')
    if not admin_group_id_str:
        await message.answer(to_rtl("⚠️ تعذر إرسال الطلب، حاول لاحقًا."), parse_mode="HTML")
        await state.clear()
        return

    approve_btn = InlineKeyboardButton(text="✅ الموافقة على الطلب", callback_data=f"approve_order:{order_id}")
    cancel_btn = InlineKeyboardButton(text="❌ إلغاء الطلب", callback_data=f"cancel_order:{order_id}")
    await message.bot.send_message(
        chat_id=int(admin_group_id_str),
        text=order_text_admin,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[approve_btn, cancel_btn]]),
        parse_mode="HTML",
    )

    order_text_client = build_order_message(
        user=user,
        cart=cart_items,
        payment_method=method,
        order_id=order_id,
        show_personal=False,
        delivery_location=delivery_location,
        discount_amount=discount_amount,
    )
    order_text_client = to_rtl(f"📝 <b>تفاصيل طلبك #{order_id}</b>\n\n") + order_text_client

    client_msg = await message.answer(order_text_client, parse_mode="HTML")
    update_order_client_message_id(order_id, client_msg.message_id)

    clear_cart_v2(cart_id)
    set_cart_as_used(cart_id)
    await state.update_data(
        applied_coupon_code=None,
        current_cart_id=None,
        payment_method_id=None,
    )
    await state.clear()
    

# ═══════════════════════════════════════════════════
#  COUPON
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "cart_apply_coupon")
async def cart_apply_coupon(callback: types.CallbackQuery, state: FSMContext):
    if not (await state.get_data()).get('current_cart_id'):
        await callback.answer(to_rtl("⚠️ افتح سلة معينة أولاً ثم اضغط «تطبيق كوبون»."), show_alert=True)
        return

    await state.set_state(CheckoutStates.waiting_for_coupon_code)
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ إلغاء", callback_data="cart_cancel_coupon_entry")]
    ])
    await callback.message.edit_text(
        to_rtl("🎟️ <b>أدخل كود الكوبون:</b>\nمثال: <code>WELCOME10</code>"),
        reply_markup=cancel_kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(CheckoutStates.waiting_for_coupon_code)
async def coupon_code_received(message: types.Message, state: FSMContext):
    code = (message.text or '').strip().upper().replace(' ', '')
    if not code:
        await message.answer(to_rtl("⚠️ أدخل كودًا صحيحًا."), parse_mode="HTML")
        return

    user_id = message.from_user.id
    cart_id = (await state.get_data()).get('current_cart_id')
    if not cart_id:
        await message.answer(to_rtl("⚠️ لم يتم تحديد السلة."), parse_mode="HTML")
        await state.set_state(None)
        return

    subtotal = (await calculate_cart_totals(user_id, cart_id, None))['subtotal']
    if subtotal == 0:
        await message.answer(to_rtl("🛒 السلة فارغة."), parse_mode="HTML")
        await state.set_state(None)
        return

    result = validate_coupon(code, user_id, subtotal)
    if not result['valid']:
        await message.answer(to_rtl(f"❌ <b>{result['error']}</b>\n\nحاول مرة أخرى أو اضغط إلغاء."), parse_mode="HTML")
        return

    await state.update_data(applied_coupon_code=code)
    await state.set_state(None)
    await message.answer(
        to_rtl(
            f"✅ <b>تم تطبيق الكوبون</b> <code>{code}</code>\n"
            f"💰 خصم: <b>{result['discount']:.2f}</b> جنيه"
        ),
        parse_mode="HTML",
    )
    await view_specific_cart(message, cart_id, state, edit=False)


@router.callback_query(F.data == "cart_cancel_coupon_entry")
async def cancel_coupon_entry(callback: types.CallbackQuery, state: FSMContext):
    cart_id = (await state.get_data()).get('current_cart_id')
    await state.set_state(None)
    if cart_id:
        await view_specific_cart(callback, cart_id, state, edit=True)
    else:
        await show_client_carts(callback, state, edit=True)


@router.callback_query(F.data == "cart_remove_coupon")
async def cart_remove_coupon(callback: types.CallbackQuery, state: FSMContext):
    cart_id = (await state.get_data()).get('current_cart_id')
    await state.update_data(applied_coupon_code=None)
    await callback.answer(to_rtl("تم إزالة الكوبون ✅"), show_alert=False)
    if cart_id:
        await view_specific_cart(callback, cart_id, state, edit=True)
    else:
        await show_client_carts(callback, state, edit=True)


# ═══════════════════════════════════════════════════
#  NAVIGATION HANDLERS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_show_categories")
async def show_categories_callback(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_client_categories(callback, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("client_show_category:"))
async def show_category_products(callback: types.CallbackQuery):
    await show_client_product_list(callback, callback.data.split(":", 1)[1], edit=True)


@router.callback_query(F.data.startswith("client_cat_page:"))
async def change_category_page(callback: types.CallbackQuery):
    _, cat, page = callback.data.split(":")
    await show_client_product_list(callback, cat, int(page), edit=True)


@router.callback_query(F.data.startswith("client_show_product:"))
async def show_product(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":")
    await display_client_product(callback, cat, pro)


@router.callback_query(F.data.startswith("client_show_product_id:"))
async def show_client_product_by_id(callback: types.CallbackQuery):
    pid = int(callback.data.split(":", 1)[1])
    info = get_product_by_id(pid)
    if not info:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود."), show_alert=True)
        return
    cat, pro, _ = info
    await display_client_product(callback, cat, pro)


@router.callback_query(F.data.startswith("client_prev_media:") | F.data.startswith("client_next_media:"))
async def navigate_media(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    cat = parts[1]
    pro = parts[2]
    index = int(parts[3])
    media_type = parts[4]
    await display_client_product(callback, cat, pro, media_index=index, media_type=media_type)


@router.callback_query(F.data.startswith("client_show_video:"))
async def show_video(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":")
    await display_client_product(callback, cat, pro, media_index=0, media_type="video")


@router.callback_query(F.data.startswith("client_show_photo:"))
async def show_photo(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":")
    await display_client_product(callback, cat, pro, media_index=0, media_type="photo")


@router.callback_query(F.data.startswith("client_prev_product:") | F.data.startswith("client_next_product:"))
async def navigate_product(callback: types.CallbackQuery):
    _, cat, index_str = callback.data.split(":")
    products_list = list(get_active_products(cat).keys())
    if not products_list:
        await callback.answer(to_rtl("⚠️ لا توجد منتجات متاحة في هذه الفئة."), show_alert=True)
        return
    pro = products_list[int(index_str) % len(products_list)]
    await display_client_product(callback, cat, pro)


@router.callback_query(F.data.startswith("client_show_category_delete:"))
async def back_to_category(callback: types.CallbackQuery):
    cat = callback.data.split(":", 1)[1]
    await callback.message.delete()
    await show_client_product_list(callback.message, cat, edit=False)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ABANDONED CART REMINDERS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("abandoned_open:"))
async def abandoned_open_cart(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart:
        await callback.answer(to_rtl("⚠️ السلة لم تعد موجودة."), show_alert=True)
        return
    if cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ هذه السلة ليست لك."), show_alert=True)
        return
    if not get_cart_items_v2(cart_id):
        await callback.answer(to_rtl("🛒 السلة بقت فارغة بالفعل."), show_alert=True)
        return

    await state.update_data(current_cart_id=cart_id)
    await callback.answer(to_rtl("🛒 جاري فتح السلة..."), show_alert=False)
    await view_specific_cart(callback, cart_id, state, edit=False)


@router.callback_query(F.data.startswith("abandoned_stop:"))
async def abandoned_stop_reminders(callback: types.CallbackQuery):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    toggle_cart_reminders(cart_id, False)

    try:
        await callback.message.edit_text(
            to_rtl(
                "🔕 <b>تم إيقاف تذكيرات هذه السلة.</b>\n\n"
                "لن نرسل لك تذكيرات تلقائية عنها مرة أخرى."
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🛒 فتح السلة", callback_data=f"abandoned_open:{cart_id}")],
            ]),
            parse_mode="HTML",
        )
    except Exception:
        pass

    await callback.answer(to_rtl("تم إيقاف التذكيرات لهذه السلة ✅"), show_alert=False)


# ═══════════════════════════════════════════════════
#  WISHLIST
# ═══════════════════════════════════════════════════
async def show_client_wishlist(event, page: int = 0, edit: bool = False):
    user_id = event.from_user.id
    PER_PAGE = 10
    items, total = get_user_wishlist(user_id, page=page, per_page=PER_PAGE)

    if total == 0:
        text = to_rtl(
            "❤️ <b>المنتجات المفضلة</b>\n\n"
            "📭 <i>لا توجد منتجات في المفضلة بعد.</i>\n\n"
            "أثناء تصفحك للمنتجات، اضغط زر <b>❤️</b> لإضافتها هنا."
        )
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛍️ تصفح المنتجات", callback_data="client_show_categories")]
        ])
    else:
        total_pages = (total + PER_PAGE - 1) // PER_PAGE
        page = max(0, min(page, total_pages - 1))
        text = to_rtl(
            f"❤️ <b>المنتجات المفضلة</b>\n\n"
            f"📊 عدد المنتجات: <b>{total}</b>\n"
            f"📄 صفحة {page + 1}/{total_pages}"
        )

        rows = [
            [InlineKeyboardButton(
                text=f"❤️ {item['name']}  ({item['price']})",
                callback_data=f"client_show_product_id:{item['product_id']}",
            )]
            for item in items
        ]
        nav_row = [
            InlineKeyboardButton(
                text="⬅️ السابق",
                callback_data=f"client_wishlist_view:{page - 1}" if page > 0 else "ignore",
            ),
            InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="ignore"),
            InlineKeyboardButton(
                text="التالي ➡️",
                callback_data=f"client_wishlist_view:{page + 1}" if page < total_pages - 1 else "ignore",
            ),
        ]
        rows.append(nav_row)
        rows.append([InlineKeyboardButton(text="🛍️ تصفح المنتجات", callback_data="client_show_categories")])
        markup = InlineKeyboardMarkup(inline_keyboard=rows)

    if isinstance(event, types.CallbackQuery):
        msg = event.message
        has_media = bool(msg.photo or msg.video or msg.document
                         or msg.animation or msg.audio or msg.voice or msg.sticker)
        if has_media:
            try:
                await msg.delete()
            except Exception:
                pass
            await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        else:
            if edit:
                try:
                    await msg.edit_text(text, reply_markup=markup, parse_mode="HTML")
                except Exception:
                    await msg.answer(text, reply_markup=markup, parse_mode="HTML")
            else:
                await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("client_wishlist_view:"))
async def wishlist_view_callback(callback: types.CallbackQuery):
    page = int(callback.data.split(":")[1])
    await show_client_wishlist(callback, page=page, edit=True)


@router.callback_query(F.data.startswith("wishlist_toggle:"))
async def wishlist_toggle_callback(callback: types.CallbackQuery):
    product_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود."), show_alert=True)
        return
    cat, pro, _ = info

    if is_in_wishlist(user_id, product_id):
        remove_from_wishlist(user_id, product_id)
        await callback.answer(to_rtl("💔 تم الإزالة من المفضلة"), show_alert=False)
    else:
        add_to_wishlist(user_id, product_id)
        await callback.answer(to_rtl("❤️ تمت الإضافة للمفضلة"), show_alert=False)

    await display_client_product(callback, cat, pro)


# ═══════════════════════════════════════════════════
#  CART SUGGESTIONS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("cart_suggestions:"))
async def cart_suggestions_view(callback: types.CallbackQuery, state: FSMContext):
    cart_id = int(callback.data.split(":")[1])
    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    cart_items = get_cart_items_v2(cart_id)
    if not cart_items:
        await callback.answer(to_rtl("🛒 السلة فارغة."), show_alert=True)
        return

    suggestions = get_cart_suggestions(cart_items, limit=5)

    if not suggestions:
        text = to_rtl(
            "🔥 <b>اقتراحات ذكية</b>\n\n"
            "📭 <i>لا توجد اقتراحات حاليًا.</i>\n"
            "كل ما يزيد شراؤك، كل ما نقدر نرشحلك منتجات أنسب."
        )
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع للسلة", callback_data=f"cart_view:{cart_id}")]
        ])
        try:
            await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")
        await callback.answer()
        return

    lines = [
        "🔥 <b>اقتراحات ذكية</b>\n",
        "📊 بناءً على الطلبات السابقة، العملاء اللي اشتروا من سلتك اشتروا كمان:\n",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for s in suggestions:
        lines.append(f"📦 <b>{s['name']}</b>")
        lines.append(f"   💰 السعر: {s['price']}")
        lines.append(f"   🎯 اشتروه مع طلبك: {s['count']} مرة")
        lines.append("")

    text = to_rtl("\n".join(lines))

    rows = [
        [InlineKeyboardButton(
            text=f"➕ إضافة {s['name']}",
            callback_data=f"cart_suggestion_add:{cart_id}:{s['product_id']}",
        )]
        for s in suggestions
    ]
    rows.append([InlineKeyboardButton(text="🔙 رجوع للسلة", callback_data=f"cart_view:{cart_id}")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("cart_suggestion_add:"))
async def cart_suggestion_add(callback: types.CallbackQuery, state: FSMContext):
    _, cart_id_str, product_id_str = callback.data.split(":")
    cart_id = int(cart_id_str)
    product_id = int(product_id_str)

    cart = get_cart_by_id(cart_id)
    if not cart or cart['user_id'] != callback.from_user.id:
        await callback.answer(to_rtl("⚠️ السلة غير موجودة."), show_alert=True)
        return

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود."), show_alert=True)
        return
    cat, pro, _ = info

    add_to_cart_v2(cart_id, cat, pro, 1)
    await callback.answer(to_rtl(f"✅ تمت إضافة {pro} لسلتك"), show_alert=False)
    await view_specific_cart(callback, cart_id, state, edit=True)
