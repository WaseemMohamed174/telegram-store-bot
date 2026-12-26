# Chat/chat_router.py

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import (
    get_order, get_user, is_admin,
    get_chat_session, get_chat_session_by_order,
    get_chat_session_by_complaint,
    get_active_chat_session_for_user,
    create_chat_session, update_chat_session,
    update_chat_session_status,
    add_chat_message, get_undelivered_chat_messages,
    mark_chat_message_delivered, mark_chat_messages_read,
    get_any_chat_session_for_user,
    get_complaint_by_id,
    get_session_subject_ar,
    get_employee_permissions,
    get_connection,
)

from Client.chat_utils import (
    CHAT_END_BTN, CHAT_PAUSE_BTN, CHAT_RESUME_BTN,
    extract_message_data, relay_message,
    get_pending_accept_keyboard, get_postpone_durations_keyboard,
    get_notify_other_keyboard,
    get_new_session_keyboard,
    get_resume_request_keyboard,
    get_active_chat_reply_keyboard, get_paused_chat_reply_keyboard,
    hours_later_iso, minutes_later_iso,
    format_duration_ar,
)

from keyboards import get_main_keyboard_for_role
from shared.main_menu import send_main_menu_to_user
from shared.rtl import to_rtl
import json

router = Router()


# ═══════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════
def _safe_name(user):
    if not user:
        return 'مجهول'
    return user.get('name') or ('مجهولة' if user.get('gender') == 'امرأة' else 'مجهول')


async def _restore_main_keyboard(bot, user_id: int):
    user = get_user(user_id)
    if not user:
        return
    role = user.get('role', 'client')
    perms = get_employee_permissions(user_id) if role == 'employee' else None
    kb = get_main_keyboard_for_role(role, perms)
    try:
        m = await bot.send_message(user_id, "🏠", reply_markup=kb)
        await m.delete()
    except Exception as e:
        print(f"⚠️ فشل تحديث الكيبورد لـ {user_id}: {e}")


async def notify_both_active(bot, session: dict):
    client_id = session['client_user_id']
    staff_id = session['staff_user_id']
    subject = get_session_subject_ar(session)

    client = get_user(client_id)
    staff = get_user(staff_id)
    client_name = (client.get('name') if client else None) or 'العميل'
    staff_name = (staff.get('name') if staff else None) or 'الموظف'

    reply_kb = get_active_chat_reply_keyboard()

    client_text = to_rtl(
        f"🟢 <b>بدأت المحادثة مع الموظف {staff_name}</b>\n"
        f"{subject}\n\n"
        f"⚠️ أي رسالة هتبعتها من دلوقتي (نص، صورة، فيديو، صوت، ملفات...) "
        f"هتروح مباشرة للموظف."
    )
    staff_text = to_rtl(
        f"🟢 <b>بدأت المحادثة مع العميل {client_name}</b>\n"
        f"{subject}\n\n"
        f"⚠️ أي رسالة هتبعتها من دلوقتي هتروح مباشرة للعميل."
    )

    for uid, txt in ((client_id, client_text), (staff_id, staff_text)):
        try:
            await bot.send_message(uid, txt, reply_markup=reply_kb, parse_mode="HTML")
        except Exception as e:
            print(f"⚠️ فشل إشعار {uid}: {e}")


# ═══════════════════════════════════════════════════
#  Chat Open Handler
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_open:"))
async def chat_open_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()

    parts = callback.data.split(":")
    is_complaint = len(parts) >= 3 and parts[1] == "complaint"

    if is_complaint:
        complaint_id = int(parts[2])
        order_id = None
    else:
        order_id = int(parts[1])
        complaint_id = None

    user_id = callback.from_user.id
    user = get_user(user_id)
    if not user:
        await callback.answer(to_rtl("⚠️ غير مسجل."), show_alert=True)
        return

    if is_complaint:
        await _handle_complaint_chat_open(callback, user, user_id, complaint_id)
    else:
        await _handle_order_chat_open(callback, user, user_id, order_id)


async def _handle_complaint_chat_open(callback, user, user_id, complaint_id):
    complaint = get_complaint_by_id(complaint_id)
    if not complaint:
        await callback.answer(to_rtl("⚠️ الشكوى غير موجودة."), show_alert=True)
        return

    client_id = complaint['user_id']

    if user_id == client_id:
        staff_id = complaint.get('processed_by_user_id') or complaint.get('resolved_by_user_id')
        if not staff_id:
            await callback.answer(
                to_rtl("⚠️ لم يتم تعيين موظف لهذه الشكوى بعد.\nافتحها من لوحة الأدمن أولاً."),
                show_alert=True
            )
            return
        my_role = 'client'
    elif is_admin(user_id):
        staff_id = user_id
        my_role = 'staff'
    elif user_id in (complaint.get('processed_by_user_id'), complaint.get('resolved_by_user_id')):
        staff_id = user_id
        my_role = 'staff'
    else:
        await callback.answer(to_rtl("⚠️ غير مسموح."), show_alert=True)
        return

    existing = get_chat_session_by_complaint(complaint_id)

    if existing:
        if existing['status'] in ('active', 'paused'):
            kb = get_active_chat_reply_keyboard() if existing['status'] == 'active' else get_paused_chat_reply_keyboard()
            status_ar = 'نشطة' if existing['status'] == 'active' else 'معلقة'
            await callback.message.answer(
                to_rtl(f"ℹ️ عندك محادثة {status_ar} على الشكوى #{complaint_id}."),
                reply_markup=kb,
                parse_mode="HTML",
            )
            await callback.answer()
            return
        if existing['status'] == 'pending':
            await callback.answer(to_rtl("ℹ️ فيه طلب محادثة قيد الانتظار بالفعل."), show_alert=True)
            return
        if existing['status'] in ('postponed', 'awaiting_both'):
            await callback.answer(
                to_rtl(f"⏸️ فيه محادثة مؤجلة/قيد الانتظار على الشكوى #{complaint_id}."),
                show_alert=True,
            )
            return

    deadline = hours_later_iso(24)
    session_id = create_chat_session(
        complaint_id=complaint_id,
        client_user_id=client_id,
        staff_user_id=staff_id,
        initiator=my_role,
        deadline=deadline,
    )
    if not session_id:
        await callback.answer(to_rtl("⚠️ فشل إنشاء المحادثة."), show_alert=True)
        return

    client = get_user(client_id)
    staff = get_user(staff_id)
    client_name = (client.get('name') if client else None) or 'العميل'
    staff_name = (staff.get('name') if staff else None) or 'الموظف'

    other_id = staff_id if my_role == 'client' else client_id
    other_role_ar = 'الموظف' if my_role == 'client' else 'العميل'
    my_name = staff_name if my_role == 'staff' else client_name

    notif_text = to_rtl(
        f"💬 <b>طلب فتح محادثة</b>\n\n"
        f"{other_role_ar}: <b>{my_name}</b>\n"
        f"بخصوص <b>الشكوى #{complaint_id}</b>\n\n"
        f"هل تحب توافق على فتح المحادثة؟"
    )
    kb = get_pending_accept_keyboard(session_id)

    try:
        await callback.bot.send_message(other_id, notif_text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        print(f"⚠️ فشل إشعار الطرف التاني {other_id}: {e}")

    await callback.message.answer(
        to_rtl("✅ تم إرسال طلب فتح المحادثة للطرف التاني.\nسيتم إشعارك عند الرد."),
        parse_mode="HTML",
    )
    await callback.answer()


async def _handle_order_chat_open(callback, user, user_id, order_id):
    order = get_order(order_id)
    if not order:
        await callback.answer(to_rtl("⚠️ الطلب غير موجود."), show_alert=True)
        return

    client_id = order['user_id']
    staff_id = order.get('approved_by_user_id')

    if not staff_id:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT approved_by_user_id FROM orders WHERE id = ?", (order_id,))
            row = cur.fetchone()
            staff_id = row['approved_by_user_id'] if row else None

    if not staff_id:
        await callback.answer(to_rtl("⚠️ لا يمكن فتح محادثة: الطلب لم تتم الموافقة عليه بعد."), show_alert=True)
        return

    if user_id == client_id:
        my_role = 'client'
    elif user_id == staff_id:
        my_role = 'staff'
    else:
        await callback.answer(to_rtl("⚠️ هذا ليس طلبك."), show_alert=True)
        return

    existing = get_chat_session_by_order(order_id)

    if existing:
        if existing['status'] in ('active', 'paused'):
            kb = get_active_chat_reply_keyboard() if existing['status'] == 'active' else get_paused_chat_reply_keyboard()
            status_ar = 'نشطة' if existing['status'] == 'active' else 'معلقة'
            await callback.message.answer(
                to_rtl(f"ℹ️ عندك محادثة {status_ar} على الطلب #{order_id}."),
                reply_markup=kb,
                parse_mode="HTML",
            )
            await callback.answer()
            return
        if existing['status'] == 'pending':
            await callback.answer(to_rtl("ℹ️ فيه طلب محادثة قيد الانتظار بالفعل."), show_alert=True)
            return
        if existing['status'] in ('postponed', 'awaiting_both'):
            await callback.answer(
                to_rtl(f"⏸️ فيه محادثة مؤجلة/قيد الانتظار على الطلب #{order_id}."),
                show_alert=True,
            )
            return

    deadline = hours_later_iso(24)
    session_id = create_chat_session(
        order_id=order_id,
        client_user_id=client_id,
        staff_user_id=staff_id,
        initiator=my_role,
        deadline=deadline,
    )
    if not session_id:
        await callback.answer(to_rtl("⚠️ فشل إنشاء المحادثة."), show_alert=True)
        return

    client = get_user(client_id)
    staff = get_user(staff_id)
    client_name = (client.get('name') if client else None) or 'العميل'
    staff_name = (staff.get('name') if staff else None) or 'الموظف'

    other_id = staff_id if my_role == 'client' else client_id
    other_role_ar = 'الموظف' if my_role == 'client' else 'العميل'
    my_name = staff_name if my_role == 'staff' else client_name

    notif_text = to_rtl(
        f"💬 <b>طلب فتح محادثة</b>\n\n"
        f"{other_role_ar}: <b>{my_name}</b>\n"
        f"بخصوص الطلب: <b>#{order_id}</b>\n\n"
        f"هل تحب توافق على فتح المحادثة؟"
    )
    kb = get_pending_accept_keyboard(session_id)

    try:
        await callback.bot.send_message(other_id, notif_text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        print(f"⚠️ فشل إشعار الطرف التاني {other_id}: {e}")

    await callback.message.answer(
        to_rtl("✅ تم إرسال طلب فتح المحادثة للطرف التاني.\nسيتم إشعارك عند الرد."),
        parse_mode="HTML",
    )
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Accept / Reject
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_accept:"))
async def chat_accept_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return
    if session['status'] != 'pending':
        await callback.answer(to_rtl("ℹ️ الجلسة في حالة تانية."), show_alert=True)
        return

    update_chat_session_status(session_id, 'active')
    session = get_chat_session(session_id)

    try:
        await callback.message.delete()
    except Exception:
        pass

    await notify_both_active(callback.bot, session)
    await callback.answer(to_rtl("✅ تم بدء المحادثة."), show_alert=True)


@router.callback_query(F.data.startswith("chat_reject:"))
async def chat_reject_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return
    if session['status'] != 'pending':
        await callback.answer(to_rtl("ℹ️ الجلسة في حالة تانية."), show_alert=True)
        return

    update_chat_session_status(session_id, 'cancelled')

    try:
        await callback.message.delete()
    except Exception:
        pass

    notif_to = session['staff_user_id'] if session['initiator'] == 'staff' else session['client_user_id']
    subject = get_session_subject_ar(session)

    try:
        await callback.bot.send_message(
            notif_to,
            to_rtl(f"❌ تم إلغاء طلب فتح المحادثة بخصوص {subject}."),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")

    await callback.answer(to_rtl("تم الإلغاء."), show_alert=True)


# ═══════════════════════════════════════════════════
#  Postpone
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_postpone:"))
async def chat_postpone_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return
    if session['status'] not in ('pending', 'active', 'awaiting_both'):
        await callback.answer(to_rtl("ℹ️ ما ينفعش تأجيل في الحالة دي."), show_alert=True)
        return

    kb = get_postpone_durations_keyboard(session_id)
    await callback.message.answer(to_rtl("⏸️ اختر مدة التأجيل:"), reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("chat_postpone_set:"))
async def chat_postpone_set_handler(callback: types.CallbackQuery):
    _, session_id_str, minutes_str = callback.data.split(":")
    session_id = int(session_id_str)
    minutes = int(minutes_str)

    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return

    until = minutes_later_iso(minutes)
    update_chat_session(
        session_id,
        status='postponed',
        postponed_until=until,
        staff_approved_resume=0,
        client_approved_resume=0,
    )

    try:
        await callback.message.delete()
    except Exception:
        pass

    user_id = callback.from_user.id
    other_id = session['staff_user_id'] if user_id == session['client_user_id'] else session['client_user_id']

    duration_ar = format_duration_ar(minutes)
    subject = get_session_subject_ar(session)
    try:
        await callback.bot.send_message(
            other_id,
            to_rtl(f"⏸️ تم تأجيل المحادثة بخصوص {subject} لمدة {duration_ar}."),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")

    await callback.answer(to_rtl(f"⏸️ تم التأجيل لـ {duration_ar}."), show_alert=True)


@router.callback_query(F.data.startswith("chat_cancel_postpone:"))
async def chat_cancel_postpone_handler(callback: types.CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Resume Accept (after postpone)
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_resume_accept:"))
async def chat_resume_accept_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return
    if session['status'] != 'awaiting_both':
        await callback.answer(to_rtl("ℹ️ الجلسة مش في حالة انتظار."), show_alert=True)
        return

    user_id = callback.from_user.id
    if user_id == session['client_user_id']:
        update_chat_session(session_id, client_approved_resume=1)
    elif user_id == session['staff_user_id']:
        update_chat_session(session_id, staff_approved_resume=1)
    else:
        await callback.answer(to_rtl("⚠️ غير مسموح."), show_alert=True)
        return

    session = get_chat_session(session_id)

    try:
        await callback.message.edit_text(
            to_rtl("✅ تم تسجيل موافقتك. في انتظار الطرف التاني..."),
            parse_mode="HTML",
        )
    except Exception:
        pass

    if session['staff_approved_resume'] == 1 and session['client_approved_resume'] == 1:
        update_chat_session(session_id, status='active')
        session = get_chat_session(session_id)
        await notify_both_active(callback.bot, session)
        await callback.answer(to_rtl("🎉 الطرفين جاهزين! بدأت المحادثة."), show_alert=True)
    else:
        await callback.answer(to_rtl("✅ تم تسجيل موافقتك."), show_alert=False)


# ═══════════════════════════════════════════════════
#  Notify Other / Resume Request
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_notify_other:"))
async def chat_notify_other_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return

    user_id = callback.from_user.id
    if user_id == session['client_user_id']:
        requester_name_role = 'العميل'
        other_id = session['staff_user_id']
    elif user_id == session['staff_user_id']:
        requester_name_role = 'الموظف'
        other_id = session['client_user_id']
    else:
        await callback.answer(to_rtl("⚠️ غير مسموح."), show_alert=True)
        return

    if session['status'] not in ('postponed', 'awaiting_both'):
        await callback.answer(to_rtl("ℹ️ لا يمكن طلب الاستئناف في الحالة دي."), show_alert=True)
        return

    requester = get_user(user_id)
    requester_name = (requester.get('name') if requester else None) or f"ID:{user_id}"

    subject = get_session_subject_ar(session)
    request_text = to_rtl(
        f"🔔 <b>طلب استئناف محادثة</b>\n\n"
        f"👤 <b>{requester_name_role}:</b> {requester_name}\n"
        f"📦 <b>{subject}</b>\n\n"
        f"الطرف التاني عايز يستأنف المحادثة بدري.\n"
        f"هل توافق على فتح المحادثة الآن؟"
    )

    kb = get_resume_request_keyboard(session_id)

    try:
        await callback.bot.send_message(other_id, request_text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        print(f"⚠️ فشل إرسال طلب الاستئناف لـ {other_id}: {e}")
        await callback.answer(to_rtl("⚠️ فشل إرسال الطلب."), show_alert=True)
        return

    try:
        await callback.message.delete()
    except Exception:
        pass

    await callback.answer(to_rtl("✅ تم إرسال طلب الاستئناف للطرف التاني."), show_alert=True)


@router.callback_query(F.data.startswith("chat_resume_approve:"))
async def chat_resume_approve_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return

    if session['status'] not in ('postponed', 'awaiting_both'):
        await callback.answer(to_rtl("ℹ️ الجلسة تغيّرت حالتها بالفعل."), show_alert=True)
        return

    update_chat_session(
        session_id,
        status='active',
        postponed_until=None,
        staff_approved_resume=1,
        client_approved_resume=1,
        pause_by='none',
    )
    session = get_chat_session(session_id)

    try:
        await callback.message.edit_text(
            to_rtl("✅ تمت الموافقة على الاستئناف. جاري فتح المحادثة..."),
            parse_mode="HTML",
        )
    except Exception:
        pass

    await notify_both_active(callback.bot, session)
    await callback.answer(to_rtl("🎉 تم استئناف المحادثة."), show_alert=True)


@router.callback_query(F.data.startswith("chat_resume_reject:"))
async def chat_resume_reject_handler(callback: types.CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    session = get_chat_session(session_id)
    if not session:
        await callback.answer(to_rtl("⚠️ الجلسة غير موجودة."), show_alert=True)
        return

    try:
        await callback.message.edit_text(to_rtl("❌ تم رفض طلب الاستئناف."), parse_mode="HTML")
    except Exception:
        pass

    user_id = callback.from_user.id
    requester_id = session['staff_user_id'] if user_id == session['client_user_id'] else session['client_user_id']

    subject = get_session_subject_ar(session)
    try:
        await callback.bot.send_message(
            requester_id,
            to_rtl(
                f"❌ تم رفض طلب الاستئناف بخصوص {subject}.\n"
                f"المحادثة هتفضل مؤجلة لحد انتهاء وقت التأجيل."
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")

    await callback.answer(to_rtl("تم الرفض."), show_alert=True)


# ═══════════════════════════════════════════════════
#  Cancel Handlers
# ═══════════════════════════════════════════════════
@router.callback_query(F.data.startswith("chat_cancel_notify:"))
async def chat_cancel_notify_handler(callback: types.CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data == "chat_cancel_new")
async def chat_cancel_new_handler(callback: types.CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()


# ═══════════════════════════════════════════════════
#  Reply Keyboard: End / Pause / Resume
# ═══════════════════════════════════════════════════
@router.message(F.chat.type == 'private', F.text == CHAT_END_BTN)
async def chat_end_reply_button(message: types.Message):
    user_id = message.from_user.id
    session = get_active_chat_session_for_user(user_id)
    if not session:
        session = get_any_chat_session_for_user(user_id)

    if not session or session['status'] in ('ended', 'cancelled', 'timeout_alerted', 'stuck_alerted'):
        await _restore_main_keyboard(message.bot, user_id)
        return

    update_chat_session_status(session['id'], 'ended')
    subject = get_session_subject_ar(session)
    other_id = session['staff_user_id'] if user_id == session['client_user_id'] else session['client_user_id']

    try:
        await message.answer(to_rtl(f"🛑 تم إنهاء المحادثة بخصوص {subject}."), parse_mode="HTML")
    except Exception:
        pass
    try:
        await message.bot.send_message(
            other_id,
            to_rtl(f"🛑 تم إنهاء المحادثة بخصوص {subject}."),
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")

    await _restore_main_keyboard(message.bot, user_id)
    await _restore_main_keyboard(message.bot, other_id)


@router.message(F.chat.type == 'private', F.text == CHAT_PAUSE_BTN)
async def chat_pause_reply_button(message: types.Message):
    user_id = message.from_user.id
    session = get_active_chat_session_for_user(user_id)
    if not session or session['status'] != 'active':
        await _restore_main_keyboard(message.bot, user_id)
        return

    pause_by = 'client' if user_id == session['client_user_id'] else 'staff'
    other_id = session['staff_user_id'] if user_id == session['client_user_id'] else session['client_user_id']

    update_chat_session(session['id'], status='paused', pause_by=pause_by)

    paused_kb = get_paused_chat_reply_keyboard()
    subject = get_session_subject_ar(session)

    try:
        await message.answer(
            to_rtl("⏸️ تم تعليق المحادثة. الرسائل هتتخزن وتُسلّم عند الاستئناف."),
            reply_markup=paused_kb,
            parse_mode="HTML",
        )
    except Exception:
        pass
    try:
        await message.bot.send_message(
            other_id,
            to_rtl(
                f"⏸️ تم تعليق المحادثة مؤقتًا بخصوص {subject}.\n"
                f"الرسائل هتتخزن وتُسلّم عند الاستئناف."
            ),
            reply_markup=paused_kb,
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")


@router.message(F.chat.type == 'private', F.text == CHAT_RESUME_BTN)
async def chat_resume_reply_button(message: types.Message):
    user_id = message.from_user.id
    session = get_any_chat_session_for_user(user_id)
    if not session or session['status'] != 'paused':
        await _restore_main_keyboard(message.bot, user_id)
        return

    update_chat_session(session['id'], status='active', pause_by='none')
    session = get_chat_session(session['id'])

    if user_id == session['client_user_id']:
        my_role = 'client'
        other_id = session['staff_user_id']
    else:
        my_role = 'staff'
        other_id = session['client_user_id']

    pending_for_me = get_undelivered_chat_messages(session['id'], receiver_role=my_role)
    for msg in pending_for_me:
        content = json.loads(msg['content']) if msg['content'] else {}
        sender_name = _safe_name(get_user(msg['sender_user_id']))
        ok = await relay_message(
            message.bot, user_id, msg['message_type'],
            content, msg['caption'] or '', sender_name=sender_name
        )
        if ok:
            mark_chat_message_delivered(msg['id'])

    other_role = 'staff' if my_role == 'client' else 'client'
    pending_for_other = get_undelivered_chat_messages(session['id'], receiver_role=other_role)
    for msg in pending_for_other:
        if msg['sender_user_id'] != user_id:
            continue
        content = json.loads(msg['content']) if msg['content'] else {}
        sender_name = _safe_name(get_user(msg['sender_user_id']))
        ok = await relay_message(
            message.bot, other_id, msg['message_type'],
            content, msg['caption'] or '', sender_name=sender_name
        )
        if ok:
            mark_chat_message_delivered(msg['id'])

    active_kb = get_active_chat_reply_keyboard()
    subject = get_session_subject_ar(session)

    try:
        await message.answer(
            to_rtl("▶️ تم استئناف المحادثة."),
            reply_markup=active_kb,
            parse_mode="HTML",
        )
    except Exception:
        pass
    try:
        await message.bot.send_message(
            other_id,
            to_rtl(f"▶️ تم استئناف المحادثة بخصوص {subject}."),
            reply_markup=active_kb,
            parse_mode="HTML",
        )
    except Exception as e:
        print(f"⚠️ فشل إشعار: {e}")


# ═══════════════════════════════════════════════════
#  Message Fallback (Main Chat Relay)
# ═══════════════════════════════════════════════════
@router.message(F.chat.type == 'private')
async def chat_fallback_handler(message: types.Message, state: FSMContext):
    user_id = message.from_user.id

    if message.text and message.text.startswith('/'):
        return

    if await state.get_state() is not None:
        return

    active = get_active_chat_session_for_user(user_id)
    if active:
        await _handle_active_chat_message(message, active, user_id)
        return

    session = get_any_chat_session_for_user(user_id)
    if not session:
        return

    status = session['status']
    if status == 'pending':
        return

    if status == 'postponed':
        until = (session.get('postponed_until') or '')[:16].replace('T', ' ')
        kb = get_notify_other_keyboard(session['id'])
        await message.answer(
            to_rtl(
                f"⏸️ المحادثة مؤجلة حاليًا لحد <code>{until}</code>.\n"
                f"هل تحب تبعت تنبيه للطرف التاني إنك عايز تستأنف بدري؟"
            ),
            reply_markup=kb,
            parse_mode="HTML",
        )
    elif status == 'awaiting_both':
        kb = get_notify_other_keyboard(session['id'])
        await message.answer(
            to_rtl(
                "⏰ في انتظار موافقة الطرفين على الاستئناف.\n"
                "هل تحب تبعت تنبيه للطرف التاني؟"
            ),
            reply_markup=kb,
            parse_mode="HTML",
        )
    elif status in ('ended', 'cancelled', 'timeout_alerted', 'stuck_alerted'):
        await _restore_main_keyboard(message.bot, user_id)
        kb = get_new_session_keyboard(
            order_id=session.get('order_id'),
            complaint_id=session.get('complaint_id'),
        )
        status_ar = {
            'ended': 'انتهت',
            'cancelled': 'ملغاة',
            'timeout_alerted': 'منتهية (بسبب عدم الرد)',
            'stuck_alerted': 'منتهية (بسبب عدم اتفاق الطرفين)',
        }.get(status, status)
        subject = get_session_subject_ar(session)
        await message.answer(
            to_rtl(f"🛑 المحادثة على {subject} {status_ar}.\nهل تحب تفتح محادثة جديدة؟"),
            reply_markup=kb,
            parse_mode="HTML",
        )


async def _handle_active_chat_message(message: types.Message, session: dict, user_id: int):
    if user_id == session['client_user_id']:
        my_role = 'client'
        receiver_id = session['staff_user_id']
    elif user_id == session['staff_user_id']:
        my_role = 'staff'
        receiver_id = session['client_user_id']
    else:
        return

    msg_type, content, caption = extract_message_data(message)
    if not msg_type:
        await message.answer(
            to_rtl("⚠️ نوع الرسالة غير مدعوم في المحادثة."),
            parse_mode="HTML",
        )
        return

    is_paused = session['status'] == 'paused'
    delivered_flag = 0 if is_paused else 1

    msg_id = add_chat_message(
        session_id=session['id'],
        sender_user_id=user_id,
        sender_role=my_role,
        message_type=msg_type,
        content=json.dumps(content, ensure_ascii=False),
        caption=caption,
        delivered=delivered_flag,
    )

    if my_role == 'client':
        update_chat_session(session['id'], client_last_read_msg_id=msg_id)
        mark_chat_messages_read(session['id'], reader_role='client', up_to_id=msg_id)
    else:
        update_chat_session(session['id'], staff_last_read_msg_id=msg_id)
        mark_chat_messages_read(session['id'], reader_role='staff', up_to_id=msg_id)

    if is_paused:
        await message.answer(
            to_rtl("⏸️ المحادثة معلقة. تم حفظ رسالتك وستُسلّم عند الاستئناف."),
            parse_mode="HTML",
        )
        return

    sender_name = _safe_name(get_user(user_id))
    ok = await relay_message(message.bot, receiver_id, msg_type, content, caption, sender_name=sender_name)
    if not ok:
        await message.answer(
            to_rtl("⚠️ تعذر إرسال الرسالة للطرف التاني."),
            parse_mode="HTML",
        )
