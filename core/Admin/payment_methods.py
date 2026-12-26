# Admin/payment_methods.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    add_payment_method,
    get_payment_methods,
    get_payment_method_by_id,
    delete_payment_method,
    toggle_payment_method,
)

from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.constants import CATEGORY_AR

router = Router()


# ═══════════════════════════════════════════════════
#  STATES
# ═══════════════════════════════════════════════════
class PaymentMethodStates(StatesGroup):
    waiting_for_category = State()
    waiting_for_bank_name = State()
    waiting_for_bank_account_name = State()
    waiting_for_bank_account_number = State()
    waiting_for_bank_iban = State()
    waiting_for_wallet_name = State()
    waiting_for_wallet_number = State()
    waiting_for_gateway_name = State()
    waiting_for_gateway_email = State()
    waiting_for_notes = State()


# ═══════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════
def code_to_arabic(code: str) -> str:
    return CATEGORY_AR.get(code, code)


def _build_skip_notes_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="pm_skip_notes")]
    ])


def category_keyboard(with_back: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code, text in CATEGORY_AR.items():
        kb.button(text=text, callback_data=f"pm_cat:{code}")
    kb.adjust(1)
    if with_back:
        kb.row(InlineKeyboardButton(text="🔙 رجوع", callback_data="pm_list"))
    return kb.as_markup()


# ═══════════════════════════════════════════════════
#  PAYMENT METHODS LIST
# ═══════════════════════════════════════════════════
async def show_payment_methods_list(event, edit: bool = False):
    methods = get_payment_methods()

    text = (
        "💳 <b>طرق الدفع</b>\n\n"
        "من هنا تدير طرق الدفع المتاحة للعملاء (بنكي، محفظة، إلكتروني، كاش).\n\n"
        "🟢 <b>نشط</b> — الطريقة متاحة للعملاء.\n"
        "🔴 <b>غير نشط</b> — الطريقة معطلة مؤقتًا.\n\n"
    )

    if methods:
        text += f"📊 <b>إجمالي الطرق:</b> {len(methods)}"
    else:
        text += "📭 <i>لا توجد طرق دفع مضافة بعد.</i>"

    item_buttons = [
        (
            f"{'🟢' if m['is_active'] else '🔴'} {m['name']} — {code_to_arabic(m['category'])}",
            f"pm_view:{m['id']}",
        )
        for m in methods
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        columns=1,
        extra_rows=[[("➕ إضافة طريقة الدفع", "pm_add")]],
        home_cb="main:home",
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ إضافة طريقة الدفع", callback_data="pm_add")],
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")],
    ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "انظمة الدفع 💳:A")
async def show_payment_methods(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_payment_methods_list(callback, edit=True)


@router.callback_query(F.data == "pm_list")
async def back_to_pm_list(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_payment_methods_list(callback, edit=True)


# ═══════════════════════════════════════════════════
#  PAYMENT METHOD DETAILS
# ═══════════════════════════════════════════════════
def _format_details(method: dict) -> str:
    details = method['account_details']
    cat = method['category']

    if cat == 'bank':
        lines = [
            f"🏦 البنك: {details.get('bank_name', 'غير محدد')}",
            f"👤 صاحب الحساب: {details.get('account_name', 'غير محدد')}",
            f"🔢 رقم الحساب: {details.get('account_number', 'غير محدد')}",
        ]
        if details.get('iban'):
            lines.append(f"🌐 IBAN: {details['iban']}")
        return "\n".join(lines)

    if cat == 'wallet':
        return (
            f"📱 المحفظة: {details.get('wallet_name', 'غير محدد')}\n"
            f"🔢 الرقم: {details.get('wallet_number', 'غير محدد')}"
        )

    if cat == 'electronic':
        return (
            f"🌐 البوابة: {details.get('gateway_name', 'غير محدد')}\n"
            f"📧 البريد/المعرف: {details.get('email', 'غير محدد')}"
        )

    if cat == 'cash':
        return "💵 الدفع نقداً عند الاستلام"

    return ""


async def show_payment_method_details(callback: types.CallbackQuery, method_id: int):
    method = get_payment_method_by_id(method_id)
    if not method:
        await callback.answer(to_rtl("طريقة الدفع غير موجودة."), show_alert=True)
        return

    text = (
        f"💳 <b>تفاصيل طريقة الدفع</b>\n\n"
        f"📌 <b>الاسم:</b> {method['name']}\n"
        f"📂 <b>الفئة:</b> {code_to_arabic(method['category'])}\n"
        f"ℹ️ <b>البيانات:</b>\n{_format_details(method)}\n"
    )
    if method['notes']:
        text += f"📝 <b>ملاحظات:</b> {method['notes']}\n"
    text += f"الحالة: {'🟢 نشط' if method['is_active'] else '🔴 غير نشط'}\n\n"
    text += (
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🟢/🔴 <b>تفعيل / تعطيل</b>\n"
        "بدّل حالة الطريقة — لو معطّلة مش هتظهر للعملاء وقت الدفع.\n\n"
        "✏️ <b>تعديل</b>\n"
        "عدّل اسم الطريقة أو بياناتها (بنك، محفظة، إلكتروني...).\n\n"
        "🗑️ <b>حذف</b>\n"
        "احذف طريقة الدفع نهائياً — لا يمكن التراجع.\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )

    kb = InlineKeyboardBuilder()
    if method['is_active']:
        kb.button(text="🔴 تعطيل", callback_data=f"pm_toggle:{method_id}")
    else:
        kb.button(text="🟢 تفعيل", callback_data=f"pm_toggle:{method_id}")
    kb.button(text="✏️ تعديل", callback_data=f"pm_edit_menu:{method_id}")
    kb.button(text="🗑️ حذف", callback_data=f"pm_delete:{method_id}")
    kb.button(text="🔙 رجوع", callback_data="pm_list")
    kb.adjust(2, 1)

    await callback.message.edit_text(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("pm_view:"))
async def view_pm(callback: types.CallbackQuery):
    await show_payment_method_details(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  ADD PAYMENT METHOD - STEP 1: CATEGORY
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "pm_add")
async def add_pm_start(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(PaymentMethodStates.waiting_for_category)
    await callback.message.edit_text(
        to_rtl("📂 <b>اختر فئة طريقة الدفع:</b>"),
        reply_markup=category_keyboard(with_back=True),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pm_cat:"))
async def pm_category_chosen(callback: types.CallbackQuery, state: FSMContext):
    code = callback.data.split(":")[1]
    await state.update_data(category=code)

    if code == "bank":
        await state.set_state(PaymentMethodStates.waiting_for_bank_name)
        await callback.message.edit_text(to_rtl("🏦 <b>أدخل اسم البنك:</b>"), parse_mode="HTML")
    elif code == "wallet":
        await state.set_state(PaymentMethodStates.waiting_for_wallet_name)
        await callback.message.edit_text(
            to_rtl("📱 <b>أدخل اسم المحفظة:</b>\nمثال: فودافون كاش، اتصالات كاش، أورنج موني"),
            parse_mode="HTML",
        )
    elif code == "electronic":
        await state.set_state(PaymentMethodStates.waiting_for_gateway_name)
        await callback.message.edit_text(
            to_rtl("🌐 <b>أدخل اسم البوابة الإلكترونية:</b>\nمثال: PayPal، Stripe، Payoneer"),
            parse_mode="HTML",
        )
    elif code == "cash":
        await state.update_data(name="كاش", account_details={})
        await state.set_state(PaymentMethodStates.waiting_for_notes)
        await callback.message.edit_text(
            to_rtl("📝 <b>أدخل ملاحظات إضافية (اختياري):</b>"),
            reply_markup=_build_skip_notes_kb(),
            parse_mode="HTML",
        )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  ADD PAYMENT METHOD - BANK FLOW
# ═══════════════════════════════════════════════════
@router.message(PaymentMethodStates.waiting_for_bank_name)
async def pm_bank_name(message: types.Message, state: FSMContext):
    bank = message.text.strip()
    if not bank:
        await message.answer(to_rtl("⚠️ اسم البنك لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    await state.update_data(bank_name=bank, name=bank)
    await state.set_state(PaymentMethodStates.waiting_for_bank_account_name)
    await message.answer(to_rtl("👤 <b>أدخل اسم صاحب الحساب:</b>"), parse_mode="HTML")


@router.message(PaymentMethodStates.waiting_for_bank_account_name)
async def pm_bank_account_name(message: types.Message, state: FSMContext):
    acc_name = message.text.strip()
    if not acc_name:
        await message.answer(to_rtl("⚠️ اسم صاحب الحساب لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    await state.update_data(account_name=acc_name)
    await state.set_state(PaymentMethodStates.waiting_for_bank_account_number)
    await message.answer(to_rtl("🔢 <b>أدخل رقم الحساب:</b>"), parse_mode="HTML")


@router.message(PaymentMethodStates.waiting_for_bank_account_number)
async def pm_bank_account_number(message: types.Message, state: FSMContext):
    acc_number = message.text.strip()
    if not acc_number:
        await message.answer(to_rtl("⚠️ رقم الحساب لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    await state.update_data(account_number=acc_number)
    await state.set_state(PaymentMethodStates.waiting_for_bank_iban)
    skip_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="pm_skip_iban")]
    ])
    await message.answer(to_rtl("🌐 <b>أدخل IBAN (اختياري):</b>"), reply_markup=skip_kb, parse_mode="HTML")


@router.message(PaymentMethodStates.waiting_for_bank_iban)
async def pm_bank_iban(message: types.Message, state: FSMContext):
    await state.update_data(iban=message.text.strip())
    await _finish_bank_details(message, state)


@router.callback_query(F.data == "pm_skip_iban", PaymentMethodStates.waiting_for_bank_iban)
async def pm_skip_iban(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(iban='')
    await _finish_bank_details(callback.message, state)
    await callback.answer()


async def _finish_bank_details(message: types.Message, state: FSMContext):
    data = await state.get_data()
    account_details = {
        'bank_name': data.get('bank_name', ''),
        'account_name': data.get('account_name', ''),
        'account_number': data.get('account_number', ''),
        'iban': data.get('iban', ''),
    }
    await state.update_data(account_details=account_details)
    await state.set_state(PaymentMethodStates.waiting_for_notes)
    await message.answer(
        to_rtl("📝 <b>أدخل ملاحظات إضافية (اختياري):</b>"),
        reply_markup=_build_skip_notes_kb(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  ADD PAYMENT METHOD - WALLET FLOW
# ═══════════════════════════════════════════════════
@router.message(PaymentMethodStates.waiting_for_wallet_name)
async def pm_wallet_name(message: types.Message, state: FSMContext):
    wallet = message.text.strip()
    if not wallet:
        await message.answer(to_rtl("⚠️ اسم المحفظة لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    await state.update_data(wallet_name=wallet, name=wallet)
    await state.set_state(PaymentMethodStates.waiting_for_wallet_number)
    await message.answer(
        to_rtl("🔢 <b>أدخل رقم المحفظة:</b>\nمثال: 01012345678"),
        parse_mode="HTML",
    )


@router.message(PaymentMethodStates.waiting_for_wallet_number)
async def pm_wallet_number(message: types.Message, state: FSMContext):
    number = message.text.strip()
    if not number:
        await message.answer(to_rtl("⚠️ رقم المحفظة لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    data = await state.get_data()
    await state.update_data(
        wallet_number=number,
        account_details={
            'wallet_name': data.get('wallet_name', ''),
            'wallet_number': number,
        },
    )
    await state.set_state(PaymentMethodStates.waiting_for_notes)
    await message.answer(
        to_rtl("📝 <b>أدخل ملاحظات إضافية (اختياري):</b>"),
        reply_markup=_build_skip_notes_kb(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  ADD PAYMENT METHOD - ELECTRONIC FLOW
# ═══════════════════════════════════════════════════
@router.message(PaymentMethodStates.waiting_for_gateway_name)
async def pm_gateway_name(message: types.Message, state: FSMContext):
    gateway = message.text.strip()
    if not gateway:
        await message.answer(to_rtl("⚠️ اسم البوابة لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    await state.update_data(gateway_name=gateway, name=gateway)
    await state.set_state(PaymentMethodStates.waiting_for_gateway_email)
    await message.answer(to_rtl("📧 <b>أدخل البريد الإلكتروني أو المعرف:</b>"), parse_mode="HTML")


@router.message(PaymentMethodStates.waiting_for_gateway_email)
async def pm_gateway_email(message: types.Message, state: FSMContext):
    email = message.text.strip()
    if not email:
        await message.answer(to_rtl("⚠️ البريد الإلكتروني لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    data = await state.get_data()
    await state.update_data(
        email=email,
        account_details={
            'gateway_name': data.get('gateway_name', ''),
            'email': email,
        },
    )
    await state.set_state(PaymentMethodStates.waiting_for_notes)
    await message.answer(
        to_rtl("📝 <b>أدخل ملاحظات إضافية (اختياري):</b>"),
        reply_markup=_build_skip_notes_kb(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  ADD PAYMENT METHOD - FINALIZE
# ═══════════════════════════════════════════════════
async def _finalize_add(message: types.Message, state: FSMContext, notes: str):
    data = await state.get_data()
    name = data.get('name', '')
    if not name:
        cat = data['category']
        name = (
            data.get('bank_name', '') if cat == 'bank'
            else data.get('wallet_name', '') if cat == 'wallet'
            else data.get('gateway_name', '') if cat == 'electronic'
            else 'كاش'
        )

    success = add_payment_method(
        category=data['category'],
        name=name,
        account_details=data.get('account_details', {}),
        notes=notes,
    )
    await state.clear()

    if success:
        await message.answer(to_rtl("✅ <b>تمت إضافة طريقة الدفع بنجاح.</b>"), parse_mode="HTML")
    else:
        await message.answer(to_rtl("⚠️ <b>فشلت الإضافة، ربما الاسم موجود مسبقاً.</b>"), parse_mode="HTML")
    await show_payment_methods_list(message, edit=False)


@router.message(PaymentMethodStates.waiting_for_notes)
async def pm_notes_entered(message: types.Message, state: FSMContext):
    await _finalize_add(message, state, message.text.strip())


@router.callback_query(PaymentMethodStates.waiting_for_notes, F.data == "pm_skip_notes")
async def pm_skip_notes(callback: types.CallbackQuery, state: FSMContext):
    await _finalize_add(callback.message, state, '')
    await callback.answer()


# ═══════════════════════════════════════════════════
#  EDIT PAYMENT METHOD MENU
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("pm_edit_menu:"))
async def pm_edit_menu(callback: types.CallbackQuery, state: FSMContext):
    method_id = int(callback.data.split(":")[1])
    method = get_payment_method_by_id(method_id)
    if not method:
        await callback.answer(to_rtl("غير موجودة"), show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ تعديل الاسم", callback_data=f"pm_edit_name:{method_id}")
    kb.button(text="💳 تعديل البيانات", callback_data=f"pm_edit_details:{method_id}")
    kb.button(text="📝 تعديل الملاحظات", callback_data=f"pm_edit_notes:{method_id}")
    kb.button(text="🔙 رجوع", callback_data=f"pm_view:{method_id}")
    kb.adjust(1)

    await callback.message.edit_text(
        to_rtl(f"اختر ما تريد تعديله لطريقة الدفع <b>{method['name']}</b>:"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  DELETE PAYMENT METHOD
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("pm_delete:"))
async def pm_delete(callback: types.CallbackQuery, state: FSMContext):
    method_id = int(callback.data.split(":")[1])
    method = get_payment_method_by_id(method_id)
    if not method:
        await callback.answer(to_rtl("غير موجودة"), show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ نعم، احذف", callback_data=f"pm_confirm_delete:{method_id}")
    kb.button(text="❌ إلغاء", callback_data=f"pm_view:{method_id}")
    kb.adjust(2)

    await callback.message.edit_text(
        to_rtl(f"⚠️ هل أنت متأكد من حذف طريقة الدفع <b>{method['name']}</b> نهائياً؟"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pm_confirm_delete:"))
async def pm_confirm_delete(callback: types.CallbackQuery, state: FSMContext):
    delete_payment_method(int(callback.data.split(":")[1]))
    await callback.answer(to_rtl("تم الحذف ✅"), show_alert=True)
    await show_payment_methods_list(callback, edit=True)


# ═══════════════════════════════════════════════════
#  TOGGLE ACTIVE
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("pm_toggle:"))
async def pm_toggle(callback: types.CallbackQuery):
    method_id = int(callback.data.split(":")[1])
    method = get_payment_method_by_id(method_id)
    if not method:
        await callback.answer(to_rtl("غير موجودة"), show_alert=True)
        return

    new_status = not method['is_active']
    toggle_payment_method(method_id, new_status)
    await callback.answer(to_rtl(f"تم {'تفعيل' if new_status else 'تعطيل'} ✅"), show_alert=False)
    await show_payment_method_details(callback, method_id)
