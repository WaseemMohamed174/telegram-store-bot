# keyboards.py

from typing import List, Optional, Union
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)

from shared.rtl import to_rtl


# ═══════════════════════════════════════════════════
#  WELCOME MESSAGES
# ═══════════════════════════════════════════════════
WELCOME_ADMIN = "أهلاً بك يا أدمن 👑\n\n👇 اضغط على «🏠 القائمة الرئيسية» في الأسفل للبدء."
WELCOME_EMPLOYEE = "أهلاً بك يا {name} 💼\n\n👇 اضغط على «🏠 القائمة الرئيسية» في الأسفل للبدء."
WELCOME_CLIENT = "أهلاً بك يا {name} 🛍️\n\n👇 اضغط على «🏠 القائمة الرئيسية» في الأسفل للبدء."

WELCOME_ADMIN = to_rtl(WELCOME_ADMIN)
WELCOME_EMPLOYEE = to_rtl(WELCOME_EMPLOYEE)
WELCOME_CLIENT = to_rtl(WELCOME_CLIENT)


# ═══════════════════════════════════════════════════
#  MAIN REPLY KEYBOARD
# ═══════════════════════════════════════════════════
MAIN_MENU_REPLY_TEXT = "🏠 القائمة الرئيسية"

MAIN_MENU_REPLY_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=MAIN_MENU_REPLY_TEXT)]],
    resize_keyboard=True,
)


# ═══════════════════════════════════════════════════
#  ADMIN MAIN LIST
# ═══════════════════════════════════════════════════
MAIN_LIST_MSG = to_rtl("""مرحباً بك أيها الأدمن {name} 👋
تم عرض القائمة الرئيسية للبوت 🏠

━━━━━━━━━━━━━━━━━━━━
📌 الأزرار في الأسفل هي مدخلك لكل الأقسام.

💡 لمعرفة كيفية استخدام البوت اضغط:
"حول البوت ℹ️" → "📖 كيفية الاستخدام"
━━━━━━━━━━━━━━━━━━━━

👆 اضغط على أي زر للبدء.""")


MAIN_LIST_ADMIN = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="المنتجات 🛍️", callback_data="MainList:المنتجات 🛍️"),
        InlineKeyboardButton(text="الطلبات 📦", callback_data="MainList:الطلبات 📦"),
    ],
    [
        InlineKeyboardButton(text="الشكاوى 📝", callback_data="MainList:الشكاوى 📝"),
        InlineKeyboardButton(text="العروض 🎁", callback_data="MainList:العروض 🎁"),
    ],
    [
        InlineKeyboardButton(text="سجل المحادثات 📬", callback_data="main:chat_logs"),
        InlineKeyboardButton(text="التقارير 📊", callback_data="MainList:التقارير 📊"),
    ],
    [
        InlineKeyboardButton(text="انظمة الدفع 💳", callback_data="main:payment"),
        InlineKeyboardButton(text="الكوبونات 🎟️", callback_data="MainList:الكوبونات 🎟️"),
    ],
    [
        InlineKeyboardButton(text="الملف الشخصي 👤", callback_data="main:profile"),
        InlineKeyboardButton(text="إدارة الفريق و العملاء 👥", callback_data="MainList:إدارة الفريق و العملاء 👥"),
    ],
    [
        InlineKeyboardButton(text="حول البوت ℹ️", callback_data="main:about"),
        InlineKeyboardButton(text="متجرنا 🏪", callback_data="main:store"),
    ],
])


# ═══════════════════════════════════════════════════
#  EMPLOYEE MAIN LIST
# ═══════════════════════════════════════════════════
MAIN_LIST_EMPLOYEE_MSG = to_rtl("""مرحباً بك {name} 👋
تم عرض القائمة الرئيسية للموظف 💼

━━━━━━━━━━━━━━━━━━━━
📌 الأزرار في الأسفل حسب صلاحياتك.

💡 لمعرفة كيفية استخدام البوت اضغط:
"حول البوت ℹ️" → "📖 كيفية الاستخدام"
━━━━━━━━━━━━━━━━━━━━

👆 اضغط على أي زر للبدء.""")


EMPLOYEE_PERM_ORDER = ["products", "orders", "offers", "complaints", "reports"]

EMPLOYEE_PERM_TO_TEXT = {
    "products":   "المنتجات 🛍️",
    "orders":     "الطلبات 📦",
    "offers":     "العروض 🎁",
    "complaints": "الشكاوى 📝",
    "reports":    "التقارير 📊",
}


def build_employee_main_keyboard(allowed_perms: list) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=EMPLOYEE_PERM_TO_TEXT[p],
            callback_data=f"MainList:{EMPLOYEE_PERM_TO_TEXT[p]}",
        )
        for p in EMPLOYEE_PERM_ORDER if p in allowed_perms
    ]
    buttons.append(InlineKeyboardButton(text="متجرنا 🏪", callback_data="main:store"))

    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    rows.append([
        InlineKeyboardButton(text="الملف الشخصي 👤", callback_data="main:profile"),
        InlineKeyboardButton(text="حول البوت ℹ️", callback_data="main:about"),
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_employee_main_message(name: str, allowed_perms: list) -> str:
    return to_rtl(
        f"مرحباً بك {name} 👋\n"
        f"تم عرض القائمة الرئيسية للموظف 💼\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 الأزرار في الأسفل حسب صلاحياتك.\n\n"
        f"💡 لمعرفة كيفية استخدام البوت اضغط:\n"
        f"\"حول البوت ℹ️\" → \"📖 كيفية الاستخدام\"\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"👆 اضغط على أي زر للبدء."
    )


# ═══════════════════════════════════════════════════
#  CLIENT MAIN LIST
# ═══════════════════════════════════════════════════
MAIN_LIST_CLIENT_MSG = to_rtl("""مرحباً بك {name} 👋
القائمة الرئيسية للعميل 🛍️

━━━━━━━━━━━━━━━━━━━━
📌 الأزرار في الأسفل هي مدخلك لكل الأقسام.

💡 لمعرفة كيفية استخدام البوت اضغط:
"حول البوت ℹ️" → "📖 كيفية الاستخدام"
━━━━━━━━━━━━━━━━━━━━

👆 اضغط على أي زر للبدء.""")


MAIN_LIST_CLIENT = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="المنتجات 🛍️", callback_data="client_show_categories"),
        InlineKeyboardButton(text="طلباتي 📦", callback_data="main:client_orders"),
    ],
    [
        InlineKeyboardButton(text="السلة 🛒", callback_data="main:client_cart"),
        InlineKeyboardButton(text="العروض 🎁", callback_data="main:client_offers"),
    ],
    [
        InlineKeyboardButton(text="الشكاوى 📝", callback_data="main:client_complaints"),
    ],
    [
        InlineKeyboardButton(text="الملف الشخصي 👤", callback_data="main:profile"),
        InlineKeyboardButton(text="متجرنا 🏪", callback_data="main:store"),
    ],
    [
        InlineKeyboardButton(text="حول البوت ℹ️", callback_data="main:about"),
    ],
])


# ═══════════════════════════════════════════════════
#  UNIFIED LIST KEYBOARD BUILDER
# ═══════════════════════════════════════════════════
ButtonLike = Union[InlineKeyboardButton, tuple, list]


def _to_button(item) -> Optional[InlineKeyboardButton]:
    if item is None:
        return None
    if isinstance(item, InlineKeyboardButton):
        return item
    if isinstance(item, (tuple, list)) and len(item) == 2:
        text, cb = item
        return InlineKeyboardButton(text=str(text), callback_data=str(cb))
    return None


def build_list_keyboard(
    items: List[ButtonLike],
    page: int = 0,
    total_pages: int = 1,
    columns: int = 2,
    prev_cb: Optional[str] = None,
    next_cb: Optional[str] = None,
    page_cb: str = "ignore",
    show_page_number: Optional[bool] = None,
    search_cb: Optional[str] = None,
    sort_cb: Optional[str] = None,
    extra_rows: Optional[List[List[ButtonLike]]] = None,
    back_cb: Optional[str] = None,
    home_cb: Optional[str] = None,
) -> Optional[InlineKeyboardMarkup]:
    rows: List[List[InlineKeyboardButton]] = []

    if items:
        current_row: List[InlineKeyboardButton] = []
        for item in items:
            btn = _to_button(item)
            if btn is None:
                continue
            current_row.append(btn)
            if len(current_row) >= columns:
                rows.append(current_row)
                current_row = []
        if current_row:
            rows.append(current_row)

    has_nav = (prev_cb is not None) or (next_cb is not None)
    if show_page_number is None:
        show_page_number = has_nav

    if has_nav or show_page_number:
        nav_row: List[InlineKeyboardButton] = []
        if has_nav:
            nav_row.append(InlineKeyboardButton(
                text="⬅️ السابق",
                callback_data=prev_cb if prev_cb is not None else "ignore",
            ))
        if show_page_number:
            nav_row.append(InlineKeyboardButton(
                text=f"📄 {page + 1}/{total_pages}",
                callback_data=page_cb,
            ))
        if has_nav:
            nav_row.append(InlineKeyboardButton(
                text="التالي ➡️",
                callback_data=next_cb if next_cb is not None else "ignore",
            ))
        if nav_row:
            rows.append(nav_row)

    if search_cb is not None or sort_cb is not None:
        ss_row: List[InlineKeyboardButton] = []
        if search_cb is not None:
            ss_row.append(InlineKeyboardButton(text="🔍 بحث", callback_data=search_cb))
        if sort_cb is not None:
            ss_row.append(InlineKeyboardButton(text="🔽 فرز", callback_data=sort_cb))
        if ss_row:
            rows.append(ss_row)

    if extra_rows:
        for er in extra_rows:
            if not er:
                continue
            row_btns = [btn for b in er if (btn := _to_button(b)) is not None]
            if row_btns:
                rows.append(row_btns)

    if back_cb is not None:
        rows.append([InlineKeyboardButton(text="🔙 رجوع", callback_data=back_cb)])
    elif home_cb:
        rows.append([InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data=home_cb)])

    if not rows:
        return None
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ═══════════════════════════════════════════════════
#  MAIN KEYBOARD BY ROLE
# ═══════════════════════════════════════════════════
def get_main_keyboard_for_role(role: str, perms: list = None) -> InlineKeyboardMarkup:
    if role == 'admin':
        return MAIN_LIST_ADMIN
    if role == 'employee':
        return build_employee_main_keyboard(perms or [])
    return MAIN_LIST_CLIENT


# ═══════════════════════════════════════════════════
#  SECTION LISTS
# ═══════════════════════════════════════════════════
def _ILKB(text, role="A"):
    return InlineKeyboardButton(text=text, callback_data=text + ":" + role)


def _MAIN_MENU_ROW():
    return [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")]


LISTS = {
    "المنتجات 🛍️": (
        "🛍️ <b>إدارة المنتجات</b>\n\n"
        "من هنا تقدر تدير كل ما يخص منتجات متجرك:\n\n"
        "📂 <b>عرض الفئات 🛍️</b>\n"
        "استعرض جميع فئات المنتجات، واعرض أو عدّل أو احذف أي منتج.\n\n"
        "🔍 <b>بحث تفصيلي 🔍</b>\n"
        "ابحث عن منتج بالاسم، أو بالسعر، أو بالكمية باستخدام فلاتر متقدمة.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("عرض الفئات 🛍️"), _ILKB("بحث تفصيلي 🔍")],
            _MAIN_MENU_ROW(),
        ])
    ),

    "الطلبات 📦": (
        "📦 <b>إدارة الطلبات</b>\n\n"
        "من هنا تقدر تتابع كل طلبات العملاء:\n\n"
        "🔄 <b>نشطة 🔄</b>\n"
        "الطلبات الجديدة (بانتظار الموافقة) + قيد التنفيذ + طلبات الإلغاء المعلقة.\n\n"
        "✅ <b>مكتملة ✅</b>\n"
        "الطلبات التي تم تسليمها بنجاح للعميل.\n\n"
        "❌ <b>ملغاة ❌</b>\n"
        "الطلبات التي تم إلغاؤها من العميل أو الإدارة.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("نشطة 🔄"), _ILKB("مكتملة ✅"), _ILKB("ملغاة ❌")],
            _MAIN_MENU_ROW(),
        ])
    ),

    "العروض 🎁": (
        "🎁 <b>إدارة العروض</b>\n\n"
        "أنشئ وأدر العروض الترويجية لمتجرك:\n\n"
        "🟢 <b>العروض النشطة 🟢</b>\n"
        "استعرض كل العروض النشطة والمجدولة، وعدّل أو احذف أي عرض.\n\n"
        "➕ <b>إنشاء عرض عام ➕</b>\n"
        "أنشئ عرض يُنشر في قناة المتجر يشوفه كل المتابعين.\n\n"
        "⭐ <b>إنشاء عرض خاص ⭐</b>\n"
        "أنشئ عرض يستهدف شريحة معينة من العملاء.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("العروض النشطة 🟢")],
            [_ILKB("إنشاء عرض عام ➕"), _ILKB("إنشاء عرض خاص ⭐")],
            _MAIN_MENU_ROW(),
        ])
    ),

    "إدارة الفريق و العملاء 👥": (
        "👥 <b>إدارة الفريق والعملاء</b>\n\n"
        "من هنا تقدر تدير الموظفين والأدمنز والعملاء:\n\n"
        "👤 <b>الموظفون 👤</b>\n"
        "استعرض قائمة موظفيك وأدِر صلاحياتهم.\n\n"
        "👑 <b>الأدمن 👑</b>\n"
        "استعرض قائمة الأدمنز.\n\n"
        "👥 <b>العملاء 👥</b>\n"
        "استعرض كل العملاء المسجلين.\n\n"
        "🎯 <b>تصنيف العملاء 🎯</b>\n"
        "أنشئ شرائح عملاء مخصصة.\n\n"
        "🚫 <b>العملاء المحظورين 🚫</b>\n"
        "استعرض قائمة العملاء المحظورين.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("الموظفون 👤"), _ILKB("الأدمن 👑"), _ILKB("العملاء 👥")],
            [_ILKB("تصنيف العملاء 🎯"), _ILKB("العملاء المحظورين 🚫")],
            _MAIN_MENU_ROW(),
        ])
    ),

    "الشكاوى 📝": (
        "📝 <b>إدارة الشكاوى</b>\n\n"
        "تابع شكاوى العملاء وردّ عليها:\n\n"
        "🆕 <b>جديدة 🆕</b>\n"
        "الشكاوى الجديدة التي لم يتم معالجتها بعد.\n\n"
        "⏳ <b>قيد المعالجة ⏳</b>\n"
        "الشكاوى التي يتم العمل عليها حاليًا.\n\n"
        "✅ <b>محلولة ✅</b>\n"
        "الشكاوى التي تم حلها بنجاح.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("جديدة 🆕"), _ILKB("قيد المعالجة ⏳")],
            [_ILKB("محلولة ✅")],
            _MAIN_MENU_ROW(),
        ])
    ),

    "التقارير 📊": (
        "📊 <b>التقارير والإحصائيات</b>\n\n"
        "تقارير احترافية مدعومة برسوم بيانية:\n\n"
        "💰 <b>تقرير المبيعات 💰</b>\n"
        "إجماليات المبيعات والطلبات وتوزيع طرق الدفع.\n\n"
        "👥 <b>تقرير الموظفين 👥</b>\n"
        "أداء كل موظف.\n\n"
        "📦 <b>تقرير المنتجات 📦</b>\n"
        "المنتجات الأكثر والأقل مبيعًا.\n\n"
        "⏰ <b>أوقات الذروة ⏰</b>\n"
        "أكثر الأوقات ازدحامًا بالطلبات.\n\n"
        "📉 <b>المخزون المنخفض 📉</b>\n"
        "المنتجات القريبة من النفاد.",
        InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="تقرير الموظفين 👥", callback_data="report:employee_report"),
                InlineKeyboardButton(text="تقرير المبيعات 💰", callback_data="report:sales_report"),
            ],
            [
                InlineKeyboardButton(text="تقرير المنتجات 📦", callback_data="report:products_report"),
                InlineKeyboardButton(text="تقرير أوقات الذروة ⏰", callback_data="report:peak_hours_report"),
            ],
            [
                InlineKeyboardButton(text="تقرير التقييمات و التفضيلات ⭐", callback_data="report:reviews_wishlist_report"),
            ],
            [
                InlineKeyboardButton(text="المخزون المنخفض 📉", callback_data="report:low_stock_report"),
            ],
            _MAIN_MENU_ROW(),
        ])
    ),

    "الكوبونات 🎟️": (
        "🎟️ <b>الكوبونات</b>\n\n"
        "أنشئ وأدر كوبونات الخصم لمتجرك:\n\n"
        "🟢 <b>الكوبونات النشطة 🟢</b>\n"
        "استعرض كل الكوبونات وأنشئ كوبونات جديدة.",
        InlineKeyboardMarkup(inline_keyboard=[
            [_ILKB("الكوبونات النشطة 🟢")],
            _MAIN_MENU_ROW(),
        ])
    ),
}
LISTS = {k: (to_rtl(v[0]), v[1]) for k, v in LISTS.items()}


# ═══════════════════════════════════════════════════
#  EMPLOYEE LISTS
# ═══════════════════════════════════════════════════
EMPLOYEE_LISTS = {
    "المنتجات 🛍️": LISTS["المنتجات 🛍️"],
    "الطلبات 📦": LISTS["الطلبات 📦"],
    "العروض 🎁": LISTS["العروض 🎁"],
    "الشكاوى 📝": LISTS["الشكاوى 📝"],
    "التقارير 📊": LISTS["التقارير 📊"],
}


# ═══════════════════════════════════════════════════
#  PERMISSIONS MAPPING
# ═══════════════════════════════════════════════════
MAINLIST_NAME_TO_PERM = {
    "المنتجات 🛍️": "products",
    "الطلبات 📦": "orders",
    "العروض 🎁": "offers",
    "الشكاوى 📝": "complaints",
    "التقارير 📊": "reports",
}
