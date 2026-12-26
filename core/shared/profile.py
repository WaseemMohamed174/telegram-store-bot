# shared/profile.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import (
    get_user,
    update_user_field,
    set_admin_password,
    check_admin_password,
    is_admin as check_is_admin,
)

from shared.moderation import guard_text, REJECTION_MSG
from shared.rtl import to_rtl

router = Router()


class ProfileStates(StatesGroup):
    waiting_for_new_name = State()
    waiting_for_new_phone = State()
    waiting_for_new_location = State()
    waiting_for_current_password = State()
    waiting_for_new_password = State()
    waiting_for_confirm_new_password = State()


# ═══════════════════════════════════════════════════
#  Show Profile
# ═══════════════════════════════════════════════════
async def show_profile(event, edit: bool = True, is_admin: bool = None, state: FSMContext = None):
    user_id = event.from_user.id
    user = get_user(user_id)
    if not user:
        return

    if is_admin is None:
        is_admin = check_is_admin(user_id)

    if not is_admin and (user.get('role') == 'anonymous' or not user.get('name')):
        if state is not None:
            from Anonymous.registration import start_registration
            await start_registration(event, state, next_action='profile')
        else:
            fallback_text = (
                "📝 <b>لازم تسجل الأول عشان نعرضلك ملفك الشخصي.</b>\n\n"
                "اكتب /start عشان تبدأ التسجيل."
            )
            if isinstance(event, types.CallbackQuery):
                await event.message.answer(fallback_text, parse_mode="HTML")
                await event.answer()
            else:
                await event.answer(fallback_text, parse_mode="HTML")
        return

    role_ar = {
        'admin': 'أدمن 👑',
        'employee': 'موظف 💼',
        'client': 'عميل 🛍️',
        'anonymous': 'زائر 👤',
    }.get(user.get('role'), 'زائر 👤')

    text = (
        "<b>👤 الملف الشخصي</b>\n\n"
        f"<b>الدور:</b> {role_ar}\n"
        f"<b>الاسم:</b> {user.get('name') or 'غير محدد'}\n"
        f"<b>رقم الهاتف:</b> {user.get('phone') or 'غير محدد'}\n"
        f"<b>العنوان:</b> {user.get('location') or 'غير محدد'}\n"
    )

    kb_buttons = [
        [InlineKeyboardButton(text="تعديل الاسم ✏️", callback_data="profile_edit_name")],
        [InlineKeyboardButton(text="تعديل رقم الهاتف 📱", callback_data="profile_edit_phone")],
        [InlineKeyboardButton(text="تعديل العنوان 📍", callback_data="profile_edit_location")],
    ]
    if is_admin:
        kb_buttons.append(
            [InlineKeyboardButton(text="تغيير كلمة مرور التوظيف 🔐", callback_data="profile_change_password")]
        )
    kb_buttons.append(
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")],
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)

    if isinstance(event, types.CallbackQuery):
        if edit:
            await event.message.edit_text(to_rtl(text), reply_markup=kb, parse_mode="HTML")
        else:
            await event.message.answer(to_rtl(text), reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=kb, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Menu Handler
# ═══════════════════════════════════════════════════
@router.message(F.text == "الملف الشخصي 👤")
async def profile_menu_handler(message: types.Message, state: FSMContext):
    await state.clear()
    await show_profile(message, edit=False, state=state)


# ═══════════════════════════════════════════════════
#  Edit Name
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "profile_edit_name")
async def edit_name_start(callback: types.CallbackQuery, state: FSMContext):
    user = get_user(callback.from_user.id)
    current_name = user.get('name') if user else 'غير محدد'
    await state.set_state(ProfileStates.waiting_for_new_name)
    await callback.message.edit_text(
        f"✏️ <b>الاسم الحالي:</b> {current_name}\n\nأرسل الاسم الجديد:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="profile_cancel_edit")]
        ])
    )
    await callback.answer()


@router.message(ProfileStates.waiting_for_new_name)
async def process_new_name(message: types.Message, state: FSMContext):
    new_name = message.text.strip()
    if not new_name:
        await message.answer("⚠️ الاسم لا يمكن أن يكون فارغًا.")
        return

    if not await guard_text(message.bot, message.from_user.id, new_name, "الملف الشخصي"):
        await message.answer(REJECTION_MSG)
        return

    update_user_field(message.from_user.id, 'name', new_name)
    await state.clear()
    await message.answer("✅ تم تحديث الاسم بنجاح.")
    await show_profile(message, edit=False, state=state)


# ═══════════════════════════════════════════════════
#  Edit Phone
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "profile_edit_phone")
async def edit_phone_start(callback: types.CallbackQuery, state: FSMContext):
    user = get_user(callback.from_user.id)
    current_phone = user.get('phone') if user else 'غير محدد'
    await state.set_state(ProfileStates.waiting_for_new_phone)
    await callback.message.edit_text(
        f"📱 <b>رقم الهاتف الحالي:</b> {current_phone}\n\nأرسل رقم الهاتف الجديد:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="profile_cancel_edit")]
        ])
    )
    await callback.answer()


@router.message(ProfileStates.waiting_for_new_phone)
async def process_new_phone(message: types.Message, state: FSMContext):
    new_phone = message.text.strip()
    if not new_phone:
        await message.answer("⚠️ رقم الهاتف لا يمكن أن يكون فارغًا.")
        return
    update_user_field(message.from_user.id, 'phone', new_phone)
    await state.clear()
    await message.answer("✅ تم تحديث رقم الهاتف بنجاح.")
    await show_profile(message, edit=False, state=state)


# ═══════════════════════════════════════════════════
#  Edit Location
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "profile_edit_location")
async def edit_location_start(callback: types.CallbackQuery, state: FSMContext):
    user = get_user(callback.from_user.id)
    current_location = user.get('location') if user else 'غير محدد'
    await state.set_state(ProfileStates.waiting_for_new_location)
    await callback.message.edit_text(
        f"📍 <b>العنوان الحالي:</b> {current_location}\n\nأرسل العنوان الجديد:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="profile_cancel_edit")]
        ])
    )
    await callback.answer()


@router.message(ProfileStates.waiting_for_new_location)
async def process_new_location(message: types.Message, state: FSMContext):
    new_location = message.text.strip()
    if not new_location:
        await message.answer("⚠️ العنوان لا يمكن أن يكون فارغًا.")
        return

    if not await guard_text(message.bot, message.from_user.id, new_location, "الملف الشخصي"):
        await message.answer(REJECTION_MSG)
        return

    update_user_field(message.from_user.id, 'location', new_location)
    await state.clear()
    await message.answer("✅ تم تحديث العنوان بنجاح.")
    await show_profile(message, edit=False, state=state)


# ═══════════════════════════════════════════════════
#  Cancel Edit
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "profile_cancel_edit")
async def profile_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_profile(callback, edit=True, state=state)


# ═══════════════════════════════════════════════════
#  Change Admin Password
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "profile_change_password")
async def change_password_start(callback: types.CallbackQuery, state: FSMContext):
    if not check_is_admin(callback.from_user.id):
        await callback.answer("غير مسموح لك بهذا الإجراء.", show_alert=True)
        return
    await state.set_state(ProfileStates.waiting_for_current_password)
    await callback.message.edit_text(
        "🔐 <b>أدخل كلمة المرور الحالية:</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="profile_cancel_edit")]
        ])
    )
    await callback.answer()


@router.message(ProfileStates.waiting_for_current_password)
async def process_current_password(message: types.Message, state: FSMContext):
    current_password = message.text.strip()
    try:
        await message.delete()
    except Exception as e:
        print(f"Could not delete password message: {e}")

    if not check_admin_password(current_password):
        await message.answer("❌ كلمة المرور غير صحيحة. حاول مرة أخرى.")
        return

    await state.update_data(current_password_ok=True)
    await state.set_state(ProfileStates.waiting_for_new_password)
    await message.answer("🆕 <b>أدخل كلمة المرور الجديدة:</b>", parse_mode="HTML")


@router.message(ProfileStates.waiting_for_new_password)
async def process_new_password(message: types.Message, state: FSMContext):
    new_password = message.text.strip()
    try:
        await message.delete()
    except Exception as e:
        print(f"Could not delete new password message: {e}")

    if not new_password or len(new_password) < 4:
        await message.answer("⚠️ كلمة المرور يجب ألا تقل عن 4 أحرف.")
        return

    await state.update_data(new_password=new_password)
    await state.set_state(ProfileStates.waiting_for_confirm_new_password)
    await message.answer("🔁 <b>أعد إدخال كلمة المرور الجديدة للتأكيد:</b>", parse_mode="HTML")


@router.message(ProfileStates.waiting_for_confirm_new_password)
async def process_confirm_new_password(message: types.Message, state: FSMContext):
    confirm_password = message.text.strip()
    try:
        await message.delete()
    except Exception as e:
        print(f"Could not delete confirm password message: {e}")

    data = await state.get_data()
    new_password = data.get("new_password")

    if confirm_password != new_password:
        await message.answer("❌ كلمتا المرور غير متطابقتين. ابدأ من جديد.")
        await state.clear()
        await show_profile(message, edit=False, state=state, is_admin=True)
        return

    set_admin_password(new_password)
    await state.clear()
    await message.answer("✅ تم تغيير كلمة مرور التوظيف بنجاح.")
    await show_profile(message, edit=False, state=state, is_admin=True)
