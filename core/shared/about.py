# shared/about.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import get_user, is_admin, get_credits_info
from shared.rtl import to_rtl

router = Router()


# ═══════════════════════════════════════════════════
#  Bot Info
# ═══════════════════════════════════════════════════
def get_bot_info_text(user_id: int) -> str:
    lines = [
        "ℹ️ <b>معلومات عن البوت</b>",
        "",
        "متجر إلكتروني متكامل داخل تليجرام، من تصفح المنتجات وحتى استلام الطلب، مع تواصل مباشر بين العملاء وفريق العمل.",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
    ]

    if is_admin(user_id):
        info = get_credits_info()
        lines.append("")
        lines.append(f"💳 <b>الكريدت المتبقي:</b> <code>({info['remaining']}/{info['total']})</code>")

    lines.append("")
    lines.append("اختر من الأزرار أدناه 👇")
    return to_rtl("\n".join(lines))


# ═══════════════════════════════════════════════════
#  Usage Guides (by role)
# ═══════════════════════════════════════════════════
USAGE_GUIDE_ADMIN = """
📖 <b>كيفية الاستخدام — أدمن</b>

دليل سريع لاستخدام البوت كأدمن:

━━━━━━━━━━━━━━━━━━━━

<b>1️⃣ إعداد المتجر</b>
• من "متجرنا 🏪" اضبط الوصف والصور والفروع.
• من "انظمة الدفع 💳" أضف طرق الدفع المتاحة.

<b>2️⃣ إدارة المنتجات</b>
• "المنتجات 🛍️" → "عرض الفئات" → أضف فئة ثم منتجات.
• كل منتج يدعم صور وفيديو مع فحص تلقائي للمحتوى.

<b>3️⃣ استقبال الطلبات</b>
• الطلبات الجديدة توصل لجروب الإدارة تلقائيًا.
• من "الطلبات 📦" راجعها، وافق أو ألغِ.

<b>4️⃣ العروض</b>
• "العروض 🎁" → عام (لقناة المتجر) أو خاص (لشريحة عملاء).

<b>5️⃣ التقارير والمتابعة</b>
• "التقارير 📊" لمتابعة المبيعات والمنتجات وأوقات الذروة.
• "سجل المحادثات 📬" لمراجعة كل المحادثات.

<b>6️⃣ الفريق والصلاحيات</b>
• من "إدارة الفريق و العملاء 👥" وظّف موظفين وحدد صلاحياتهم.

━━━━━━━━━━━━━━━━━━━━

💡 <i>نصيحة: تأكد من ضبط القناة وجروب الإدارة قبل البدء.</i>
"""


USAGE_GUIDE_EMPLOYEE = """
📖 <b>كيفية الاستخدام — موظف</b>

دليل سريع للاستخدام:

━━━━━━━━━━━━━━━━━━━━

<b>1️⃣ صلاحياتك</b>
• تظهر لك الأقسام المصرّح لك بها في القائمة الرئيسية.
• لو محتاج صلاحية إضافية، تواصل مع الأدمن.

<b>2️⃣ الطلبات</b>
• الطلبات الجديدة توصل تلقائيًا لجروب الإدارة.
• من "الطلبات 📦" راجعها، أكّدها أو سلّمها.

<b>3️⃣ المحادثات</b>
• العملاء يمكنهم فتح محادثة معك على أي طلب.
• ردّ على الاستفسارات في أقرب وقت.

<b>4️⃣ المنتجات والعروض</b>
• حسب الصلاحيات، يمكنك إضافة أو تعديل منتجات وعروض.

━━━━━━━━━━━━━━━━━━━━

💡 <i>نصيحة: خلّي تنبيهاتك مفتوحة عشان توصلك الطلبات بسرعة.</i>
"""


USAGE_GUIDE_CLIENT = """
📖 <b>كيفية الاستخدام — عميل</b>

دليل سريع للاستخدام:

━━━━━━━━━━━━━━━━━━━━

<b>1️⃣ تصفح المنتجات</b>
• "المنتجات 🛍️" لعرض الفئات والمنتجات.
• اضغط "❤️" لإضافة منتج للمفضلة.

<b>2️⃣ السلة والطلب</b>
• أضف المنتجات للسلة.
• اضغط "🛒 إتمام الطلب" → اختر طريقة الدفع → أرسل العنوان.

<b>3️⃣ تتبع الطلب</b>
• "طلباتي 📦" لمتابعة حالة كل طلب.

<b>4️⃣ الكوبونات والنقاط</b>
• في السلة يمكنك تطبيق كوبون أو استخدام نقاطك.

<b>5️⃣ التواصل والدعم</b>
• "الشكاوى 📝" لتقديم شكوى.
• فتح محادثة مباشرة مع الموظف من داخل أي طلب.

<b>6️⃣ دعوة الأصدقاء</b>
• "دعوة الأصدقاء 📤" — احصل على نقاط مع كل صديق.

━━━━━━━━━━━━━━━━━━━━

💡 <i>نصيحة: تابع العروض باستمرار للاستفادة من الخصومات.</i>
"""


# ═══════════════════════════════════════════════════
#  Sections Guides (by role)
# ═══════════════════════════════════════════════════
SECTIONS_GUIDE_ADMIN = """
📚 <b>شرح الأقسام — أدمن</b>

━━━━━━━━━━━━━━━━━━━━

🎁 <b>العروض</b>
إنشاء وإدارة العروض العامة والخاصة.

📦 <b>الطلبات</b>
مراجعة كل طلبات العملاء والموافقة عليها.

🛍️ <b>المنتجات</b>
إدارة الفئات والمنتجات (إضافة، تعديل، حذف).

📝 <b>الشكاوى</b>
مراجعة شكاوى العملاء والرد عليها.

📊 <b>التقارير</b>
تقارير المبيعات والمنتجات والموظفين وأوقات الذروة.

💳 <b>انظمة الدفع</b>
إدارة طرق الدفع المتاحة للعملاء.

📬 <b>سجل المحادثات</b>
استعراض وتصدير كل المحادثات.

🎟️ <b>الكوبونات</b>
إدارة الكوبونات ونظام المكافآت ونقاط العملاء.

👥 <b>إدارة الفريق و العملاء</b>
إدارة الموظفين والأدمنز والعملاء والشرائح.

🏪 <b>متجرنا</b>
تفاصيل المتجر وفروعه وصوره وقناته.

👤 <b>الملف الشخصي</b>
عرض بياناتك الشخصية وتعديلها.

ℹ️ <b>حول البوت</b>
معلومات عامة ودليل الاستخدام.

━━━━━━━━━━━━━━━━━━━━
"""


SECTIONS_GUIDE_EMPLOYEE = """
📚 <b>شرح الأقسام — موظف</b>

الأقسام المتاحة حسب صلاحياتك:

━━━━━━━━━━━━━━━━━━━━

🛍️ <b>المنتجات</b>
إدارة الفئات والمنتجات (حسب الصلاحية).

📦 <b>الطلبات</b>
مراجعة الطلبات النشطة والموافقة عليها وتسليمها.

🎁 <b>العروض</b>
إنشاء وإدارة العروض العامة والخاصة.

📝 <b>الشكاوى</b>
مراجعة شكاوى العملاء والرد عليها.

📊 <b>التقارير</b>
تقاريرك الخاصة (مبيعاتك، منتجاتك، المخزون).

🏪 <b>متجرنا</b>
تفاصيل المتجر وفروعه وقناته.

👤 <b>الملف الشخصي</b>
عرض بياناتك وتعديلها.

ℹ️ <b>حول البوت</b>
معلومات عامة ودليل الاستخدام.

━━━━━━━━━━━━━━━━━━━━

💡 <i>الأقسام اللي مش ظاهرة لك معناها إنها مش في صلاحياتك. تواصل مع الأدمن لو محتاجها.</i>
"""


SECTIONS_GUIDE_CLIENT = """
📚 <b>شرح الأقسام — عميل</b>

━━━━━━━━━━━━━━━━━━━━

🛍️ <b>المنتجات</b>
تصفح منتجات المتجر حسب الفئات.

🛒 <b>السلة</b>
عرض مشترياتك، تعديل الكميات، وإتمام الطلب.

🎁 <b>العروض</b>
استعرض العروض الخاصة اللي وصلت لك.

📦 <b>طلباتي</b>
تابع حالة طلباتك (نشطة، مكتملة، ملغاة).

📤 <b>دعوة الأصدقاء</b>
ادعُ أصحابك واحصل على نقاط عند أول طلب لهم.

👤 <b>الملف الشخصي</b>
عرض بياناتك وتعديل الاسم أو الهاتف أو العنوان.

📝 <b>الشكاوى</b>
تقديم شكوى جديدة أو متابعة شكاويك السابقة.

🎁 <b>نقاطي ومكافآتي</b>
متابعة رصيد نقاطك وسجل الحركات.

ℹ️ <b>حول البوت</b>
معلومات عامة ودليل الاستخدام.

🏪 <b>متجرنا</b>
تفاصيل المتجر وفروعه وصوره وقناته.

━━━━━━━━━━━━━━━━━━━━
"""


# ═══════════════════════════════════════════════════
#  Developer & Buy Bot
# ═══════════════════════════════════════════════════
DEVELOPER_INFO_TEXT = """
👨‍💻 <b>بيانات المطور</b>

<b>وسيم محمد | Waseem Mohamed</b>
<b>التخصص:</b> تطوير بوتات تليجرام الاحترافية

━━━━━━━━━━━━━━━━━━━━

<b>✍️ للشكاوى والملاحظات:</b>

لو واجهتك أي مشكلة، أو عندك اقتراح أو ملاحظة أو استفسار،
من فضلك تواصل مباشرة مع المطوّر على:
• 📱 <b>Telegram:</b> @WMWASEEM
• 💼 <b>LinkedIn:</b> <a href="https://linkedin.com/in/waseem-mohamed-491b15277">Waseem-Mohamed</a>

وسيتم مراجعة رسالتك والرد عليها في أقرب وقت ممكن 🙏

━━━━━━━━━━━━━━━━━━━━

😊 يسعدنا دائمًا خدمتكم وتلقي ملاحظاتكم لتطوير الخدمة.
"""


BUY_BOT_TEXT = """
🏪 <b>امتلك متجرك الإلكتروني الخاص على تليجرام</b>

احصل على نسخة كاملة وجاهزة من هذا البوت، وابدأ تشغيل متجرك الخاص خلال دقائق.

━━━━━━━━━━━━━━━━━━━━

<b>📦 ماذا ستحصل عليه؟</b>

1. لوحة تحكم متكاملة للأدمن
2. إدارة سهلة وسريعة للمنتجات والفئات
3. نظام طلبات متكامل مع تتبع لحظي للحالة
4. عروض ذكية تستهدف فئات محددة من العملاء
5. تقارير احترافية مدعومة برسوم بيانية
6. نظام كوبونات ومكافآت لتحفيز العملاء
7. محادثات مباشرة بين العملاء وفريق العمل
8. سجل محادثات كامل قابل للتصدير بصيغة HTML
9. تصنيف تلقائي للعملاء إلى شرائح (VIP / نشط / في خطر)
10. دعم طرق دفع متعددة (بنكي، محفظة، إلكتروني، أو نقدًا)

━━━━━━━━━━━━━━━━━━━━

💰 <b>الباقات والأسعار:</b>

🎁 <b>التجربة المجانية</b> — 25 كريدت شهريًا مجانًا
💼 <b>الباقة الأساسية</b> — $10 مقابل 500 كريدت
⭐ <b>الباقة الاحترافية</b> — $30 مقابل 2000 كريدت
👑 <b>باقة المؤسسات</b> — $50 مقابل 5000 كريدت

📌 <b>ملاحظة:</b> الكريدت الواحد = طلب واحد يتم الموافقة عليه، بغض النظر عن عدد المنتجات في الطلب.

━━━━━━━━━━━━━━━━━━━━

<b>📞 للطلب أو الاستفسار:</b>

تواصلوا مباشرة مع المطوّر:
📱 <b>تليجرام:</b> @WMWASEEM
"""


DEVELOPER_INFO_TEXT = to_rtl(DEVELOPER_INFO_TEXT)
BUY_BOT_TEXT = to_rtl(BUY_BOT_TEXT)
USAGE_GUIDE_ADMIN = to_rtl(USAGE_GUIDE_ADMIN)
USAGE_GUIDE_EMPLOYEE = to_rtl(USAGE_GUIDE_EMPLOYEE)
USAGE_GUIDE_CLIENT = to_rtl(USAGE_GUIDE_CLIENT)
SECTIONS_GUIDE_ADMIN = to_rtl(SECTIONS_GUIDE_ADMIN)
SECTIONS_GUIDE_EMPLOYEE = to_rtl(SECTIONS_GUIDE_EMPLOYEE)
SECTIONS_GUIDE_CLIENT = to_rtl(SECTIONS_GUIDE_CLIENT)


# ═══════════════════════════════════════════════════
#  Keyboards
# ═══════════════════════════════════════════════════
def _get_about_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 كيفية الاستخدام", callback_data="about:usage")],
        [InlineKeyboardButton(text="📚 شرح الأقسام", callback_data="about:sections")],
        [InlineKeyboardButton(text="👨‍💻 بيانات المطور", callback_data="about:developer")],
        [InlineKeyboardButton(text="🏪 إنشاء متجر خاص بك", callback_data="about:buy_bot")],
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")],
    ])


def _get_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="about:back")],
    ])


# ═══════════════════════════════════════════════════
#  Role Helpers
# ═══════════════════════════════════════════════════
def _resolve_role(user_id: int) -> str:
    user = get_user(user_id)
    if not user:
        return 'client'
    role = user.get('role') or 'client'
    if role in ('admin', 'employee', 'client'):
        return role
    return 'client'


def _get_usage_text(role: str) -> str:
    return {
        'admin': USAGE_GUIDE_ADMIN,
        'employee': USAGE_GUIDE_EMPLOYEE,
        'client': USAGE_GUIDE_CLIENT,
    }.get(role, USAGE_GUIDE_CLIENT)


def _get_sections_text(role: str) -> str:
    return {
        'admin': SECTIONS_GUIDE_ADMIN,
        'employee': SECTIONS_GUIDE_EMPLOYEE,
        'client': SECTIONS_GUIDE_CLIENT,
    }.get(role, SECTIONS_GUIDE_CLIENT)


# ═══════════════════════════════════════════════════
#  Render Helper
# ═══════════════════════════════════════════════════
async def _safe_render(event, text: str, markup=None):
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
            await msg.answer(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
        else:
            try:
                await msg.edit_text(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
            except Exception:
                await msg.answer(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)


# ═══════════════════════════════════════════════════
#  Handlers
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "about:usage")
async def show_usage(callback: types.CallbackQuery):
    role = _resolve_role(callback.from_user.id)
    await _safe_render(callback, _get_usage_text(role), _get_back_kb())
    await callback.answer()


@router.callback_query(F.data == "about:sections")
async def show_sections(callback: types.CallbackQuery):
    role = _resolve_role(callback.from_user.id)
    await _safe_render(callback, _get_sections_text(role), _get_back_kb())
    await callback.answer()


@router.callback_query(F.data == "about:developer")
async def show_developer_info(callback: types.CallbackQuery):
    await _safe_render(callback, DEVELOPER_INFO_TEXT, _get_back_kb())
    await callback.answer()


@router.callback_query(F.data == "about:buy_bot")
async def show_buy_bot_info(callback: types.CallbackQuery):
    await _safe_render(callback, BUY_BOT_TEXT, _get_back_kb())
    await callback.answer()


@router.callback_query(F.data == "about:back")
async def back_to_about_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await _safe_render(callback, get_bot_info_text(callback.from_user.id), _get_about_menu_kb())
    await callback.answer()