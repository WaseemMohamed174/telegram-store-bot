# Client/client_search.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

from database import get_all_products, get_products_by_category, get_all_categories
from rapidfuzz import fuzz, process
from shared.rtl import to_rtl

router = Router()


class SearchStates(StatesGroup):
    waiting_for_name_query = State()
    waiting_for_price_operator = State()
    waiting_for_price_value = State()
    waiting_for_price_min = State()
    waiting_for_price_max = State()
    waiting_for_quantity_operator = State()
    waiting_for_quantity_value = State()
    waiting_for_quantity_min = State()
    waiting_for_quantity_max = State()
    waiting_for_combined_categories = State()
    waiting_for_combined_price_operators = State()
    waiting_for_combined_quantity_operators = State()
    waiting_for_combined_price_min = State()
    waiting_for_combined_price_max = State()
    waiting_for_combined_price_value = State()
    waiting_for_combined_qty_min = State()
    waiting_for_combined_qty_max = State()
    waiting_for_combined_qty_value = State()


# ═══════════════════════════════════════════════════
#  Keyboard & Menu Helpers
# ═══════════════════════════════════════════════════
def build_search_menu_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🔤 بحث بالاسم", callback_data="client_search_name")
    kb.button(text="💰 بحث بالسعر", callback_data="client_search_price")
    kb.button(text="📦 بحث بالكمية", callback_data="client_search_quantity")
    kb.button(text="🔎 بحث مدمج", callback_data="client_search_combined")
    kb.button(text="🔙 الرجوع", callback_data="client_show_categories")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


async def show_search_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    msg = to_rtl(
        "🔍 <b>البحث التفصيلي</b>\n\n"
        "اختر طريقة البحث:\n\n"
        "🔤 <b>بحث بالاسم:</b> بحث ضبابي — يشتغل حتى لو الاسم مكتوب غلط.\n"
        "💰 <b>بحث بالسعر:</b> فلتر حسب أقل / أكبر / يساوي / بين نطاق.\n"
        "📦 <b>بحث بالكمية:</b> فلتر حسب الكمية المتوفرة.\n"
        "🔎 <b>بحث مدمج:</b> اجمع بين فئات + شروط سعر + شروط كمية."
    )
    await callback.message.edit_text(
        msg,
        reply_markup=build_search_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


async def send_search_menu_message(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🔍 <b>اختر نوع البحث التفصيلي:</b>",
        reply_markup=build_search_menu_keyboard(),
        parse_mode="HTML"
    )


def build_results_keyboard(results: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, (cat, pro, data) in enumerate(results, start=1):
        kb.button(text=f"{i}. {pro}", callback_data=f"client_show_product:{cat}:{pro}")
    kb.button(text="🔙 رجوع للبحث", callback_data="client_search_start")
    kb.adjust(1)
    return kb.as_markup()


# ═══════════════════════════════════════════════════
#  Formatters
# ═══════════════════════════════════════════════════
def format_condition(op, v1, v2):
    return {
        "lt": f"أقل من {v1}",
        "gt": f"أكبر من {v1}",
        "eq": f"يساوي {v1}",
        "between": f"بين {v1} و {v2}",
    }.get(op, "")


def format_conditions_list(price_conditions, qty_conditions):
    lines = []
    if price_conditions:
        lines.append("💰 <b>شروط السعر:</b>")
        lines.extend(f"  - {format_condition(*cond)}" for cond in price_conditions)
    if qty_conditions:
        lines.append("📦 <b>شروط الكمية:</b>")
        lines.extend(f"  - {format_condition(*cond)}" for cond in qty_conditions)
    return "\n".join(lines) if lines else "لا توجد شروط مضافة بعد."


def format_search_criteria(search_type: str, criteria_text: str) -> str:
    if not criteria_text:
        return ""
    return f"🔍 <b>معايير البحث ({search_type}):</b>\n{criteria_text}\n\n"


def format_results(results: list, search_criteria: str = "") -> str:
    if not results:
        return "⚠️ لا توجد منتجات مطابقة."

    lines = [search_criteria] if search_criteria else []
    lines.append("🔎 <b>نتائج البحث:</b>\n")

    for i, (cat, pro, data) in enumerate(results, start=1):
        lines.append(f"{i}. <b>{pro}</b>")
        lines.append(f"   📂 الفئة: {cat}")
        lines.append(f"   💰 السعر: {data['price']}")
        lines.append(f"   📦 الكمية: {data['quantity']}")
        if i < len(results):
            lines.append("")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════
#  Filters
# ═══════════════════════════════════════════════════
def filter_by_price(val, val2, op):
    results = []
    for cat, products in get_all_products().items():
        for pro, data in products.items():
            if not data.get('is_active', True):
                continue
            price = data['price']
            if not isinstance(price, (int, float)):
                continue
            if (op == "lt" and price < val) or \
               (op == "gt" and price > val) or \
               (op == "eq" and price == val) or \
               (op == "between" and val <= price <= val2):
                results.append((cat, pro, data))
    return results


def filter_by_quantity(val, val2, op):
    results = []
    for cat, products in get_all_products().items():
        for pro, data in products.items():
            if not data.get('is_active', True):
                continue
            qty = data['quantity']
            if not isinstance(qty, (int, float)):
                continue
            if (op == "lt" and qty < val) or \
               (op == "gt" and qty > val) or \
               (op == "eq" and qty == val) or \
               (op == "between" and val <= qty <= val2):
                results.append((cat, pro, data))
    return results


def filter_combined(categories, price_conditions, qty_conditions):
    def _check(value, conditions):
        for op, v1, v2 in conditions:
            if op == "lt" and not value < v1:
                return False
            if op == "gt" and not value > v1:
                return False
            if op == "eq" and not value == v1:
                return False
            if op == "between" and not (v1 <= value <= v2):
                return False
        return True

    results = []
    for cat in categories:
        for pro, data in get_products_by_category(cat).items():
            if not data.get('is_active', True):
                continue
            if _check(data['price'], price_conditions) and _check(data['quantity'], qty_conditions):
                results.append((cat, pro, data))
    return results


# ═══════════════════════════════════════════════════
#  Results Display
# ═══════════════════════════════════════════════════
async def show_filtered_results(message: types.Message, results, state: FSMContext, search_criteria: str = ""):
    await message.answer(
        format_results(results, search_criteria),
        reply_markup=build_results_keyboard(results),
        parse_mode="HTML"
    )
    await send_search_menu_message(message, state)


# ═══════════════════════════════════════════════════
#  Entry Point
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search_start")
async def search_main(callback: types.CallbackQuery, state: FSMContext):
    await show_search_menu(callback, state)


# ═══════════════════════════════════════════════════
#  Search by Name
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search_name")
async def start_name_search(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(SearchStates.waiting_for_name_query)
    await callback.message.edit_text(
        to_rtl("✏️ <b>اكتب جزءًا من اسم المنتج للبحث عنه:</b>"),
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(SearchStates.waiting_for_name_query)
async def process_name_search(message: types.Message, state: FSMContext):
    query = message.text.strip()
    if not query:
        await message.answer("⚠️ اكتب نصًا غير فارغ.")
        return

    all_products = get_all_products()
    all_items = [
        (pro, cat)
        for cat, products in all_products.items()
        for pro, data in products.items()
        if data.get('is_active', True)
    ]

    if not all_items:
        await message.answer("⚠️ لا توجد منتجات متاحة للبحث حاليًا.")
        await state.clear()
        await send_search_menu_message(message, state)
        return

    names = [p[0] for p in all_items]
    results = process.extract(query, names, scorer=fuzz.partial_ratio, limit=5)

    if not results or results[0][1] < 70:
        await message.answer("⚠️ لا توجد نتائج مطابقة.")
        await state.clear()
        await send_search_menu_message(message, state)
        return

    search_criteria = format_search_criteria("بحث بالاسم", f"بحث بالاسم: <b>{query}</b>")
    results_data = [
        (all_items[idx][1], all_items[idx][0], all_products[all_items[idx][1]][all_items[idx][0]])
        for _, _, idx in results
    ]

    await message.answer(
        format_results(results_data, search_criteria),
        reply_markup=build_results_keyboard(results_data),
        parse_mode="HTML"
    )
    await send_search_menu_message(message, state)


# ═══════════════════════════════════════════════════
#  Search by Price
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search_price")
async def start_price_search(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(SearchStates.waiting_for_price_operator)
    kb = InlineKeyboardBuilder()
    for op, label in [("lt", "أقل من"), ("gt", "أكبر من"), ("eq", "يساوي"), ("between", "بين نطاق")]:
        kb.button(text=label, callback_data=f"client_price_op:{op}")
    kb.button(text="🔙 رجوع", callback_data="client_search_start")
    kb.adjust(4, 1)
    await callback.message.edit_text(
        to_rtl("💰 <b>اختر نوع المقارنة على السعر:</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_price_op:"))
async def price_operator_chosen(callback: types.CallbackQuery, state: FSMContext):
    op = callback.data.split(":")[1]
    await state.update_data(price_op=op)
    if op == "between":
        await state.set_state(SearchStates.waiting_for_price_min)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل الحد الأدنى للسعر:</b>"), parse_mode="HTML")
    else:
        await state.set_state(SearchStates.waiting_for_price_value)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل قيمة السعر:</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(SearchStates.waiting_for_price_min)
async def price_min_received(message: types.Message, state: FSMContext):
    try:
        min_val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return
    await state.update_data(price_min=min_val)
    await state.set_state(SearchStates.waiting_for_price_max)
    await message.answer(to_rtl("✏️ <b>أدخل الحد الأقصى للسعر:</b>"), parse_mode="HTML")


@router.message(SearchStates.waiting_for_price_max)
async def price_max_received(message: types.Message, state: FSMContext):
    try:
        max_val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    min_val = (await state.get_data())["price_min"]
    results = filter_by_price(min_val, max_val, "between")
    search_criteria = format_search_criteria("بحث بالسعر", f"السعر بين {min_val} و {max_val}")
    await show_filtered_results(message, results, state, search_criteria)


@router.message(SearchStates.waiting_for_price_value)
async def price_value_received(message: types.Message, state: FSMContext):
    try:
        val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    op = (await state.get_data())["price_op"]
    results = filter_by_price(val, None, op)
    search_criteria = format_search_criteria("بحث بالسعر", f"السعر {format_condition(op, val, None)}")
    await show_filtered_results(message, results, state, search_criteria)


# ═══════════════════════════════════════════════════
#  Search by Quantity
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search_quantity")
async def start_quantity_search(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(SearchStates.waiting_for_quantity_operator)
    kb = InlineKeyboardBuilder()
    for op, label in [("lt", "أقل من"), ("gt", "أكبر من"), ("eq", "يساوي"), ("between", "بين نطاق")]:
        kb.button(text=label, callback_data=f"client_qty_op:{op}")
    kb.button(text="🔙 رجوع", callback_data="client_search_start")
    kb.adjust(4, 1)
    await callback.message.edit_text(
        to_rtl("📦 <b>اختر نوع المقارنة على الكمية:</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_qty_op:"))
async def quantity_operator_chosen(callback: types.CallbackQuery, state: FSMContext):
    op = callback.data.split(":")[1]
    await state.update_data(qty_op=op)
    if op == "between":
        await state.set_state(SearchStates.waiting_for_quantity_min)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل الحد الأدنى للكمية:</b>"), parse_mode="HTML")
    else:
        await state.set_state(SearchStates.waiting_for_quantity_value)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل قيمة الكمية:</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(SearchStates.waiting_for_quantity_min)
async def quantity_min_received(message: types.Message, state: FSMContext):
    try:
        min_val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return
    await state.update_data(qty_min=min_val)
    await state.set_state(SearchStates.waiting_for_quantity_max)
    await message.answer(to_rtl("✏️ <b>أدخل الحد الأقصى للكمية:</b>"), parse_mode="HTML")


@router.message(SearchStates.waiting_for_quantity_max)
async def quantity_max_received(message: types.Message, state: FSMContext):
    try:
        max_val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    min_val = (await state.get_data())["qty_min"]
    results = filter_by_quantity(min_val, max_val, "between")
    search_criteria = format_search_criteria("بحث بالكمية", f"الكمية بين {min_val} و {max_val}")
    await show_filtered_results(message, results, state, search_criteria)


@router.message(SearchStates.waiting_for_quantity_value)
async def quantity_value_received(message: types.Message, state: FSMContext):
    try:
        val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    op = (await state.get_data())["qty_op"]
    results = filter_by_quantity(val, None, op)
    search_criteria = format_search_criteria("بحث بالكمية", f"الكمية {format_condition(op, val, None)}")
    await show_filtered_results(message, results, state, search_criteria)


# ═══════════════════════════════════════════════════
#  Combined Search - Categories
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_search_combined")
async def start_combined_search(callback: types.CallbackQuery, state: FSMContext):
    categories = get_all_categories()
    if not categories:
        await callback.message.edit_text("⚠️ لا توجد فئات في المتجر.")
        return

    kb = InlineKeyboardBuilder()
    for cat in categories:
        kb.button(text=f"📂 {cat}", callback_data=f"client_comb_cat_toggle:{cat}")
    kb.button(text="✅ تم الاختيار", callback_data="client_comb_cats_done")
    kb.button(text="🔙 رجوع", callback_data="client_search_start")
    kb.adjust(1)

    await state.update_data(selected_categories=[])
    await state.set_state(SearchStates.waiting_for_combined_categories)
    await callback.message.edit_text(
        to_rtl("🗂️ <b>اضغط على الفئات لتحديدها (يمكن اختيار أكثر من واحدة). بعد الانتهاء اضغط 'تم الاختيار':</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_comb_cat_toggle:"))
async def toggle_combined_category(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":", 1)[1]
    selected = (await state.get_data()).get("selected_categories", [])
    selected.remove(cat) if cat in selected else selected.append(cat)
    await state.update_data(selected_categories=selected)

    kb = InlineKeyboardBuilder()
    for c in get_all_categories():
        mark = "✅" if c in selected else ""
        kb.button(text=f"{mark} {c}", callback_data=f"client_comb_cat_toggle:{c}")
    kb.button(text="✅ تم الاختيار", callback_data="client_comb_cats_done")
    kb.button(text="🔙 رجوع", callback_data="client_search_start")
    kb.adjust(1)

    await callback.message.edit_reply_markup(reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data == "client_comb_cats_done")
async def combined_categories_done(callback: types.CallbackQuery, state: FSMContext):
    selected = (await state.get_data()).get("selected_categories", [])
    if not selected:
        await callback.answer("⚠️ اختر فئة واحدة على الأقل.", show_alert=True)
        return

    await state.set_state(SearchStates.waiting_for_combined_price_operators)
    await state.update_data(combined_price_conditions=[], combined_quantity_conditions=[])

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ إضافة شرط سعر", callback_data="client_comb_add_price_condition")
    kb.button(text="✅ إنهاء شروط السعر", callback_data="client_comb_price_done")
    kb.button(text="🔙 رجوع", callback_data="client_search_combined")
    kb.adjust(1)

    await callback.message.edit_text(
        to_rtl("💰 <b>الآن أضف شروط السعر (يمكن إضافة عدة شروط ثم اضغط 'تم'):</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Combined Search - Price Conditions
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_comb_add_price_condition")
async def combined_add_price_condition(callback: types.CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    for op, label in [("lt", "أقل من"), ("gt", "أكبر من"), ("eq", "يساوي"), ("between", "بين نطاق")]:
        kb.button(text=label, callback_data=f"client_comb_price_op:{op}")
    kb.button(text="🔙 رجوع", callback_data="client_comb_cats_done")
    kb.adjust(4, 1)
    await callback.message.edit_text(
        to_rtl("❓ <b>اختر نوع المقارنة لشرط السعر:</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_comb_price_op:"))
async def combined_price_op_chosen(callback: types.CallbackQuery, state: FSMContext):
    op = callback.data.split(":")[1]
    await state.update_data(temp_comb_price_op=op)
    if op == "between":
        await state.set_state(SearchStates.waiting_for_combined_price_min)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل الحد الأدنى للسعر:</b>"), parse_mode="HTML")
    else:
        await state.set_state(SearchStates.waiting_for_combined_price_value)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل قيمة السعر:</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(SearchStates.waiting_for_combined_price_min)
async def combined_price_min_received(message: types.Message, state: FSMContext):
    try:
        min_val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return
    await state.update_data(temp_comb_price_min=min_val)
    await state.set_state(SearchStates.waiting_for_combined_price_max)
    await message.answer(to_rtl("✏️ <b>أدخل الحد الأقصى للسعر:</b>"), parse_mode="HTML")


@router.message(SearchStates.waiting_for_combined_price_max)
async def combined_price_max_received(message: types.Message, state: FSMContext):
    try:
        max_val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    data = await state.get_data()
    conditions = data.get("combined_price_conditions", [])
    conditions.append(("between", data["temp_comb_price_min"], max_val))
    await state.update_data(combined_price_conditions=conditions)
    await show_combined_conditions_menu(message, state, "price")


@router.message(SearchStates.waiting_for_combined_price_value)
async def combined_price_value_received(message: types.Message, state: FSMContext):
    try:
        val = float(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    data = await state.get_data()
    conditions = data.get("combined_price_conditions", [])
    conditions.append((data["temp_comb_price_op"], val, None))
    await state.update_data(combined_price_conditions=conditions)
    await show_combined_conditions_menu(message, state, "price")


# ═══════════════════════════════════════════════════
#  Combined Search - Move to Quantity
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_comb_price_done")
async def combined_price_done(callback: types.CallbackQuery, state: FSMContext):
    price_conditions = (await state.get_data()).get("combined_price_conditions", [])

    await state.set_state(SearchStates.waiting_for_combined_quantity_operators)
    await state.update_data(combined_quantity_conditions=[])

    text = to_rtl("📦 <b>الآن أضف شروط الكمية:</b>\n\n" + format_conditions_list(price_conditions, []))

    kb = InlineKeyboardBuilder()
    kb.button(text="➕ إضافة شرط كمية", callback_data="client_comb_add_quantity_condition")
    kb.button(text="✅ إنهاء شروط الكمية", callback_data="client_comb_quantity_done")
    kb.button(text="🔙 رجوع", callback_data="client_comb_cats_done")
    kb.adjust(1)

    await callback.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Combined Search - Quantity Conditions
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_comb_add_quantity_condition")
async def combined_add_quantity_condition(callback: types.CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    for op, label in [("lt", "أقل من"), ("gt", "أكبر من"), ("eq", "يساوي"), ("between", "بين نطاق")]:
        kb.button(text=label, callback_data=f"client_comb_qty_op:{op}")
    kb.button(text="🔙 رجوع", callback_data="client_comb_price_done")
    kb.adjust(4, 1)
    await callback.message.edit_text(
        to_rtl("❓ <b>اختر نوع المقارنة لشرط الكمية:</b>"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("client_comb_qty_op:"))
async def combined_qty_op_chosen(callback: types.CallbackQuery, state: FSMContext):
    op = callback.data.split(":")[1]
    await state.update_data(temp_comb_qty_op=op)
    if op == "between":
        await state.set_state(SearchStates.waiting_for_combined_qty_min)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل الحد الأدنى للكمية:</b>"), parse_mode="HTML")
    else:
        await state.set_state(SearchStates.waiting_for_combined_qty_value)
        await callback.message.edit_text(to_rtl("✏️ <b>أدخل قيمة الكمية:</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(SearchStates.waiting_for_combined_qty_min)
async def combined_qty_min_received(message: types.Message, state: FSMContext):
    try:
        min_val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return
    await state.update_data(temp_comb_qty_min=min_val)
    await state.set_state(SearchStates.waiting_for_combined_qty_max)
    await message.answer(to_rtl("✏️ <b>أدخل الحد الأقصى للكمية:</b>"), parse_mode="HTML")


@router.message(SearchStates.waiting_for_combined_qty_max)
async def combined_qty_max_received(message: types.Message, state: FSMContext):
    try:
        max_val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    data = await state.get_data()
    conditions = data.get("combined_quantity_conditions", [])
    conditions.append(("between", data["temp_comb_qty_min"], max_val))
    await state.update_data(combined_quantity_conditions=conditions)
    await show_combined_conditions_menu(message, state, "quantity")


@router.message(SearchStates.waiting_for_combined_qty_value)
async def combined_qty_value_received(message: types.Message, state: FSMContext):
    try:
        val = int(message.text)
    except ValueError:
        await message.answer("⚠️ أدخل رقمًا صحيحًا.")
        return

    data = await state.get_data()
    conditions = data.get("combined_quantity_conditions", [])
    conditions.append((data["temp_comb_qty_op"], val, None))
    await state.update_data(combined_quantity_conditions=conditions)
    await show_combined_conditions_menu(message, state, "quantity")


# ═══════════════════════════════════════════════════
#  Combined Conditions Menu
# ═══════════════════════════════════════════════════
async def show_combined_conditions_menu(message: types.Message, state: FSMContext, kind: str):
    data = await state.get_data()
    price_conditions = data.get("combined_price_conditions", [])
    qty_conditions = data.get("combined_quantity_conditions", [])

    if kind == "price":
        text = "✅ <b>تم إضافة شرط سعر.</b>\n\n💰 <b>شروط السعر الحالية:</b>\n"
        text += "\n".join(f"  - {format_condition(*c)}" for c in price_conditions) or "لا توجد شروط.\n"

        kb = InlineKeyboardBuilder()
        kb.button(text="➕ إضافة شرط سعر", callback_data="client_comb_add_price_condition")
        kb.button(text="✅ إنهاء شروط السعر", callback_data="client_comb_price_done")
        kb.button(text="🔙 رجوع", callback_data="client_search_combined")
        kb.adjust(1)
        await state.set_state(SearchStates.waiting_for_combined_price_operators)
    else:
        text = format_conditions_list(price_conditions, [])
        text += "\n\n\n✅ <b>تم إضافة شرط كمية.</b>\n\n📦 <b>شروط الكمية الحالية:</b>\n"
        text += "\n".join(f"  - {format_condition(*c)}" for c in qty_conditions) or "لا توجد شروط.\n"

        kb = InlineKeyboardBuilder()
        kb.button(text="➕ إضافة شرط كمية", callback_data="client_comb_add_quantity_condition")
        kb.button(text="✅ إنهاء شروط الكمية", callback_data="client_comb_quantity_done")
        kb.button(text="🔙 رجوع", callback_data="client_comb_price_done")
        kb.adjust(1)
        await state.set_state(SearchStates.waiting_for_combined_quantity_operators)

    await message.answer(text, reply_markup=kb.as_markup(), parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Combined Search - Execute
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_comb_quantity_done")
async def combined_quantity_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected_cats = data.get("selected_categories", [])
    price_conditions = data.get("combined_price_conditions", [])
    qty_conditions = data.get("combined_quantity_conditions", [])

    results = filter_combined(selected_cats, price_conditions, qty_conditions)

    criteria_parts = []
    if selected_cats:
        criteria_parts.append(f"📂 <b>الفئات:</b> {', '.join(selected_cats)}")
    if price_conditions:
        criteria_parts.append(
            "💰 <b>شروط السعر:</b>\n" + "\n".join(f"  - {format_condition(*c)}" for c in price_conditions)
        )
    if qty_conditions:
        criteria_parts.append(
            "📦 <b>شروط الكمية:</b>\n" + "\n".join(f"  - {format_condition(*c)}" for c in qty_conditions)
        )

    search_criteria = format_search_criteria("بحث مدمج", "\n".join(criteria_parts))

    if not results:
        await callback.message.edit_text(
            search_criteria + "\n⚠️ لا توجد منتجات مطابقة لشروطك.",
            parse_mode="HTML"
        )
        await state.clear()
        await send_search_menu_message(callback.message, state)
        return

    await callback.message.edit_text(
        format_results(results, search_criteria),
        reply_markup=build_results_keyboard(results),
        parse_mode="HTML"
    )
    await state.clear()
    await send_search_menu_message(callback.message, state)
    await callback.answer()


