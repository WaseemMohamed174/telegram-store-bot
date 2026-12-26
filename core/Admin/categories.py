# Admin/categories.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from math import ceil

from database import (
    get_all_categories,
    get_products_by_category,
    rename_category,
    delete_category,
    get_product_by_id,
)
from Admin.products import AddProductStates, display_product as display_admin_product
from shared.moderation import guard_text, REJECTION_MSG
from keyboards import build_list_keyboard
from shared.permissions import require_perm
from shared.rtl import to_rtl

router = Router()

BACK_CB = "MainList:المنتجات 🛍️"
CATEGORIES_LIST_CB = "عرض الفئات 🛍️:A"
PER_PAGE = 10

INVALID_CHARS = (':', ' ', '\n', '\t', '/', '\\', '_')


class EditCategoryStates(StatesGroup):
    waiting_for_new_name = State()


# ═══════════════════════════════════════════════════
#  Categories List
# ═══════════════════════════════════════════════════
def _build_categories_markup(cats):
    item_buttons = [
        (f"{idx}. {cat}", f"show_category:{cat}")
        for idx, cat in enumerate(cats, start=1)
    ]
    return build_list_keyboard(
        items=item_buttons,
        columns=2,
        extra_rows=[[("➕ إضافة فئة", "add_category")]],
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 الرجوع", callback_data=BACK_CB)]
    ])


async def show_categories_from_message(message: types.Message):
    cats = get_all_categories()
    text = to_rtl(f"<b>📂 فئات المنتجات المتوفرة في المتجر</b>\nلديك <i>{len(cats)}</i> فئة")
    await message.answer(text, reply_markup=_build_categories_markup(cats), parse_mode="HTML")


@router.callback_query(F.data == "عرض الفئات 🛍️:A")
@require_perm("products")
async def show_categories(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    cats = get_all_categories()
    text = to_rtl(f"<b>📂 فئات المنتجات المتوفرة في المتجر</b>\nلديك <i>{len(cats)}</i> فئة")
    await callback.message.edit_text(text, reply_markup=_build_categories_markup(cats), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Category Products
# ═══════════════════════════════════════════════════
async def build_category_list_message(cat: str, page: int = 0) -> tuple:
    products = get_products_by_category(cat)
    length = len(products)
    total_pages = ceil(length / PER_PAGE) if length > 0 else 1
    page = max(0, min(page, total_pages - 1))

    start = page * PER_PAGE
    items = list(products.items())[start:start + PER_PAGE]

    msg = to_rtl(f"<b>📋 قائمة منتجات فئة:</b> <i>{cat}</i>")

    item_buttons = []
    for idx, (pro, data) in enumerate(items, start=start + 1):
        circle = "🔴 " if not data.get('is_active', True) else ""
        pid = data.get('id')
        cb = f"show_product_id:{pid}" if pid else f"show_product:{cat}:{pro}"
        item_buttons.append((f"{circle}{idx}. {pro}", cb))

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=2,
        prev_cb=f"cat_page:{cat}:{page - 1}" if page > 0 else None,
        next_cb=f"cat_page:{cat}:{page + 1}" if page < total_pages - 1 else None,
        extra_rows=[[
            ("تعديل الفئة", f"edit_category:{cat}"),
            ("➕ إضافة منتج", f"add_product:{cat}"),
        ]],
        back_cb=CATEGORIES_LIST_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 الرجوع", callback_data=CATEGORIES_LIST_CB)]
    ])

    return msg, markup


@router.callback_query(F.data.startswith("show_category:"))
async def show_category(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    cat = callback.data.split(":", 1)[1]
    msg, markup = await build_category_list_message(cat, page=0)
    await callback.message.edit_text(msg, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("show_category_delete_message:"))
async def show_category_delete(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    cat = callback.data.split(":", 1)[1]
    msg, markup = await build_category_list_message(cat, page=0)

    if callback.message.photo or callback.message.video:
        await callback.message.delete()
        await callback.message.answer(msg, reply_markup=markup, parse_mode="HTML")
    else:
        await callback.message.edit_text(msg, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("cat_page:"))
async def navigate_category_page(callback: types.CallbackQuery, state: FSMContext):
    _, cat, page_str = callback.data.split(":")
    msg, markup = await build_category_list_message(cat, page=int(page_str))
    await callback.message.edit_text(msg, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


async def show_admin_category_from_message(message: types.Message, cat: str):
    msg, markup = await build_category_list_message(cat, page=0)
    await message.answer(msg, reply_markup=markup, parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Edit Category
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("edit_category:"))
async def edit_category(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":", 1)[1]
    text = to_rtl(
        f"✏️ <b>تعديل الفئة:</b> <i>{cat}</i>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "📝 <b>تعديل الاسم</b>\n"
        "غيّر اسم الفئة — المنتجات المرتبطة بها هتتحدث تلقائياً.\n\n"
        "🗑️ <b>حذف الفئة نهائي</b>\n"
        "احذف الفئة مع كل المنتجات اللي جواها — لا يمكن التراجع.\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="تعديل الاسم", callback_data=f"rename_category:{cat}"),
            InlineKeyboardButton(text="حذف الفئة نهائي", callback_data=f"delete_category:{cat}")
        ],
        [InlineKeyboardButton(text="🔙 الرجوع", callback_data=f"show_category:{cat}")]
    ])
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("rename_category:"))
async def rename_category_callback(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":", 1)[1]
    await state.set_state(EditCategoryStates.waiting_for_new_name)
    await state.update_data(old_category_name=cat)
    await callback.message.edit_text(to_rtl("✏️ <b>ادخل الاسم الجديد للفئة</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(EditCategoryStates.waiting_for_new_name)
async def process_new_category_name(message: types.Message, state: FSMContext):
    data = await state.get_data()
    old_name = data["old_category_name"]
    new_name = message.text.strip()

    if not new_name:
        await state.clear()
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا. أرسل اسمًا صحيحًا."), parse_mode="HTML")
        await show_categories_from_message(message)
        return

    if not await guard_text(message.bot, message.from_user.id, new_name, "تعديل فئة"):
        await message.answer(to_rtl(REJECTION_MSG), parse_mode="HTML")
        return

    if any(char in new_name for char in INVALID_CHARS):
        await state.clear()
        await message.answer(
            to_rtl("⚠️ اسم الفئة لا يمكن أن يحتوي على مسافات أو رموز خاصة مثل (: / \\). أرسل اسمًا بدون هذه الرموز."),
            parse_mode="HTML",
        )
        await show_categories_from_message(message)
        return

    if new_name in get_all_categories():
        await state.clear()
        await message.answer(to_rtl("⚠️ هذه الفئة موجودة بالفعل. اختر اسمًا آخر."), parse_mode="HTML")
        await show_categories_from_message(message)
        return

    if not rename_category(old_name, new_name):
        await state.clear()
        await message.answer(to_rtl("⚠️ تعذر تعديل الاسم، حاول مرة أخرى."), parse_mode="HTML")
        await show_categories_from_message(message)
        return

    await state.clear()
    await message.answer(
        to_rtl(f"✅ تم تعديل اسم الفئة من <i>{old_name}</i> إلى <i>{new_name}</i>"),
        parse_mode="HTML",
    )
    msg, markup = await build_category_list_message(new_name, page=0)
    await message.answer(msg, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("delete_category:"))
async def delete_category_callback(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":", 1)[1]
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ نعم، احذف", callback_data=f"confirm_delete_category:{cat}"),
            InlineKeyboardButton(text="❌ إلغاء", callback_data=f"show_category:{cat}")
        ]
    ])
    await callback.message.edit_text(
        to_rtl(f"⚠️ هل أنت متأكد من حذف فئة <b>{cat}</b> نهائيًا؟\nسيتم حذف جميع المنتجات المرتبطة بها."),
        reply_markup=markup,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_category:"))
async def confirm_delete_category(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":", 1)[1]
    if cat in get_all_categories():
        delete_category(cat)
        await show_categories(callback, state)
    else:
        await callback.message.edit_text(to_rtl("⚠️ الفئة غير موجودة."), parse_mode="HTML")
        await callback.answer()


# ═══════════════════════════════════════════════════
#  Add Category
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "add_category")
async def add_category_callback(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AddProductStates.waiting_for_category_name)
    await callback.message.edit_text(to_rtl("✏️ <b>ادخل اسم الفئة الجديدة للمتجر</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(AddProductStates.waiting_for_category_name)
async def process_category(message: types.Message, state: FSMContext):
    category = message.text.strip()

    if not category:
        await state.clear()
        await message.answer(to_rtl("⚠️ اسم الفئة لا يمكن أن يكون فارغًا. رجاءً أدخل اسمًا صحيحًا."), parse_mode="HTML")
        await show_categories_from_message(message)
        return

    if not await guard_text(message.bot, message.from_user.id, category, "إضافة فئة"):
        await message.answer(to_rtl(REJECTION_MSG), parse_mode="HTML")
        return

    if any(char in category for char in INVALID_CHARS):
        await state.clear()
        await message.answer(
            to_rtl("⚠️ اسم الفئة لا يمكن أن يحتوي على مسافات أو رموز خاصة مثل (: / \\). أرسل اسمًا بدون هذه الرموز."),
            parse_mode="HTML",
        )
        await show_categories_from_message(message)
        return

    if category in get_all_categories():
        await state.clear()
        await message.answer(to_rtl("⚠️ هذه الفئة موجودة بالفعل. اختر اسمًا آخر."), parse_mode="HTML")
        await show_categories_from_message(message)
        return

    await state.update_data(category=category)
    await message.answer(
        to_rtl(
            f"✅ <b>تم اختيار اسم الفئة:</b> <i>{category}</i>\n\n"
            "📦 <b>إضافة منتج جديد</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "البيانات المطلوبة لإكمال إضافة المنتج:\n\n"
            "1️⃣ <b>الاسم</b> — اسم المنتج\n"
            "2️⃣ <b>السعر</b> — سعر المنتج بالجنيه (رقم)\n"
            "3️⃣ <b>الكمية</b> — العدد المتاح بالمخزن (رقم صحيح)\n"
            "4️⃣ <b>الوصف</b> — وصف مختصر للمنتج\n"
            "5️⃣ <b>الصور</b> — أرسل صورة أو عدة صور\n"
            "6️⃣ <b>الفيديو</b> — أرسل فيديو قصير (اختياري)\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>سيتم فحص جميع الصور والفيديوهات وفقًا لسياسة البوت.\n"
            "الوسائط المخالفة لن يتم اعتمادها.</i>"
        ),
        parse_mode="HTML",
    )
    await message.answer(to_rtl("✏️ <b>ادخل اسم المنتج</b>"), parse_mode="HTML")
    await state.set_state(AddProductStates.waiting_for_product_name)


# ═══════════════════════════════════════════════════
#  Show Product by ID
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("show_product_id:"))
async def show_product_by_id(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    pid = int(callback.data.split(":", 1)[1])
    info = get_product_by_id(pid)
    if not info:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود."), show_alert=True)
        return
    cat, pro, _ = info
    await display_admin_product(callback, cat, pro)
