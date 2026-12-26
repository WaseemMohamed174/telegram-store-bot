# Admin/offers.py

import base64
import io
from datetime import datetime, timedelta
import asyncio

from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BufferedInputFile,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    create_offer,
    get_offer_by_id,
    get_offers_for_display,
    update_offer_status,
    update_offer_message_ids,
    get_all_clients,
    get_product_by_id,
    get_all_categories,
    get_products_by_category,
    get_product_id_by_name,
    filter_clients_by_criteria,
    get_setting,
    get_user,
    is_staff,
    encode_category_for_deeplink,
    get_all_segments,
    get_segment,
    get_segment_clients,
    save_media_bulk,
    get_media,
    delete_media_by_owner,
    get_connection,
)

from shared.moderation import guard_text, REJECTION_MSG
from Admin.products import _restore_main_keyboard
from shared.permissions import require_perm
from shared.fuzzy import fuzzy_filter
from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.search_sort import build_sort_keyboard, SORT_DATE, sort_by_date, show_search_prompt
from shared.safe_render import safe_render_or_edit

router = Router()

BACK_CB = "MainList:العروض 🎁"
VIDEOS_DONE_TEXT = "تم الانتهاء من ارسال الصور و الفيديوهات"
HOURS = ['الفجر', 'الظهر', 'العصر', 'المغرب', 'العشاء']
PER_PAGE_USERS = 5
PER_PAGE_OFFERS = 5
DEFAULT_SORT = "newest"


class OfferStates(StatesGroup):
    waiting_for_schedule = State()
    waiting_for_schedule_time = State()
    waiting_for_text = State()
    waiting_for_description = State()
    waiting_for_media_choice = State()
    waiting_for_media = State()
    waiting_for_product_choice = State()
    waiting_for_product_selection = State()
    waiting_for_confirmation = State()
    waiting_for_duration = State()
    waiting_for_criteria_selection = State()
    waiting_for_gender_criteria = State()
    waiting_for_avg_price_min = State()
    waiting_for_avg_price_max = State()
    waiting_for_purchase_rate_min = State()
    waiting_for_purchase_rate_max = State()
    waiting_for_purchase_hours = State()
    waiting_for_specific_users = State()
    waiting_for_segment_selection = State()


class OfferActions(StatesGroup):
    waiting_for_search = State()


offer_media_done_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=VIDEOS_DONE_TEXT)]],
    resize_keyboard=True,
    one_time_keyboard=True,
)


AVAILABLE_CRITERIA = [
    {"id": "gender", "name": "الجنس (رجل/امرأة)"},
    {"id": "avg_price", "name": "متوسط سعر الشراء"},
    {"id": "purchase_rate", "name": "معدل الشراء (آخر شهرين)"},
    {"id": "purchase_hours", "name": "ساعة الشراء"},
    {"id": "specific_users", "name": "تحديد المستخدمين بالاسم"},
    {"id": "segment", "name": "استخدام شريحة محفوظة"},
]

CRITERIA_ORDER = ['gender', 'avg_price', 'purchase_rate', 'purchase_hours', 'specific_users', 'segment']


def chunk_list(items, chunk_size=2):
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


# ═══════════════════════════════════════════════════
#  Media Helpers
# ═══════════════════════════════════════════════════
def _make_input_file(media_row: dict) -> BufferedInputFile:
    file_name = media_row.get('file_name') or f"media_{media_row['id']}"
    if not any(file_name.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.mp4', '.webm', '.gif')):
        ext = '.mp4' if media_row.get('media_type') == 'video' else '.jpg'
        file_name = f"{file_name}{ext}"
    return BufferedInputFile(file=media_row['data'], filename=file_name)


async def _download_bytes(bot, file_id: str):
    try:
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        return buf.getvalue()
    except Exception as e:
        print(f"⚠️ فشل تحميل {file_id}: {e}")
        return None


def _get_offer_media_ids(offer: dict) -> list:
    return offer.get('media', []) or []


# ═══════════════════════════════════════════════════
#  Offer Content Builders
# ═══════════════════════════════════════════════════
def build_offer_caption(offer: dict) -> str:
    caption = offer['text']
    if offer.get('description'):
        caption += f"\n\n📝 <b>الوصف:</b>\n{offer['description']}"
    return caption


def build_offer_keyboard(offer: dict, bot_username: str, is_private: bool = False) -> InlineKeyboardMarkup:
    rows = []

    for pid in offer.get('products', [])[:3]:
        product_info = get_product_by_id(pid)
        if not product_info:
            continue
        _, pro, _ = product_info
        if is_private:
            rows.append([InlineKeyboardButton(text=f"🛒 {pro}", callback_data=f"offer_product:{offer['id']}:{pid}")])
        else:
            deep_link = f"https://t.me/{bot_username}?start=product_{pid}"
            rows.append([InlineKeyboardButton(text=f"🛒 {pro}", url=deep_link)])

    for cat_name in offer.get('categories', [])[:3]:
        if is_private:
            rows.append([InlineKeyboardButton(text=f"📂 فئة {cat_name}", callback_data=f"offer_category:{offer['id']}:{cat_name}")])
        else:
            safe_cat = encode_category_for_deeplink(cat_name)
            deep_link = f"https://t.me/{bot_username}?start=category_{safe_cat}"
            rows.append([InlineKeyboardButton(text=f"📂 فئة {cat_name}", url=deep_link)])

    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def send_offer_in_product_style(bot: Bot, chat_id: int, offer: dict, is_private: bool = False):
    media_ids = _get_offer_media_ids(offer)
    caption = build_offer_caption(offer)
    bot_username = (await bot.me()).username
    markup = build_offer_keyboard(offer, bot_username, is_private=is_private)

    first_media = get_media(media_ids[0]) if media_ids else None

    if not first_media:
        msg = await bot.send_message(chat_id=chat_id, text=caption, reply_markup=markup, parse_mode="HTML")
        return msg.message_id

    file = _make_input_file(first_media)

    if first_media['media_type'] == 'video':
        msg = await bot.send_video(chat_id=chat_id, video=file, caption=caption, reply_markup=markup, parse_mode="HTML")
    else:
        msg = await bot.send_photo(chat_id=chat_id, photo=file, caption=caption, reply_markup=markup, parse_mode="HTML")
    return msg.message_id


async def send_offer_to_channel(bot: Bot, offer: dict):
    channel_id_str = get_setting('channel_id')
    if not channel_id_str:
        return False, None
    try:
        msg_id = await send_offer_in_product_style(bot, int(channel_id_str), offer, is_private=False)
        return True, msg_id
    except Exception as e:
        print(f"Error sending offer to channel: {e}")
        return False, None


async def send_offer_to_clients(bot: Bot, offer: dict):
    criteria = offer.get('target_criteria', {})

    if criteria.get('segment_id'):
        clients = get_segment_clients(criteria['segment_id'])
    elif criteria.get('specific_user_ids'):
        clients = [
            u for uid in criteria['specific_user_ids']
            if (u := get_user(uid)) and u.get('role') == 'client'
        ]
    elif criteria:
        clients = filter_clients_by_criteria(criteria)
    else:
        clients = get_all_clients()

    sent_messages = []
    for client in clients:
        try:
            msg_id = await send_offer_in_product_style(bot, client['user_id'], offer, is_private=True)
            sent_messages.append({"user_id": client['user_id'], "message_id": msg_id})
        except Exception as e:
            print(f"Could not send offer {offer['id']} to user {client['user_id']}: {e}")
    return True, sent_messages


# ═══════════════════════════════════════════════════
#  Active Offers List
# ═══════════════════════════════════════════════════
def _filter_offers_by_query(offers: list, query: str) -> list:
    return fuzzy_filter(offers, query, ['id', 'text', 'description'])


async def show_active_offers(event, edit: bool = False, page: int = 0,
                              sort_by: str = DEFAULT_SORT, query: str = None):
    offers = get_offers_for_display()

    offers = _filter_offers_by_query(offers, query)
    offers = sort_by_date(offers, sort_by, date_key='created_at')

    def _icon(o):
        if o['status'] == 'active':
            return "🟢"
        if o['status'] == 'draft' and o['schedule_type'] == 'scheduled':
            return "⏳"
        return "⚪"

    total = len(offers)
    total_pages = (total + PER_PAGE_OFFERS - 1) // PER_PAGE_OFFERS if total else 1
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE_OFFERS
    items = offers[start:start + PER_PAGE_OFFERS]

    text = (
        "📢 <b>العروض النشطة والمجدولة</b>\n\n"
        "العرض هو رسالة ترويجية بتوصل للعملاء (عام في القناة، أو خاص لشريحة محددة).\n\n"
        "🟢 <b>نشط</b> — العرض اتنشر وشغال حاليًا.\n"
        "⏳ <b>مجدول</b> — العرض في انتظار وقت النشر المحدد.\n"
        "⚪ <b>أخرى</b> — حالة أخرى (منتهي / ملغي).\n\n"
    )

    if query:
        text += f"🔍 <b>بحث:</b> <code>{query}</code>\n📊 <b>النتائج:</b> {total}"
    elif not offers:
        text += "📭 <i>لا توجد عروض نشطة أو مجدولة حاليًا.</i>"
    else:
        text += f"📊 <b>إجمالي العروض:</b> {total}"
        if total_pages > 1:
            text += f"\n📄 صفحة {page + 1}/{total_pages}"

    item_buttons = [
        (
            f"{_icon(o)} عرض #{o['id']} — {'عام' if o['type'] == 'public' else 'خاص'}",
            f"offer_details:{o['id']}",
        )
        for o in items
    ]

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=2,
        prev_cb=f"offer_page:{sort_by}:{page - 1}" if page > 0 else None,
        next_cb=f"offer_page:{sort_by}:{page + 1}" if page < total_pages - 1 else None,
        search_cb="offers_search",
        sort_cb="offers_sort",
        back_cb=BACK_CB,
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 بحث", callback_data="offers_search"),
            InlineKeyboardButton(text="🔽 فرز", callback_data="offers_sort"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)]
    ])

    await safe_render_or_edit(event, text, markup, edit=edit)


@router.callback_query(F.data == "العروض النشطة 🟢:A")
@require_perm("offers")
async def active_offers_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_active_offers(callback, edit=True)


@router.callback_query(F.data == "back_to_active_offers")
async def back_to_active_offers_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_active_offers(callback, edit=True)


@router.callback_query(F.data.startswith("offer_page:"))
async def offer_page_handler(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    if len(parts) == 3:
        sort_by = parts[1]
        try:
            page = int(parts[2])
        except ValueError:
            sort_by = DEFAULT_SORT
            page = int(parts[1])
    else:
        sort_by = DEFAULT_SORT
        page = int(parts[1])
    await show_active_offers(callback, edit=True, page=page, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Offers Search
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "offers_search")
async def offers_search_prompt(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(OfferActions.waiting_for_search)
    await show_search_prompt(
        callback,
        "أدخل رقم العرض أو جزء من نصه أو وصفه:",
        cancel_cb="offers_search_cancel",
    )


@router.message(OfferActions.waiting_for_search)
async def offers_search_process(message: types.Message, state: FSMContext):
    query = (message.text or '').strip()
    await state.clear()
    if not query:
        await message.answer("⚠️ أرسل نصاً للبحث.")
        await show_active_offers(message, edit=False)
        return
    await show_active_offers(message, edit=False, query=query)


@router.callback_query(F.data == "offers_search_cancel")
async def offers_search_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_active_offers(callback, edit=True)


# ═══════════════════════════════════════════════════
#  Offers Sort
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "offers_sort")
async def offers_sort_handler(callback: types.CallbackQuery):
    kb = build_sort_keyboard(SORT_DATE, "offers_sort_by", "offers_back_to_list")
    await callback.message.edit_text("⏬ <b>اختر طريقة الفرز:</b>", reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "offers_back_to_list")
async def offers_back_to_list(callback: types.CallbackQuery):
    await show_active_offers(callback, edit=True)


@router.callback_query(F.data.startswith("offers_sort_by:"))
async def offers_sort_by_handler(callback: types.CallbackQuery):
    sort_by = callback.data.split(":")[1]
    await show_active_offers(callback, edit=True, sort_by=sort_by)


# ═══════════════════════════════════════════════════
#  Offer Start (Public / Private)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "إنشاء عرض عام ➕:A")
@require_perm("offers")
async def start_public_offer(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(offer_type='public')
    await state.set_state(OfferStates.waiting_for_schedule)
    await ask_schedule(callback, state)


@router.callback_query(F.data == "إنشاء عرض خاص ⭐:A")
@require_perm("offers")
async def start_private_offer(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(offer_type='private')
    await state.set_state(OfferStates.waiting_for_criteria_selection)
    await show_criteria_selection(callback, state)


# ═══════════════════════════════════════════════════
#  Schedule
# ═══════════════════════════════════════════════════
async def ask_schedule(event, state):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⚡ مباشر", callback_data="schedule_immediate"),
            InlineKeyboardButton(text="⏰ مجدول", callback_data="schedule_scheduled"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data=BACK_CB)],
    ])
    text = to_rtl(
        "🕐 <b>اختر توقيت نشر العرض:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ <b>مباشر</b>\n"
        "العرض هيتنشر فوراً للعملاء المستهدفين أو القناة.\n\n"
        "⏰ <b>مجدول</b>\n"
        "حدّد وقت وتاريخ معيّن، والبوت هينشر العرض تلقائياً في الوقت ده.\n"
        "مناسب للعروض الليلية أو المناسبات.\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(OfferStates.waiting_for_schedule, F.data.startswith("schedule_"))
async def process_schedule(callback: types.CallbackQuery, state: FSMContext):
    schedule_type = callback.data.split("_")[1]
    await state.update_data(schedule_type=schedule_type)

    if schedule_type == 'scheduled':
        min_allowed_str = (datetime.now() + timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")
        await state.set_state(OfferStates.waiting_for_schedule_time)
        await callback.message.edit_text(
            to_rtl(
                f"⏰ أرسل وقت الإرسال بالصيغة:\n`YYYY-MM-DD HH:MM`\n\n"
                f"مثال (الحد الأدنى المسموح): `{min_allowed_str}`"
            ),
            parse_mode="Markdown",
        )
    else:
        await state.set_state(OfferStates.waiting_for_text)
        await callback.message.edit_text(to_rtl("✏️ أرسل عنوان العرض:"), parse_mode="HTML")
    await callback.answer()


@router.message(OfferStates.waiting_for_schedule_time)
async def process_schedule_time(message: types.Message, state: FSMContext):
    min_allowed = datetime.now() + timedelta(minutes=1)
    min_allowed_str = min_allowed.strftime("%Y-%m-%d %H:%M")

    try:
        dt = datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer(to_rtl("⚠️ صيغة غير صحيحة. استخدم: `YYYY-MM-DD HH:MM`"), parse_mode="Markdown")
        return

    if dt < min_allowed:
        await message.answer(
            to_rtl(
                f"⛔ الوقت المحدد قريب جدًا.\n"
                f"الحد الأدنى المسموح هو: `{min_allowed_str}`"
            ),
            parse_mode="Markdown",
        )
        return

    await state.update_data(schedule_time=dt.isoformat())
    await state.set_state(OfferStates.waiting_for_duration)
    await message.answer(
        to_rtl(
            "⏳ كم مدة العرض بعد الإرسال؟\n"
            "أرسل المدة بالدقائق (مثال: 60) أو أرسل 0 لعدم الانتهاء التلقائي."
        ),
        parse_mode="HTML",
    )


@router.message(OfferStates.waiting_for_duration)
async def process_duration(message: types.Message, state: FSMContext):
    try:
        duration_minutes = int(message.text.strip())
        if duration_minutes < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا غير سالب."), parse_mode="HTML")
        return

    data = await state.get_data()
    schedule_time = data['schedule_time']
    end_time = None
    if duration_minutes > 0:
        end_time = (datetime.fromisoformat(schedule_time) + timedelta(minutes=duration_minutes)).isoformat()

    await state.update_data(end_time=end_time)
    await state.set_state(OfferStates.waiting_for_text)
    await message.answer(to_rtl("✏️ أرسل عنوان العرض:"), parse_mode="HTML")


# ═══════════════════════════════════════════════════
#  Text & Description
# ═══════════════════════════════════════════════════
@router.message(OfferStates.waiting_for_text)
async def process_offer_text(message: types.Message, state: FSMContext):
    text = message.text.strip()
    if not text:
        await message.answer(to_rtl("⚠️ عنوان العرض لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return

    if not await guard_text(message.bot, message.from_user.id, text, "إنشاء عرض"):
        await message.answer(to_rtl(REJECTION_MSG), parse_mode="HTML")
        return

    await state.update_data(offer_text=text)
    await state.set_state(OfferStates.waiting_for_description)
    await message.answer(
        to_rtl(
            "📝 أرسل وصف العرض (النص الكامل للعرض).\n"
            "يمكنك تخطي هذه الخطوة بالضغط على زر (تخطي) أدناه."
        ),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ تخطي", callback_data="skip_description")]
        ]),
        parse_mode="HTML",
    )


@router.callback_query(OfferStates.waiting_for_description, F.data == "skip_description")
async def skip_description(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(offer_description="")
    await _ask_media_choice(callback.message, state)
    await callback.answer()


@router.message(OfferStates.waiting_for_description)
async def process_offer_description(message: types.Message, state: FSMContext):
    text = message.text.strip()

    if not await guard_text(message.bot, message.from_user.id, text, "إنشاء عرض"):
        await message.answer(to_rtl(REJECTION_MSG), parse_mode="HTML")
        return

    await state.update_data(offer_description=text)
    await _ask_media_choice(message, state)


async def _ask_media_choice(message: types.Message, state: FSMContext):
    await state.set_state(OfferStates.waiting_for_media_choice)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼️ إضافة صور/فيديو", callback_data="media_yes")],
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="media_no")],
    ])
    await message.answer(
        to_rtl(
            "هل تريد إضافة صور أو فيديوهات للعرض؟\n"
            "يمكنك إرسال عدة صور وفيديو، وعند الانتهاء اضغط زر 'تم الانتهاء'."
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  Media
# ═══════════════════════════════════════════════════
@router.callback_query(OfferStates.waiting_for_media_choice, F.data.startswith("media_"))
async def process_media_choice(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    choice = callback.data.split("_")[1]

    if choice == 'no':
        await state.update_data(media=[], images=[], videos=[])
        await ask_product_choice(callback, state)
        return

    await state.set_state(OfferStates.waiting_for_media)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(
        to_rtl(
            "📎 أرسل الصور أو الفيديوهات التي تريد حفظها.\n"
            "عندما تنتهي اضغط على زر 'تم الانتهاء'."
        ),
        reply_markup=offer_media_done_kb,
        parse_mode="HTML",
    )


@router.message(OfferStates.waiting_for_media, F.photo)
async def offer_media_photo(message: types.Message, state: FSMContext):
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    images = data.get("images", [])
    images.append(file_id)
    await state.update_data(images=images)


@router.message(OfferStates.waiting_for_media, F.video)
async def offer_media_video(message: types.Message, state: FSMContext):
    file_id = message.video.file_id
    data = await state.get_data()
    videos = data.get("videos", [])
    videos.append(file_id)
    await state.update_data(videos=videos)


@router.message(OfferStates.waiting_for_media, F.text == VIDEOS_DONE_TEXT)
async def media_done_reply(message: types.Message, state: FSMContext):
    data = await state.get_data()
    images_ids = data.get("images", [])
    videos_ids = data.get("videos", [])

    image_bytes_list, video_bytes_list = await asyncio.gather(
        asyncio.gather(*[_download_bytes(message.bot, fid) for fid in images_ids]),
        asyncio.gather(*[_download_bytes(message.bot, fid) for fid in videos_ids]),
    )

    approved_images = [b for b in image_bytes_list if b]
    approved_videos = [b for b in video_bytes_list if b]

    approved_media = []
    for idx, img_bytes in enumerate(approved_images):
        approved_media.append({
            'data_b64': base64.b64encode(img_bytes).decode('ascii'),
            'file_name': f"offer_{idx}.jpg",
            'media_type': 'photo',
        })
    for idx, vid_bytes in enumerate(approved_videos):
        approved_media.append({
            'data_b64': base64.b64encode(vid_bytes).decode('ascii'),
            'file_name': f"offer_{idx}.mp4",
            'media_type': 'video',
        })

    await state.update_data(media=approved_media)
    await _restore_main_keyboard(message.bot, message.from_user.id)
    await ask_product_choice(message, state)


# ═══════════════════════════════════════════════════
#  Product Choice
# ═══════════════════════════════════════════════════
async def ask_product_choice(event, state):
    await state.set_state(OfferStates.waiting_for_product_choice)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، اربط منتجات", callback_data="product_yes")],
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="product_no")],
    ])
    msg = to_rtl("هل تريد ربط منتجات بهذا العرض؟")
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    else:
        await event.answer(msg, reply_markup=kb, parse_mode="HTML")


@router.callback_query(OfferStates.waiting_for_product_choice, F.data.startswith("product_"))
async def process_product_choice(callback: types.CallbackQuery, state: FSMContext):
    choice = callback.data.split("_")[1]
    if choice == 'no':
        await state.update_data(products=[], categories=[])
        await confirm_offer(callback, state)
    else:
        await state.set_state(OfferStates.waiting_for_product_selection)
        await _show_categories_for_offer(callback.message, state)
    await callback.answer()


async def _show_categories_for_offer(message: types.Message, state: FSMContext):
    kb = InlineKeyboardBuilder()
    for cat in get_all_categories():
        kb.button(text=f"📂 {cat}", callback_data=f"select_cat_for_offer:{cat}")
    kb.button(text="✅ تم الانتهاء", callback_data="products_done")
    kb.button(text="🔙 رجوع", callback_data="product_choice_back")
    kb.adjust(1)
    await message.edit_text(
        to_rtl("اختر الفئات لعرض منتجاتها أو اختر الفئة كاملة:"),
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════════
#  Product Selection
# ═══════════════════════════════════════════════════
@router.callback_query(OfferStates.waiting_for_product_selection, F.data.startswith("select_cat_for_offer:"))
async def select_category_for_offer(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":")[1]
    await state.update_data(current_offer_category=cat)
    products = get_products_by_category(cat)
    if not products:
        await callback.answer(to_rtl("لا توجد منتجات في هذه الفئة."), show_alert=True)
        return
    await update_product_selection_keyboard(callback.message, state, cat)


async def update_product_selection_keyboard(message: types.Message, state: FSMContext, category: str):
    data = await state.get_data()
    selected_products = data.get("selected_products", [])
    selected_categories = data.get("selected_categories", [])
    products = get_products_by_category(category)

    kb = InlineKeyboardBuilder()

    cat_prefix = "✅ " if category in selected_categories else ""
    kb.button(
        text=f"{cat_prefix}📂 اختيار الفئة كاملة",
        callback_data=f"toggle_category_offer:{category}",
    )

    for pro in products:
        pid = get_product_id_by_name(category, pro)
        prefix = "✅ " if pid in selected_products else ""
        kb.button(text=f"{prefix}{pro}", callback_data=f"toggle_offer_product:{category}:{pro}")

    kb.button(text="✅ تم الانتهاء", callback_data="products_done")
    kb.button(text="🔙 رجوع للفئات", callback_data="back_to_categories_offer")
    kb.adjust(1)
    await message.edit_reply_markup(reply_markup=kb.as_markup())


@router.callback_query(OfferStates.waiting_for_product_selection, F.data.startswith("toggle_category_offer:"))
async def toggle_category_selection(callback: types.CallbackQuery, state: FSMContext):
    cat = callback.data.split(":")[1]
    selected_categories = (await state.get_data()).get("selected_categories", [])
    selected_categories.remove(cat) if cat in selected_categories else selected_categories.append(cat)
    await state.update_data(selected_categories=selected_categories)
    await update_product_selection_keyboard(callback.message, state, cat)
    await callback.answer(to_rtl(f"تم تحديث اختيار الفئات: {len(selected_categories)} فئة محددة."))


@router.callback_query(OfferStates.waiting_for_product_selection, F.data.startswith("toggle_offer_product:"))
async def toggle_product_selection(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    selected_products = (await state.get_data()).get("selected_products", [])
    pid = get_product_id_by_name(cat, pro)
    selected_products.remove(pid) if pid in selected_products else selected_products.append(pid)
    await state.update_data(selected_products=selected_products)
    await update_product_selection_keyboard(callback.message, state, cat)
    await callback.answer(to_rtl(f"تم التحديث: {len(selected_products)} منتج محدد."))


@router.callback_query(OfferStates.waiting_for_product_selection, F.data == "back_to_categories_offer")
async def back_to_categories_offer(callback: types.CallbackQuery, state: FSMContext):
    await _show_categories_for_offer(callback.message, state)
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_product_selection, F.data == "products_done")
async def products_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.update_data(
        products=data.get("selected_products", []),
        categories=data.get("selected_categories", []),
    )
    await confirm_offer(callback, state)
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_product_selection, F.data == "product_choice_back")
async def back_to_product_choice(callback: types.CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، اربط منتجات", callback_data="product_yes")],
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="product_no")],
    ])
    await callback.message.edit_text(
        to_rtl("هل تريد ربط منتجات بهذا العرض؟"),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await state.set_state(OfferStates.waiting_for_product_choice)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Confirm Offer
# ═══════════════════════════════════════════════════
async def confirm_offer(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()

    product_names = []
    for pid in data.get('products', []):
        product_info = get_product_by_id(pid)
        if product_info:
            _, pro, _ = product_info
            product_names.append(pro)

    category_names = data.get('categories', [])

    summary = (
        f"📋 <b>ملخص العرض:</b>\n\n"
        f"النوع: {'عام' if data['offer_type'] == 'public' else 'خاص'}\n"
        f"الجدولة: {'مجدول' if data['schedule_type'] == 'scheduled' else 'مباشر'}\n"
        f"النص: {data['offer_text']}\n"
        f"عدد الوسائط: {len(data.get('media', []))}\n"
    )

    if product_names:
        summary += "📦 <b>المنتجات المرتبطة:</b>\n" + "".join(f"{i}. {name}\n" for i, name in enumerate(product_names, 1))
    else:
        summary += "📦 <b>المنتجات المرتبطة:</b> لا يوجد\n"

    if category_names:
        summary += "📂 <b>الفئات المرتبطة:</b>\n" + "".join(f"{i}. {cat}\n" for i, cat in enumerate(category_names, 1))

    if data['schedule_type'] == 'scheduled':
        summary += f"⏰ وقت الإرسال: {data['schedule_time']}\n"

    if data.get('specific_user_ids'):
        summary += f"👥 عدد المستخدمين المحددين: {len(data['specific_user_ids'])}\n"

    if data.get('selected_segment_id'):
        seg = get_segment(data['selected_segment_id'])
        if seg:
            summary += f"🎯 <b>الشريحة المستهدفة:</b> {seg['name']}\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تأكيد", callback_data="confirm_offer_yes")],
        [InlineKeyboardButton(text="❌ إلغاء", callback_data="confirm_offer_no")],
    ])
    await callback.message.edit_text(to_rtl(summary), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "confirm_offer_yes")
async def confirm_offer_yes(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()

    target_criteria = {}
    for key in ('criteria_gender', 'avg_price_min', 'avg_price_max',
                'purchase_rate_min', 'purchase_rate_max', 'criteria_hours'):
        if key in data:
            target_criteria[key.replace('criteria_', '')] = data[key]

    if data.get('specific_user_ids'):
        target_criteria['specific_user_ids'] = data['specific_user_ids']
    if data.get('selected_segment_id'):
        target_criteria['segment_id'] = data['selected_segment_id']

    offer_id = create_offer(
        offer_type=data['offer_type'],
        schedule_type=data['schedule_type'],
        text=data['offer_text'],
        description=data.get('offer_description', ''),
        media=[],
        products=data.get('products', []),
        categories=data.get('categories', []),
        target_criteria=target_criteria,
        schedule_time=data.get('schedule_time'),
        end_time=data.get('end_time'),
    )

    raw_media = data.get('media', []) or []
    media_items = []
    for idx, m in enumerate(raw_media):
        if isinstance(m, dict) and 'data_b64' in m:
            try:
                media_items.append({
                    'data': base64.b64decode(m['data_b64']),
                    'file_name': m.get('file_name', f'offer_{offer_id}_{idx}.jpg'),
                    'media_order': idx,
                })
            except Exception as e:
                print(f"⚠️ فشل فك ترميز وسائط العرض: {e}")

    media_type = 'video' if media_items and raw_media and raw_media[0].get('media_type') == 'video' else 'photo'

    if media_items:
        media_ids = save_media_bulk('offer', offer_id, media_type, media_items)
        if media_ids:
            with get_connection() as conn:
                cur = conn.cursor()
                cur.execute("UPDATE offers SET media = ? WHERE id = ?",
                            (__import__('json').dumps(media_ids), offer_id))
                conn.commit()

    offer_type = data['offer_type']
    schedule_type = data['schedule_type']
    await state.clear()

    if schedule_type == 'immediate':
        offer = get_offer_by_id(offer_id)
        if offer_type == 'public':
            success, channel_msg_id = await send_offer_to_channel(callback.bot, offer)
            client_msg_ids = []
            if success:
                update_offer_message_ids(offer_id, channel_msg_id, client_msg_ids)
                update_offer_status(offer_id, 'active')
                await callback.answer(to_rtl(f"✅ تم نشر العرض #{offer_id} بنجاح."), show_alert=True)
            else:
                await callback.answer(to_rtl("⚠️ حدث خطأ أثناء النشر."), show_alert=True)
        else:
            success, client_msg_ids = await send_offer_to_clients(callback.bot, offer)
            if success and client_msg_ids:
                update_offer_message_ids(offer_id, None, client_msg_ids)
                update_offer_status(offer_id, 'active')
                await callback.answer(to_rtl(f"✅ تم إرسال العرض الخاص #{offer_id} إلى {len(client_msg_ids)} عميل."), show_alert=True)
            else:
                await callback.answer(to_rtl("⚠️ لا يوجد عملاء مطابقون للمعايير المحددة، لم يتم إرسال العرض."), show_alert=True)
        await show_active_offers(callback, edit=True)
    else:
        await callback.answer(to_rtl(f"✅ تم إنشاء العرض #{offer_id} وسيتم إرساله في الوقت المحدد تلقائيًا."), show_alert=True)
        await show_active_offers(callback, edit=True)


@router.callback_query(F.data == "confirm_offer_no")
async def confirm_offer_no(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(to_rtl("❌ تم إلغاء إنشاء العرض."), parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Offer Details
# ═══════════════════════════════════════════════════
def _format_offer_time(iso_str):
    if not iso_str:
        return "غير محدد"
    try:
        return datetime.fromisoformat(iso_str).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso_str


@router.callback_query(F.data.startswith("offer_details:"))
async def offer_details(callback: types.CallbackQuery):
    offer_id = int(callback.data.split(":")[1])
    offer = get_offer_by_id(offer_id)
    if not offer:
        await callback.answer("العرض غير موجود.", show_alert=True)
        return

    media_ids = _get_offer_media_ids(offer)
    if media_ids:
        first = get_media(media_ids[0])
        media_type = "فيديو" if first and first['media_type'] == 'video' else "صورة" if first else "لا يوجد"
    else:
        media_type = "لا يوجد"

    if offer['status'] == 'active':
        status_str = "نشط 🟢"
    elif offer['status'] == 'draft' and offer['schedule_type'] == 'scheduled':
        status_str = "مجدول ⏳"
    else:
        status_str = offer['status']

    summary = (
        f"📋 <b>تفاصيل العرض #{offer_id}</b>\n\n"
        f"النوع: {'عام' if offer['type']=='public' else 'خاص'}\n"
        f"الجدولة: {'مجدول' if offer['schedule_type']=='scheduled' else 'مباشر'}\n"
        f"الحالة: {status_str}\n"
        f"⏰ وقت البدء: {_format_offer_time(offer.get('schedule_time'))}\n"
        f"⏳ وقت الانتهاء: {_format_offer_time(offer.get('end_time'))}\n"
        f"النص: {offer['text'] or 'لا'}\n"
        f"الوصف: {offer.get('description') or 'لا'}\n"
        f"نوع الوسائط: {media_type}\n"
        f"المنتجات المرتبطة: {len(offer['products'])}\n"
        f"الفئات المرتبطة: {len(offer.get('categories', []))}\n"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🗑️ حذف العرض", callback_data=f"offer_delete_confirm:{offer_id}"),
            InlineKeyboardButton(text="🔙 رجوع للقائمة", callback_data="offers_back_to_list"),
        ]
    ])
    await callback.message.edit_text(to_rtl(summary), reply_markup=kb, parse_mode="HTML")
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Delete Offer
# ═══════════════════════════════════════════════════
async def delete_offer_messages(bot: Bot, offer: dict):
    channel_id_str = get_setting('channel_id')
    if offer.get('channel_message_id') and channel_id_str:
        try:
            await bot.delete_message(chat_id=int(channel_id_str), message_id=offer['channel_message_id'])
        except Exception as e:
            print(f"Could not delete channel message: {e}")

    for client_msg in offer.get('client_message_ids', []):
        if isinstance(client_msg, dict):
            user_id = client_msg.get('user_id')
            message_id = client_msg.get('message_id')
            if user_id and message_id:
                try:
                    await bot.delete_message(chat_id=user_id, message_id=message_id)
                except Exception as e:
                    print(f"Could not delete client message for user {user_id}: {e}")

    delete_media_by_owner('offer', offer['id'])


@router.callback_query(F.data.startswith("offer_delete_confirm:"))
async def offer_delete_confirm(callback: types.CallbackQuery):
    offer_id = int(callback.data.split(":")[1])
    offer = get_offer_by_id(offer_id)
    if not offer:
        await callback.answer("العرض غير موجود.", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ نعم، احذف", callback_data=f"offer_delete_execute:{offer_id}"),
            InlineKeyboardButton(text="❌ إلغاء", callback_data=f"offer_details:{offer_id}"),
        ]
    ])
    await callback.message.edit_text(
        to_rtl(
            f"⚠️ هل أنت متأكد من حذف العرض #{offer_id}؟\n"
            f"سيتم حذف الرسائل المرتبطة به (إن أمكن) ولن يمكن التراجع."
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("offer_delete_execute:"))
async def offer_delete_execute(callback: types.CallbackQuery):
    offer_id = int(callback.data.split(":")[1])
    offer = get_offer_by_id(offer_id)
    if not offer:
        await callback.answer("العرض غير موجود.", show_alert=True)
        return

    await delete_offer_messages(callback.bot, offer)
    update_offer_status(offer_id, 'deleted')

    await callback.answer("تم حذف العرض بنجاح ✅", show_alert=True)
    await show_active_offers(callback, edit=True)


# ═══════════════════════════════════════════════════
#  Criteria Selection
# ═══════════════════════════════════════════════════
async def show_criteria_selection(callback: types.CallbackQuery, state: FSMContext):
    selected = (await state.get_data()).get('selected_criteria', [])

    kb = InlineKeyboardBuilder()
    for crit in AVAILABLE_CRITERIA:
        prefix = "✅ " if crit['id'] in selected else ""
        kb.button(text=f"{prefix}{crit['name']}", callback_data=f"toggle_criteria:{crit['id']}")
    kb.button(text="✅ تم الاختيار", callback_data="criteria_done")
    kb.button(text="🔙 رجوع", callback_data=BACK_CB)
    kb.adjust(1)

    await callback.message.edit_text(
        to_rtl(
            "🎯 <b>اختر معايير استهداف العملاء للعرض الخاص:</b>\n"
            "اضغط على المعيار لتفعيله أو إلغاء تفعيله، ثم اضغط 'تم الاختيار'."
        ),
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )


@router.callback_query(OfferStates.waiting_for_criteria_selection, F.data.startswith("toggle_criteria:"))
async def toggle_criteria(callback: types.CallbackQuery, state: FSMContext):
    crit_id = callback.data.split(":")[1]
    selected = (await state.get_data()).get('selected_criteria', [])
    selected.remove(crit_id) if crit_id in selected else selected.append(crit_id)
    await state.update_data(selected_criteria=selected)
    await show_criteria_selection(callback, state)
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_criteria_selection, F.data == "criteria_done")
async def criteria_done(callback: types.CallbackQuery, state: FSMContext):
    if not (await state.get_data()).get('selected_criteria', []):
        await callback.answer("⚠️ اختر معيارًا واحدًا على الأقل أو اضغط رجوع.", show_alert=True)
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
            await state.set_state(OfferStates.waiting_for_gender_criteria)
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="رجل", callback_data="gender_male"),
                 InlineKeyboardButton(text="امرأة", callback_data="gender_female")]
            ])
            await message.answer(to_rtl("اختر الجنس المستهدف:"), reply_markup=kb, parse_mode="HTML")
            return

        if crit == 'avg_price':
            await state.set_state(OfferStates.waiting_for_avg_price_min)
            await message.answer(to_rtl("أدخل الحد الأدنى لمتوسط سعر الشراء (أرسل 0 للتجاهل):"), parse_mode="HTML")
            return

        if crit == 'purchase_rate':
            await state.set_state(OfferStates.waiting_for_purchase_rate_min)
            await message.answer(to_rtl("أدخل الحد الأدنى لعدد المشتريات في آخر شهرين (أرسل 0 للتجاهل):"), parse_mode="HTML")
            return

        if crit == 'purchase_hours':
            await state.set_state(OfferStates.waiting_for_purchase_hours)
            kb = _build_hours_keyboard(data.get('selected_hours', []))
            await message.answer(to_rtl("اختر ساعات الشراء المستهدفة (يمكن اختيار أكثر من واحدة):"), reply_markup=kb, parse_mode="HTML")
            return

        if crit == 'specific_users':
            await start_specific_users_selection(message, state)
            return

        if crit == 'segment':
            await state.set_state(OfferStates.waiting_for_segment_selection)
            segments = get_all_segments()
            if not segments:
                await message.answer(to_rtl("⚠️ لا توجد شرائح محفوظة. يمكنك إنشاء شريحة من قسم تصنيف العملاء."), parse_mode="HTML")
                processed.append('segment')
                await state.update_data(processed_criteria=processed)
                await process_next_criterion(message, state)
                return
            kb = InlineKeyboardBuilder()
            for seg in segments:
                kb.button(text=f"{seg['name']} ({seg.get('client_count', 0)} عميل)", callback_data=f"select_segment:{seg['id']}")
            kb.button(text="🔙 رجوع", callback_data="back_to_criteria")
            kb.adjust(1)
            await message.answer(to_rtl("اختر الشريحة المستهدفة:"), reply_markup=kb.as_markup(), parse_mode="HTML")
            return

    await state.set_state(OfferStates.waiting_for_schedule)
    await ask_schedule(event, state)


def _build_hours_keyboard(selected_hours: list) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for h in HOURS:
        prefix = "✅ " if h in selected_hours else ""
        kb.button(text=f"{prefix}{h}", callback_data=f"toggle_hour:{h}")
    kb.button(text="✅ تم", callback_data="hours_done")
    kb.adjust(2)
    return kb.as_markup()


# ═══════════════════════════════════════════════════
#  Gender Criteria
# ═══════════════════════════════════════════════════
@router.callback_query(OfferStates.waiting_for_gender_criteria, F.data.startswith("gender_"))
async def process_gender_criteria(callback: types.CallbackQuery, state: FSMContext):
    gender = "رجل" if callback.data.split("_")[1] == "male" else "امرأة"
    await state.update_data(criteria_gender=gender)

    processed = (await state.get_data()).get('processed_criteria', [])
    processed.append('gender')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(callback, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Avg Price Criteria
# ═══════════════════════════════════════════════════
@router.message(OfferStates.waiting_for_avg_price_min)
async def process_avg_price_min(message: types.Message, state: FSMContext):
    try:
        min_price = float(message.text.strip())
        if min_price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا أو عشريًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(avg_price_min=min_price)
    await state.set_state(OfferStates.waiting_for_avg_price_max)
    await message.answer(to_rtl("الآن أدخل الحد الأقصى لمتوسط السعر (أرسل 0 للتجاهل):"), parse_mode="HTML")


@router.message(OfferStates.waiting_for_avg_price_max)
async def process_avg_price_max(message: types.Message, state: FSMContext):
    try:
        max_price = float(message.text.strip())
        if max_price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل رقمًا صحيحًا أو عشريًا غير سالب."))
        return
    await state.update_data(avg_price_max=max_price)

    processed = (await state.get_data()).get('processed_criteria', [])
    processed.append('avg_price')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(message, state)


# ═══════════════════════════════════════════════════
#  Purchase Rate Criteria
# ═══════════════════════════════════════════════════
@router.message(OfferStates.waiting_for_purchase_rate_min)
async def process_purchase_rate_min(message: types.Message, state: FSMContext):
    try:
        min_count = int(message.text.strip())
        if min_count < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل عددًا صحيحًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(purchase_rate_min=min_count)
    await state.set_state(OfferStates.waiting_for_purchase_rate_max)
    await message.answer(to_rtl("الآن أدخل الحد الأقصى لعدد المشتريات (أرسل 0 للتجاهل):"), parse_mode="HTML")


@router.message(OfferStates.waiting_for_purchase_rate_max)
async def process_purchase_rate_max(message: types.Message, state: FSMContext):
    try:
        max_count = int(message.text.strip())
        if max_count < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أرسل عددًا صحيحًا غير سالب."))
        return
    await state.update_data(purchase_rate_max=max_count)

    processed = (await state.get_data()).get('processed_criteria', [])
    processed.append('purchase_rate')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(message, state)


# ═══════════════════════════════════════════════════
#  Purchase Hours Criteria
# ═══════════════════════════════════════════════════
@router.callback_query(OfferStates.waiting_for_purchase_hours, F.data.startswith("toggle_hour:"))
async def toggle_hour(callback: types.CallbackQuery, state: FSMContext):
    hour = callback.data.split(":")[1]
    selected_hours = (await state.get_data()).get('selected_hours', [])
    selected_hours.remove(hour) if hour in selected_hours else selected_hours.append(hour)
    await state.update_data(selected_hours=selected_hours)
    await callback.message.edit_reply_markup(reply_markup=_build_hours_keyboard(selected_hours))
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_purchase_hours, F.data == "hours_done")
async def hours_done(callback: types.CallbackQuery, state: FSMContext):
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


# ═══════════════════════════════════════════════════
#  Specific Users Selection
# ═══════════════════════════════════════════════════
async def start_specific_users_selection(message: types.Message, state: FSMContext):
    data = await state.get_data()

    criteria = {}
    for key in ('criteria_gender', 'avg_price_min', 'avg_price_max',
                'purchase_rate_min', 'purchase_rate_max', 'criteria_hours'):
        if key in data:
            criteria[key.replace('criteria_', '')] = data[key]

    filtered_ids = [user['user_id'] for user in filter_clients_by_criteria(criteria)]

    await state.update_data(
        filtered_user_ids=filtered_ids,
        selected_user_ids=[],
        current_user_page=0,
    )
    await state.set_state(OfferStates.waiting_for_specific_users)

    if not filtered_ids:
        await message.answer(to_rtl("⚠️ لا يوجد عملاء مطابقون للمعايير السابقة."), parse_mode="HTML")
        processed = data.get('processed_criteria', [])
        processed.append('specific_users')
        await state.update_data(processed_criteria=processed)
        await process_next_criterion(message, state)
        return

    await show_specific_users_page(message, state, 0)


async def show_specific_users_page(message: types.Message, state: FSMContext, page: int):
    data = await state.get_data()
    filtered_ids = data.get('filtered_user_ids', [])
    selected_ids = data.get('selected_user_ids', [])

    total_pages = max(1, (len(filtered_ids) + PER_PAGE_USERS - 1) // PER_PAGE_USERS)
    page = max(0, min(page, total_pages - 1))
    start = page * PER_PAGE_USERS
    page_ids = filtered_ids[start:start + PER_PAGE_USERS]

    item_buttons = []
    for uid in page_ids:
        user = get_user(uid)
        if user:
            name = user.get('name') or f"User {uid}"
            prefix = "✅ " if uid in selected_ids else ""
            item_buttons.append((f"{prefix}{name}", f"toggle_specific_user:{uid}"))

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=f"specific_users_page:{page - 1}" if page > 0 else None,
        next_cb=f"specific_users_page:{page + 1}" if page < total_pages - 1 else None,
        extra_rows=[[("✅ تم الاختيار", "specific_users_done")]],
    ) or InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تم الاختيار", callback_data="specific_users_done")]
    ])

    await state.update_data(current_user_page=page)
    await message.edit_text(
        to_rtl(
            f"👥 <b>اختر المستخدمين الذين تريد إرسال العرض لهم:</b>\n"
            f"عدد المحدد: {len(selected_ids)} من {len(filtered_ids)}\n"
            f"اضغط على اسم المستخدم لتحديده أو إلغاء تحديده."
        ),
        reply_markup=markup,
        parse_mode="HTML",
    )


@router.callback_query(OfferStates.waiting_for_specific_users, F.data.startswith("toggle_specific_user:"))
async def toggle_specific_user(callback: types.CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split(":")[1])
    data = await state.get_data()
    selected_ids = data.get('selected_user_ids', [])
    selected_ids.remove(user_id) if user_id in selected_ids else selected_ids.append(user_id)
    await state.update_data(selected_user_ids=selected_ids)
    await show_specific_users_page(callback.message, state, data.get('current_user_page', 0))
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_specific_users, F.data.startswith("specific_users_page:"))
async def change_specific_users_page(callback: types.CallbackQuery, state: FSMContext):
    await show_specific_users_page(callback.message, state, int(callback.data.split(":")[1]))
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_specific_users, F.data == "specific_users_done")
async def specific_users_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.update_data(specific_user_ids=data.get('selected_user_ids', []))

    processed = data.get('processed_criteria', [])
    processed.append('specific_users')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(callback, state)
    await callback.answer(to_rtl("تم حفظ اختيار المستخدمين."))


# ═══════════════════════════════════════════════════
#  Segment Selection
# ═══════════════════════════════════════════════════
@router.callback_query(OfferStates.waiting_for_segment_selection, F.data.startswith("select_segment:"))
async def select_segment(callback: types.CallbackQuery, state: FSMContext):
    seg_id = int(callback.data.split(":")[1])
    if not get_segment(seg_id):
        await callback.answer(to_rtl("الشريحة غير موجودة."), show_alert=True)
        return

    await state.update_data(selected_segment_id=seg_id)

    processed = (await state.get_data()).get('processed_criteria', [])
    processed.append('segment')
    await state.update_data(processed_criteria=processed)

    await process_next_criterion(callback, state)
    await callback.answer()


@router.callback_query(OfferStates.waiting_for_segment_selection, F.data == "back_to_criteria")
async def back_to_criteria_from_segment(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(OfferStates.waiting_for_criteria_selection)
    await show_criteria_selection(callback, state)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Offer Product / Category Callbacks
# ═══════════════════════════════════════════════════
async def _validate_offer_ownership(callback: types.CallbackQuery, offer_id: int) -> bool:
    offer = get_offer_by_id(offer_id)
    if not offer:
        await callback.answer(to_rtl("⚠️ العرض غير موجود."), show_alert=True)
        return False
    if offer.get('status') != 'active':
        await callback.answer(to_rtl("⌛ هذا العرض انتهت صلاحيته."), show_alert=True)
        return False

    user_id = callback.from_user.id
    client_msg_ids = offer.get('client_message_ids') or []
    if not any(isinstance(m, dict) and m.get('user_id') == user_id for m in client_msg_ids):
        await callback.answer(to_rtl("⚠️ هذا العرض غير مخصص لك."), show_alert=True)
        return False

    return True


@router.callback_query(F.data.startswith("offer_category:"))
async def handle_offer_category(callback: types.CallbackQuery):
    parts = callback.data.split(":", 2)

    if len(parts) == 3:
        try:
            offer_id = int(parts[1])
        except ValueError:
            offer_id = None
        cat_name = parts[2]
    else:
        offer_id = None
        cat_name = parts[1] if len(parts) > 1 else ""

    if offer_id is not None and not await _validate_offer_ownership(callback, offer_id):
        return

    user_id = callback.from_user.id

    from Admin.categories import show_admin_category_from_message
    from Client.client_products import show_client_product_list

    if is_staff(user_id):
        await show_admin_category_from_message(callback.message, cat_name)
    else:
        await show_client_product_list(callback.message, cat_name, edit=False)
    await callback.answer()


@router.callback_query(F.data.startswith("offer_product:"))
async def handle_offer_product(callback: types.CallbackQuery):
    parts = callback.data.split(":", 2)

    if len(parts) == 3:
        try:
            offer_id = int(parts[1])
            product_id = int(parts[2])
        except ValueError:
            await callback.answer(to_rtl("⚠️ بيانات غير صالحة."), show_alert=True)
            return
    else:
        offer_id = None
        try:
            product_id = int(parts[1]) if len(parts) > 1 else 0
        except ValueError:
            await callback.answer(to_rtl("⚠️ بيانات غير صالحة."), show_alert=True)
            return

    if offer_id is not None and not await _validate_offer_ownership(callback, offer_id):
        return

    product_info = get_product_by_id(product_id)
    if not product_info:
        await callback.answer(to_rtl("المنتج غير موجود"), show_alert=True)
        return

    cat, pro, _ = product_info
    user_id = callback.from_user.id

    from Admin.products import display_product as display_admin_product
    from Client.client_products import display_client_product

    if is_staff(user_id):
        await display_admin_product(callback.message, cat, pro)
    else:
        await display_client_product(callback.message, cat, pro)
    await callback.answer()

