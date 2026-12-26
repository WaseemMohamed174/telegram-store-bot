# Client/client_offers.py

from datetime import datetime

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile

from database import (
    get_user_private_offers,
    get_offer_by_id,
    get_product_by_id,
    get_user,
    is_admin,
    get_media,
)

from keyboards import build_list_keyboard
from shared.rtl import to_rtl
from shared.main_menu import send_main_menu_to_user

router = Router()

PAGE_SIZE = 5


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
def _make_input_file(media_row: dict) -> BufferedInputFile:
    file_name = media_row.get('file_name') or f"media_{media_row['id']}"
    if not any(file_name.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.mp4', '.webm', '.gif')):
        ext = '.mp4' if media_row.get('media_type') == 'video' else '.jpg'
        file_name = f"{file_name}{ext}"
    return BufferedInputFile(file=media_row['data'], filename=file_name)


def build_offer_caption(offer: dict) -> str:
    caption = offer.get('text', '') or ''
    if offer.get('description'):
        caption += f"\n\n📝 <b>الوصف:</b>\n{offer['description']}"
    return to_rtl(caption)


def build_offer_keyboard(offer: dict) -> InlineKeyboardMarkup:
    rows = []
    offer_id = offer.get('id')

    for pid in (offer.get('products') or [])[:3]:
        product_info = get_product_by_id(pid)
        if product_info:
            _, pro, _ = product_info
            rows.append([InlineKeyboardButton(text=f"🛒 {pro}", callback_data=f"offer_product:{offer_id}:{pid}")])

    for cat_name in (offer.get('categories') or [])[:3]:
        rows.append([InlineKeyboardButton(text=f"📂 فئة {cat_name}", callback_data=f"offer_category:{offer_id}:{cat_name}")])

    rows.append([InlineKeyboardButton(text="🔙 رجوع للعروض", callback_data="client_offers_back")])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def format_offer_date(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        return datetime.fromisoformat(iso_str).strftime("%Y-%m-%d")
    except Exception:
        return ""


def is_offer_expired(offer: dict) -> bool:
    end_time = offer.get('end_time')
    if not end_time:
        return False
    try:
        return datetime.fromisoformat(end_time) <= datetime.now()
    except Exception:
        return False


# ═══════════════════════════════════════════════════
#  Offers List
# ═══════════════════════════════════════════════════
async def show_client_offers(event, page: int = 0, edit: bool = False):
    if isinstance(event, types.CallbackQuery):
        user = event.from_user
        message = event.message
    else:
        user = event.from_user
        message = event

    offers = get_user_private_offers(user.id)
    total_pages = max(1, (len(offers) + PAGE_SIZE - 1) // PAGE_SIZE) if offers else 1
    page = max(0, min(page, total_pages - 1))

    if not offers:
        text = (
            "🎁 <b>العروض</b>\n\n"
            "استعرض العروض الحصرية المتاحة لك.\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📭 <b>لا توجد عروض متاحة حاليًا.</b>\n"
            "تابعنا للحصول على أحدث العروض!"
        )
    else:
        text = (
            "🎁 <b>العروض</b>\n\n"
            "استعرض العروض الحصرية المتاحة لك.\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>عدد العروض المتاحة:</b> {len(offers)}\n\n"
            "اضغط على أي عرض لعرض تفاصيله والمنتجات المرتبطة به."
        )

    start = page * PAGE_SIZE
    page_offers = offers[start:start + PAGE_SIZE]

    item_buttons = []
    for offer in page_offers:
        raw_text = offer.get('text') or ''
        title = raw_text[:35] + ("…" if len(raw_text) > 35 else "")
        date_str = format_offer_date(offer.get('created_at', ''))
        label = f"🎁 {title}"
        if date_str:
            label += f"  •  {date_str}"
        item_buttons.append((label, f"client_offer_view:{offer['id']}"))

    prev_cb = f"client_offers_page:{page-1}" if page > 0 else None
    next_cb = f"client_offers_page:{page+1}" if page < total_pages - 1 else None

    markup = build_list_keyboard(
        items=item_buttons,
        page=page,
        total_pages=total_pages,
        columns=1,
        prev_cb=prev_cb,
        next_cb=next_cb,
        home_cb="main:home",
    )

    if markup is None:
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home")]
        ])

    if isinstance(event, types.CallbackQuery):
        if edit:
            try:
                await message.edit_text(to_rtl(text), reply_markup=markup, parse_mode="HTML")
            except Exception:
                await message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        else:
            await message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
    else:
        await message.answer(to_rtl(text), reply_markup=markup, parse_mode="HTML")
        

# ═══════════════════════════════════════════════════
#  Handlers - List
# ═══════════════════════════════════════════════════
@router.message(lambda m: get_user(m.from_user.id) and not is_admin(m.from_user.id) and m.text == "العروض 🎁")
async def show_offers_message(message: types.Message, state: FSMContext):
    await state.clear()
    await show_client_offers(message, page=0)


@router.callback_query(F.data.startswith("client_offers_page:"))
async def change_offers_page(callback: types.CallbackQuery, state: FSMContext):
    try:
        page = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        page = 0
    await show_client_offers(callback, page=page, edit=True)
    await callback.answer()


# ═══════════════════════════════════════════════════
#  View Single Offer
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("client_offer_view:"))
async def view_offer(callback: types.CallbackQuery, state: FSMContext):
    try:
        offer_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer("⚠️ بيانات غير صالحة.", show_alert=True)
        return

    offer = get_offer_by_id(offer_id)
    if not offer:
        await callback.answer("⚠️ العرض غير موجود.", show_alert=True)
        return

    user_id = callback.from_user.id
    client_msg_ids = offer.get('client_message_ids') or []
    received = False
    for m in client_msg_ids:
        if isinstance(m, dict) and m.get('user_id') == user_id:
            received = True
            break
        elif isinstance(m, (int, str)):
            try:
                if int(m) == int(user_id):
                    received = True
                    break
            except (ValueError, TypeError):
                pass

    if not received:
        await callback.answer("⚠️ هذا العرض غير مخصص لك.", show_alert=True)
        return

    if is_offer_expired(offer):
        await callback.answer("⌛ هذا العرض انتهت صلاحيته.", show_alert=True)
        return

    if offer.get('status') != 'active':
        await callback.answer("⚠️ هذا العرض لم يعد متاحًا.", show_alert=True)
        return

    caption = build_offer_caption(offer)
    media_ids = offer.get('media') or []
    kb = build_offer_keyboard(offer)

    sent = False
    for media_id in media_ids:
        media_row = get_media(media_id)
        if not media_row:
            continue

        try:
            file = _make_input_file(media_row)
            if media_row['media_type'] == 'video':
                await callback.message.answer_video(video=file, caption=caption, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.answer_photo(photo=file, caption=caption, reply_markup=kb, parse_mode="HTML")
            sent = True
            break
        except Exception as e:
            print(f"خطأ في إرسال وسائط العرض {offer_id}: {e}")
            continue

    if not sent:
        await callback.message.answer(caption, reply_markup=kb, parse_mode="HTML")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  Back Handlers
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "client_offers_back")
async def back_to_offers_list(callback: types.CallbackQuery, state: FSMContext):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_client_offers(callback, page=0, edit=False)
    await callback.answer()


@router.callback_query(F.data == "client_offers_back_to_main")
async def client_offers_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_main_menu_to_user(
        callback.bot,
        callback.from_user.id,
        name=callback.from_user.first_name,
        edit_message=callback.message,
    )
    await callback.answer()


@router.callback_query(F.data == "ignore")
async def ignore_callback(callback: types.CallbackQuery):
    await callback.answer()
