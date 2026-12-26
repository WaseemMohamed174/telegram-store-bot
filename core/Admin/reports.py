# Admin/reports.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime, timedelta
import os

from Admin.products import display_product as display_admin_product

from database import (
    get_sales_report_data,
    get_products_report_data,
    get_setting,
    get_low_stock_products,
    set_setting,
    get_peak_hours_data,
    get_employee_performance_stats,
    is_employee,
    get_all_products_reviews_stats,
)
from Admin.reports_utils.chart_generator import (
    generate_sales_line_chart,
    generate_products_bar_chart,
    generate_low_stock_bar_chart,
    generate_peak_hours_bar_chart,
    generate_employee_bar_chart,
    generate_reviews_wishlist_chart,
)
from shared.excel_generator import (
    generate_sales_excel,
    generate_products_excel,
    generate_low_stock_excel,
    generate_peak_hours_excel,
    generate_employee_excel,
    generate_reviews_wishlist_excel,
)

from shared.permissions import require_perm
from shared.rtl import to_rtl

router = Router()


# ═══════════════════════════════════════════════════
#  States
# ═══════════════════════════════════════════════════
class SalesReportStates(StatesGroup):
    waiting_for_custom_date_from = State()
    waiting_for_custom_date_to = State()


class ProductReportStates(StatesGroup):
    waiting_for_custom_date_from = State()
    waiting_for_custom_date_to = State()


class LowStockStates(StatesGroup):
    waiting_for_threshold = State()


class EmployeeReportStates(StatesGroup):
    waiting_for_custom_date_from = State()
    waiting_for_custom_date_to = State()


REPORTS_LIST = {
    "تقرير المبيعات 💰": "sales_report",
    "تقرير الموظفين 👥": "employee_report",
    "تقرير المنتجات 📦": "products_report",
    "تقرير التقييمات والمفضلة ⭐": "reviews_wishlist_report",
    "أوقات الذروة ⏰": "peak_hours_report",
    "المخزون المنخفض 📉": "low_stock_report",
}

EMPLOYEE_REPORT_MENU_MSG = to_rtl(
    "👥 <b>تقرير الموظفين</b>\n\n"
    "اختر الفترة الزمنية:\n\n"
    "📅 <b>كل الوقت:</b> أداء الموظفين من البداية حتى الآن.\n"
    "🗓️ <b>شهري:</b> أداء الموظفين خلال الشهر الحالي.\n"
    "⚙️ <b>فترة مخصصة:</b> حدّد تاريخ البداية والنهاية بنفسك."
)


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
def period_name_to_key(period_name: str) -> str:
    return {
        "اليوم": "today",
        "آخر 7 أيام": "7days",
        "هذا الشهر": "month",
        "فترة مخصصة": "custom",
        "كل الوقت": "all",
        "المنتجات المعطلة": "disabled",
    }.get(period_name, "custom")


def period_key_to_name(period_key: str) -> str:
    return {
        "today": "اليوم",
        "7days": "آخر 7 أيام",
        "month": "هذا الشهر",
        "custom": "فترة مخصصة",
        "all": "كل الوقت",
        "disabled": "المنتجات المعطلة",
    }.get(period_key, "فترة مخصصة")


def date_to_ts(iso_str) -> str:
    if not iso_str or iso_str in ('all', 'None'):
        return "0"
    try:
        return str(int(datetime.fromisoformat(iso_str).timestamp()))
    except Exception:
        return "0"


def ts_to_date(ts_str: str):
    if not ts_str or ts_str == "0":
        return None
    try:
        return datetime.fromtimestamp(int(ts_str)).isoformat()
    except Exception:
        return None


def _build_markup_from_buttons(extra_buttons):
    if not extra_buttons:
        return None
    rows = []
    for row in extra_buttons:
        btn_row = []
        for item in row:
            if isinstance(item, InlineKeyboardButton):
                btn_row.append(item)
            elif isinstance(item, (tuple, list)) and len(item) == 2:
                text, cb = item
                btn_row.append(InlineKeyboardButton(text=str(text), callback_data=str(cb)))
        if btn_row:
            rows.append(btn_row)
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def _safe_render_menu(event, text: str, markup, parse_mode: str = "HTML"):
    out_text = to_rtl(text)

    if isinstance(event, types.CallbackQuery):
        msg = event.message
        has_media = bool(
            msg.photo or msg.video or msg.document
            or msg.animation or msg.audio or msg.voice or msg.sticker
        )
        if has_media:
            try:
                await msg.delete()
            except Exception:
                pass
            await msg.answer(out_text, reply_markup=markup, parse_mode=parse_mode)
        else:
            try:
                await msg.edit_text(out_text, reply_markup=markup, parse_mode=parse_mode)
            except Exception as e:
                print(f"⚠️ فشل التعديل، هيتم الإرسال الجديد: {e}")
                try:
                    await msg.delete()
                except Exception:
                    pass
                await msg.answer(out_text, reply_markup=markup, parse_mode=parse_mode)
    else:
        await event.answer(out_text, reply_markup=markup, parse_mode=parse_mode)


async def _auto_send_chart(
    event,
    chart_path: str,
    chart_gen_fn,
    chart_gen_args: tuple = (),
    chart_gen_kwargs: dict = None,
    chart_caption: str = "",
    extra_buttons: list = None,
):
    chart_gen_kwargs = chart_gen_kwargs or {}

    if isinstance(event, types.CallbackQuery):
        chat_id = event.message.chat.id
        msg = event.message
    else:
        chat_id = event.chat.id
        msg = event

    loading_text = to_rtl("⏳ جاري تجهيز التقرير... لحظات")

    try:
        await msg.edit_text(loading_text)
    except Exception:
        try:
            await msg.delete()
        except Exception:
            pass
        msg = await event.bot.send_message(chat_id, loading_text)

    try:
        chart_gen_fn(*chart_gen_args, **chart_gen_kwargs)
    except Exception as e:
        print(f"⚠️ فشل توليد التقرير: {e}")
        try:
            await msg.edit_text(to_rtl("⚠️ فشل توليد التقرير."))
        except Exception:
            pass
        return

    markup = _build_markup_from_buttons(extra_buttons)
    caption_out = to_rtl(chart_caption) if chart_caption else None

    try:
        await event.bot.send_photo(
            chat_id=chat_id,
            photo=FSInputFile(chart_path),
            caption=caption_out,
            reply_markup=markup,
            parse_mode="HTML",
        )
        try:
            await msg.delete()
        except Exception:
            pass
    except Exception as e:
        print(f"⚠️ فشل إرسال الصورة: {e}")
        try:
            await msg.edit_text(to_rtl("⚠️ فشل إرسال التقرير."))
        except Exception:
            pass
    finally:
        if os.path.exists(chart_path):
            try:
                os.remove(chart_path)
            except Exception:
                pass


# ═══════════════════════════════════════════════════
#  Reports Menu
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "التقارير 📊:A")
@require_perm("reports")
async def show_reports_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id

    if is_employee(user_id):
        await state.update_data(employee_filter_user_id=user_id)

    kb = InlineKeyboardBuilder()
    if not is_employee(user_id):
        kb.button(text="تقرير الموظفين 👥", callback_data="report:employee_report")
        kb.button(text="تقرير المبيعات 💰", callback_data="report:sales_report")
        kb.button(text="تقرير المنتجات 📦", callback_data="report:products_report")
        kb.button(text="تقرير أوقات الذروة ⏰", callback_data="report:peak_hours_report")
        kb.button(text="تقرير التقييمات و التفضيلات ⭐", callback_data="report:reviews_wishlist_report")
        kb.button(text="المخزون المنخفض 📉", callback_data="report:low_stock_report")
        kb.adjust(2, 2, 1, 1)
    else:
        kb.button(text="تقرير المبيعات 💰", callback_data="report:sales_report")
        kb.button(text="تقرير المنتجات 📦", callback_data="report:products_report")
        kb.button(text="أوقات الذروة ⏰", callback_data="report:peak_hours_report")
        kb.button(text="المخزون المنخفض 📉", callback_data="report:low_stock_report")
        kb.adjust(2, 1, 1)
    kb.row(InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊"))

    await _safe_render_menu(
        callback,
        "📊 <b>اختر التقرير المطلوب:</b>",
        kb.as_markup()
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Sales Report
# ═══════════════════════════════════════════════════
SALES_PERIOD_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="📅 يومي", callback_data="sales_period:today"),
        InlineKeyboardButton(text="📆 أسبوعي", callback_data="sales_period:7days"),
        InlineKeyboardButton(text="🗓️ شهري", callback_data="sales_period:month"),
    ],
    [InlineKeyboardButton(text="⚙️ فترة مخصصة", callback_data="sales_period:custom")],
    [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")],
])


@router.callback_query(F.data == "report:sales_report")
@require_perm("reports")
async def sales_report_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    msg = to_rtl(
        "📊 <b>تقرير المبيعات</b>\n\n"
        "اختر الفترة الزمنية:\n\n"
        "📅 <b>يومي:</b> مبيعات اليوم الحالي.\n"
        "📆 <b>أسبوعي:</b> مبيعات آخر 7 أيام.\n"
        "🗓️ <b>شهري:</b> مبيعات الشهر الحالي.\n"
        "⚙️ <b>فترة مخصصة:</b> حدّد تاريخ البداية والنهاية بنفسك."
    )
    await _safe_render_menu(callback, msg, SALES_PERIOD_KEYBOARD)
    await callback.answer()


@router.callback_query(F.data.startswith("sales_period:"))
async def sales_period_chosen(callback: types.CallbackQuery, state: FSMContext):
    period = callback.data.split(":")[1]
    now = datetime.now()
    data_state = await state.get_data()
    emp_filter = data_state.get('employee_filter_user_id')
    if is_employee(callback.from_user.id) and not emp_filter:
        emp_filter = callback.from_user.id

    if period == "today":
        date_from = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_sales_report(callback, date_from, date_to, "اليوم", employee_user_id=emp_filter)
    elif period == "7days":
        date_from = (now - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_sales_report(callback, date_from, date_to, "آخر 7 أيام", employee_user_id=emp_filter)
    elif period == "month":
        date_from = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_sales_report(callback, date_from, date_to, "هذا الشهر", employee_user_id=emp_filter)
    elif period == "custom":
        await state.set_state(SalesReportStates.waiting_for_custom_date_from)
        await _safe_render_menu(
            callback,
            "📅 <b>أدخل تاريخ البداية</b>\nبصيغة: YYYY-MM-DD\nمثال: 2026-09-01",
            None
        )
    await callback.answer()


@router.message(SalesReportStates.waiting_for_custom_date_from)
async def custom_date_from_received(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return
    await state.update_data(custom_from=dt.replace(hour=0, minute=0, second=0, microsecond=0).isoformat())
    await state.set_state(SalesReportStates.waiting_for_custom_date_to)
    await message.answer("📅 <b>أدخل تاريخ النهاية</b>\nبصيغة: YYYY-MM-DD")


@router.message(SalesReportStates.waiting_for_custom_date_to)
async def custom_date_to_received(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return

    data = await state.get_data()
    date_from = data['custom_from']
    date_to = dt.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()

    if date_to < date_from:
        await message.answer("⚠️ تاريخ النهاية قبل تاريخ البداية. أعد الإدخال.")
        return

    emp_filter = data.get('employee_filter_user_id')
    if is_employee(message.from_user.id) and not emp_filter:
        emp_filter = message.from_user.id

    await show_sales_report(message, date_from, date_to, "فترة مخصصة", employee_user_id=emp_filter)
    await state.clear()


async def show_sales_report(event, date_from: str, date_to: str, period_name: str,
                             employee_user_id: int = None):
    data = get_sales_report_data(date_from, date_to, employee_user_id=employee_user_id)

    if not data['daily_sales']:
        msg = f"📊 <b>تقرير المبيعات - {period_name}</b>\n\n⚠️ لا توجد بيانات في هذه الفترة."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="back_to_sales_period")]
        ])
        await _safe_render_menu(event, msg, kb)
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    ts_from = date_to_ts(date_from)
    ts_to = date_to_ts(date_to)
    period_key = period_name_to_key(period_name)

    extra_buttons = [
        [("📄 تصدير Excel", f"sales_xlsx:{ts_from}|{ts_to}|{period_key}|{employee_user_id or 0}")],
        [("🔙 رجوع", "back_to_sales_period")],
    ]

    await _auto_send_chart(
        event,
        chart_path="sales_chart.png",
        chart_gen_fn=generate_sales_line_chart,
        chart_gen_args=(
            data['daily_sales'],
            f"المبيعات اليومية - {period_name}",
            "sales_chart.png",
        ),
        chart_gen_kwargs={
            "payment_distribution": data['payment_distribution'],
            "period_name": period_name,
        },
        extra_buttons=extra_buttons,
    )


@router.callback_query(F.data == "back_to_sales_period")
async def back_to_sales_period(callback: types.CallbackQuery):
    await _safe_render_menu(
        callback,
        "📊 <b>تقرير المبيعات</b>\nاختر الفترة الزمنية:",
        SALES_PERIOD_KEYBOARD
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sales_xlsx:"))
async def sales_xlsx_callback(callback: types.CallbackQuery):
    _, params = callback.data.split(":", 1)
    ts_from, ts_to, period_key, *rest = params.split("|")
    emp_filter = None
    if rest:
        try:
            v = int(rest[0])
            emp_filter = v if v > 0 else None
        except ValueError:
            emp_filter = None

    date_from = ts_to_date(ts_from)
    date_to = ts_to_date(ts_to)
    period_name = period_key_to_name(period_key)

    data = get_sales_report_data(date_from, date_to, employee_user_id=emp_filter)
    if not data['orders']:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "sales_report.xlsx"
    generate_sales_excel(data, xlsx_path)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption=f"📄 <b>تقرير المبيعات Excel - {period_name}</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await show_sales_report(callback, date_from, date_to, period_name, employee_user_id=emp_filter)


# ═══════════════════════════════════════════════════
#  Products Report
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "report:products_report")
@require_perm("reports")
async def products_report_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    msg = to_rtl(
        "📦 <b>تقرير المنتجات</b>\n\n"
        "اختر نوع العرض:\n\n"
        "🔥 <b>الأكثر مبيعاً:</b> أفضل 10 منتجات حسب الكمية المباعة.\n"
        "🐢 <b>الأقل مبيعاً / راكدة:</b> منتجات قليلة الحركة محتاجة مراجعة.\n"
        "📂 <b>الأداء حسب الفئة:</b> مقارنة الفئات في الكمية والإيراد."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 الأكثر مبيعاً", callback_data="products_type:top_selling")],
        [InlineKeyboardButton(text="🐢 الأقل مبيعاً / راكدة", callback_data="products_type:least_selling")],
        [InlineKeyboardButton(text="📂 الأداء حسب الفئة", callback_data="products_type:by_category")],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")]
    ])
    await _safe_render_menu(callback, msg, kb)
    await callback.answer()


PRODUCTS_PERIOD_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="📅 يومي", callback_data="products_period:today"),
        InlineKeyboardButton(text="📆 أسبوعي", callback_data="products_period:7days"),
        InlineKeyboardButton(text="🗓️ شهري", callback_data="products_period:month"),
    ],
    [InlineKeyboardButton(text="⚙️ فترة مخصصة", callback_data="products_period:custom")],
    [InlineKeyboardButton(text="🔙 رجوع", callback_data="report:products_report")],
])


@router.callback_query(F.data.startswith("products_type:"))
async def products_type_chosen(callback: types.CallbackQuery, state: FSMContext):
    report_type = callback.data.split(":", 1)[1]
    await state.update_data(products_report_type=report_type)
    await _safe_render_menu(
        callback,
        "📅 <b>اختر الفترة الزمنية لتقرير المنتجات:</b>",
        PRODUCTS_PERIOD_KEYBOARD
    )
    await callback.answer()


@router.callback_query(F.data.startswith("products_period:"))
async def products_period_chosen(callback: types.CallbackQuery, state: FSMContext):
    period = callback.data.split(":")[1]
    data_state = await state.get_data()
    report_type = data_state.get('products_report_type')
    if not report_type:
        await callback.answer("حدث خطأ، اختر نوع التقرير أولاً", show_alert=True)
        return

    emp_filter = data_state.get('employee_filter_user_id')
    if is_employee(callback.from_user.id) and not emp_filter:
        emp_filter = callback.from_user.id

    now = datetime.now()
    if period == "today":
        date_from = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_products_report(callback, report_type, date_from, date_to, "اليوم", employee_user_id=emp_filter)
    elif period == "7days":
        date_from = (now - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_products_report(callback, report_type, date_from, date_to, "آخر 7 أيام", employee_user_id=emp_filter)
    elif period == "month":
        date_from = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_products_report(callback, report_type, date_from, date_to, "هذا الشهر", employee_user_id=emp_filter)
    elif period == "custom":
        await state.set_state(ProductReportStates.waiting_for_custom_date_from)
        await _safe_render_menu(
            callback,
            "📅 <b>أدخل تاريخ البداية</b>\nبصيغة: YYYY-MM-DD",
            None
        )
    await callback.answer()


@router.message(ProductReportStates.waiting_for_custom_date_from)
async def products_custom_date_from(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return
    await state.update_data(products_custom_from=dt.replace(hour=0, minute=0, second=0, microsecond=0).isoformat())
    await state.set_state(ProductReportStates.waiting_for_custom_date_to)
    await message.answer("📅 <b>أدخل تاريخ النهاية</b>\nبصيغة: YYYY-MM-DD")


@router.message(ProductReportStates.waiting_for_custom_date_to)
async def products_custom_date_to(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return

    data = await state.get_data()
    date_from = data['products_custom_from']
    date_to = dt.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()

    if date_to < date_from:
        await message.answer("⚠️ تاريخ النهاية قبل تاريخ البداية. أعد الإدخال.")
        return

    report_type = data.get('products_report_type')
    emp_filter = data.get('employee_filter_user_id')
    if is_employee(message.from_user.id) and not emp_filter:
        emp_filter = message.from_user.id

    await show_products_report(message, report_type, date_from, date_to, "فترة مخصصة",
                                employee_user_id=emp_filter)
    await state.clear()


async def show_products_report(event, report_type: str, date_from: str = None,
                                date_to: str = None, period_name: str = '',
                                employee_user_id: int = None):
    data = get_products_report_data(report_type, date_from, date_to,
                                     employee_user_id=employee_user_id)

    if not data:
        msg = f"📦 <b>تقرير المنتجات - {period_name}</b>\n\n⚠️ لا توجد بيانات."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="back_to_products_period")]
        ])
        await _safe_render_menu(event, msg, kb)
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    ts_from = date_to_ts(date_from)
    ts_to = date_to_ts(date_to)
    period_key = period_name_to_key(period_name)

    extra_buttons = [
        [("📄 تصدير Excel", f"products_xlsx:{report_type}|{ts_from}|{ts_to}|{period_key}|{employee_user_id or 0}")],
        [("🔙 رجوع", "back_to_products_period")],
    ]

    await _auto_send_chart(
        event,
        chart_path="products_chart.png",
        chart_gen_fn=generate_products_bar_chart,
        chart_gen_args=(
            data,
            f"{'تقرير المنتجات' if report_type != 'by_category' else 'أداء الفئات'} - {period_name}",
            "products_chart.png",
        ),
        chart_gen_kwargs={"report_type": report_type},
        extra_buttons=extra_buttons,
    )


@router.callback_query(F.data == "back_to_products_period")
async def back_to_products_period(callback: types.CallbackQuery, state: FSMContext):
    data_state = await state.get_data()
    report_type = data_state.get('products_report_type')
    if not report_type:
        await callback.answer("حدث خطأ، اختر نوع التقرير أولاً", show_alert=True)
        return
    await _safe_render_menu(
        callback,
        "📅 <b>اختر الفترة الزمنية لتقرير المنتجات:</b>",
        PRODUCTS_PERIOD_KEYBOARD
    )
    await callback.answer()


@router.callback_query(F.data.startswith("products_xlsx:"))
async def products_xlsx_callback(callback: types.CallbackQuery):
    _, params = callback.data.split(":", 1)
    parts = params.split("|")
    report_type = parts[0]
    ts_from = parts[1]
    ts_to = parts[2]
    period_key = parts[3]
    emp_filter = None
    if len(parts) > 4:
        try:
            v = int(parts[4])
            emp_filter = v if v > 0 else None
        except ValueError:
            emp_filter = None

    date_from = ts_to_date(ts_from)
    date_to = ts_to_date(ts_to)
    period_name = period_key_to_name(period_key)

    data = get_products_report_data(report_type, date_from, date_to, employee_user_id=emp_filter)
    if not data:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "products_report.xlsx"
    if report_type == 'by_category':
        flat_data = [item for cat in data for item in cat['products']]
        generate_products_excel(flat_data, xlsx_path)
    else:
        generate_products_excel(data, xlsx_path)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption="📄 <b>تقرير المنتجات Excel</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await show_products_report(
        callback, report_type, date_from, date_to, period_name,
        employee_user_id=emp_filter,
    )


# ═══════════════════════════════════════════════════
#  Low Stock Report
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "report:low_stock_report")
@require_perm("reports")
async def low_stock_report_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_low_stock_report(callback)


async def show_low_stock_report(event):
    threshold_str = get_setting('low_stock_threshold')
    threshold = int(threshold_str) if threshold_str else 5
    data = get_low_stock_products(threshold)

    if not data:
        msg = "📉 <b>تقرير المخزون المنخفض</b>\n\n✅ لا توجد منتجات منخفضة المخزون حالياً."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ تعديل الحد الأدنى", callback_data="low_stock_change_threshold")],
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")]
        ])
        await _safe_render_menu(event, msg, kb)
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    extra_buttons = [
        [("✏️ تعديل الحد الأدنى", "low_stock_change_threshold")],
        [("📄 تصدير Excel", f"low_stock_xlsx:{threshold}")],
        [("🔙 رجوع", "MainList:التقارير 📊")],
    ]

    await _auto_send_chart(
        event,
        chart_path="low_stock_chart.png",
        chart_gen_fn=generate_low_stock_bar_chart,
        chart_gen_args=(
            data,
            "تقرير المخزون المنخفض",
            "low_stock_chart.png",
        ),
        chart_gen_kwargs={"threshold": threshold},
        extra_buttons=extra_buttons,
    )


@router.callback_query(F.data == "low_stock_change_threshold")
async def low_stock_change_threshold(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(LowStockStates.waiting_for_threshold)
    await _safe_render_menu(
        callback,
        "✏️ <b>أدخل الحد الجديد للمخزون المنخفض:</b>\n"
        "أرسل رقماً صحيحاً (مثال: 5)",
        None
    )
    await callback.answer()


@router.message(LowStockStates.waiting_for_threshold)
async def process_new_threshold(message: types.Message, state: FSMContext):
    try:
        new_threshold = int(message.text.strip())
        if new_threshold < 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ أرسل رقماً صحيحاً غير سالب.")
        return

    set_setting('low_stock_threshold', str(new_threshold))
    await state.clear()
    await message.answer(f"✅ تم تحديث الحد الأدنى إلى {new_threshold}")
    await show_low_stock_report(message)


@router.callback_query(F.data.startswith("low_stock_xlsx:"))
async def low_stock_xlsx_callback(callback: types.CallbackQuery):
    _, threshold_str = callback.data.split(":", 1)
    threshold = int(threshold_str)
    data = get_low_stock_products(threshold)
    if not data:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "low_stock_report.xlsx"
    generate_low_stock_excel(data, xlsx_path)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption="📄 <b>تقرير المخزون المنخفض Excel</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await show_low_stock_report(callback)


@router.callback_query(F.data.startswith("low_stock_view_product:"))
async def low_stock_view_product(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":", 2)
    back_btn = [InlineKeyboardButton(text="🔙 الرجوع إلى تقرير المخزون", callback_data="back_to_low_stock_report")]
    await display_admin_product(callback.message, cat, pro, extra_buttons=back_btn)
    await callback.answer()


@router.callback_query(F.data == "back_to_low_stock_report")
async def back_to_low_stock_report(callback: types.CallbackQuery):
    await show_low_stock_report(callback)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Peak Hours Report
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "report:peak_hours_report")
@require_perm("reports")
async def peak_hours_report_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    msg = to_rtl(
        "⏰ <b>أوقات الذروة</b>\n\n"
        "اختر طريقة تحليل أوقات الطلبات:\n\n"
        "🕐 <b>حسب الساعة الدقيقة:</b> توزيع الطلبات على 24 ساعة (00:00 → 23:00).\n"
        "🌙 <b>حسب الفترة العربية:</b> تجميع الطلبات في فترات (الفجر، الظهر، العصر، المغرب، العشاء)."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕐 حسب الساعة الدقيقة", callback_data="peak_hours_type:hour")],
        [InlineKeyboardButton(text="🌙 حسب الفترة العربية", callback_data="peak_hours_type:period")],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")]
    ])
    await _safe_render_menu(callback, msg, kb)
    await callback.answer()


@router.callback_query(F.data.startswith("peak_hours_type:"))
async def peak_hours_type_chosen(callback: types.CallbackQuery, state: FSMContext):
    by = callback.data.split(":", 1)[1]
    data_state = await state.get_data()
    emp_filter = data_state.get('employee_filter_user_id')
    if is_employee(callback.from_user.id) and not emp_filter:
        emp_filter = callback.from_user.id
    await show_peak_hours_report(callback, by, employee_user_id=emp_filter)


@router.callback_query(F.data.startswith("peak_hours_xlsx:"))
async def peak_hours_xlsx_callback(callback: types.CallbackQuery):
    parts = callback.data.split(":", 1)[1].split("|")
    by = parts[0]
    emp_filter = None
    if len(parts) > 1:
        try:
            v = int(parts[1])
            emp_filter = v if v > 0 else None
        except ValueError:
            emp_filter = None

    result = get_peak_hours_data(by, employee_user_id=emp_filter)
    data = result['data']
    if not data:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "peak_hours_report.xlsx"
    generate_peak_hours_excel(data, xlsx_path, by)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption="📄 <b>تقرير أوقات الذروة Excel</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await show_peak_hours_report(callback, by, employee_user_id=emp_filter)


async def show_peak_hours_report(event, by: str, employee_user_id: int = None):
    result = get_peak_hours_data(by, employee_user_id=employee_user_id)
    data = result['data']

    if not data:
        msg = "⏰ <b>أوقات الذروة</b>\n\n⚠️ لا توجد بيانات."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")]
        ])
        await _safe_render_menu(event, msg, kb)
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    extra_buttons = [
        [("📄 تصدير Excel", f"peak_hours_xlsx:{by}|{employee_user_id or 0}")],
        [("🔙 رجوع", "MainList:التقارير 📊")],
    ]

    await _auto_send_chart(
        event,
        chart_path="peak_hours_chart.png",
        chart_gen_fn=generate_peak_hours_bar_chart,
        chart_gen_args=(
            data,
            "أوقات الذروة",
            "peak_hours_chart.png",
        ),
        chart_gen_kwargs={"by": by},
        extra_buttons=extra_buttons,
    )


# ═══════════════════════════════════════════════════
#  Employee Report
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "report:employee_report")
async def employee_report_start(callback: types.CallbackQuery, state: FSMContext):
    if is_employee(callback.from_user.id):
        await callback.answer("⚠️ غير مسموح لك بهذا التقرير.", show_alert=True)
        return
    await state.clear()
    await _safe_render_menu(
        callback,
        EMPLOYEE_REPORT_MENU_MSG,
        EMPLOYEE_PERIOD_KEYBOARD
    )
    await callback.answer()


EMPLOYEE_PERIOD_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="📅 كل الوقت", callback_data="employee_period:all"),
        InlineKeyboardButton(text="🗓️ شهري", callback_data="employee_period:month"),
    ],
    [InlineKeyboardButton(text="⚙️ فترة مخصصة", callback_data="employee_period:custom")],
    [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")],
])


@router.callback_query(F.data.startswith("employee_period:"))
async def employee_period_chosen(callback: types.CallbackQuery, state: FSMContext):
    if is_employee(callback.from_user.id):
        await callback.answer("⚠️ غير مسموح لك بهذا التقرير.", show_alert=True)
        return

    period = callback.data.split(":")[1]
    now = datetime.now()
    if period == "all":
        await show_employee_report(callback, None, None, "كل الوقت")
    elif period == "month":
        date_from = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        date_to = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        await show_employee_report(callback, date_from, date_to, "هذا الشهر")
    elif period == "custom":
        await state.set_state(EmployeeReportStates.waiting_for_custom_date_from)
        await _safe_render_menu(
            callback,
            "📅 <b>أدخل تاريخ البداية</b>\nبصيغة: YYYY-MM-DD",
            None
        )
    await callback.answer()


@router.message(EmployeeReportStates.waiting_for_custom_date_from)
async def employee_custom_date_from(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return
    await state.update_data(employee_custom_from=dt.replace(hour=0, minute=0, second=0, microsecond=0).isoformat())
    await state.set_state(EmployeeReportStates.waiting_for_custom_date_to)
    await message.answer("📅 <b>أدخل تاريخ النهاية</b>\nبصيغة: YYYY-MM-DD")


@router.message(EmployeeReportStates.waiting_for_custom_date_to)
async def employee_custom_date_to(message: types.Message, state: FSMContext):
    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d")
    except ValueError:
        await message.answer("⚠️ صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD")
        return

    data = await state.get_data()
    date_from = data['employee_custom_from']
    date_to = dt.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()

    if date_to < date_from:
        await message.answer("⚠️ تاريخ النهاية قبل تاريخ البداية. أعد الإدخال.")
        return

    await show_employee_report(message, date_from, date_to, "فترة مخصصة")
    await state.clear()


async def show_employee_report(event, date_from: str = None, date_to: str = None, period_name: str = ''):
    stats = get_employee_performance_stats(date_from, date_to)

    if not stats:
        msg = f"👥 <b>تقرير أداء الموظفين - {period_name}</b>\n\n⚠️ لا توجد بيانات."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="back_to_employee_period")]
        ])
        await _safe_render_menu(event, msg, kb)
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    ts_from = date_to_ts(date_from)
    ts_to = date_to_ts(date_to)
    period_key = period_name_to_key(period_name)

    extra_buttons = [
        [("📄 تصدير Excel", f"employee_xlsx:{ts_from}|{ts_to}|{period_key}")],
        [("🔙 رجوع", "back_to_employee_period")],
    ]

    await _auto_send_chart(
        event,
        chart_path="employee_chart.png",
        chart_gen_fn=generate_employee_bar_chart,
        chart_gen_args=(
            stats,
            f"أداء الموظفين - {period_name}",
            "employee_chart.png",
        ),
        extra_buttons=extra_buttons,
    )


@router.callback_query(F.data == "back_to_employee_period")
async def back_to_employee_period(callback: types.CallbackQuery):
    await _safe_render_menu(
        callback,
        EMPLOYEE_REPORT_MENU_MSG,
        EMPLOYEE_PERIOD_KEYBOARD
    )
    await callback.answer()


@router.callback_query(F.data.startswith("employee_xlsx:"))
async def employee_xlsx_callback(callback: types.CallbackQuery):
    _, params = callback.data.split(":", 1)
    ts_from, ts_to, period_key = params.split("|")
    date_from = ts_to_date(ts_from)
    date_to = ts_to_date(ts_to)
    period_name = period_key_to_name(period_key)

    stats = get_employee_performance_stats(date_from, date_to)
    if not stats:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "employee_report.xlsx"
    generate_employee_excel(stats, xlsx_path)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption="📄 <b>تقرير الموظفين Excel</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await show_employee_report(callback, date_from, date_to, period_name)


# ═══════════════════════════════════════════════════
#  Reviews & Wishlist Report
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "report:reviews_wishlist_report")
@require_perm("reports")
async def reviews_wishlist_report_start(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    data = get_all_products_reviews_stats()

    filtered = [d for d in data if d.get('review_count', 0) > 0 or d.get('wishlist_count', 0) > 0]

    if not filtered:
        msg = (
            "⭐ <b>تقرير التقييمات والمفضلة</b>\n\n"
            "⚠️ لا توجد بيانات بعد.\n"
            "لم يقم أي عميل بتقييم منتج أو إضافته للمفضلة."
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 رجوع", callback_data="MainList:التقارير 📊")]
        ])
        await _safe_render_menu(callback, msg, kb)
        await callback.answer()
        return

    extra_buttons = [
        [("📄 تصدير Excel", "reviews_wishlist_xlsx")],
        [("🔙 رجوع", "MainList:التقارير 📊")],
    ]

    await _auto_send_chart(
        event=callback,
        chart_path="reviews_wishlist_chart.png",
        chart_gen_fn=generate_reviews_wishlist_chart,
        chart_gen_args=(
            data,
            "تقرير التقييمات والمفضلة",
            "reviews_wishlist_chart.png",
        ),
        chart_caption="⭐ <b>تقرير التقييمات والمفضلة</b>",
        extra_buttons=extra_buttons,
    )
    await callback.answer()


@router.callback_query(F.data == "reviews_wishlist_xlsx")
async def reviews_wishlist_xlsx_callback(callback: types.CallbackQuery, state: FSMContext):
    data = get_all_products_reviews_stats()
    filtered = [
        d for d in data
        if d.get('review_count', 0) > 0 or d.get('wishlist_count', 0) > 0
    ]
    if not filtered:
        await callback.answer("لا توجد بيانات للتصدير.", show_alert=True)
        return

    xlsx_path = "reviews_wishlist_report.xlsx"
    generate_reviews_wishlist_excel(filtered, xlsx_path)

    chat_id = callback.message.chat.id

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer()

    try:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(xlsx_path),
            caption="📄 <b>تقرير التقييمات والمفضلة Excel</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"Error sending Excel: {e}")
        try:
            await callback.bot.send_message(chat_id, "⚠️ حدث خطأ أثناء إرسال الملف.")
        except Exception:
            pass
    finally:
        if os.path.exists(xlsx_path):
            os.remove(xlsx_path)

    await reviews_wishlist_report_start(callback, state)

