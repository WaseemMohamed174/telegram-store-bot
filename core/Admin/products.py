# Admin/products.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
import asyncio
import io

from shared.main_menu import send_main_menu_to_user
from keyboards import MAIN_MENU_REPLY_KB

from database import (
    get_products_by_category,
    get_product,
    add_product,
    get_setting,
    get_product_by_id,
    update_product_field,
    save_media_bulk,
    get_media,
    get_user,
)

from shared.moderation import guard_text, REJECTION_MSG
from shared.rtl import to_rtl

router = Router()

VIDEOS_DONE_TEXT = "تم الانتهاء من ارسال الصور و الفيديوهات"

done_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=VIDEOS_DONE_TEXT)]],
    resize_keyboard=True,
    one_time_keyboard=True,
)

class AddProductStates(StatesGroup):
    waiting_for_category_name = State()
    waiting_for_product_name = State()
    waiting_for_price = State()
    waiting_for_quantity = State()
    waiting_for_description = State()
    waiting_for_media = State()
    waiting_for_promotion_choice = State()


# ═══════════════════════════════════════════════════
#  Helpers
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
#  Display Product
# ═══════════════════════════════════════════════════
async def display_product(event, cat: str, pro: str, media_index: int = 0, media_type: str = "photo", extra_buttons: list = None):
    product = get_product(cat, pro)
    if not product:
        msg = to_rtl("المنتج غير موجود.")
        if isinstance(event, types.CallbackQuery):
            await event.answer(msg, show_alert=True)
        else:
            await event.answer(msg)
        return

    images = product['images']
    videos = product['videos']
    products_in_cat = get_products_by_category(cat)
    products_list = list(products_in_cat.keys())
    len_products = len(products_in_cat)
    current_product_index = products_list.index(pro)

    is_callback = isinstance(event, types.CallbackQuery)
    callback = event if is_callback else None
    msg = event.message if is_callback else event

    if media_type == "video" and videos:
        media_list = videos
        input_media_class = types.InputMediaVideo
        media_type_arabic = "فيديو"
    else:
        media_list = images
        input_media_class = types.InputMediaPhoto
        media_type_arabic = "صورة"

    current_media = get_media(media_list[media_index]) if 0 <= media_index < len(media_list) else None

    active_status = "🟢 نشط" if product['is_active'] else "🔴 غير نشط"

    lines = [
        "<b>📦 بيانات المنتج</b>",
        f"<b>📌 الاسم:</b> <i>{pro}</i>",
        f"<b>💰 السعر:</b> <code>{product['price']}</code>",
        f"<b>📊 الكمية المتوفرة:</b> <code>{product['quantity']}</code>",
        f"<b>📝 الوصف:</b> {product['description']}",
        f"<b>الحالة:</b> {active_status}",
        "",
        f"<b>🔢 رقم المنتج:</b> ({current_product_index + 1}/{len_products})",
    ]

    if current_media:
        lines.append(f"<b>🔢 رقم {media_type_arabic}:</b> ({media_index + 1}/{len(media_list)})")
    else:
        lines.append(f"<b>⚠️ لا توجد {media_type_arabic} لعرضها</b>")

    description = to_rtl("\n".join(lines))
    rows = []

    if current_media and len(media_list) > 1:
        total = len(media_list)
        prev_idx = (media_index - 1) % total
        next_idx = (media_index + 1) % total
        media_label = "🖼️" if media_type == "photo" else "🎥"
        rows.append([
            InlineKeyboardButton(text="◀️", callback_data=f"prev_{media_type}:{cat}:{pro}:{prev_idx}"),
            InlineKeyboardButton(text=f"{media_label} ({media_index + 1}/{total})", callback_data="ignore"),
            InlineKeyboardButton(text="▶️", callback_data=f"next_{media_type}:{cat}:{pro}:{next_idx}"),
        ])

    prev_prod_idx = (current_product_index - 1) % len_products
    next_prod_idx = (current_product_index + 1) % len_products
    rows.append([
        InlineKeyboardButton(text="◀️", callback_data=f"prev_product:{cat}:{prev_prod_idx}"),
        InlineKeyboardButton(text=f"📦 ({current_product_index + 1}/{len_products})", callback_data="ignore"),
        InlineKeyboardButton(text="▶️", callback_data=f"next_product:{cat}:{next_prod_idx}"),
    ])

    if media_type == "photo" and videos:
        rows.append([InlineKeyboardButton(text="🟢 الفيديوهات", callback_data=f"show_videos:{cat}:{pro}")])
    elif media_type == "video" and images:
        rows.append([InlineKeyboardButton(text="🖼️ عرض الصور", callback_data=f"show_photos:{cat}:{pro}")])

    rows.append([InlineKeyboardButton(text="تعديل المنتج", callback_data=f"edit_product_menu:{cat}:{pro}")])
    rows.append([InlineKeyboardButton(text="🔙 الرجوع", callback_data=f"show_category_delete_message:{cat}")])

    if extra_buttons:
        rows.append(extra_buttons)

    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)

    if extra_buttons:
        await msg.edit_text(description, reply_markup=keyboard, parse_mode="HTML")
        return

    if not current_media:
        if is_callback:
            if msg.photo or msg.video:
                await msg.delete()
                await msg.answer(description, reply_markup=keyboard, parse_mode="HTML")
            else:
                await msg.edit_text(description, reply_markup=keyboard, parse_mode="HTML")
            await callback.answer()
        else:
            await msg.answer(description, reply_markup=keyboard, parse_mode="HTML")
        return

    if not is_callback:
        if media_type == "video":
            await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")
        else:
            await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")
        return

    if msg.photo or msg.video:
        try:
            media = input_media_class(media=_make_input_file(current_media), caption=description, parse_mode="HTML")
            await msg.edit_media(media=media, reply_markup=keyboard)
        except Exception:
            await msg.delete()
            if media_type == "video":
                await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")
            else:
                await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")
    else:
        await msg.delete()
        if media_type == "video":
            await msg.answer_video(video=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")
        else:
            await msg.answer_photo(photo=_make_input_file(current_media), caption=description, reply_markup=keyboard, parse_mode="HTML")

    await callback.answer()


# ═══════════════════════════════════════════════════
#  Product Display Handlers
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("show_product:"))
async def show_product_handler(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":", 2)
    await display_product(callback, cat, pro, media_index=0, media_type="photo")


@router.callback_query(F.data.startswith("show_photos:"))
async def show_photos(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":", 2)
    product = get_product(cat, pro)
    if product and product['images']:
        await display_product(callback, cat, pro, media_index=0, media_type="photo")
    else:
        await callback.answer(to_rtl("لا توجد صور لهذا المنتج"), show_alert=True)


@router.callback_query(F.data.startswith("show_videos:"))
async def show_videos(callback: types.CallbackQuery):
    _, cat, pro = callback.data.split(":", 2)
    product = get_product(cat, pro)
    if product and product['videos']:
        await display_product(callback, cat, pro, media_index=0, media_type="video")
    else:
        await callback.answer(to_rtl("لا توجد فيديوهات لهذا المنتج"), show_alert=True)


@router.callback_query(F.data.startswith("prev_photo:") | F.data.startswith("next_photo:"))
async def navigate_photo(callback: types.CallbackQuery):
    _, cat, pro, index_str = callback.data.split(":")
    await display_product(callback, cat, pro, media_index=int(index_str), media_type="photo")


@router.callback_query(F.data.startswith("prev_video:") | F.data.startswith("next_video:"))
async def navigate_video(callback: types.CallbackQuery):
    _, cat, pro, index_str = callback.data.split(":")
    await display_product(callback, cat, pro, media_index=int(index_str), media_type="video")


@router.callback_query(F.data.startswith("prev_product:") | F.data.startswith("next_product:"))
async def navigate_product(callback: types.CallbackQuery):
    _, cat, index_str = callback.data.split(":")
    products_list = list(get_products_by_category(cat).keys())
    pro = products_list[int(index_str)]
    await display_product(callback, cat, pro, media_index=0, media_type="photo")


# ═══════════════════════════════════════════════════
#  Add Product Flow
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("add_product:"))
async def add_product_callback(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split(":", 1)[1]
    await state.set_state(AddProductStates.waiting_for_product_name)
    await state.update_data(category=category)
    await callback.message.answer(
        to_rtl(
        f"✅ <b>تم اختيار الفئة:</b> <i>{category}</i>\n\n"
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
        "الوسائط المخالفة لن يتم اعتمادها.</i>"),
        parse_mode="HTML",
    )
    await callback.message.answer("✏️ <b>ادخل اسم المنتج</b>", parse_mode="HTML")
    await callback.answer()


@router.message(AddProductStates.waiting_for_product_name)
async def process_product_name(message: types.Message, state: FSMContext):
    product_name = message.text.strip()
    if not product_name:
        await message.answer(to_rtl("⚠️ اسم المنتج لا يمكن أن يكون فارغًا."), parse_mode="HTML")
        return

    if not await guard_text(message.bot, message.from_user.id, product_name, "إضافة منتج"):
        await message.answer(REJECTION_MSG)
        return

    await state.update_data(product_name=product_name)
    await message.answer(to_rtl("💰 <b>ادخل سعر المنتج</b>"), parse_mode="HTML")
    await state.set_state(AddProductStates.waiting_for_price)


@router.message(AddProductStates.waiting_for_price)
async def process_product_price(message: types.Message, state: FSMContext):
    try:
        price = float(message.text)
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل رقمًا صحيحًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(price=price)
    await message.answer(to_rtl("📦 <b>ادخل الكمية المتاحة</b>"), parse_mode="HTML")
    await state.set_state(AddProductStates.waiting_for_quantity)


@router.message(AddProductStates.waiting_for_quantity)
async def process_product_quantity(message: types.Message, state: FSMContext):
    try:
        quantity = int(message.text)
        if quantity < 0:
            raise ValueError
    except ValueError:
        await message.answer(to_rtl("⚠️ أدخل عددًا صحيحًا غير سالب."), parse_mode="HTML")
        return
    await state.update_data(quantity=quantity)
    await message.answer(to_rtl("📝 <b>ادخل وصف المنتج</b>"), parse_mode="HTML")
    await state.set_state(AddProductStates.waiting_for_description)


@router.message(AddProductStates.waiting_for_description)
async def process_product_description(message: types.Message, state: FSMContext):
    description = message.text.strip()

    if not await guard_text(message.bot, message.from_user.id, description, "إضافة منتج"):
        await message.answer(REJECTION_MSG)
        return

    await state.update_data(description=description)
    await message.answer(
        to_rtl("📎 أرسل الصور أو الفيديوهات التي تريد حفظها، وعندما تنتهي اضغط على زر 'تم الانتهاء'.")
,
        reply_markup=done_kb,
    )
    await state.set_state(AddProductStates.waiting_for_media)


@router.message(AddProductStates.waiting_for_media, F.photo)
async def process_product_images(message: types.Message, state: FSMContext):
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    images = data.get("images", [])
    images.append(file_id)
    await state.update_data(images=images)


@router.message(AddProductStates.waiting_for_media, F.video)
async def process_product_videos(message: types.Message, state: FSMContext):
    file_id = message.video.file_id
    data = await state.get_data()
    videos = data.get("videos", [])
    videos.append(file_id)
    await state.update_data(videos=videos)


@router.message(AddProductStates.waiting_for_media, F.text == VIDEOS_DONE_TEXT)
async def finish_media(message: types.Message, state: FSMContext):
    data = await state.get_data()
    category = data["category"]
    product_name = data["product_name"]
    price = data["price"]
    quantity = data["quantity"]
    description = data["description"]
    images_ids = data.get("images", [])
    videos_ids = data.get("videos", [])

    image_bytes_list, video_bytes_list = await asyncio.gather(
        _download_bytes_bulk(message.bot, images_ids),
        _download_bytes_bulk(message.bot, videos_ids),
    )

    approved_images = [
        {
            'data': img_bytes,
            'file_name': f"{product_name}_{idx}.jpg",
            'media_order': idx,
        }
        for idx, img_bytes in enumerate(b for b in image_bytes_list if b)
    ]
    approved_videos = [
        {
            'data': vid_bytes,
            'file_name': f"{product_name}_{idx}.mp4",
            'media_order': idx,
        }
        for idx, vid_bytes in enumerate(b for b in video_bytes_list if b)
    ]

    product_id = add_product(
        category=category,
        name=product_name,
        price=price,
        quantity=quantity,
        description=description,
        images=[],
        videos=[],
    )

    if not product_id:
        await state.clear()
        await message.answer(
            to_rtl("⚠️ <b>فشل إضافة المنتج، ربما يوجد منتج بنفس الاسم في نفس الفئة.</b>"),
            parse_mode="HTML",
        )
        await _restore_main_keyboard(message.bot, message.from_user.id)
        return

    image_media_ids = save_media_bulk('product', product_id, 'photo', approved_images) if approved_images else []
    video_media_ids = save_media_bulk('product', product_id, 'video', approved_videos) if approved_videos else []

    if image_media_ids:
        update_product_field(category, product_name, 'images', image_media_ids)
    if video_media_ids:
        update_product_field(category, product_name, 'videos', video_media_ids)

    adder = get_user(message.from_user.id)
    adder_name = (adder.get('name') if adder else None) or f"ID:{message.from_user.id}"

    admin_group_id = get_setting('admin_group_id')
    if admin_group_id:
        notif_lines = [
            "🆕 <b>منتج جديد تمت إضافته</b>\n",
            f"👤 <b>أضيف بواسطة:</b> {adder_name}",
            f"🆔 <b>معرفه:</b> <code>{message.from_user.id}</code>\n",
            "━━━━━━━━━━━━━━━━━━━━",
            f"📂 <b>الفئة:</b> {category}",
            f"📌 <b>الاسم:</b> {product_name}",
            f"💰 <b>السعر:</b> {price}",
            f"📊 <b>الكمية:</b> {quantity}",
            f"📝 <b>الوصف:</b> {description or 'لا يوجد'}",
            "━━━━━━━━━━━━━━━━━━━━",
            f"🖼️ <b>عدد الصور:</b> {len(image_media_ids)}",
            f"🎥 <b>عدد الفيديوهات:</b> {len(video_media_ids)}",
        ]
        try:
            await message.bot.send_message(int(admin_group_id), to_rtl("\n".join(notif_lines)), parse_mode="HTML")
        except Exception as e:
            print(f"⚠️ فشل إشعار جروب الإدارة: {e}")

    await state.update_data(product_id=product_id, category=category, product_name=product_name)
    await state.set_state(AddProductStates.waiting_for_promotion_choice)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ نعم، اعرضه في القناة", callback_data="promote_yes")],
        [InlineKeyboardButton(text="⏭️ تخطي", callback_data="promote_no")],
    ])
    await message.answer(
        to_rtl(
            "✅ <b>تم إضافة المنتج بنجاح.</b>\n\n"
            "هل تريد عرض هذا المنتج في قناة المتجر؟"
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await _restore_main_keyboard(message.bot, message.from_user.id)


# ═══════════════════════════════════════════════════
#  Promote Product
# ═══════════════════════════════════════════════════
@router.callback_query(F.data == "promote_yes", AddProductStates.waiting_for_promotion_choice)
async def promote_yes(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    product_id = data.get("product_id")
    user_id = callback.from_user.id

    if not product_id:
        await callback.answer(to_rtl("حدث خطأ، حاول مرة أخرى."), show_alert=True)
        await state.clear()
        await _restore_main_keyboard(callback.bot, user_id)
        return

    product_info = get_product_by_id(product_id)
    if not product_info:
        await callback.answer(to_rtl("المنتج غير موجود."), show_alert=True)
        await state.clear()
        await _restore_main_keyboard(callback.bot, user_id)
        return

    cat, pro, product = product_info

    bot_me = await callback.bot.me()
    bot_username = bot_me.username
    deep_link = f"https://t.me/{bot_username}?start=product_{product_id}"

    active_status = "🟢 نشط" if product['is_active'] else "🔴 غير نشط"
    caption = to_rtl(
        f"<b>📦 منتج جديد في المتجر</b>\n\n"
        f"<b>📌 الاسم:</b> <i>{pro}</i>\n"
        f"<b>💰 السعر:</b> <code>{product['price']}</code>\n"
        f"<b>📊 الكمية المتوفرة:</b> <code>{product['quantity']}</code>\n"
        f"<b>📝 الوصف:</b> {product['description']}\n"
        f"<b>الحالة:</b> {active_status}\n\n"
        f"<i>اضغط الزر أدناه للطلب مباشرة 🛒</i>"
    )

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 اشتري الان", url=deep_link)]
    ])

    channel_id_str = get_setting('channel_id')
    if not channel_id_str:
        await callback.answer(to_rtl("لم يتم ضبط معرف القناة في الإعدادات."), show_alert=True)
        await state.clear()
        await _restore_main_keyboard(callback.bot, user_id)
        return
    channel_id = int(channel_id_str)

    first_image = get_media(product['images'][0]) if product['images'] else None

    try:
        if first_image:
            await callback.bot.send_photo(
                chat_id=channel_id,
                photo=_make_input_file(first_image),
                caption=caption,
                reply_markup=markup,
                parse_mode="HTML",
            )
        else:
            await callback.bot.send_message(
                chat_id=channel_id,
                text=caption,
                reply_markup=markup,
                parse_mode="HTML",
            )
    except Exception as e:
        print(f"Error sending to channel: {e}")
        await callback.answer(to_rtl("حدث خطأ أثناء النشر في القناة."), show_alert=True)

    await state.clear()
    try:
        await callback.message.edit_text(to_rtl("✅ تم إضافة المنتج بنجاح ونشره في القناة."), parse_mode="HTML")
    except Exception:
        pass
    await display_product(callback, cat, pro)


@router.callback_query(F.data == "promote_no", AddProductStates.waiting_for_promotion_choice)
async def promote_no(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    product_id = data.get("product_id")
    await state.clear()

    product_info = get_product_by_id(product_id) if product_id else None
    if not product_info:
        await callback.answer(to_rtl("تم التخطي."))
        await _restore_main_keyboard(callback.bot, callback.from_user.id)
        return

    cat, pro, _ = product_info
    try:
        await callback.message.edit_text(to_rtl("✅ تم إضافة المنتج بنجاح."), parse_mode="HTML")
    except Exception:
        pass
    await display_product(callback, cat, pro)


