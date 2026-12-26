# Admin/blocked.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from keyboards import build_list_keyboard
from database import (
    get_blocked_clients,
    get_user,
    unblock_user,
    delete_user,
)

from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, sort_by_date, show_search_prompt
from shared.safe_render import safe_render_or_edit
from shared.fuzzy import fuzzy_filter

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:إدارة الفريق و العملاء 👥"
DEFAULT_SORT = "newest"


class BlockedActions(StatesGroup):
    waiting_for_search = State()


# ═══════════════════════════════════════════════════
#  Blocked List
# ═══════════════════════════════════════════════════
async def show_blocked_list(event, page: int = 0, sort_by: str = DEFAULT_SORT, query: str = None):
    blocked = get_blocked_clients()

    if query:
        blocked = fuzzy_filter(blocked, query, ['name', 'user_id', 'phone'])

    blocked = sort_by_date(blocked, sort_by, date_key='created_at')

    total_pages = ceil(len(blocked) / PER_PAGE) if blocked else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = blocked[start:start + PER_PAGE]

    if query:
        text = (
            "🚫 <b>العملاء المحظورون</b>\n\n"
            f"🔍 <b>نتائج البحث عن:</b> <code>{query}</code>\n"
            f"📊 <b>العدد:</b> {len(blocked)}"
        )
    elif not blocked:
        text = (
            "🚫 <b>العملاء المحظورون</b>\n\n"
            "من هنا تتابع العملاء المحظورين من استخدام البوت، "
            "وتقدر تفك الحظر عن أي حد أو تحذفه نهائيًا.\n\n"
            "📭 <i>لا يوجد عملاء محظورون حاليًا.</i>"
        )
    else:
        text = (
            "🚫 <b>العملاء المحظورون</b>\n\n"
            "من هنا تتابع العملاء المحظورين من استخدام البوت، "
            "وتقدر تفك الحظر عن أي حد أو تحذفه نهائيًا.\n\n"
            f"📊 <b>العدد:</b> {len(blocked)}"
        )

    item_buttons = [
        (f"{c.get('name') or 'غير معروف'} (ID: {c['user_id']})", f"blocked_profile:{c['user_id']}")
        for c in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"blocked_page:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"blocked_page:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="blocked_search",
        sort_cb="blocked_sort",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 بحث", callback_data="blocked_search"),
            InlineKeyboardButton(text="🔽 فرز", callback_data="blocked_sort"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)],
    ])

    await safe_render_or_edit(event, text, markup, edit=isinstance(event, types.CallbackQuery))


@router.callback_query(F.data == "العملاء المحظورين 🚫:A")
async def blocked_handler(callback: types.CallbackQuery):
    await show_blocked_list(callback, page=0, sort_by=DEFAULT_SORT)


@router.callback_query(F.data.startswith("blocked_page:"))
async def blocked_page_handler(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    sort_by = parts[1] if len(parts) > 1 else DEFAULT_SORT
    page = int(parts[2]) if len(parts) > 2 else 0
    await show_blocked_list(callback, page=page, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "blocked_search")
async def blocked_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(BlockedActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل اسم العميل أو الـ ID أو رقم الهاتف:",
        cancel_cb="blocked_search_cancel",
    )


@router.message(BlockedActions.waiting_for_search)
async def blocked_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    await state.clear()
    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_blocked_list(message, page=0)
        return
    await show_blocked_list(message, page=0, query=query)


@router.callback_query(F.data == "blocked_search_cancel")
async def blocked_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_blocked_list(callback, page=0)


# ═══════════════════════════════════════════════════
#  Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "blocked_sort")
async def blocked_sort_handler(callback: types.CallbackQuery):
    kb = build_sort_keyboard(SORT_DATE, "blocked_sort_by", "blocked_back_to_list")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "blocked_back_to_list")
async def blocked_back_to_list(callback: types.CallbackQuery):
    await show_blocked_list(callback, page=0)


@router.callback_query(F.data.startswith("blocked_sort_by:"))
async def blocked_sort_by_handler(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_blocked_list(callback, page=0, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Blocked Profile
# ═══════════════════════════════════════════════════
async def show_blocked_profile(event, user_id: int):
    user = get_user(user_id)
    if not user or not user.get('is_blocked', 0):
        msg = "العميل غير موجود أو غير محظور."
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    text = (
        f"<b>🚫 عميل محظور</b>\n\n"
        f"<b>الاسم:</b> {user.get('name') or 'غير معروف'}\n"
        f"<b>الهاتف:</b> {user.get('phone') or 'غير محدد'}\n"
        f"<b>الموقع:</b> {user.get('location') or 'غير محدد'}\n"
        f"<b>تاريخ التسجيل:</b> {user.get('created_at') or 'غير محدد'}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ <b>فك الحظر</b>\n"
        f"رجّع للعميل صلاحية استخدام البوت.\n\n"
        f"🗑️ <b>حذف نهائي</b>\n"
        f"احذف العميل وكل بياناته (طلبات، شكاوى، سلة) — لا يمكن التراجع.\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ فك الحظر", callback_data=f"blocked_unblock:{user_id}")
    kb.button(text="🗑️ حذف نهائي", callback_data=f"blocked_delete:{user_id}")
    kb.button(text="🔙 رجوع لقائمة المحظورين", callback_data="blocked_back_to_list")
    kb.adjust(1)

    await safe_render_or_edit(event, text, kb.as_markup())


@router.callback_query(F.data.startswith("blocked_profile:"))
async def blocked_profile_handler(callback: types.CallbackQuery):
    await show_blocked_profile(callback, int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  Actions: Unblock / Delete
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("blocked_unblock:"))
async def blocked_unblock(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    unblock_user(user_id)
    await callback.answer("تم فك الحظر ✅", show_alert=True)
    await show_blocked_list(callback, page=0)


@router.callback_query(F.data.startswith("blocked_delete:"))
async def blocked_delete(callback: types.CallbackQuery):
    user_id = int(callback.data.split(":")[1])
    user = get_user(user_id)
    if not user:
        await callback.answer("المستخدم غير موجود.", show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ نعم، احذف نهائيًا", callback_data=f"blocked_delete_confirm:{user_id}")
    kb.button(text="❌ إلغاء", callback_data=f"blocked_profile:{user_id}")
    kb.adjust(1)

    await callback.message.edit_text(
        f"⚠️ تحذير: سيتم حذف <b>{user.get('name', 'غير معروف')}</b> نهائيًا من قاعدة البيانات "
        f"وجميع بياناته (طلبات، شكاوى، سلة).\n"
        f"هذا الإجراء لا يمكن التراجع عنه.",
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("blocked_delete_confirm:"))
async def blocked_delete_confirm(callback: types.CallbackQuery):
    delete_user(int(callback.data.split(":")[1]))
    await callback.answer("تم الحذف النهائي ✅", show_alert=True)
    await show_blocked_list(callback, page=0)