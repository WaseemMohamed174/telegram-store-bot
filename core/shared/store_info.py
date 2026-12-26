# shared/store_info.py

import io
import json

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    BufferedInputFile,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    get_setting, set_setting, is_admin,
    save_media_bulk,
    delete_media_by_owner,
    get_media_by_owner,
    get_channel_url, set_channel_url,
)

from shared.rtl import to_rtl

router = Router()

STORE_INFO_MEDIA_OWNER = 'store_info'
STORE_INFO_MEDIA_ID = 0


class StoreInfoStates(StatesGroup):
    waiting_for_text = State()
    waiting_for_image = State()
    waiting_for_location_name = State()
    waiting_for_location_address = State()
    waiting_for_location_map = State()
    editing_location_name = State()
    editing_location_address = State()
    editing_location_map = State()


# ═══════════════════════════════════════════════════
#  Storage Helpers
# ═══════════════════════════════════════════════════
def get_store_info_text() -> str:
    return get_setting('store_info_text') or ""


def set_store_info_text(text: str) -> None:
    set_setting('store_info_text', text or "")


def get_store_locations() -> list:
    raw = get_setting('store_info_locations') or "[]"
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def set_store_locations(locations: list) -> None:
    set_setting('store_info_locations', json.dumps(locations, ensure_ascii=False))


def _next_location_id(locations: list) -> int:
    return max((loc.get('id', 0) for loc in locations), default=0) + 1


def _get_store_image() -> dict:
    images = get_media_by_owner(STORE_INFO_MEDIA_OWNER, STORE_INFO_MEDIA_ID, 'photo')
    return images[0] if images else None


def _make_input_file(media_row: dict) -> BufferedInputFile:
    file_name = media_row.get('file_name') or f"media_{media_row['id']}"
    if not any(file_name.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.webp')):
        file_name = f"{file_name}.jpg"
    return BufferedInputFile(file=media_row['data'], filename=file_name)


async def _download_bytes(bot, file_id: str):
    try:
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        return buf.getvalue()
    except Exception as e:
        print(f"store_info download error: {e}")
        return None


def _location_map_link(loc: dict) -> str:
    if loc.get('map_url'):
        return loc['map_url']
    lat = loc.get('latitude')
    lng = loc.get('longitude')
    if lat is not None and lng is not None:
        return f"https://maps.google.com/?q={lat},{lng}"
    return ""


# ═══════════════════════════════════════════════════
#  Builders
# ═══════════════════════════════════════════════════
def _build_store_info_text(is_admin_view: bool) -> str:
    text = get_store_info_text()
    locations = get_store_locations()

    lines = ["🏪 <b>متجرنا</b>\n"]

    if text:
        lines.append(text)
    else:
        if is_admin_view:
            lines.append("<i>لم تتم إضافة وصف للمتجر بعد.</i>")
        else:
            lines.append("<i>لا توجد تفاصيل متاحة حاليًا.</i>")

    if locations:
        lines.append("\n━━━━━━━━━━━━━━━━━━━━")
        lines.append("📍 <b>فروعنا:</b>")
        for i, loc in enumerate(locations, start=1):
            name = loc.get('name') or f"فرع {i}"
            address = loc.get('address') or ""
            map_link = _location_map_link(loc)

            lines.append(f"\n<b>{i}. {name}</b>")
            if address:
                lines.append(f"📌 {address}")
            if map_link:
                lines.append(f"🗺️ <a href=\"{map_link}\">فتح الموقع على الخريطة</a>")

    if is_admin_view:
        lines.append("\n━━━━━━━━━━━━━━━━━━━━")
        lines.append("🛠️ <b>أدوات الأدمن:</b>")
        lines.append("✏️ <b>تعديل النص:</b> غيّر وصف المتجر الظاهر للعملاء.")
        lines.append("🖼️ <b>تعديل الصورة:</b> استبدل صورة المتجر (اللوجو أو صورة المقر).")
        lines.append("📍 <b>إدارة الفروع:</b> أضف أو عدّل أو احذف فروع المتجر ومواقعها.")

    return to_rtl("\n".join(lines))


async def _ensure_channel_url(bot):
    if get_channel_url():
        return
    channel_id_str = get_setting('channel_id')
    if not channel_id_str:
        return
    try:
        chat = await bot.get_chat(int(channel_id_str))
        if getattr(chat, 'username', None):
            set_channel_url(f"https://t.me/{chat.username}")
            return
        if getattr(chat, 'invite_link', None):
            set_channel_url(chat.invite_link)
            return
        invite = await bot.export_chat_invite_link(int(channel_id_str))
        if invite:
            set_channel_url(invite)
    except Exception as e:
        print(f"channel url fetch error: {e}")


def _build_store_info_kb(is_admin_view: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    if is_admin_view:
        kb.row(
            InlineKeyboardButton(text="✏️ تعديل النص", callback_data="store_info_edit_text"),
            InlineKeyboardButton(text="🖼️ تعديل الصورة", callback_data="store_info_edit_image"),
        )
        kb.row(InlineKeyboardButton(text="📍 إدارة الفروع", callback_data="store_info_manage_locations"))

    channel_url = get_channel_url()

    if channel_url:
        kb.row(InlineKeyboardButton(text="📢 عرض القناة", url=channel_url))

    kb.row(InlineKeyboardButton(text="🏠 القائمة الرئيسية", callback_data="main:home"))
    return kb.as_markup()


async def _safe_render(event, text, markup):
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
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)


# ═══════════════════════════════════════════════════
#  Main Entry
# ═══════════════════════════════════════════════════
async def show_store_info(event, edit: bool = False):
    user_id = event.from_user.id
    admin_view = is_admin(user_id)

    await _ensure_channel_url(event.bot)

    text = _build_store_info_text(admin_view)
    kb = _build_store_info_kb(admin_view)
    image = _get_store_image()

    if isinstance(event, types.CallbackQuery):
        msg = event.message

        if image:
            file = _make_input_file(image)
            try:
                if msg.photo:
                    media = types.InputMediaPhoto(media=file, caption=text, parse_mode="HTML")
                    await msg.edit_media(media=media, reply_markup=kb)
                else:
                    try:
                        await msg.delete()
                    except Exception:
                        pass
                    await msg.answer_photo(photo=file, caption=text, reply_markup=kb, parse_mode="HTML")
            except Exception:
                try:
                    await msg.delete()
                except Exception:
                    pass
                await msg.answer_photo(photo=file, caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await _safe_render(event, text, kb)

        await event.answer()
        return

    if image:
        await event.answer_photo(
            photo=_make_input_file(image),
            caption=text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


# ═══════════════════════════════════════════════════
#  Text
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "store_info_edit_text")
async def edit_text_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return

    await state.set_state(StoreInfoStates.waiting_for_text)
    current = get_store_info_text() or "لا يوجد"
    await _safe_render(
        callback,
        f"✏️ <b>النص الحالي:</b>\n\n{current}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"أرسل النص الجديد للمتجر:",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="store_info_back")]
        ]),
    )


@router.message(StoreInfoStates.waiting_for_text)
async def edit_text_received(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text:
        await message.answer("⚠️ النص لا يمكن أن يكون فارغًا.")
        return
    set_store_info_text(text)
    await state.clear()
    await message.answer("✅ تم تحديث نص المتجر بنجاح.")
    await show_store_info(message)


# ═══════════════════════════════════════════════════
#  Image (Single)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "store_info_edit_image")
async def edit_image_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return

    has_image = _get_store_image() is not None
    prompt = (
        "🖼️ <b>أرسل الصورة الجديدة للمتجر</b>\n(سيتم استبدال الصورة الحالية تلقائيًا)"
        if has_image else
        "🖼️ <b>أرسل صورة المتجر</b>\n(اللوجو أو صورة المقر)"
    )

    await state.set_state(StoreInfoStates.waiting_for_image)
    await _safe_render(
        callback,
        prompt + "\n\n━━━━━━━━━━━━━━━━━━━━\n📌 صورة واحدة فقط",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="store_info_back")]
        ]),
    )


@router.message(StoreInfoStates.waiting_for_image, F.photo)
async def receive_image(message: types.Message, state: FSMContext):
    photo = message.photo[-1]
    data_bytes = await _download_bytes(message.bot, photo.file_id)
    if not data_bytes:
        await message.answer("⚠️ فشل تحميل الصورة، حاول مرة أخرى.")
        return

    delete_media_by_owner(STORE_INFO_MEDIA_OWNER, STORE_INFO_MEDIA_ID, 'photo')
    save_media_bulk(
        STORE_INFO_MEDIA_OWNER, STORE_INFO_MEDIA_ID, 'photo',
        [{'data': data_bytes, 'file_name': "store_info.jpg", 'media_order': 0}],
    )

    await state.clear()
    await message.answer("✅ تم تحديث صورة المتجر بنجاح.")
    await show_store_info(message)


@router.message(StoreInfoStates.waiting_for_image)
async def receive_image_invalid(message: types.Message):
    await message.answer("⚠️ من فضلك أرسل صورة.")


# ═══════════════════════════════════════════════════
#  Locations Management
# ═══════════════════════════════════════════════════
async def _show_locations_manager(callback: types.CallbackQuery):
    locations = get_store_locations()

    text = (
        "📍 <b>إدارة فروع المتجر</b>\n\n"
        f"📊 <b>عدد الفروع:</b> {len(locations)}"
    )
    if not locations:
        text += "\n\n📭 <i>لا توجد فروع. اضغط «➕ إضافة فرع جديد».</i>"

    kb = InlineKeyboardBuilder()
    for loc in locations:
        name = loc.get('name') or "فرع"
        kb.button(text=f"📍 {name}", callback_data=f"store_loc_view:{loc['id']}")
    if locations:
        kb.adjust(1)
    kb.row(InlineKeyboardButton(text="➕ إضافة فرع جديد", callback_data="store_loc_add"))
    kb.row(InlineKeyboardButton(text="🔙 رجوع", callback_data="store_info_back"))

    await _safe_render(callback, text, kb.as_markup())


@router.callback_query(F.data == "store_info_manage_locations")
async def manage_locations(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    await state.clear()
    await _show_locations_manager(callback)


@router.callback_query(F.data.startswith("store_loc_view:"))
async def view_location(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    loc_id = int(callback.data.split(":")[1])
    loc = next((l for l in get_store_locations() if l.get('id') == loc_id), None)
    if not loc:
        await callback.answer("الفرع غير موجود.", show_alert=True)
        return

    name = loc.get('name') or "فرع"
    address = loc.get('address') or "غير محدد"
    map_link = _location_map_link(loc) or "غير محدد"

    text = (
        f"📍 <b>{name}</b>\n\n"
        f"📌 <b>العنوان:</b> {address}\n"
        f"🗺️ <b>الخريطة:</b> {map_link}"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ تعديل الاسم", callback_data=f"store_loc_edit_name:{loc_id}")
    kb.button(text="✏️ تعديل العنوان", callback_data=f"store_loc_edit_addr:{loc_id}")
    kb.button(text="✏️ تعديل الموقع", callback_data=f"store_loc_edit_map:{loc_id}")
    kb.button(text="🗑️ حذف الفرع", callback_data=f"store_loc_del:{loc_id}")
    kb.button(text="🔙 رجوع", callback_data="store_info_manage_locations")
    kb.adjust(1)

    await _safe_render(callback, text, kb.as_markup())


@router.callback_query(F.data == "store_loc_add")
async def add_location_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    await state.set_state(StoreInfoStates.waiting_for_location_name)
    await _safe_render(
        callback,
        "✍️ <b>أرسل اسم الفرع:</b>\nمثال: الفرع الرئيسي، فرع الإسكندرية...",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data="store_info_manage_locations")]
        ]),
    )


@router.message(StoreInfoStates.waiting_for_location_name)
async def loc_name_received(message: types.Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("⚠️ الاسم لا يمكن أن يكون فارغًا.")
        return
    await state.update_data(loc_name=name)
    await state.set_state(StoreInfoStates.waiting_for_location_address)
    await message.answer("📍 <b>أرسل عنوان الفرع:</b>", parse_mode="HTML")


@router.message(StoreInfoStates.waiting_for_location_address)
async def loc_address_received(message: types.Message, state: FSMContext):
    address = (message.text or "").strip()
    if not address:
        await message.answer("⚠️ العنوان لا يمكن أن يكون فارغًا.")
        return
    await state.update_data(loc_address=address, loc_lat=None, loc_lng=None, loc_map_url="")
    await state.set_state(StoreInfoStates.waiting_for_location_map)
    await message.answer(
        "🗺️ <b>حدد موقع الفرع</b>\n\n"
        "يمكنك:\n"
        "• إرسال الموقع من أيقونة الموقع في تيليجرام 📎\n"
        "• أو إرسال رابط خريطة يدويًا\n"
        "• أو تخطي هذه الخطوة",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭️ تخطي", callback_data="store_loc_skip_map")]
        ]),
        parse_mode="HTML",
    )


@router.message(StoreInfoStates.waiting_for_location_map, F.location)
async def loc_location_received(message: types.Message, state: FSMContext):
    await state.update_data(
        loc_lat=message.location.latitude,
        loc_lng=message.location.longitude,
        loc_map_url="",
    )
    await _save_new_location_from_state(message.bot, message.from_user.id, state, success_target=message)


@router.message(StoreInfoStates.waiting_for_location_map)
async def loc_map_text_received(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()
    if text:
        await state.update_data(loc_map_url=text)
    await _save_new_location_from_state(message.bot, message.from_user.id, state, success_target=message)


@router.callback_query(StoreInfoStates.waiting_for_location_map, F.data == "store_loc_skip_map")
async def loc_skip_map(callback: types.CallbackQuery, state: FSMContext):
    await _save_new_location_from_state(callback.bot, callback.from_user.id, state, success_target=callback.message)
    await callback.answer()
    await _show_locations_manager(callback)


async def _save_new_location_from_state(bot, user_id, state: FSMContext, success_target):
    data = await state.get_data()
    name = data.get('loc_name')

    locations = get_store_locations()
    locations.append({
        'id': _next_location_id(locations),
        'name': name,
        'address': data.get('loc_address') or "",
        'map_url': data.get('loc_map_url') or "",
        'latitude': data.get('loc_lat'),
        'longitude': data.get('loc_lng'),
    })
    set_store_locations(locations)
    await state.clear()

    try:
        await success_target.answer(f"✅ تم إضافة الفرع <b>{name}</b> بنجاح.", parse_mode="HTML")
    except Exception as e:
        print(f"save location success msg error: {e}")

    await show_store_info(success_target)


@router.callback_query(F.data.startswith("store_loc_del:"))
async def delete_location(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    loc_id = int(callback.data.split(":")[1])
    set_store_locations([l for l in get_store_locations() if l.get('id') != loc_id])
    await callback.answer("✅ تم حذف الفرع.")
    await _show_locations_manager(callback)


# ═══════════════════════════════════════════════════
#  Edit Location Fields
# ═══════════════════════════════════════════════════
def _update_location_fields(loc_id: int, **fields) -> None:
    locations = get_store_locations()
    for loc in locations:
        if loc.get('id') == loc_id:
            loc.update(fields)
            break
    set_store_locations(locations)


@router.callback_query(F.data.startswith("store_loc_edit_name:"))
async def edit_loc_name_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    loc_id = int(callback.data.split(":")[1])
    await state.update_data(edit_loc_id=loc_id)
    await state.set_state(StoreInfoStates.editing_location_name)
    await _safe_render(
        callback,
        "✏️ <b>أرسل الاسم الجديد للفرع:</b>",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"store_loc_view:{loc_id}")]
        ]),
    )


@router.message(StoreInfoStates.editing_location_name)
async def edit_loc_name_received(message: types.Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("⚠️ الاسم لا يمكن أن يكون فارغًا.")
        return
    _update_location_fields((await state.get_data()).get('edit_loc_id'), name=name)
    await state.clear()
    await message.answer("✅ تم تحديث اسم الفرع.")
    await show_store_info(message)


@router.callback_query(F.data.startswith("store_loc_edit_addr:"))
async def edit_loc_addr_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    loc_id = int(callback.data.split(":")[1])
    await state.update_data(edit_loc_id=loc_id)
    await state.set_state(StoreInfoStates.editing_location_address)
    await _safe_render(
        callback,
        "✏️ <b>أرسل العنوان الجديد للفرع:</b>",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"store_loc_view:{loc_id}")]
        ]),
    )


@router.message(StoreInfoStates.editing_location_address)
async def edit_loc_addr_received(message: types.Message, state: FSMContext):
    address = (message.text or "").strip()
    if not address:
        await message.answer("⚠️ العنوان لا يمكن أن يكون فارغًا.")
        return
    _update_location_fields((await state.get_data()).get('edit_loc_id'), address=address)
    await state.clear()
    await message.answer("✅ تم تحديث عنوان الفرع.")
    await show_store_info(message)


@router.callback_query(F.data.startswith("store_loc_edit_map:"))
async def edit_loc_map_start(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("غير مسموح.", show_alert=True)
        return
    loc_id = int(callback.data.split(":")[1])
    await state.update_data(edit_loc_id=loc_id)
    await state.set_state(StoreInfoStates.editing_location_map)
    await _safe_render(
        callback,
        "🗺️ <b>أرسل الموقع الجديد للفرع</b>\n\n"
        "يمكنك:\n"
        "• إرسال الموقع من أيقونة الموقع في تيليجرام 📎\n"
        "• أو إرسال رابط خريطة يدويًا",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🗑️ حذف الموقع", callback_data=f"store_loc_map_clear:{loc_id}")],
            [InlineKeyboardButton(text="❌ إلغاء", callback_data=f"store_loc_view:{loc_id}")],
        ]),
    )


@router.message(StoreInfoStates.editing_location_map, F.location)
async def edit_loc_location_received(message: types.Message, state: FSMContext):
    loc_id = (await state.get_data()).get('edit_loc_id')
    _update_location_fields(
        loc_id,
        latitude=message.location.latitude,
        longitude=message.location.longitude,
        map_url="",
    )
    await state.clear()
    await message.answer("✅ تم تحديث موقع الفرع.")
    await show_store_info(message)


@router.message(StoreInfoStates.editing_location_map)
async def edit_loc_map_received(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()
    loc_id = (await state.get_data()).get('edit_loc_id')
    _update_location_fields(loc_id, map_url=text, latitude=None, longitude=None)
    await state.clear()
    await message.answer("✅ تم تحديث رابط الموقع.")
    await show_store_info(message)


@router.callback_query(F.data.startswith("store_loc_map_clear:"))
async def edit_loc_map_clear(callback: types.CallbackQuery, state: FSMContext):
    loc_id = int(callback.data.split(":")[1])
    _update_location_fields(loc_id, map_url="", latitude=None, longitude=None)
    await state.clear()
    await callback.answer("✅ تم حذف موقع الفرع.")
    await show_store_info(callback)


# ═══════════════════════════════════════════════════
#  Back
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "store_info_back")
async def back_to_store_info(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await show_store_info(callback, edit=True)


# ═══════════════════════════════════════════════════
#  Entry Handler
# ═══════════════════════════════════════════════════
@router.message(F.text == "متجرنا 🏪")
async def store_info_from_message(message: types.Message, state: FSMContext):
    await state.clear()
    await show_store_info(message, edit=False)
