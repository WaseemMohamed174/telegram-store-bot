# shared/permissions.py

from functools import wraps
from aiogram import types
from database import get_user, has_permission


def require_perm(perm_key: str):
    def decorator(handler):
        @wraps(handler)
        async def wrapper(event, *args, **kwargs):
            user = get_user(event.from_user.id)
            if user and user.get('role') == 'employee' and not has_permission(event.from_user.id, perm_key):
                msg = "⚠️ هذا القسم غير متاح لك، تواصل مع الأدمن."
                if isinstance(event, types.CallbackQuery):
                    await event.answer(msg, show_alert=True)
                else:
                    await event.answer(msg)
                return
            return await handler(event, *args, **kwargs)
        return wrapper
    return decorator
