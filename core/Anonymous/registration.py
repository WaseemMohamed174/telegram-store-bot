# Anonymous/registration.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from shared.moderation import guard_text, REJECTION_MSG
from database import update_user_field
from shared.main_menu import send_main_menu_to_user
from shared.rtl import to_rtl

router = Router()

PRESERVED_STATE_KEYS = ('current_cart_id', 'applied_coupon_code', 'payment_method_id')


class RegistrationStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_gender = State()
    waiting_for_phone = State()


gender_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(text="👨 رجل", callback_data="gender:male"),
            InlineKeyboardButton(text="👩 امرأة", callback_data="gender:female"),
        ]
    ]
)


# ═══════════════════════════════════════════════════
#  START REGISTRATION
# ═══════════════════════════════════════════════════
async def start_registration(event, state: FSMContext, next_action: str = None):
    data = await state.get_data()
    preserved = {k: data[k] for k in PRESERVED_STATE_KEYS if k in data}

    await state.clear()
    if preserved:
        await state.update_data(**preserved)
    if next_action:
        await state.update_data(next_action=next_action)

    intro_text = to_rtl(
        "📝 <b>لازم تسجل الأول</b>\n\n"
        "👤 <b>الخطوة 1/3: أرسل اسمك الكامل:</b>"
    )
    await state.set_state(RegistrationStates.waiting_for_name)

    if isinstance(event, types.CallbackQuery):
        await event.message.answer(intro_text, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(intro_text, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  NAME
# ═══════════════════════════════════════════════════
@router.message(RegistrationStates.waiting_for_name)
async def process_name(message: types.Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا، أرسل اسمك من فضلك."), parse_mode="HTML")
        return

    if not await guard_text(message.bot, message.from_user.id, name, "التسجيل"):
        await message.answer(to_rtl(REJECTION_MSG), parse_mode="HTML")
        return

    await state.update_data(name=name)
    await message.answer(
        to_rtl("👤 <b>الخطوة 2/3: اختر الجنس:</b>"),
        reply_markup=gender_kb,
        parse_mode="HTML"
    )
    await state.set_state(RegistrationStates.waiting_for_gender)


# ═══════════════════════════════════════════════════
#  GENDER
# ═══════════════════════════════════════════════════
@router.callback_query(RegistrationStates.waiting_for_gender, F.data.startswith("gender:"))
async def process_gender_callback(callback: types.CallbackQuery, state: FSMContext):
    gender_code = callback.data.split(":")[1]
    gender = "رجل" if gender_code == "male" else "امرأة"
    await state.update_data(gender=gender)
    await callback.message.edit_text(
        to_rtl(
            f"✅ <b>تم اختيار الجنس:</b> {gender}\n\n"
            f"📱 <b>الخطوة 3/3: أرسل رقم الهاتف الخاص بك:</b>"
        ),
        parse_mode="HTML"
    )
    await state.set_state(RegistrationStates.waiting_for_phone)
    await callback.answer()


@router.message(RegistrationStates.waiting_for_gender)
async def invalid_gender(message: types.Message):
    await message.answer(
        to_rtl("⚠️ الرجاء اختيار الجنس من الأزرار الموجودة في الرسالة."),
        reply_markup=gender_kb,
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════
#  PHONE
# ═══════════════════════════════════════════════════
@router.message(RegistrationStates.waiting_for_phone)
async def process_phone(message: types.Message, state: FSMContext):
    phone = message.text.strip()
    if not phone:
        await message.answer(to_rtl("⚠️ رقم الهاتف لا يمكن أن يكون فارغًا، أرسل رقمك."), parse_mode="HTML")
        return
    await state.update_data(phone=phone)
    await finish_registration(message, state)


# ═══════════════════════════════════════════════════
#  FINISH REGISTRATION
# ═══════════════════════════════════════════════════
async def finish_registration(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user_id = message.chat.id
    next_action = data.get('next_action')

    preserved = {k: data[k] for k in PRESERVED_STATE_KEYS if k in data}

    update_user_field(user_id, 'name', data['name'])
    update_user_field(user_id, 'gender', data['gender'])
    update_user_field(user_id, 'phone', data['phone'])
    update_user_field(user_id, 'role', 'client')

    await state.clear()

    if preserved:
        await state.update_data(**preserved)

    success_text = to_rtl(
        f"✅ <b>تم تسجيلك بنجاح!</b>\n\n"
        f"👤 الاسم: {data['name']}\n"
        f"👥 الجنس: {data['gender']}\n"
        f"📱 الهاتف: {data['phone']}\n"
    )

    if next_action == 'checkout':
        success_text += to_rtl("\n🛒 تمام، خلينا نكمل طلبك دلوقتي.")
        await message.answer(success_text, parse_mode="HTML")

        from Client.client_products import show_payment_methods_for_checkout_message
        await show_payment_methods_for_checkout_message(message)
        return

    if next_action == 'complaint':
        success_text += to_rtl("\n📝 تمام، خلينا نكمل شكوتك دلوقتي.")
        await message.answer(success_text, parse_mode="HTML")

        from Client.client_complaints import ComplaintStates
        await state.set_state(ComplaintStates.waiting_for_text)
        await message.answer(
            to_rtl(
                "✍️ <b>أرسل نص الشكوى وسيتم إرسالها للإدارة للمراجعة.</b>\n"
                "يمكنك كتابة التفاصيل بحرية."
            ),
            parse_mode="HTML"
        )
        return

    if next_action == 'profile':
        success_text += to_rtl("\n👤 خلينا نعرضلك ملفك الشخصي دلوقتي.")
        await message.answer(success_text, parse_mode="HTML")

        new_state = FSMContext(storage=state.storage, key=state.key)
        from shared.profile import show_profile
        await show_profile(message, edit=False, is_admin=False, state=new_state)
        return

    success_text += to_rtl("\n🎉 شكرًا لتسجيلك، يمكنك الآن تصفح المتجر.")
    await message.answer(success_text, parse_mode="HTML")

    await send_main_menu_to_user(
        message.bot,
        user_id,
        name=data['name'],
    )
