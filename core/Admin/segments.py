# Admin/segments.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from math import ceil

from database import (
    create_segment,
    get_all_segments,
    get_segment,
    delete_segment,
    get_segment_clients,
    add_client_to_segment,
    search_clients_in_segment,
    get_user,
    update_segment_name,
)

from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.constants import HOURS

router = Router()

PER_PAGE = 5
BACK_CB = "MainList:إدارة الفريق و العملاء 👥"


class SegmentStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_criteria_selection = State()
    waiting_for_gender = State()
    waiting_for_avg_price_min = State()
    waiting_for_avg_price_max = State()
    waiting_for_purchase_rate_min = State()
    waiting_for_purchase_rate_max = State()
    waiting_for_purchase_hours = State()
    waiting_for_add_user_id = State()
    waiting_for_search_query = State()
    waiting_for_rename = State()


AVAILABLE_CRITERIA = [
    {"id": "gender", "name": "الجنس (رجل/امرأة)"},
    {"id": "avg_price", "name": "متوسط سعر الشراء"},
    {"id": "purchase_rate", "name": "معدل الشراء (آخر شهرين)"},
    {"id": "purchase_hours", "name": "ساعة الشراء"},
]

CRITERIA_ORDER = ['gender', 'avg_price', 'purchase_rate', 'purchase_hours']


# ═══════════════════════════════════════════════════
#  SEGMENTS LIST
# ═══════════════════════════════════════════════════
async def show_segments_list(event, page: int = 0):
    segments = get_all_segments()
    total_pages = ceil(len(segments) / PER_PAGE) if segments else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = segments[start:start + PER_PAGE]

    if not segments:
        text = (
            "🎯 <b>شرائح العملاء</b>\n\n"
            "من هنا تقدر تصنّف عملاءك في شرائح مخصصة (بنات، ولاد، VIP...) "
            "لاستهدافهم بالعروض.\n\n"
            "📭 <i>لا توجد شرائح محفوظة.</i>\n"
            "يمكنك إنشاء شريحة جديدة."
        )
    else:
        text = (
            "🎯 <b>شرائح العملاء</b>\n\n"
            "من هنا تقدر تصنّف عملاءك في شرائح مخصصة (بنات، ولاد، VIP...) "
            "لاستهدافهم بالعروض.\n\n"
            f"📊 <b>عدد الشرائح:</b> {len(segments)}"
        )

    item_buttons = [
        (f"{s['name']} ({s.get('client_count', 0)} عميل)", f"segment_view:{s['id']}")
        for s in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"segments_page:{page - 1}" if page > 0 else None,
        next_cb=f"segments_page:{page + 1}" if page < total_pages - 1 else None,
        extra_rows=[[("➕ إنشاء شريحة جديدة", "segment_create")]],
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)]
    ])

    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "تصنيف العملاء 🎯:A")
async def segments_handler(callback: types.CallbackQuery):
    await show_segments_list(callback, page=0)


@router.callback_query(F.data.startswith("segments_page:"))
async def segments_page_handler(callback: types.CallbackQuery):
    await show_segments_list(callback, page=int(callback.data.split(":")[1]))


# ═══════════════════════════════════════════════════
#  CREATE SEGMENT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "segment_create")
async def segment_create_start(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(SegmentStates.waiting_for_name)
    await callback.message.edit_text(to_rtl("✍️ <b>أدخل اسم الشريحة الجديدة:</b>"), parse_mode="HTML")
    await callback.answer()


@router.message(SegmentStates.waiting_for_name)
async def segment_name_entered(message: types.Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return
    if any(seg['name'] == name for seg in get_all_segments()):
        await message.answer(to_rtl("⚠️ يوجد شريحة بنفس الاسم، اختر اسمًا آخر."), parse_mode="HTML")
        return

    await state.update_data(segment_name=name)
    await state.set_state(SegmentStates.waiting_for_criteria_selection)
    await show_criteria_selection(message, state)


def _build_criteria_keyboard(selected: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for crit in AVAILABLE_CRITERIA:
        prefix = "✅ " if crit['id'] in selected else ""
        kb.button(text=f"{prefix}{crit['name']}", callback_data=f"seg_toggle_criteria:{crit['id']}")
    kb.button(text="✅ تم الاختيار", callback_data="seg_criteria_done")
    kb.button(text="❌ إلغاء", callback_data="seg_cancel")
    kb.adjust(1)
    return kb.as_markup()


async def show_criteria_selection(event, state: FSMContext):
    data = await state.get_data()
    selected = data.get('selected_criteria', [])

    text = (
        "🎯 <b>اختر معايير الشريحة:</b>\n"
        "اضغط على المعيار لتفعيله أو إلغاء تفعيله، ثم اضغط 'تم الاختيار'."
    )

    markup = _build_criteria_keyboard(selected)

    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(SegmentStates.waiting_for_criteria_selection, F.data.startswith("seg_toggle_criteria:"))
async def seg_toggle_criteria(callback: types.CallbackQuery, state: FSMContext):
    crit_id = callback.data.split(":")[1]
    data = await state.get_data()
    selected = data.get('selected_criteria', [])
    selected.remove(crit_id) if crit_id in selected else selected.append(crit_id)
    await state.update_data(selected_criteria=selected)
    await show_criteria_selection(callback, state)
    await callback.answer()


@router.callback_query(SegmentStates.waiting_for_criteria_selection, F.data == "seg_criteria_done")
async def seg_criteria_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get('selected_criteria', []):
        await callback.answer(to_rtl("⚠️ اختر معيارًا واحدًا على الأقل."), show_alert=True)
        return
    await process_next_criterion(callback, state)


async def process_next_criterion(event, state: FSMContext):
    message = event.message if isinstance(event, types.CallbackQuery) else event

    data = await state.get_data()
    selected = data.get('selected_criteria', [])
    processed = data.get('processed_criteria', [])

    for crit in CRITERIA_ORDER:
        if crit not in selected or crit in processed:
            continue

        if crit == 'gender':
            await state.set_state(SegmentStates.waiting_for_gender)
            kb = InlineKeyboardBuilder()
            kb.button(text="رجل", callback_data="seg_gender_male")
            kb.button(text="امرأة", callback_data="seg_gender_female")
            kb.adjust(2)
            await message.answer(to_rtl("اختر الجنس المستهدف:"), reply_markup=kb.as_markup(), parse_mode="HTML")
            return

        if crit == 'avg_price':
            await state.set_state(SegmentStates.waiting_for_avg_price_min)
            await message.answer(to_rtl("أدخل الحد الأدنى لمتوسط سعر الشراء (أرسل 0 للتجاهل):"), parse_mode="HTML")
            return

        if crit == 'purchase_rate':
            await state.set_state(SegmentStates.waiting_for_purchase_rate_min)
            await message.answer(to_rtl("أدخل الحد الأدنى لعدد المشتريات في آخر شهرين (أرسل 0 للتجاهل):"), parse_mode="HTML")
            return

        if crit == 'purchase_hours':
            await state.set_state(SegmentStates.waiting_for_purchase_hours)
            kb = _build_hours_keyboard(data.get('selected_hours', []))
            await message.answer(to_rtl("اختر ساعات الشراء المستهدفة:"), reply_markup=kb, parse_mode="HTML")
            return

    await create_segment_from_state(message, state)


def _build_hours_keyboard(selected_hours: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for h in HOURS:
        prefix = "✅ " if h in selected_hours else ""
        kb.button(text=f"{prefix}{h}", callback_data=f"seg_toggle_hour:{h}")
    kb.button(text="✅ تم", callback_data="seg_hours_done")
    kb.adjust(2)
    return kb.as_markup()


async def create_segment_from_state(message: types.Message, state: FSMContext):
    data = await state.get_data()
    name = data['segment_name']

    criteria = {}
    if 'criteria_gender' in data:
        criteria['gender'] = data['criteria_gender']
    if 'avg_price_min' in data:
        criteria['avg_price_min'] = data['avg_price_min']
    if 'avg_price_max' in data:
        criteria['avg_price_max'] = data['avg_price_max']
    if 'purchase_rate_min' in data:
        criteria['purchase_rate_min'] = data['purchase_rate_min']
    if 'purchase_rate_max' in data:
        criteria['purchase_rate_max'] = data['purchase_rate_max']
    if 'criteria_hours' in data:
        criteria['purchase_hours'] = data['criteria_hours']

    segment_id = create_segment(name, criteria)
    await state.clear()

    if segment_id:
        await message.answer(to_rtl(f"✅ تم إنشاء الشريحة <b>{name}</b> بنجاح."), parse_mode="HTML")
    else:
        await message.answer(to_rtl("⚠️ فشل إنشاء الشريحة، ربما الاسم موجود."), parse_mode="HTML")
    await show_segments_list(message, page=0)


# ═══════════════════════════════════════════════════
#  CRITERIA INPUT HANDLERS
# ═══════════════════════════════════════════════════
@router.callback_query(SegmentStates.waiting_for_gender, F.data.startswith("seg_gender_"))
async def seg_gender(callback: types.CallbackQuery, state: FSMContext):
    gender_code = callback.data.split("_")[1]
    gender = "رجل" if gender_code == "male" else "امرأة"
    await state.update_data(criteria_gender=gender)

    data = await state.get_data()
    processed = data.get('processed_criteria', [])
    processed.append('gender')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(callback, state)
    await callback.answer()


@router.message(SegmentStates.waiting_for_avg_price_min)
async def seg_avg_min(message: types.Message, state: FSMContext):
    try:
        min_price = float(message.text.strip())
        if min_price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا أو عشريًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(avg_price_min=min_price)
    await state.set_state(SegmentStates.waiting_for_avg_price_max)
    await message.answer(to_rtl("الآن أدخل الحد الأقصى لمتوسط السعر (أرسل 0 للتجاهل):"), parse_mode="HTML")


@router.message(SegmentStates.waiting_for_avg_price_max)
async def seg_avg_max(message: types.Message, state: FSMContext):
    try:
        max_price = float(message.text.strip())
        if max_price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا أو عشريًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(avg_price_max=max_price)

    data = await state.get_data()
    processed = data.get('processed_criteria', [])
    processed.append('avg_price')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(message, state)


@router.message(SegmentStates.waiting_for_purchase_rate_min)
async def seg_rate_min(message: types.Message, state: FSMContext):
    try:
        min_count = int(message.text.strip())
        if min_count < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل عددًا صحيحًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(purchase_rate_min=min_count)
    await state.set_state(SegmentStates.waiting_for_purchase_rate_max)
    await message.answer(to_rtl("الآن أدخل الحد الأقصى لعدد المشتريات (أرسل 0 للتجاهل):"), parse_mode="HTML")


@router.message(SegmentStates.waiting_for_purchase_rate_max)
async def seg_rate_max(message: types.Message, state: FSMContext):
    try:
        max_count = int(message.text.strip())
        if max_count < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل عددًا صحيحًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(purchase_rate_max=max_count)

    data = await state.get_data()
    processed = data.get('processed_criteria', [])
    processed.append('purchase_rate')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(message, state)


@router.callback_query(SegmentStates.waiting_for_purchase_hours, F.data.startswith("seg_toggle_hour:"))
async def seg_toggle_hour(callback: types.CallbackQuery, state: FSMContext):
    hour = callback.data.split(":")[1]
    data = await state.get_data()
    selected_hours = data.get('selected_hours', [])
    selected_hours.remove(hour) if hour in selected_hours else selected_hours.append(hour)
    await state.update_data(selected_hours=selected_hours)
    await callback.message.edit_reply_markup(reply_markup=_build_hours_keyboard(selected_hours))
    await callback.answer()


@router.callback_query(SegmentStates.waiting_for_purchase_hours, F.data == "seg_hours_done")
async def seg_hours_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected_hours = data.get('selected_hours', [])
    if not selected_hours:
        await callback.answer(to_rtl("⚠️ اختر ساعة واحدة على الأقل."), show_alert=True)
        return
    await state.update_data(criteria_hours=selected_hours)

    processed = data.get('processed_criteria', [])
    processed.append('purchase_hours')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(callback, state)
    await callback.answer()


@router.callback_query(F.data == "seg_cancel")
async def seg_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_segments_list(callback, page=0)
    await callback.answer(to_rtl("تم الإلغاء"), show_alert=False)


# ═══════════════════════════════════════════════════
#  SEGMENT VIEW & MANAGEMENT
# ═══════════════════════════════════════════════════
def _build_segment_view_kb(seg_id: int, with_rename: bool = True) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="👥 عرض العملاء", callback_data=f"segment_manage_clients:{seg_id}")
    kb.button(text="➕ إضافة عميل", callback_data=f"segment_add_client:{seg_id}")
    if with_rename:
        kb.button(text="✏️ تعديل اسم الشريحة", callback_data=f"segment_rename:{seg_id}")
    kb.button(text="🗑️ حذف الشريحة", callback_data=f"segment_delete:{seg_id}")
    kb.button(text="🔙 رجوع", callback_data=BACK_CB)
    kb.adjust(2, 1, 1, 1)
    return kb.as_markup()


def _build_segment_view_text(seg: dict, count: int) -> str:
    return to_rtl(
        f"<b>🎯 الشريحة: {seg['name']}</b>\n"
        f"👥 <b>عدد العملاء المطابقين:</b> {count}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>عرض العملاء</b>\n"
        f"شوف كل عملاء الشريحة وافتح ملف أي عميل منهم.\n\n"
        f"➕ <b>إضافة عميل</b>\n"
        f"أضف عميل للشريحة يدوياً بالـ ID أو بالبحث.\n\n"
        f"✏️ <b>تعديل اسم الشريحة</b>\n"
        f"غيّر اسم الشريحة لاسم أوضح.\n\n"
        f"🗑️ <b>حذف الشريحة</b>\n"
        f"احذف الشريحة نهائياً — لا يمكن التراجع.\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )


@router.callback_query(F.data.startswith("segment_view:"))
async def segment_view(callback: types.CallbackQuery):
    seg_id = int(callback.data.split(":")[1])
    seg = get_segment(seg_id)
    if not seg:
        await callback.answer(to_rtl("الشريحة غير موجودة."), show_alert=True)
        return

    count = len(get_segment_clients(seg_id))
    text = _build_segment_view_text(seg, count)
    await callback.message.edit_text(text, reply_markup=_build_segment_view_kb(seg_id), parse_mode="HTML")
    await callback.answer()


async def segment_view_by_message(message: types.Message, seg_id: int):
    seg = get_segment(seg_id)
    if not seg:
        await message.answer(to_rtl("الشريحة غير موجودة."), parse_mode="HTML")
        return
    count = len(get_segment_clients(seg_id))
    text = _build_segment_view_text(seg, count)
    await message.answer(text, reply_markup=_build_segment_view_kb(seg_id), parse_mode="HTML")


@router.callback_query(F.data.startswith("segment_manage_clients:"))
async def segment_manage_clients(callback: types.CallbackQuery):
    await show_segment_clients(callback, int(callback.data.split(":")[1]), page=0)


async def show_segment_clients(event, seg_id: int, page: int = 0):
    seg = get_segment(seg_id)
    if not seg:
        msg = to_rtl("الشريحة غير موجودة.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg, parse_mode="HTML")
        return

    clients = get_segment_clients(seg_id)
    total_pages = ceil(len(clients) / PER_PAGE) if clients else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE
    items = clients[start:start + PER_PAGE]

    if not clients:
        text = (
            f"👥 <b>عملاء شريحة: {seg['name']}</b>\n\n"
            "📭 <i>لا يوجد عملاء في هذه الشريحة حالياً.</i>\n\n"
            "اضغط <b>🔍 بحث</b> لإضافة عملاء موجودين أصلاً."
        )
    else:
        text = (
            f"👥 <b>عملاء شريحة: {seg['name']}</b>\n\n"
            f"📊 <b>إجمالي العملاء:</b> {len(clients)}"
        )

    item_buttons = [
        (f"{c.get('name') or 'غير معروف'} (ID: {c['user_id']})",
         f"segment_client_info:{seg_id}:{c['user_id']}")
        for c in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"segment_clients_page:{seg_id}:{page - 1}" if page > 0 else None,
        next_cb=f"segment_clients_page:{seg_id}:{page + 1}" if page < total_pages - 1 else None,
        search_cb=f"segment_search:{seg_id}",
        back_cb=f"segment_view:{seg_id}",
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 بحث", callback_data=f"segment_search:{seg_id}")],
        [InlineKeyboardButton(text="🔙 رجوع للشريحة", callback_data=f"segment_view:{seg_id}")],
    ])

    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("segment_clients_page:"))
async def segment_clients_page(callback: types.CallbackQuery):
    _, seg_id_str, page_str = callback.data.split(":")
    await show_segment_clients(callback, int(seg_id_str), page=int(page_str))


@router.callback_query(F.data.startswith("segment_client_info:"))
async def segment_client_info(callback: types.CallbackQuery):
    _, seg_id_str, user_id_str = callback.data.split(":")
    seg_id = int(seg_id_str)
    user_id = int(user_id_str)

    seg = get_segment(seg_id)
    user = get_user(user_id)
    if not seg or not user:
        await callback.answer(to_rtl("بيانات غير موجودة."), show_alert=True)
        return

    text = (
        f"<b>👤 العميل داخل شريحة {seg['name']}</b>\n\n"
        f"الاسم: {user.get('name', 'غير معروف')}\n"
        f"الهاتف: {user.get('phone', 'غير محدد')}\n"
        f"الموقع: {user.get('location', 'غير محدد')}\n"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="🚫 إزالة من الشريحة", callback_data=f"segment_remove_client:{seg_id}:{user_id}")
    kb.button(text="🔙 رجوب للقائمة", callback_data=f"segment_manage_clients:{seg_id}")
    kb.adjust(1)

    await callback.message.edit_text(to_rtl(text), reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("segment_remove_client:"))
async def segment_remove_client(callback: types.CallbackQuery):
    _, seg_id_str, user_id_str = callback.data.split(":")
    seg_id = int(seg_id_str)
    add_client_to_segment(seg_id, int(user_id_str), mode='excluded')
    await callback.answer(to_rtl("تمت الإزالة من الشريحة ✅"), show_alert=True)
    await show_segment_clients(callback, seg_id, page=0)


# ═══════════════════════════════════════════════════
#  ADD CLIENT TO SEGMENT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("segment_add_client:"))
async def segment_add_client(callback: types.CallbackQuery, state: FSMContext):
    seg_id = int(callback.data.split(":")[1])
    await state.update_data(segment_id=seg_id)
    await state.set_state(SegmentStates.waiting_for_add_user_id)
    await callback.message.edit_text(
        to_rtl("✍️ أرسل معرف المستخدم (user_id) أو استخدم زر البحث أدناه."),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔍 بحث", callback_data=f"segment_search:{seg_id}")],
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"segment_view:{seg_id}")]
        ]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(SegmentStates.waiting_for_add_user_id)
async def process_add_user_id(message: types.Message, state: FSMContext):
    try:
        user_id = int(message.text.strip())
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا."), parse_mode="HTML")
        return

    data = await state.get_data()
    seg_id = data.get('segment_id')
    await state.clear()

    user = get_user(user_id)
    if not user or user.get('role') != 'client':
        await message.answer(to_rtl("⚠️ لا يوجد عميل بهذا المعرف."), parse_mode="HTML")
        return

    add_client_to_segment(seg_id, user_id, mode='included')
    await message.answer(to_rtl(f"✅ تمت إضافة {user.get('name', 'العميل')} إلى الشريحة."), parse_mode="HTML")
    await segment_view_by_message(message, seg_id)


# ═══════════════════════════════════════════════════
#  SEARCH IN SEGMENT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("segment_search:"))
async def segment_search(callback: types.CallbackQuery, state: FSMContext):
    seg_id = int(callback.data.split(":")[1])
    await state.update_data(segment_id=seg_id)
    await state.set_state(SegmentStates.waiting_for_search_query)
    await callback.message.edit_text(
        to_rtl("🔍 أرسل اسم العميل أو رقم الهاتف أو معرف المستخدم للبحث داخل الشريحة:"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"segment_view:{seg_id}")]
        ]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(SegmentStates.waiting_for_search_query)
async def process_segment_search(message: types.Message, state: FSMContext):
    query = message.text.strip()
    if not query:
        await message.answer(to_rtl("⚠️ أرسل نصًا للبحث."), parse_mode="HTML")
        return

    data = await state.get_data()
    seg_id = data.get('segment_id')
    await state.clear()

    results = search_clients_in_segment(seg_id, query)
    if not results:
        await message.answer(to_rtl("⚠️ لا توجد نتائج."), parse_mode="HTML")
        return

    kb = InlineKeyboardBuilder()
    for client in results[:20]:
        name = client.get('name') or 'غير معروف'
        kb.button(
            text=f"{name} (ID: {client['user_id']})",
            callback_data=f"segment_client_info:{seg_id}:{client['user_id']}"
        )
    kb.adjust(1)
    kb.row(InlineKeyboardButton(text="🔙 رجوب للشريحة", callback_data=f"segment_view:{seg_id}"))

    await message.answer(to_rtl("🔍 <b>نتائج البحث:</b>"), reply_markup=kb.as_markup(), parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  RENAME & DELETE SEGMENT
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("segment_delete:"))
async def segment_delete(callback: types.CallbackQuery):
    seg_id = int(callback.data.split(":")[1])
    delete_segment(seg_id)
    await callback.answer(to_rtl("تم حذف الشريحة ✅"), show_alert=True)
    await show_segments_list(callback, page=0)


@router.callback_query(F.data.startswith("segment_rename:"))
async def segment_rename(callback: types.CallbackQuery, state: FSMContext):
    seg_id = int(callback.data.split(":")[1])
    await state.update_data(segment_id=seg_id)
    await state.set_state(SegmentStates.waiting_for_rename)
    await callback.message.edit_text(
        to_rtl("✍️ أرسل الاسم الجديد للشريحة:"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"segment_view:{seg_id}")]
        ]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(SegmentStates.waiting_for_rename)
async def segment_rename_entered(message: types.Message, state: FSMContext):
    new_name = message.text.strip()
    if not new_name:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return

    data = await state.get_data()
    seg_id = data.get('segment_id')
    await state.clear()

    if update_segment_name(seg_id, new_name):
        await message.answer(to_rtl(f"✅ تم تغيير اسم الشريحة إلى <b>{new_name}</b> بنجاح."), parse_mode="HTML")
    else:
        await message.answer(to_rtl("⚠️ يوجد شريحة بنفس الاسم، لم يتم التغيير."), parse_mode="HTML")
    await segment_view_by_message(message, seg_id)
