# Admin/edit_product.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
import asyncio
import io

from shared.main_menu import send_main_menu_to_user
from keyboards import get_main_keyboard_for_role, MAIN_MENU_REPLY_KB
from database import (
    get_products_by_category,
    get_product,
    get_product_by_id,
    update_product_field,
    set_product_active,
    delete_product,
    save_media_bulk,
    delete_media_by_owner,
    delete_media,
    get_media_ids_by_owner,
    get_user,
    get_employee_permissions,
)

from shared.moderation import guard_text, REJECTION_MSG
from Admin.products import display_product
from shared.rtl import to_rtl
from keyboards import get_main_keyboard_for_role

router = Router()

MEDIA_DONE_TEXT = "تم الانتهاء من الإرسال"
INVALID_NAME_CHARS = (':', ' ', '\n', '\t', '/', '\\')


class EditProductStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_price = State()
    waiting_for_quantity = State()
    waiting_for_description = State()
    waiting_for_images = State()
    waiting_for_videos = State()
    waiting_for_delete_confirmation = State()


media_done_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=MEDIA_DONE_TEXT)]],
    resize_keyboard=True,
    one_time_keyboard=True,
)


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
async def _download_bytes(bot, file_id: str):
    try:
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        return buf.getvalue()
    except Exception as e:
        print(f"⚠️ فشل تحميل {file_id}: {e}")
        return None


async def _download_bytes_bulk(bot, file_ids: list) -> list:
    if not file_ids:
        return []
    return await asyncio.gather(*[_download_bytes(bot, fid) for fid in file_ids])


async def _restore_main_keyboard(bot, user_id: int):
    try:
        await bot.send_message(user_id, "🏠", reply_markup=MAIN_MENU_REPLY_KB)
    except Exception as e:
        print(f"⚠️ فشل تحديث الكيبورد لـ {user_id}: {e}")

# ═══════════════════════════════════════════════════
#  Edit Product Menu
# ═══════════════════════════════════════════════════
async def edit_product_menu(callback: types.CallbackQuery, cat: str, pro: str):
    product = get_product(cat, pro)
    if not product:
        await callback.answer("المنتج غير موجود.", show_alert=True)
        return

    status_text = "🟢 نشط" if product['is_active'] else "🔴 غير نشط"
    text = to_rtl(f"<b>تعديل المنتج:</b> <i>{pro}</i>\nالحالة: {status_text}\n\nاختر ما تريد تعديله:")

    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ تعديل الاسم", callback_data=f"edit_name:{cat}:{pro}")
    kb.button(text="💰 تعديل السعر", callback_data=f"edit_price:{cat}:{pro}")
    kb.button(text="📦 تعديل الكمية", callback_data=f"edit_quantity:{cat}:{pro}")
    kb.button(text="📝 تعديل الوصف", callback_data=f"edit_description:{cat}:{pro}")
    kb.button(text="🖼️ تعديل الصور", callback_data=f"edit_images:{cat}:{pro}")
    kb.button(text="🎥 تعديل الفيديوهات", callback_data=f"edit_videos:{cat}:{pro}")

    if product['is_active']:
        kb.button(text="🔴 تعطيل المنتج", callback_data=f"toggle_active:{cat}:{pro}")
    else:
        kb.button(text="🟢 تفعيل المنتج", callback_data=f"toggle_active:{cat}:{pro}")

    kb.button(text="❌ حذف المنتج", callback_data=f"delete_product:{cat}:{pro}")
    kb.button(text="🔙 رجوع", callback_data=f"show_product:{cat}:{pro}")
    kb.adjust(2, 2, 2, 1, 1)

    await callback.message.delete()
    await callback.message.answer(text, reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("edit_product_menu:"))
async def handle_edit_product_menu(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.clear()
    await state.update_data(edit_cat=cat, edit_pro=pro)
    await edit_product_menu(callback, cat, pro)


# ═══════════════════════════════════════════════════
#  Toggle Active
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("toggle_active:"))
async def toggle_product_active(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    product = get_product(cat, pro)
    if not product:
        await callback.answer("المنتج غير موجود.", show_alert=True)
        return

    set_product_active(cat, pro, not product['is_active'])
    await edit_product_menu(callback, cat, pro)


# ═══════════════════════════════════════════════════
#  Edit Field Starters
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("edit_name:"))
async def edit_name(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.set_state(EditProductStates.waiting_for_name)
    await callback.message.edit_text(
        to_rtl(
            f"✏️ <b>تعديل الاسم</b>\n\n"
            f"📌 المنتج الحالي: <b>{pro}</b>\n"
            f"أرسل الاسم الجديد:"
        ),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("edit_price:"))
async def edit_price(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    product = get_product(cat, pro)
    await state.set_state(EditProductStates.waiting_for_price)
    await callback.message.edit_text(
        to_rtl(
            f"💰 <b>تعديل السعر</b>\n\n"
            f"📌 المنتج الحالي: <b>{pro}</b>\n"
            f"السعر الحالي: <b>{product['price']}</b>\n"
            f"أرسل السعر الجديد:"
        ),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("edit_quantity:"))
async def edit_quantity(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    product = get_product(cat, pro)
    await state.set_state(EditProductStates.waiting_for_quantity)
    await callback.message.edit_text(
        to_rtl(
            f"📦 <b>تعديل الكمية</b>\n\n"
            f"📌 المنتج الحالي: <b>{pro}</b>\n"
            f"الكمية الحالية: <b>{product['quantity']}</b>\n"
            f"أرسل الكمية الجديدة:"
        ),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("edit_description:"))
async def edit_description(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    product = get_product(cat, pro)
    await state.set_state(EditProductStates.waiting_for_description)
    await callback.message.edit_text(
        to_rtl(
            f"📝 <b>تعديل الوصف</b>\n\n"
            f"📌 المنتج الحالي: <b>{pro}</b>\n"
            f"الوصف الحالي: <b>{product['description']}</b>\n"
            f"أرسل الوصف الجديد:"
        ),
        parse_mode="HTML",
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Media Manager (Photos / Videos)
# ═══════════════════════════════════════════════════
def _media_labels(media_type: str) -> dict:
    if media_type == "photo":
        return {"title": "الصور", "single": "صورة", "emoji": "🖼️", "type": "photo"}
    return {"title": "الفيديوهات", "single": "فيديو", "emoji": "🎥", "type": "video"}


async def show_media_manager(event, cat: str, pro: str, media_type: str, edit: bool = True):
    product = get_product(cat, pro)
    if not product:
        msg = to_rtl("المنتج غير موجود.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    product_id = get_products_by_category(cat).get(pro, {}).get('id')
    if not product_id:
        msg = to_rtl("⚠️ تعذر تحديد المنتج.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    labels = _media_labels(media_type)
    media_ids = product['images'] if media_type == "photo" else product['videos']
    count = len(media_ids)

    lines = [
        f"{labels['emoji']} <b>تعديل {labels['title']}</b>\n",
        f"📌 المنتج: <b>{pro}</b>\n",
        f"📊 <b>عدد {labels['title']} الحالية:</b> {count}",
    ]

    if count == 0:
        lines.append("")
        lines.append(f"<i>لا توجد {labels['title']} حالياً. اضغط «إضافة {labels['title']}» للبدء.</i>")
    else:
        lines.append("")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"👁️ <b>اضغط على أي {labels['single']} لعرضه أو حذفه.</b>")

    text = to_rtl("\n".join(lines))

    rows = []
    for idx, mid in enumerate(media_ids, start=1):
        rows.append([
            InlineKeyboardButton(
                text=f"{labels['emoji']} {labels['single']} رقم {idx}",
                callback_data=f"product_media_view:{product_id}:{mid}",
            ),
        ])

    rows.append([InlineKeyboardButton(
        text=f"➕ إضافة {labels['title']} جديدة",
        callback_data=f"media_add:{cat}:{pro}:{media_type}",
    )])

    rows.append([InlineKeyboardButton(
        text="🔙 رجوع",
        callback_data=f"edit_product_menu:{cat}:{pro}",
    )])

    markup = types.InlineKeyboardMarkup(inline_keyboard=rows)

    if isinstance(event, types.CallbackQuery):
        msg = event.message
        has_media = bool(msg.photo or msg.video or msg.document
                         or msg.animation or msg.audio or msg.voice or msg.sticker)
        if has_media:
            try:
                await msg.delete()
            except Exception:
                pass
            await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        else:
            if edit:
                try:
                    await msg.edit_text(text, reply_markup=markup, parse_mode="HTML")
                except Exception:
                    await msg.answer(text, reply_markup=markup, parse_mode="HTML")
            else:
                await msg.answer(text, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML")

@router.callback_query(F.data.startswith("edit_images:"))
async def edit_images(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.update_data(edit_cat=cat, edit_pro=pro)
    await show_media_manager(callback, cat, pro, "photo", edit=True)


@router.callback_query(F.data.startswith("edit_videos:"))
async def edit_videos(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.update_data(edit_cat=cat, edit_pro=pro)
    await show_media_manager(callback, cat, pro, "video", edit=True)


# ═══════════════════════════════════════════════════
#  Media Preview
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("product_media_view:"))
async def product_media_view(callback: types.CallbackQuery, state: FSMContext):
    _, product_id_str, media_id_str = callback.data.split(":")
    product_id = int(product_id_str)
    media_id = int(media_id_str)

    from database import get_media

    media_row = get_media(media_id)
    if not media_row:
        await callback.answer(to_rtl("⚠️ الوسيط غير موجود."), show_alert=True)
        return

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer(to_rtl("⚠️ المنتج غير موجود."), show_alert=True)
        return

    cat, pro, _ = info
    media_type = media_row['media_type']
    file_name = media_row.get('file_name') or f"media_{media_id}"
    if not any(file_name.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.mp4', '.webm', '.gif')):
        file_name = f"{file_name}{'.mp4' if media_type == 'video' else '.jpg'}"

    from aiogram.types import BufferedInputFile
    file = BufferedInputFile(file=media_row['data'], filename=file_name)

    labels = _media_labels('photo' if media_type == 'photo' else 'video')
    back_target = 'images' if media_type == 'photo' else 'videos'

    caption = f"{labels['emoji']} <b>{labels['single']}</b>\n📌 المنتج: <b>{pro}</b>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"🗑️ حذف {labels['single']}",
            callback_data=f"delete_product_media:{product_id}:{media_id}:{media_type}",
        )],
        [InlineKeyboardButton(
            text="🔙 رجوع",
            callback_data=f"edit_{back_target}:{cat}:{pro}",
        )],
    ])

    input_media = (
        types.InputMediaVideo(media=file, caption=caption, parse_mode="HTML")
        if media_type == 'video'
        else types.InputMediaPhoto(media=file, caption=caption, parse_mode="HTML")
    )

    try:
        await callback.message.edit_media(media=input_media, reply_markup=kb)
    except Exception as e:
        print(f"⚠️ edit_media failed: {e}")
        try:
            await callback.message.delete()
        except Exception:
            pass
        try:
            if media_type == 'video':
                await callback.message.answer_video(video=file, caption=caption, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.answer_photo(photo=file, caption=caption, reply_markup=kb, parse_mode="HTML")
        except Exception as e2:
            print(f"⚠️ fallback answer failed: {e2}")
            await callback.answer("⚠️ تعذر عرض الوسيط.", show_alert=True)
            return

    await callback.answer()

# ═══════════════════════════════════════════════════
#  Delete Individual Media
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("delete_product_media:"))
async def delete_product_media(callback: types.CallbackQuery, state: FSMContext):
    _, product_id_str, media_id_str, media_type = callback.data.split(":")
    product_id = int(product_id_str)
    media_id = int(media_id_str)

    info = get_product_by_id(product_id)
    if not info:
        await callback.answer("⚠️ المنتج غير موجود.", show_alert=True)
        return

    cat, pro, _ = info

    delete_media(media_id)

    field = 'images' if media_type == 'photo' else 'videos'
    new_ids = get_media_ids_by_owner('product', product_id, media_type)
    update_product_field(cat, pro, field, new_ids)

    labels = _media_labels(media_type)
    await callback.answer(to_rtl(f"✅ تم حذف {labels['single']}"))

    await show_media_manager(callback, cat, pro, media_type, edit=True)


# ═══════════════════════════════════════════════════
#  Media Add / Replace Starters
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("media_add:"))
async def media_add_start(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro, media_type = callback.data.split(":")

    if media_type == 'photo':
        await state.set_state(EditProductStates.waiting_for_images)
        await state.update_data(edit_cat=cat, edit_pro=pro, temp_images=[])
        labels = _media_labels('photo')
    else:
        await state.set_state(EditProductStates.waiting_for_videos)
        await state.update_data(edit_cat=cat, edit_pro=pro, temp_videos=[])
        labels = _media_labels('video')

    sent = await callback.message.answer(
        to_rtl(
        f"{labels['emoji']} <b>إضافة {labels['title']} جديدة</b>\n\n"
        f"📌 المنتج: <b>{pro}</b>\n\n"
        f"أرسل {labels['title']} الجديدة، وعندما تنتهي اضغط زر <b>«{MEDIA_DONE_TEXT}»</b>."),
        reply_markup=media_done_kb,
        parse_mode="HTML")
    await state.update_data(add_media_msg_id=sent.message_id)
    await callback.answer()

# ═══════════════════════════════════════════════════
#  Delete Product
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("delete_product:"))
async def delete_product_callback(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    await state.set_state(EditProductStates.waiting_for_delete_confirmation)

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ نعم، احذف", callback_data=f"confirm_delete:{cat}:{pro}")
    kb.button(text="❌ إلغاء", callback_data=f"show_product:{cat}:{pro}")
    kb.adjust(2)

    await callback.message.edit_text(
        to_rtl(
            f"⚠️ <b>تأكيد الحذف</b>\n\n"
            f"📌 المنتج: <b>{pro}</b>\n"
            f"هل أنت متأكد من الحذف نهائيًا؟"
        ),
        reply_markup=kb.as_markup(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete:"))
async def confirm_delete(callback: types.CallbackQuery, state: FSMContext):
    _, cat, pro = callback.data.split(":")
    product = get_product(cat, pro)

    if product:
        pid = get_products_by_category(cat).get(pro, {}).get('id')
        if pid:
            delete_media_by_owner('product', pid, 'photo')
            delete_media_by_owner('product', pid, 'video')

    delete_product(cat, pro)
    await state.clear()
    await callback.message.edit_text(to_rtl(f"✅ تم حذف المنتج <b>{pro}</b> نهائيًا."), parse_mode="HTML")
    await callback.answer("تم الحذف بنجاح")


# ═══════════════════════════════════════════════════
#  Field Input Handlers
# ═══════════════════════════════════════════════════
@router.message(EditProductStates.waiting_for_name)
async def process_new_name(message: types.Message, state: FSMContext):
    data = await state.get_data()
    cat = data["edit_cat"]
    old_pro = data["edit_pro"]
    new_pro = message.text.strip()

    if not new_pro:
        await message.answer(to_rtl("⚠️ الاسم لا يمكن أن يكون فارغًا. حاول مرة أخرى."), parse_mode="HTML")
        return

    if not await guard_text(message.bot, message.from_user.id, new_pro, "تعديل منتج"):
        await message.answer(REJECTION_MSG)
        return

    if any(char in new_pro for char in INVALID_NAME_CHARS):
        await message.answer(to_rtl("⚠️ اسم المنتج لا يمكن أن يحتوي على مسافات أو رموز خاصة مثل (: / \\). أرسل اسمًا بدونها."), parse_mode="HTML")
        return
    if new_pro in get_products_by_category(cat) and new_pro != old_pro:
        await message.answer(to_rtl("⚠️ يوجد منتج بنفس الاسم في هذه الفئة. اختر اسمًا آخر."), parse_mode="HTML")
        return

    try:
        update_product_field(cat, old_pro, 'name', new_pro)
        await state.clear()
        await message.answer(
            to_rtl(f"✅ تم تعديل اسم المنتج من <b>{old_pro}</b> إلى <b>{new_pro}</b>"),
            parse_mode="HTML",
        )
        await display_product(message, cat, new_pro)
    except Exception as e:
        await message.answer(to_rtl("⚠️ حدث خطأ أثناء تعديل الاسم، حاول مرة أخرى."), parse_mode="HTML")
        print(f"Error renaming product: {e}")


@router.message(EditProductStates.waiting_for_price)
async def process_new_price(message: types.Message, state: FSMContext):
    data = await state.get_data()
    cat = data["edit_cat"]
    pro = data["edit_pro"]

    try:
        price = float(message.text)
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقمًا صحيحًا غير سالب."), parse_mode="HTML")
        return

    update_product_field(cat, pro, 'price', price)
    await state.clear()
    await message.answer(to_rtl(f"✅ تم تعديل سعر المنتج <b>{pro}</b> إلى <b>{price}</b>"), parse_mode="HTML")
    await display_product(message, cat, pro)


@router.message(EditProductStates.waiting_for_quantity)
async def process_new_quantity(message: types.Message, state: FSMContext):
    data = await state.get_data()
    cat = data["edit_cat"]
    pro = data["edit_pro"]

    try:
        quantity = int(message.text)
        if quantity < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل عددًا صحيحًا غير سالب."), parse_mode="HTML")
        return

    update_product_field(cat, pro, 'quantity', quantity)
    await state.clear()
    await message.answer(to_rtl(f"✅ تم تعديل كمية المنتج <b>{pro}</b> إلى <b>{quantity}</b>"), parse_mode="HTML")
    await display_product(message, cat, pro)


@router.message(EditProductStates.waiting_for_description)
async def process_new_description(message: types.Message, state: FSMContext):
    data = await state.get_data()
    cat = data["edit_cat"]
    pro = data["edit_pro"]
    new_desc = message.text.strip()

    if not new_desc:
        await message.answer(to_rtl("⚠️ الوصف لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return

    if not await guard_text(message.bot, message.from_user.id, new_desc, "تعديل منتج"):
        await message.answer(REJECTION_MSG)
        return

    update_product_field(cat, pro, 'description', new_desc)
    await state.clear()
    await message.answer(to_rtl(f"✅ تم تعديل وصف المنتج <b>{pro}</b> بنجاح."), parse_mode="HTML")
    await display_product(message, cat, pro)

# ═══════════════════════════════════════════════════
#  Media Receivers
# ═══════════════════════════════════════════════════
@router.message(EditProductStates.waiting_for_images, F.photo)
async def receive_new_images(message: types.Message, state: FSMContext):
    images = (await state.get_data()).get("temp_images", [])
    images.append(message.photo[-1].file_id)
    await state.update_data(temp_images=images)


@router.message(EditProductStates.waiting_for_videos, F.video)
async def receive_new_videos(message: types.Message, state: FSMContext):
    videos = (await state.get_data()).get("temp_videos", [])
    videos.append(message.video.file_id)
    await state.update_data(temp_videos=videos)


# ═══════════════════════════════════════════════════
#  Media Finalize (Add / Replace)
# ═══════════════════════════════════════════════════
async def _finalize_media_update(
    message: types.Message,
    state: FSMContext,
    file_ids: list,
    media_kind: str,
):
    data = await state.get_data()
    cat = data["edit_cat"]
    pro = data["edit_pro"]
    add_media_msg_id = data.get('add_media_msg_id')
    user_id = message.from_user.id

    is_image = media_kind == 'image'
    labels = _media_labels('photo' if is_image else 'video')

    if not file_ids:
        await message.answer(
            to_rtl(f"⚠️ لم ترسل أي {labels['title']}. أرسل {labels['title']} أو ألغِ العملية.")
        )
        return

    product_info = get_products_by_category(cat).get(pro)
    if not product_info:
        await state.clear()
        await message.answer(to_rtl("⚠️ المنتج غير موجود."), parse_mode="HTML")
        await _restore_main_keyboard(message.bot, user_id)
        return

    product_id = product_info.get('id')
    if not product_id:
        await state.clear()
        await message.answer(to_rtl("⚠️ تعذر تحديد المنتج."), parse_mode="HTML")
        await _restore_main_keyboard(message.bot, user_id)
        return

    media_bytes_list = await _download_bytes_bulk(message.bot, file_ids)
    valid_bytes = [b for b in media_bytes_list if b]

    if not valid_bytes:
        await state.clear()
        await message.answer(to_rtl("⚠️ لم يتم تحميل أي وسائط. تم إلغاء العملية."), parse_mode="HTML")
        await _restore_main_keyboard(message.bot, user_id)
        return

    ext = 'jpg' if is_image else 'mp4'
    media_type = 'photo' if is_image else 'video'
    field = 'images' if is_image else 'videos'

    existing_ids = get_media_ids_by_owner('product', product_id, media_type)
    start_order = len(existing_ids)

    media_items = [
        {'data': b, 'file_name': f"{pro}_{start_order + i}.{ext}", 'media_order': start_order + i}
        for i, b in enumerate(valid_bytes)
    ]

    new_ids = save_media_bulk('product', product_id, media_type, media_items)
    final_ids = existing_ids + new_ids
    update_product_field(cat, pro, field, final_ids)

    await state.clear()

    try:
        await message.delete()
    except Exception:
        pass

    if add_media_msg_id:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=add_media_msg_id)
        except Exception:
            pass

    msg_lines = [f"✅ تم إضافة {labels['title']} المنتج <b>{pro}</b> بنجاح.", ""]
    msg_lines.append(f"📊 <b>عدد {labels['title']} الآن:</b> {len(final_ids)}")

    await message.answer(
        to_rtl("\n".join(msg_lines)),
        reply_markup=MAIN_MENU_REPLY_KB,
        parse_mode="HTML",
    )
    await show_media_manager(message, cat, pro, media_type, edit=False)
    
@router.message(EditProductStates.waiting_for_images, F.text == MEDIA_DONE_TEXT)
async def finish_images(message: types.Message, state: FSMContext):
    file_ids = (await state.get_data()).get("temp_images", [])
    await _finalize_media_update(message, state, file_ids, 'image')


@router.message(EditProductStates.waiting_for_videos, F.text == MEDIA_DONE_TEXT)
async def finish_videos(message: types.Message, state: FSMContext):
    file_ids = (await state.get_data()).get("temp_videos", [])
    await _finalize_media_update(message, state, file_ids, 'video')


