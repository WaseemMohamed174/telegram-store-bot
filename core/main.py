# main.py

"""
═══════════════════════════════════════════════════
طريقة التشغيل
═══════════════════════════════════════════════════
cd stores/<store_name>      # المجلد اللي فيه config.json
python3 ../../core/main.py
═══════════════════════════════════════════════════
"""

import sys
import os

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)


import json
import logging
from pathlib import Path

STORE_DIR = Path.cwd().resolve()
CONFIG_PATH = STORE_DIR / "config.json"

if not CONFIG_PATH.is_file():
    print(f"❌ config.json غير موجود في: {STORE_DIR}")
    print("📌 شغّل البوت من داخل مجلد المتجر: python /path/to/core/main.py")
    sys.exit(1)

try:
    CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
except Exception as e:
    print(f"❌ فشل قراءة config.json: {e}")
    sys.exit(1)

BOT_TOKEN = CONFIG.get("bot_token")
if not BOT_TOKEN:
    print("❌ bot_token مطلوب في config.json")
    sys.exit(1)

ADMIN_DATA = CONFIG.get("admin") or {}
if not ADMIN_DATA.get("user_id"):
    print("❌ admin.user_id مطلوب في config.json")
    sys.exit(1)

if not CONFIG.get("admin_group_id"):
    print("❌ admin_group_id مطلوب في config.json")
    sys.exit(1)

if not CONFIG.get("channel_id"):
    print("❌ channel_id مطلوب في config.json")
    sys.exit(1)

if not CONFIG.get("admin_password"):
    print("❌ admin_password مطلوب في config.json")
    sys.exit(1)

os.environ["STORE_DIR"] = str(STORE_DIR)
os.environ["STORE_CONFIG"] = json.dumps(CONFIG, ensure_ascii=False)


# ═══════════════════════════════════════════════════
#  LOGGING SETUP
# ═══════════════════════════════════════════════════
LOG_FILE = f"{STORE_DIR.name}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
    force=True,
)

logger = logging.getLogger("bot")


import asyncio
from aiogram import Bot, Dispatcher, F, types, BaseMiddleware
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from datetime import datetime, timedelta

from Anonymous import registration

from Admin.products import (
    display_product as display_admin_product,
    router as products_router
)
from Admin.offers import (
    router as offers_router,
    send_offer_to_channel,
    send_offer_to_clients,
    delete_offer_messages
)
from Admin.edit_product import router as edit_product_router
from Admin.categories import (
    router as categories_router,
    show_admin_category_from_message
)
from Admin.search import router as search_router
from Admin.payment_methods import router as payment_methods_router
from Admin.order_handling import router as order_handling_router
from Admin.complaints import router as complaints_router

from Admin.admins import router as admins_router
from Admin.employees import router as employees_router
from Admin.clients import router as clients_router
from Admin.segments import router as segments_router
from Admin.blocked import router as blocked_router

from Admin.reports import router as reports_router
from Admin.chat_logs import router as chat_logs_router

from Admin.reports_utils.chart_generator import (
    start_chart_worker,
    shutdown_chart_worker,
)

from Admin.coupons import router as coupons_router

from shared.profile import router as profile_router
from shared.about import router as about_router
from shared.store_info import router as store_info_router
from shared.main_menu import router as main_menu_router, send_welcome_message

from Client.client_products import (
    router as client_products_router,
    display_client_product,
    show_client_product_list,
)
from Client.client_offers import router as client_offers_router
from Client.client_search import router as client_search_router
from Client.client_orders import router as client_orders_router
from Client.client_complaints import router as client_complaints_router
from Client.client_reviews import router as client_reviews_router
from Client.chat_utils import hours_later_iso

from Chat.chat_router import router as chat_router

from database import (
    init_db,
    get_user,
    create_user,
    is_admin,
    is_employee,
    is_staff,
    get_product_by_id,
    get_due_scheduled_offers,
    update_offer_status,
    get_all_categories,
    get_expired_offers,
    update_offer_message_ids,
    update_user_field,
    decode_category_from_deeplink,
    get_pending_chat_sessions_past_deadline,
    get_postponed_chat_sessions_due,
    get_awaiting_both_sessions_past_deadline,
    update_chat_session,
    update_chat_session_status,
    get_setting,
    set_setting,
    get_session_subject_ar,
    get_abandoned_carts,
    mark_cart_reminded,
    get_employee_permissions,
    has_permission,
    get_all_employees,
    get_all_admins,
    get_complaints_by_status,
    get_low_stock_products,
    get_sales_report_data,
    get_active_orders,
    get_pending_orders_past_deadline,
    mark_order_staff_alerted,
    get_approved_orders_pending_reminder,
    mark_order_pending_reminder_sent,
    get_pending_chat_sessions_past_hours,
    has_chat_warning,
    add_chat_warning,
    check_and_apply_auto_ban,
)

from keyboards import LISTS, EMPLOYEE_LISTS, MAINLIST_NAME_TO_PERM

from shared.rtl import to_rtl


# ═══════════════════════════════════════════════════
#  MIDDLEWARE — PRIVATE CHAT ONLY
# ═══════════════════════════════════════════════════
class PrivateChatOnlyMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data: dict):
        if isinstance(event, types.Message) and event.chat.type != 'private':
            return

        user = getattr(event, 'from_user', None)
        if user:
            user_id = user.id
            db_user = get_user(user_id)
            if db_user:
                update_user_field(user_id, 'last_activity', datetime.now().isoformat())

                if db_user.get('role') == 'admin':
                    return await handler(event, data)

                check_and_apply_auto_ban(user_id)

                if db_user.get('is_blocked', 0) == 1 or get_user(user_id).get('is_blocked', 0) == 1:
                    if isinstance(event, types.Message):
                        await event.answer(to_rtl("⛔ تم حظرك من استخدام البوت."))
                    elif isinstance(event, types.CallbackQuery):
                        await event.answer(to_rtl("⛔ تم حظرك من استخدام البوت."), show_alert=True)
                    return

        return await handler(event, data)


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
dp.message.middleware(PrivateChatOnlyMiddleware())
dp.callback_query.middleware(PrivateChatOnlyMiddleware())


# ═══════════════════════════════════════════════════
#  EMPLOYEE REPORTS
# ═══════════════════════════════════════════════════
EMPLOYEE_REPORTS_MSG = to_rtl(
    "📊 <b>التقارير والإحصائيات</b>\n\n"
    "تقاريرك الخاصة فقط (ما قمت ببيعه وقبوله وتسليمه):\n\n"
    "💰 <b>تقرير المبيعات 💰</b>\n"
    "إجماليات المبيعات والطلبات اللي أنت وافقت عليها أو سلّمتها.\n\n"
    "📦 <b>تقرير المنتجات 📦</b>\n"
    "المنتجات الأكثر والأقل مبيعًا من قبلك.\n\n"
    "⏰ <b>أوقات الذروة ⏰</b>\n"
    "أكثر الأوقات ازدحامًا بالطلبات اللي تعاملت معاها.\n\n"
    "📉 <b>المخزون المنخفض 📉</b>\n"
    "المنتجات القريبة من النفاد التي تحتاج إعادة تعبئة."
)

EMPLOYEE_LISTS["التقارير 📊"] = (
    EMPLOYEE_REPORTS_MSG,
    InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="تقرير المبيعات 💰", callback_data="report:sales_report")],
        [InlineKeyboardButton(text="تقرير المنتجات 📦", callback_data="report:products_report")],
        [InlineKeyboardButton(text="أوقات الذروة ⏰", callback_data="report:peak_hours_report")],
        [InlineKeyboardButton(text="المخزون المنخفض 📉", callback_data="report:low_stock_report")],
        [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")],
    ])
)


# ═══════════════════════════════════════════════════
#  START COMMAND
# ═══════════════════════════════════════════════════
@dp.message(Command("start"))
async def start_cmd(message: types.Message, state: FSMContext):
    if message.chat.type != 'private':
        return

    args = message.text.split()
    payload = args[1] if len(args) > 1 else None
    user_id = message.from_user.id

    if payload and payload.startswith("product_"):
        try:
            product_id = int(payload[len("product_"):])
        except ValueError:
            product_id = None

        if product_id:
            product_info = get_product_by_id(product_id)
            if not product_info:
                await message.answer(to_rtl("⚠️ المنتج غير موجود."), parse_mode="HTML")
                return
            cat, pro, product_data = product_info

            user = get_user(user_id)
            if user and is_staff(user_id):
                await display_admin_product(message, cat, pro)
            else:
                if user is None:
                    create_user(user_id)
                if not product_data.get('is_active', True):
                    await message.answer(to_rtl("⚠️ هذا المنتج غير متاح حاليًا."), parse_mode="HTML")
                    return
                await display_client_product(message, cat, pro)
            return

    if payload and payload.startswith("category_"):
        encoded_cat = payload[len("category_"):]
        try:
            cat_name = decode_category_from_deeplink(encoded_cat)
        except Exception:
            cat_name = None

        if cat_name and cat_name in get_all_categories():
            user = get_user(user_id)
            if user is None:
                create_user(user_id)
            if is_staff(user_id):
                await show_admin_category_from_message(message, cat_name)
            else:
                await show_client_product_list(message, cat_name, edit=False)
        else:
            await message.answer(to_rtl("⚠️ الفئة غير موجودة."), parse_mode="HTML")
        return

    user = get_user(user_id)
    if user is None:
        create_user(user_id)
        user = get_user(user_id)

    await state.clear()

    role = (user.get('role') if user else 'client') or 'client'
    await send_welcome_message(
        message.bot,
        user_id,
        role=role,
        name=message.from_user.first_name,
    )


# ═══════════════════════════════════════════════════
#  MAIN LIST CALLBACK
# ═══════════════════════════════════════════════════
@dp.callback_query(F.data.startswith("MainList:"))
async def show_list_callback(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    name_list = callback.data.split(":", 1)[1]

    user = get_user(callback.from_user.id)
    is_employee_user = bool(user and user.get('role') == 'employee')

    if is_employee_user:
        required_perm = MAINLIST_NAME_TO_PERM.get(name_list)
        if required_perm and not has_permission(callback.from_user.id, required_perm):
            await callback.answer(to_rtl("⚠️ هذا القسم غير متاح لك."), show_alert=True)
            return
        msg, keyboard = EMPLOYEE_LISTS.get(name_list, LISTS.get(name_list))
    else:
        msg, keyboard = LISTS.get(name_list, (None, None))

    if msg is None:
        await callback.answer(to_rtl("⚠️ القسم غير متاح."), show_alert=True)
        return

    m = callback.message
    has_media = bool(m.photo or m.video or m.document or m.animation or m.audio or m.voice or m.sticker)
    if has_media:
        try:
            await m.delete()
        except Exception:
            pass
        await m.answer(msg, reply_markup=keyboard, parse_mode="HTML")
    else:
        try:
            await m.edit_text(msg, reply_markup=keyboard, parse_mode="HTML")
        except Exception:
            await m.answer(msg, reply_markup=keyboard, parse_mode="HTML")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  ROUTERS
# ═══════════════════════════════════════════════════
dp.include_router(main_menu_router)

dp.include_router(registration.router)

dp.include_router(edit_product_router)
dp.include_router(categories_router)
dp.include_router(products_router)
dp.include_router(search_router)
dp.include_router(payment_methods_router)
dp.include_router(order_handling_router)
dp.include_router(offers_router)
dp.include_router(complaints_router)
dp.include_router(coupons_router)

dp.include_router(admins_router)
dp.include_router(employees_router)
dp.include_router(clients_router)
dp.include_router(segments_router)
dp.include_router(blocked_router)
dp.include_router(reports_router)
dp.include_router(chat_logs_router)
dp.include_router(about_router)
dp.include_router(store_info_router)

dp.include_router(profile_router)

dp.include_router(client_products_router)
dp.include_router(client_search_router)
dp.include_router(client_orders_router)
dp.include_router(client_complaints_router)
dp.include_router(client_offers_router)
dp.include_router(client_reviews_router)

dp.include_router(chat_router)


# ═══════════════════════════════════════════════════
#  CHAT SCHEDULER TICK
# ═══════════════════════════════════════════════════
async def chat_scheduler_tick():
    now = datetime.now().isoformat()

    try:
        pending_timeout = get_pending_chat_sessions_past_deadline(now)
        for s in pending_timeout:
            client = get_user(s['client_user_id'])
            staff = get_user(s['staff_user_id'])
            client_name = (client.get('name') if client else None) or f"ID:{s['client_user_id']}"
            staff_name = (staff.get('name') if staff else None) or f"ID:{s['staff_user_id']}"
            subject = get_session_subject_ar(s)

            admin_group_id = get_setting('admin_group_id')
            if admin_group_id:
                try:
                    text = to_rtl(
                        f"⚠️ <b>تنبيه إداري</b>\n\n"
                        f"👨‍💼 الموظف: <b>{staff_name}</b> (ID: {s['staff_user_id']})\n"
                        f"👤 العميل: <b>{client_name}</b> (ID: {s['client_user_id']})\n"
                        f"📦 <b>{subject}</b>\n\n"
                        f"📌 لم يستجب الموظف لطلب المحادثة منذ 24 ساعة.\n"
                        f"🕐 الطلب من: <b>{s['initiator']}</b>"
                    )
                    await bot.send_message(int(admin_group_id), text, parse_mode="HTML")
                except Exception as e:
                    logger.warning(f"فشل تنبيه الجروب: {e}")

            update_chat_session_status(s['id'], 'timeout_alerted')
    except Exception as e:
        logger.warning(f"chat_scheduler_tick pending: {e}")

    try:
        postponed_due = get_postponed_chat_sessions_due(now)
        for s in postponed_due:
            update_chat_session(
                s['id'],
                status='awaiting_both',
                staff_approved_resume=0,
                client_approved_resume=0,
                deadline=hours_later_iso(24),
            )
            kb_text = to_rtl(
                f"⏰ <b>انتهى وقت التأجيل</b>\n"
                f"الطلب: #{s['order_id']}\n\n"
                f"هل أنت جاهز لاستئناف المحادثة؟"
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="✅ جاهز أستأنف",
                    callback_data=f"chat_resume_accept:{s['id']}"
                )],
                [InlineKeyboardButton(
                    text="⏸️ تأجيل تاني",
                    callback_data=f"chat_postpone:{s['id']}"
                )]
            ])
            for uid in (s['client_user_id'], s['staff_user_id']):
                try:
                    await bot.send_message(uid, kb_text, reply_markup=kb, parse_mode="HTML")
                except Exception as e:
                    logger.warning(f"فشل إشعار {uid}: {e}")
    except Exception as e:
        logger.warning(f"chat_scheduler_tick postponed: {e}")

    try:
        stuck = get_awaiting_both_sessions_past_deadline(now)
        for s in stuck:
            client = get_user(s['client_user_id'])
            staff = get_user(s['staff_user_id'])
            client_name = (client.get('name') if client else None) or f"ID:{s['client_user_id']}"
            staff_name = (staff.get('name') if staff else None) or f"ID:{s['staff_user_id']}"

            admin_group_id = get_setting('admin_group_id')
            if admin_group_id:
                try:
                    text = to_rtl(
                        f"⚠️ <b>تنبيه إداري</b>\n\n"
                        f"👤 العميل: <b>{client_name}</b>\n"
                        f"👨‍💼 الموظف: <b>{staff_name}</b>\n"
                        f"📦 الطلب: <b>#{s['order_id']}</b>\n\n"
                        f"📌 لم يتفق الطرفان على استئناف المحادثة منذ 24 ساعة.\n"
                        f"الحالة الحالية: <b>awaiting_both</b>"
                    )
                    await bot.send_message(int(admin_group_id), text, parse_mode="HTML")
                except Exception as e:
                    logger.warning(f"فشل تنبيه الجروب: {e}")

            update_chat_session_status(s['id'], 'stuck_alerted')
    except Exception as e:
        logger.warning(f"chat_scheduler_tick awaiting: {e}")


# ═══════════════════════════════════════════════════
#  ABANDONED CARTS TICK
# ═══════════════════════════════════════════════════
async def abandoned_carts_tick(bot: Bot):
    try:
        hours_threshold = int(get_setting('abandoned_cart_hours') or 24)
        max_reminders = int(get_setting('abandoned_cart_max_reminders') or 2)
    except (ValueError, TypeError):
        hours_threshold, max_reminders = 24, 2

    try:
        carts = get_abandoned_carts(hours_threshold, max_reminders)
    except Exception as e:
        logger.warning(f"abandoned_carts_tick fetch: {e}")
        return

    for c in carts:
        user_id = c['user_id']
        cart_id = c['cart_id']
        cart_name = c.get('cart_name') or 'سلتك'
        items_count = c.get('items_count', 0)
        total_value = c.get('total_value', 0)
        total_quantity = c.get('total_quantity', 0)
        reminder_count = c.get('reminder_count', 0)

        if reminder_count == 0:
            header = "🛒 <b>لسه فاكر سلتك؟</b>"
            body = "لاحظنا إنك سبت شوية منتجات في سلتك من غير ما تكمل الطلب."
        else:
            header = "🛒 <b>تذكير أخير!</b>"
            body = "سلتك لسه مستنياك، والمنتجات اللي فيها ممكن تخلص في أي وقت."

        text = to_rtl(
            f"{header}\n\n"
            f"{body}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🛒 <b>السلة:</b> {cart_name}\n"
            f"📦 <b>عدد المنتجات:</b> {items_count}\n"
            f"🔢 <b>إجمالي القطع:</b> {total_quantity}\n"
            f"💰 <b>الإجمالي الحالي:</b> <b>{total_value:.2f}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"تحب نكمل الطلب؟ اضغط الزر أدناه 👇"
        )

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="🛒 فتح السلة وإكمال الطلب",
                callback_data=f"abandoned_open:{cart_id}"
            )],
            [InlineKeyboardButton(
                text="🔕 إيقاف التذكيرات لهذه السلة",
                callback_data=f"abandoned_stop:{cart_id}"
            )],
        ])

        try:
            await bot.send_message(
                chat_id=user_id,
                text=text,
                reply_markup=kb,
                parse_mode="HTML"
            )
            mark_cart_reminded(cart_id)
        except Exception as e:
            logger.warning(f"failed to send abandoned cart reminder to {user_id}: {e}")


# ═══════════════════════════════════════════════════
#  DAILY DIGEST TICK
# ═══════════════════════════════════════════════════
async def daily_digest_tick(bot: Bot):
    now = datetime.now()
    if now.hour != 9:
        return

    today = now.strftime("%Y-%m-%d")
    last = get_setting('last_daily_digest_date')
    if last == today:
        return
    set_setting('last_daily_digest_date', today)

    yesterday = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day_before = yesterday - timedelta(days=1)

    try:
        yesterday_data = get_sales_report_data(
            yesterday.isoformat(),
            yesterday.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        )
        day_before_data = get_sales_report_data(
            day_before.isoformat(),
            day_before.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
        )
    except Exception as e:
        logger.warning(f"daily_digest sales fetch error: {e}")
        yesterday_data = {'total_sales': 0}
        day_before_data = {'total_sales': 0}

    yesterday_sales = yesterday_data['total_sales']
    day_before_sales = day_before_data['total_sales']

    change_str = ""
    if day_before_sales > 0:
        pct = ((yesterday_sales - day_before_sales) / day_before_sales) * 100
        arrow = "⬆️" if pct >= 0 else "⬇️"
        change_str = f" ({arrow} {abs(pct):.0f}% مقارنة باليوم السابق)"
    elif yesterday_sales > 0:
        change_str = " (⬆️ لا توجد مبيعات بالأمس الأول)"

    try:
        active_orders = get_active_orders()
    except Exception:
        active_orders = []
    pending_count = len([o for o in active_orders if o['status'] == 'pending'])

    try:
        new_complaints = get_complaints_by_status('new')
    except Exception:
        new_complaints = []

    try:
        low_stock = get_low_stock_products()
    except Exception:
        low_stock = []

    admins = get_all_admins()
    if not admins:
        return

    for admin in admins:
        admin_name = admin.get('name') or 'أدمن'

        lines = [
            f"صباح الخير يا <b>{admin_name}</b> 👋",
            "",
            "━━━━━━━━━━━━━━━━━━━━",
            f"💰 <b>مبيعات أمس:</b> {yesterday_sales:,.2f} جنيه{change_str}",
            f"📦 <b>طلبات نشطة:</b> {len(active_orders)} (منها {pending_count} بانتظار الموافقة)",
            f"📝 <b>شكاوى جديدة:</b> {len(new_complaints)}",
        ]

        if low_stock:
            lines.append(f"📉 <b>منتجات وصلت للحد الأدنى ({len(low_stock)}):</b>")
            for p in low_stock[:10]:
                lines.append(f"   • {p['name']} — متبقي: {p['quantity']}")
            if len(low_stock) > 10:
                lines.append(f"   <i>... و{len(low_stock) - 10} منتجات أخرى</i>")
        else:
            lines.append("📉 <b>المخزون:</b> ✅ لا توجد منتجات منخفضة")

        lines.append("━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        lines.append("🌟 يوم موفق!")

        try:
            await bot.send_message(
                admin['user_id'],
                to_rtl("\n".join(lines)),
                parse_mode="HTML"
            )
        except Exception as e:
            logger.warning(f"daily_digest_tick send error for {admin['user_id']}: {e}")


# ═══════════════════════════════════════════════════
#  STAFF RESPONSE ALERTS TICK
# ═══════════════════════════════════════════════════
async def staff_response_alerts_tick(bot: Bot):
    try:
        hours = int(get_setting('staff_alert_hours') or 1)
    except (ValueError, TypeError):
        hours = 1

    staff_ids = set()
    try:
        for a in get_all_admins():
            staff_ids.add(a['user_id'])
    except Exception as e:
        logger.warning(f"get_all_admins error: {e}")

    try:
        for e in get_all_employees():
            staff_ids.add(e['user_id'])
    except Exception as e:
        logger.warning(f"get_all_employees error: {e}")

    if not staff_ids:
        return

    try:
        pending_orders = get_pending_orders_past_deadline(hours)
    except Exception as e:
        logger.warning(f"get_pending_orders_past_deadline error: {e}")
        pending_orders = []

    for order in pending_orders:
        client = get_user(order['user_id'])
        client_name = (client.get('name') if client else None) or f"ID:{order['user_id']}"
        text = to_rtl(
            f"⚠️ <b>تنبيه: طلب بانتظار الموافقة</b>\n\n"
            f"📦 <b>الطلب:</b> #{order['id']}\n"
            f"👤 <b>العميل:</b> {client_name}\n"
            f"💰 <b>الإجمالي:</b> {order['total_price']:.2f}\n"
            f"🕐 <b>منتظر منذ:</b> {hours}+ ساعة\n\n"
            f"من فضلك راجع الطلب في أقرب وقت."
        )
        for uid in staff_ids:
            try:
                await bot.send_message(uid, text, parse_mode="HTML")
            except Exception as e:
                logger.warning(f"staff alert to {uid} failed: {e}")
        try:
            mark_order_staff_alerted(order['id'])
        except Exception as e:
            logger.warning(f"mark_order_staff_alerted error: {e}")

    try:
        pending_sessions = get_pending_chat_sessions_past_hours(hours)
    except Exception as e:
        logger.warning(f"get_pending_chat_sessions_past_hours error: {e}")
        pending_sessions = []

    for s in pending_sessions:
        staff_id = s['staff_user_id']
        try:
            if has_chat_warning(staff_id, s['id'], 'staff_slow_response'):
                continue
        except Exception:
            pass

        client = get_user(s['client_user_id'])
        client_name = (client.get('name') if client else None) or f"ID:{s['client_user_id']}"
        subject = get_session_subject_ar(s)
        text = to_rtl(
            f"⚠️ <b>تنبيه: محادثة بانتظار ردّك</b>\n\n"
            f"📦 <b>{subject}</b>\n"
            f"👤 <b>العميل:</b> {client_name}\n"
            f"🕐 <b>منتظر منذ:</b> {hours}+ ساعة\n\n"
            f"من فضلك افتح المحادثة ورد على العميل."
        )
        try:
            await bot.send_message(staff_id, text, parse_mode="HTML")
            add_chat_warning(staff_id, s['id'], 'staff_slow_response')
        except Exception as e:
            logger.warning(f"staff chat alert failed for {staff_id}: {e}")


# ═══════════════════════════════════════════════════
#  PENDING ORDER REMINDERS TICK
# ═══════════════════════════════════════════════════
async def pending_order_reminders_tick(bot: Bot):
    try:
        hours = int(get_setting('pending_order_reminder_hours') or 48)
    except (ValueError, TypeError):
        hours = 48

    try:
        orders = get_approved_orders_pending_reminder(hours)
    except Exception as e:
        logger.warning(f"get_approved_orders_pending_reminder error: {e}")
        return

    for order in orders:
        client_id = order['user_id']
        text = to_rtl(
            f"👋 <b>مرحباً، طلبك رقم #{order['id']} ما زال قيد التجهيز.</b>\n\n"
            f"لأي استفسار يمكنك التواصل مع الموظف من هنا 💬"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💬 فتح محادثة مع الموظف", callback_data=f"chat_open:{order['id']}")]
        ])
        try:
            await bot.send_message(client_id, text, reply_markup=kb, parse_mode="HTML")
            mark_order_pending_reminder_sent(order['id'])
        except Exception as e:
            logger.warning(f"pending reminder failed for order {order['id']}: {e}")


# ═══════════════════════════════════════════════════
#  SCHEDULER
# ═══════════════════════════════════════════════════
async def scheduler():
    while True:
        now = datetime.now().isoformat()
        due_offers = get_due_scheduled_offers(now)
        for offer in due_offers:
            try:
                if offer['type'] == 'public':
                    success, channel_msg_id = await send_offer_to_channel(bot, offer)
                    client_msg_ids = []
                else:
                    success, client_msg_ids = await send_offer_to_clients(bot, offer)
                    channel_msg_id = None
                if success:
                    update_offer_message_ids(offer['id'], channel_msg_id, client_msg_ids)
                    update_offer_status(offer['id'], 'active')
            except Exception as e:
                logger.error(f"Error sending scheduled offer {offer['id']}: {e}")

        expired_offers = get_expired_offers(now)
        for offer in expired_offers:
            try:
                await delete_offer_messages(bot, offer)
                update_offer_status(offer['id'], 'deleted')
            except Exception as e:
                logger.error(f"Error deleting expired offer {offer['id']}: {e}")

        await chat_scheduler_tick()
        await abandoned_carts_tick(bot)

        try:
            await daily_digest_tick(bot)
        except Exception as e:
            logger.warning(f"daily_digest_tick error: {e}")

        try:
            await staff_response_alerts_tick(bot)
        except Exception as e:
            logger.warning(f"staff_response_alerts_tick error: {e}")

        try:
            await pending_order_reminders_tick(bot)
        except Exception as e:
            logger.warning(f"pending_order_reminders_tick error: {e}")

        await asyncio.sleep(60)


# ═══════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════
async def main():
    logger.info(f"🚀 بدء تشغيل البوت — المتجر: {STORE_DIR.name}")
    logger.info(f"📄 ملف اللوج: {LOG_FILE}")

    init_db()
    start_chart_worker()

    asyncio.create_task(scheduler())

    try:
        await dp.start_polling(bot)
    finally:
        shutdown_chart_worker()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("👋 تم إيقاف البوت يدويًا")
    except Exception as e:
        logger.exception(f"💥 خطأ فادح في التشغيل: {e}")
        raise
