# shared/main_menu.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext

from database import get_user, get_employee_permissions
from keyboards import (
    MAIN_LIST_MSG, MAIN_LIST_ADMIN,
    MAIN_LIST_CLIENT_MSG, MAIN_LIST_CLIENT,
    build_employee_main_keyboard,
    build_employee_main_message,
    MAIN_MENU_REPLY_KB,
    MAIN_MENU_REPLY_TEXT,
    WELCOME_ADMIN, WELCOME_EMPLOYEE, WELCOME_CLIENT,
)

router = Router()


# ═══════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════
def _build_main_menu(role: str, perms: list = None, name: str = ""):
    if role == 'admin':
        return MAIN_LIST_MSG.format(name=name), MAIN_LIST_ADMIN
    if role == 'employee':
        return (
            build_employee_main_message(name, perms or []),
            build_employee_main_keyboard(perms or []),
        )
    return MAIN_LIST_CLIENT_MSG.format(name=name), MAIN_LIST_CLIENT


def _has_media(msg: types.Message) -> bool:
    return bool(
        msg.photo or msg.video or msg.document
        or msg.animation or msg.audio or msg.voice or msg.sticker
    )


# ═══════════════════════════════════════════════════
#  WELCOME MESSAGE
# ═══════════════════════════════════════════════════
async def send_welcome_message(bot, user_id: int, role: str = "client", name: str = ""):
    if role == 'admin':
        text = WELCOME_ADMIN
    elif role == 'employee':
        text = WELCOME_EMPLOYEE.format(name=name or "موظف")
    else:
        text = WELCOME_CLIENT.format(name=name or "عميل")

    await bot.send_message(
        user_id,
        text,
        reply_markup=MAIN_MENU_REPLY_KB,
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  PUBLIC ENTRY
# ═══════════════════════════════════════════════════
async def send_main_menu_to_user(
    bot,
    user_id: int,
    role: str = None,
    perms: list = None,
    name: str = "",
    edit_message: types.Message = None,
):
    if role is None:
        user = get_user(user_id)
        role = (user.get('role') if user else 'client') or 'client'
        if role == 'employee':
            perms = get_employee_permissions(user_id)
        if not name:
            name = (user.get('name') if user else None) or ""

    msg_text, kb = _build_main_menu(role, perms, name)

    if edit_message is not None:
        if not _has_media(edit_message):
            try:
                await edit_message.edit_text(msg_text, reply_markup=kb, parse_mode="HTML")
                return
            except Exception:
                pass
        else:
            try:
                await edit_message.delete()
            except Exception:
                pass

    await bot.send_message(user_id, msg_text, reply_markup=kb, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  MAIN MENU — HOME
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "main:home")
async def main_home_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        callback.bot,
        callback.from_user.id,
        name=callback.from_user.first_name,
        edit_message=callback.message,
    )
    await callback.answer()


@router.message(F.text == MAIN_MENU_REPLY_TEXT)
async def reply_main_menu_handler(message: types.Message, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        message.bot,
        message.from_user.id,
        name=message.from_user.first_name,
    )


# ═══════════════════════════════════════════════════
#  SHARED ITEMS
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "main:about")
async def main_about_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from shared.about import get_bot_info_text, _get_about_menu_kb

    msg = callback.message
    text = get_bot_info_text(callback.from_user.id)
    kb = _get_about_menu_kb()

    if _has_media(msg):
        try:
            await msg.delete()
        except Exception:
            pass
        await msg.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        try:
            await msg.edit_text(text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            await msg.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()
    


@router.callback_query(F.data == "main:store")
async def main_store_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from shared.store_info import show_store_info
    await show_store_info(callback, edit=True)


@router.callback_query(F.data == "main:profile")
async def main_profile_handler(callback: types.CallbackQuery, state: FSMContext):
    from shared.profile import show_profile
    user = get_user(callback.from_user.id)
    is_admin_flag = bool(user and user.get('role') == 'admin')
    await show_profile(callback, edit=True, is_admin=is_admin_flag, state=state)


# ═══════════════════════════════════════════════════
#  ADMIN ONLY
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "main:payment")
async def main_payment_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user = get_user(callback.from_user.id)
    if not user or user.get('role') != 'admin':
        await callback.answer("⚠️ غير مسموح.", show_alert=True)
        return
    from Admin.payment_methods import show_payment_methods_list
    await show_payment_methods_list(callback, edit=True)


@router.callback_query(F.data == "main:chat_logs")
async def main_chat_logs_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user = get_user(callback.from_user.id)
    if not user or user.get('role') != 'admin':
        await callback.answer("⚠️ غير مسموح.", show_alert=True)
        return
    from Admin.chat_logs import show_chat_logs_list
    await show_chat_logs_list(callback, 'all', 0, edit=True)


# ═══════════════════════════════════════════════════
#  CLIENT ONLY
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "main:client_cart")
async def main_client_cart_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from Client.client_products import show_client_carts
    await show_client_carts(callback, state=state, edit=True)


@router.callback_query(F.data == "main:client_orders")
async def main_client_orders_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from Client.client_orders import show_client_orders_menu
    await show_client_orders_menu(callback, edit=True)


@router.callback_query(F.data == "main:client_offers")
async def main_client_offers_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from Client.client_offers import show_client_offers
    await show_client_offers(callback, page=0, edit=True)


@router.callback_query(F.data == "main:client_complaints")
async def main_client_complaints_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    from Client.client_complaints import show_client_complaints
    await show_client_complaints(callback, edit=True)
