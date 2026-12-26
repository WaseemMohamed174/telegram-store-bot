# Client/client_reviews.py

from aiogram import Router, F, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import (
    get_order,
    get_product_by_id,
    add_review,
    has_user_reviewed,
    get_product_review_stats,
    get_product_wishlist_count,
    get_unreviewed_products_in_order,
)

from shared.rtl import to_rtl

router = Router()

STAR_LIT = "⭐"
STAR_UNLIT = "⚪"

RATING_LABELS = {
    0: "",
    1: "😞 سيء جدًا",
    2: "😐 مقبول",
    3: "🙂 جيد",
    4: "😀 جيد جدًا",
    5: "🤩 ممتاز",
}


# ═══════════════════════════════════════════════════
#  Builders
# ═══════════════════════════════════════════════════
def build_stars_row(order_id: int, product_id: int, current_rating: int) -> list:
    return [
        InlineKeyboardButton(
            text=STAR_LIT if star_num <= current_rating else STAR_UNLIT,
            callback_data=f"star_pick:{order_id}:{product_id}:{star_num}"
        )
        for star_num in (5, 4, 3, 2, 1)
    ]


def build_rating_keyboard(order_id: int, product_id: int, current_rating: int) -> InlineKeyboardMarkup:
    rows = [build_stars_row(order_id, product_id, current_rating)]

    if current_rating > 0:
        rows.append([InlineKeyboardButton(
            text=f"✅ تأكيد التقييم ({current_rating}/5)",
            callback_data=f"star_confirm:{order_id}:{product_id}:{current_rating}"
        )])

    rows.append([InlineKeyboardButton(
        text="🔙 رجوب لقائمة المنتجات",
        callback_data=f"review_open:{order_id}"
    )])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_rating_text(product_name: str, current_rating: int) -> str:
    header = (
        f"⭐ <b>كيف كانت تجربتك مع:</b>\n"
        f"<b>{product_name}</b>؟\n\n"
    )

    if current_rating == 0:
        hint = (
            "👈 <i>اضغط على النجوم لتقييمك.\n"
            "النجمة الأولى على اليمين = نجمة واحدة.</i>"
        )
    else:
        label = RATING_LABELS.get(current_rating, "")
        hint = (
            f"تقييمك الحالي: <b>{current_rating}/5</b> {label}\n\n"
            f"✅ اضغط <b>تأكيد</b> لحفظ التقييم،\n"
            f"أو غيّر اختيارك بضغط نجمة تانية."
        )

    return to_rtl(header + hint)


# ═══════════════════════════════════════════════════
#  Open Review List
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("review_open:"))
async def review_open(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id

    order = get_order(order_id)
    if not order or order['user_id'] != user_id:
        await callback.answer("⚠️ الطلب غير موجود.", show_alert=True)
        return

    pending = get_unreviewed_products_in_order(user_id, order_id)
    if not pending:
        await callback.answer("✅ تم تقييم كل منتجات الطلب، شكراً لك!", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            pass
        return

    rows = [
        [InlineKeyboardButton(text=f"⭐ {p['name']}", callback_data=f"review_rate:{order_id}:{p['product_id']}")]
        for p in pending
    ]
    rows.append([InlineKeyboardButton(text="⏭️ لاحقًا", callback_data=f"review_skip:{order_id}")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    text = to_rtl(
        f"📝 <b>اختر منتج لتقييمه:</b>\n\n"
        f"عدد المنتجات المتبقية: <b>{len(pending)}</b>"
    )

    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  Rate Product
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("review_rate:"))
async def review_rate(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    order_id = int(parts[1])
    product_id = int(parts[2])
    user_id = callback.from_user.id

    order = get_order(order_id)
    if not order or order['user_id'] != user_id:
        await callback.answer("⚠️ الطلب غير موجود.", show_alert=True)
        return

    if has_user_reviewed(user_id, product_id, order_id):
        await callback.answer("✅ قيّمت هذا المنتج بالفعل.", show_alert=True)
        return

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer("⚠️ المنتج غير موجود.", show_alert=True)
        return

    _, pro_name, _ = info
    markup = build_rating_keyboard(order_id, product_id, 0)
    text = build_rating_text(pro_name, 0)

    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  Star Pick
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("star_pick:"))
async def star_pick(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    order_id = int(parts[1])
    product_id = int(parts[2])
    rating = int(parts[3])
    user_id = callback.from_user.id

    if rating < 1 or rating > 5:
        await callback.answer("⚠️ تقييم غير صالح.", show_alert=True)
        return

    order = get_order(order_id)
    if not order or order['user_id'] != user_id:
        await callback.answer("⚠️ الطلب غير موجود.", show_alert=True)
        return

    if has_user_reviewed(user_id, product_id, order_id):
        await callback.answer("✅ قيّمت هذا المنتج بالفعل.", show_alert=True)
        return

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer("⚠️ المنتج غير موجود.", show_alert=True)
        return

    _, pro_name, _ = info
    markup = build_rating_keyboard(order_id, product_id, rating)
    text = build_rating_text(pro_name, rating)

    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        if "message is not modified" not in str(e).lower():
            print(f"⚠️ star_pick edit error: {e}")

    await callback.answer(f"اخترت {rating}/5 ⭐", show_alert=False)


# ═══════════════════════════════════════════════════
#  Confirm Review
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("star_confirm:"))
async def star_confirm(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    order_id = int(parts[1])
    product_id = int(parts[2])
    rating = int(parts[3])
    user_id = callback.from_user.id

    if rating < 1 or rating > 5:
        await callback.answer("⚠️ تقييم غير صالح.", show_alert=True)
        return

    order = get_order(order_id)
    if not order or order['user_id'] != user_id:
        await callback.answer("⚠️ الطلب غير موجود.", show_alert=True)
        return

    review_id = add_review(product_id, user_id, order_id, rating)
    if not review_id:
        await callback.answer("⚠️ تعذر حفظ التقييم (قد يكون مكررًا).", show_alert=True)
        return

    stats = get_product_review_stats(product_id)
    wishlist_count = get_product_wishlist_count(product_id)
    info = get_product_by_id(product_id)
    pro_name = info[1] if info else "المنتج"

    await callback.answer(f"✅ شكراً لتقييمك! {rating}/5", show_alert=True)

    pending_after = get_unreviewed_products_in_order(user_id, order_id)

    text = to_rtl(
        f"✅ <b>شكراً لتقييمك!</b>\n\n"
        f"📦 المنتج: <b>{pro_name}</b>\n"
        f"⭐ تقييمك: <b>{rating}/5</b>\n\n"
        f"📊 <b>إحصائيات المنتج الحالية:</b>\n"
        f"   • متوسط التقييم: <b>{stats['avg']}/5</b>\n"
        f"   • عدد المقيّمين: {stats['count']}\n"
        f"   • عدد المفضلات: ❤️ {wishlist_count}"
    )

    rows = []
    if pending_after:
        rows.append([InlineKeyboardButton(
            text=f"📝 قيّم منتج آخر ({len(pending_after)})",
            callback_data=f"review_open:{order_id}"
        )])
    else:
        rows.append([InlineKeyboardButton(text="🎉 تم تقييم كل المنتجات", callback_data=f"review_done:{order_id}")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)

    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Skip / Done
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("review_skip:"))
async def review_skip(callback: types.CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer(to_rtl("تم التخطي، يمكنك التقييم لاحقًا ✅"))


@router.callback_query(F.data.startswith("review_done:"))
async def review_done(callback: types.CallbackQuery):
    try:
        await callback.message.edit_text(
            to_rtl(
                "🎉 <b>شكراً لك!</b>\n\n"
                "رأيك يساعدنا على تحسين جودة منتجاتنا وخدماتنا. 💙"
            ),
            parse_mode="HTML"
        )
    except Exception:
        pass
    await callback.answer()
