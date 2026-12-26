# Admin/coupons.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime

from database import (
    create_coupon,
    get_coupon_by_code,
    get_coupon_by_id,
    get_all_coupons,
    delete_coupon,
    toggle_coupon,
    get_coupon_usage_history,
)

from shared.rtl import to_rtl

router = Router()

BACK_CB = "MainList:الكوبونات 🎟️"


class CouponStates(StatesGroup):
    waiting_for_code = State()
    waiting_for_type = State()
    waiting_for_value = State()
    waiting_for_min_order = State()
    waiting_for_max_discount = State()
    waiting_for_usage_limit = State()
    waiting_for_valid_until = State()


def _coupon_summary_line(c: dict) -> str:
    status = "🟢" if c['is_active'] else "🔴"
    value_str = f"{c['value']:.0f}%" if c['type'] == 'percentage' else f"{c['value']:.2f} ج"
    limit = f"/{c['usage_limit']}" if c['usage_limit'] else ""
    return f"{status} <b>{c['code']}</b> — {value_str} ({c['used_count']}{limit})"


# ═══════════════════════════════════════════════════
#  COUPONS LIST
# ═══════════════════════════════════════════════════
async def show_coupons_list(event, edit: bool = False):
    coupons = get_all_coupons()

    if not coupons:
        text = "🎟️ <b>الكوبونات</b>\n\nلا توجد كوبونات بعد."
    else:
        text = "\n".join(["🎟️ <b>الكوبونات</b>\n"] + [_coupon_summary_line(c) for c in coupons])

    kb = InlineKeyboardBuilder()
    for c in coupons:
        status = "🟢" if c['is_active'] else "🔴"
        kb.button(text=f"{status} {c['code']}", callback_data=f"coupon_view:{c['id']}")
    kb.adjust(1)
    kb.row(InlineKeyboardButton(text="➕ إنشاء كوبون", callback_data="coupon_add"))
    kb.row(InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB))
    markup = kb.as_markup()

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "الكوبونات النشطة 🟢:A")
async def show_active_coupons(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_coupons_list(callback, edit=True)


@router.callback_query(F.data == "coupon_list")
async def back_to_coupons(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_coupons_list(callback, edit=True)


# ═══════════════════════════════════════════════════
#  COUPON DETAILS
# ═══════════════════════════════════════════════════
async def show_coupon_details(callback: types.CallbackQuery, coupon_id: int):
    c = get_coupon_by_id(coupon_id)
    if not c:
        await callback.answer(to_rtl("الكوبون غير موجود"), show_alert=True)
        return

    type_ar = "نسبة مئوية %" if c['type'] == 'percentage' else "مبلغ ثابت"
    value_str = f"{c['value']:.0f}%" if c['type'] == 'percentage' else f"{c['value']:.2f} جنيه"

    lines = [
        "🎟️ <b>تفاصيل الكوبون</b>\n",
        f"🔖 الكود: <code>{c['code']}</code>",
        f"📌 النوع: {type_ar}",
        f"💰 القيمة: {value_str}",
        f"📊 الحد الأدنى للطلب: {c['min_order_amount']:.2f} جنيه",
    ]
    if c['max_discount']:
        lines.append(f"⬆️ أقصى خصم: {c['max_discount']:.2f} جنيه")
    if c['usage_limit']:
        lines.append(f"🔢 حد الاستخدام: {c['used_count']}/{c['usage_limit']}")
    else:
        lines.append(f"🔢 عدد مرات الاستخدام: {c['used_count']} (بلا حد)")
    if c['valid_until']:
        lines.append(f"📅 ينتهي: {c['valid_until'][:10]}")
    lines.append(f"الحالة: {'🟢 نشط' if c['is_active'] else '🔴 غير نشط'}")

    kb = InlineKeyboardBuilder()
    kb.button(text="📊 سجل الاستخدام", callback_data=f"coupon_history:{coupon_id}")
    if c['is_active']:
        kb.button(text="🔴 تعطيل", callback_data=f"coupon_toggle:{coupon_id}")
    else:
        kb.button(text="🟢 تفعيل", callback_data=f"coupon_toggle:{coupon_id}")
    kb.button(text="🗑️ حذف", callback_data=f"coupon_delete:{coupon_id}")
    kb.button(text="🔙 رجوع", callback_data="coupon_list")
    kb.adjust(1)

    await callback.message.edit_text(to_rtl("\n".join(lines)), reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("coupon_view:"))
async def view_coupon(callback: types.CallbackQuery):
    await show_coupon_details(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  TOGGLE / DELETE
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("coupon_toggle:"))
async def toggle_coupon_cb(callback: types.CallbackQuery):
    coupon_id = int(callback.data.split(":")[1])
    c = get_coupon_by_id(coupon_id)
    if not c:
        await callback.answer(to_rtl("غير موجود"), show_alert=True)
        return

    toggle_coupon(coupon_id, not c['is_active'])
    new_status = "🟢 نشط" if not c['is_active'] else "🔴 غير نشط"
    await callback.answer(to_rtl(f"تم التحديث — الكوبون الآن {new_status}"), show_alert=False)
    await show_coupons_list(callback, edit=True)


@router.callback_query(F.data.startswith("coupon_delete:"))
async def delete_coupon_cb(callback: types.CallbackQuery):
    coupon_id = int(callback.data.split(":")[1])
    c = get_coupon_by_id(coupon_id)
    if not c:
        await callback.answer(to_rtl("غير موجود"), show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، احذف", callback_data=f"coupon_confirm_delete:{coupon_id}")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"coupon_view:{coupon_id}")],
    ])
    await callback.message.edit_text(
        to_rtl(f"⚠️ هل أنت متأكد من حذف الكوبون <code>{c['code']}</code>؟"),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("coupon_confirm_delete:"))
async def confirm_delete_coupon(callback: types.CallbackQuery):
    delete_coupon(int(callback.data.split(":")[1]))
    await callback.answer(to_rtl("تم الحذف ✅"), show_alert=True)
    await show_coupons_list(callback, edit=True)


# ═══════════════════════════════════════════════════
#  USAGE HISTORY
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("coupon_history:"))
async def coupon_history(callback: types.CallbackQuery):
    coupon_id = int(callback.data.split(":")[1])
    c = get_coupon_by_id(coupon_id)
    if not c:
        await callback.answer(to_rtl("غير موجود"), show_alert=True)
        return

    history, total = get_coupon_usage_history(coupon_id, page=0, per_page=15)

    lines = [f"📊 <b>سجل استخدام {c['code']}</b>\nالإجمالي: {total}\n"]
    if not history:
        lines.append("لا يوجد استخدام بعد.")
    else:
        for h in history:
            name = h.get('user_name') or f"ID:{h['user_id']}"
            date = h['used_at'][:16].replace('T', ' ')
            lines.append(f"• {name} — {h['discount_amount']:.2f} ج — {date}")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=f"coupon_view:{coupon_id}")]
    ])
    await callback.message.edit_text(to_rtl("\n".join(lines)), reply_markup=kb, parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 1: CODE
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "coupon_add")
async def add_coupon_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(admin_id=callback.from_user.id)
    await state.set_state(CouponStates.waiting_for_code)
    await callback.message.edit_text(
        to_rtl("🔖 <b>أدخل كود الكوبون</b>\nمثال: <code>WELCOME10</code>"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(CouponStates.waiting_for_code)
async def coupon_code_received(message: types.Message, state: FSMContext):
    code = message.text.strip().upper().replace(' ', '')
    if not code or len(code) < 3:
        await message.answer(to_rtl("⚠️ الكود قصير جدًا (3 أحرف على الأقل)."), parse_mode="HTML")
        return
    if not code.isalnum():
        await message.answer(to_rtl("⚠️ الكود لازم يكون حروف وأرقام فقط."), parse_mode="HTML")
        return
    if get_coupon_by_code(code):
        await message.answer(to_rtl("⚠️ الكود مستخدم بالفعل. أدخل كودًا آخر."), parse_mode="HTML")
        return

    await state.update_data(code=code)
    await state.set_state(CouponStates.waiting_for_type)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 نسبة مئوية %", callback_data="coupon_type:percentage")],
        [InlineKeyboardButton(text="💰 مبلغ ثابت", callback_data="coupon_type:fixed")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data="coupon_list")],
    ])
    await message.answer(to_rtl("📌 <b>اختر نوع الخصم:</b>"), reply_markup=kb, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 2: TYPE
# ═══════════════════════════════════════════════════
@router.callback_query(CouponStates.waiting_for_type, F.data.startswith("coupon_type:"))
async def coupon_type_chosen(callback: types.CallbackQuery, state: FSMContext):
    coupon_type = callback.data.split(":")[1]
    await state.update_data(type=coupon_type)
    await state.set_state(CouponStates.waiting_for_value)
    prompt = (
        "💰 <b>أدخل قيمة الخصم كنسبة مئوية</b>\nمثال: <code>10</code>"
        if coupon_type == 'percentage'
        else "💰 <b>أدخل قيمة الخصم بالمبلغ</b>\nمثال: <code>50</code>"
    )
    await callback.message.edit_text(to_rtl(prompt), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 3: VALUE
# ═══════════════════════════════════════════════════
@router.message(CouponStates.waiting_for_value)
async def coupon_value_received(message: types.Message, state: FSMContext):
    try:
        value = float(message.text.strip())
        if value <= 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقماً موجباً."), parse_mode="HTML")
        return

    data = await state.get_data()
    if data['type'] == 'percentage' and value > 100:
        await message.answer(to_rtl("⚠️ النسبة لا تتجاوز 100."), parse_mode="HTML")
        return

    await state.update_data(value=value)
    await state.set_state(CouponStates.waiting_for_min_order)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ لا يوجد", callback_data="coupon_skip_min")]
    ])
    await message.answer(
        to_rtl("📊 <b>الحد الأدنى للطلب (0 لو مفيش):</b>"),
        reply_markup=kb,
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 4: MIN ORDER
# ═══════════════════════════════════════════════════
@router.message(CouponStates.waiting_for_min_order)
async def coupon_min_order_received(message: types.Message, state: FSMContext):
    try:
        min_order = float(message.text.strip())
        if min_order < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقماً (0 أو أكثر)."), parse_mode="HTML")
        return
    await state.update_data(min_order_amount=min_order)
    await _ask_for_max_discount(message, state)


@router.callback_query(CouponStates.waiting_for_min_order, F.data == "coupon_skip_min")
async def coupon_skip_min(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(min_order_amount=0)
    await _ask_for_max_discount(callback.message, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 5: MAX DISCOUNT
# ═══════════════════════════════════════════════════
async def _ask_for_max_discount(message: types.Message, state: FSMContext):
    data = await state.get_data()
    await state.set_state(CouponStates.waiting_for_max_discount)

    if data['type'] == 'percentage':
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ بدون سقف", callback_data="coupon_skip_max")]
        ])
        await message.answer(
            to_rtl("⬆️ <b>أقصى مبلغ خصم (اختياري):</b>"),
            reply_markup=kb,
            parse_mode="HTML",
        )
    else:
        await state.update_data(max_discount=None)
        await _ask_for_usage_limit(message, state)


@router.message(CouponStates.waiting_for_max_discount)
async def coupon_max_discount_received(message: types.Message, state: FSMContext):
    try:
        max_d = float(message.text.strip())
        if max_d <= 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقماً موجباً."), parse_mode="HTML")
        return
    await state.update_data(max_discount=max_d)
    await _ask_for_usage_limit(message, state)


@router.callback_query(CouponStates.waiting_for_max_discount, F.data == "coupon_skip_max")
async def coupon_skip_max(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(max_discount=None)
    await _ask_for_usage_limit(callback.message, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 6: USAGE LIMIT
# ═══════════════════════════════════════════════════
async def _ask_for_usage_limit(message: types.Message, state: FSMContext):
    await state.set_state(CouponStates.waiting_for_usage_limit)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ بدون حد", callback_data="coupon_skip_limit")]
    ])
    await message.answer(
        to_rtl("🔢 <b>عدد مرات الاستخدام الكلي (اختياري):</b>"),
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.message(CouponStates.waiting_for_usage_limit)
async def coupon_usage_limit_received(message: types.Message, state: FSMContext):
    try:
        limit = int(message.text.strip())
        if limit <= 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقماً موجباً."), parse_mode="HTML")
        return
    await state.update_data(usage_limit=limit)
    await _ask_for_valid_until(message, state)


@router.callback_query(CouponStates.waiting_for_usage_limit, F.data == "coupon_skip_limit")
async def coupon_skip_limit(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(usage_limit=None)
    await _ask_for_valid_until(callback.message, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - STEP 7: VALID UNTIL
# ═══════════════════════════════════════════════════
async def _ask_for_valid_until(message: types.Message, state: FSMContext):
    await state.set_state(CouponStates.waiting_for_valid_until)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ بدون انتهاء", callback_data="coupon_skip_expiry")]
    ])
    await message.answer(
        to_rtl("📅 <b>تاريخ الانتهاء (اختياري)</b>\nبصيغة: <code>YYYY-MM-DD</code>"),
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.message(CouponStates.waiting_for_valid_until)
async def coupon_valid_until_received(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
        valid_until = dt.replace(hour=23, minute=59, second=59).isoformat()
    except ValueError:
        await message.answer(to_rtl("⚠️ صيغة غير صحيحة. استخدم YYYY-MM-DD"), parse_mode="HTML")
        return
    await state.update_data(valid_until=valid_until)
    await _finalize_coupon(message, state)


@router.callback_query(CouponStates.waiting_for_valid_until, F.data == "coupon_skip_expiry")
async def coupon_skip_expiry(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(valid_until=None)
    await _finalize_coupon(callback.message, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD COUPON - FINALIZE
# ═══════════════════════════════════════════════════
async def _finalize_coupon(message: types.Message, state: FSMContext):
    data = await state.get_data()
    coupon_id = create_coupon(
        code=data['code'],
        coupon_type=data['type'],
        value=data['value'],
        min_order_amount=data.get('min_order_amount', 0),
        max_discount=data.get('max_discount'),
        usage_limit=data.get('usage_limit'),
        valid_until=data.get('valid_until'),
        created_by=data.get('admin_id'),
    )
    code = data['code']
    await state.clear()

    if coupon_id:
        await message.answer(to_rtl(f"✅ تم إنشاء الكوبون <code>{code}</code> بنجاح."), parse_mode="HTML")
    else:
        await message.answer(to_rtl("⚠️ فشل الإنشاء."), parse_mode="HTML")
    await show_coupons_list(message, edit=False)
