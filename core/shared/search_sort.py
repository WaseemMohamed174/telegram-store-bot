# shared/search_sort.py

from typing import List, Callable, Optional
from aiogram import types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from shared.rtl import to_rtl


# ═══════════════════════════════════════════════════
#  Sort Options
# ═══════════════════════════════════════════════════
SORT_DATE = [
    ("newest", "🕒 الأحدث تسجيلاً"),
    ("oldest", "🕰️ الأقدم تسجيلاً"),
]

SORT_ORDER = [
    ("newest", "🕒 الأحدث"),
    ("oldest", "🕰️ الأقدم"),
    ("price_high", "💰 الأعلى سعراً"),
    ("price_low", "💵 الأقل سعراً"),
]


# ═══════════════════════════════════════════════════
#  Sort Keyboard
# ═══════════════════════════════════════════════════
def build_sort_keyboard(options: list, prefix: str, back_cb: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for key, label in options:
        kb.button(text=label, callback_data=f"{prefix}:{key}")
    kb.button(text="🔙 رجوع", callback_data=back_cb)
    kb.adjust(1)
    return kb.as_markup()


# ═══════════════════════════════════════════════════
#  Generic Sorters
# ═══════════════════════════════════════════════════
def sort_by_date(items: List[dict], sort_by: str = 'newest', date_key: str = 'created_at') -> List[dict]:
    reverse = sort_by != 'oldest'
    return sorted(items, key=lambda x: x.get(date_key) or '', reverse=reverse)


def sort_by_price(items: List[dict], sort_by: str = 'newest',
                  date_key: str = 'created_at', price_key: str = 'total_price') -> List[dict]:
    if sort_by == 'newest':
        return sort_by_date(items, 'newest', date_key)
    if sort_by == 'oldest':
        return sort_by_date(items, 'oldest', date_key)
    if sort_by == 'price_high':
        return sorted(items, key=lambda x: x.get(price_key) or 0, reverse=True)
    if sort_by == 'price_low':
        return sorted(items, key=lambda x: x.get(price_key) or 0)
    return sort_by_date(items, 'newest', date_key)


# ═══════════════════════════════════════════════════
#  Search Prompt (UI only)
# ═══════════════════════════════════════════════════
CANCEL_KB = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="❌ إلغاء", callback_data="cancel_search_action")]
])


async def show_search_prompt(callback: types.CallbackQuery, hint: str, cancel_cb: str = "cancel_search_action"):
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ إلغاء", callback_data=cancel_cb)]
    ])
    await callback.message.edit_text(
        to_rtl(f"🔍 <b>{hint}</b>"),
        parse_mode="HTML",
        reply_markup=cancel_kb,
    )
