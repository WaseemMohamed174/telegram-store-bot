# shared/safe_render.py

from aiogram import types
from aiogram.exceptions import TelegramBadRequest
from shared.rtl import to_rtl


def _has_media(msg: types.Message) -> bool:
    return bool(
        msg.photo or msg.video or msg.document
        or msg.animation or msg.audio or msg.voice or msg.sticker
    )


async def safe_render_or_edit(event, text: str, markup, edit: bool = True,
                              parse_mode: str = "HTML", rtl: bool = True):
    out_text = to_rtl(text) if rtl else text

    if isinstance(event, types.CallbackQuery):
        msg = event.message
        if _has_media(msg):
            try:
                await msg.delete()
            except Exception:
                pass
            try:
                await msg.answer(out_text, reply_markup=markup, parse_mode=parse_mode)
            except Exception as e:
                print(f"⚠️ فشل الإرسال: {e}")
            await event.answer()
            return

        if edit:
            try:
                await msg.edit_text(out_text, reply_markup=markup, parse_mode=parse_mode)
                await event.answer()
                return
            except TelegramBadRequest as e:
                if "message is not modified" in str(e):
                    await event.answer()
                    return
            except Exception:
                pass

        try:
            await msg.answer(out_text, reply_markup=markup, parse_mode=parse_mode)
        except Exception as e:
            print(f"⚠️ فشل الإرسال: {e}")
        await event.answer()
        return

    await event.answer(out_text, reply_markup=markup, parse_mode=parse_mode)