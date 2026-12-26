# shared/order_utils.py

from shared.rtl import to_rtl
from shared.constants import CATEGORY_AR


# ═══════════════════════════════════════════════════
#  FORMAT PAYMENT DETAILS
# ═══════════════════════════════════════════════════
def format_payment_details(method: dict) -> str:
    details = method['account_details']
    cat = method['category']

    if cat == 'bank':
        lines = [
            f"🏦 البنك: {details.get('bank_name', 'غير محدد')}",
            f"👤 صاحب الحساب: {details.get('account_name', 'غير محدد')}",
            f"🔢 رقم الحساب: {details.get('account_number', 'غير محدد')}",
        ]
        if details.get('iban'):
            lines.append(f"🌐 IBAN: {details['iban']}")
        return "\n".join(lines)

    if cat == 'wallet':
        return (
            f"📱 المحفظة: {details.get('wallet_name', 'غير محدد')}\n"
            f"🔢 الرقم: {details.get('wallet_number', 'غير محدد')}"
        )

    if cat == 'electronic':
        return (
            f"🌐 البوابة: {details.get('gateway_name', 'غير محدد')}\n"
            f"📧 البريد/المعرف: {details.get('email', 'غير محدد')}"
        )

    if cat == 'cash':
        return "💵 الدفع نقداً عند الاستلام"

    return ""


# ═══════════════════════════════════════════════════
#  BUILD ORDER MESSAGE
# ═══════════════════════════════════════════════════
def build_order_message(user: dict, cart: dict, payment_method: dict, order_id: int = None,
                        show_personal: bool = False, delivery_location: str = '',
                        discount_amount: float = 0, header: str = None) -> str:
    user = user or {}
    lines = [header or f"🆕 <b>طلب جديد #{order_id if order_id else ''}</b>\n"]

    if show_personal:
        lines.append("👤 <b>بيانات العميل:</b>")
        lines.append(f"الاسم: {user.get('name', 'غير محدد')}")
        lines.append(f"الهاتف: {user.get('phone', 'غير محدد')}")
        lines.append(f"الموقع: {user.get('location') or 'غير محدد'}")
        if user.get('gender'):
            lines.append(f"الجنس: {user['gender']}")
        lines.append("")

    if delivery_location:
        lines.append(f"📍 <b>عنوان التوصيل:</b> {delivery_location}")
        lines.append("")

    lines.append("🛒 <b>عناصر الطلب:</b>")
    subtotal = 0
    total_items = 0

    for cat, products in cart.items():
        for pro, data in products.items():
            qty = data['quantity']
            price = data['price']
            item_total = qty * price
            subtotal += item_total
            total_items += qty

            lines.append(f"▫️ <b>{pro}</b>")
            lines.append(f"   💰 سعر القطعة: {price}")
            lines.append(f"   📦 الكمية: {qty}")
            lines.append(f"   🔢 الإجمالي: {price} × {qty} = {item_total}")
            lines.append(f"   <i>({cat})</i>")
            lines.append("")

    lines.append(f"📦 إجمالي القطع: {total_items}")
    lines.append(f"💰 الإجمالي الفرعي: {subtotal:.2f}")

    if discount_amount > 0:
        lines.append("")
        lines.append("🎁 <b>الخصومات:</b>")
        lines.append(f"   🎟️ خصم كوبون: -{discount_amount:.2f}")
        final_total = subtotal - discount_amount
        lines.append(f"💰 <b>الإجمالي النهائي: {final_total:.2f}</b>")
    else:
        lines.append(f"💰 <b>الإجمالي الكلي: {subtotal:.2f}</b>")

    lines.append("")
    lines.append("💳 <b>طريقة الدفع:</b>")
    lines.append(f"الاسم: {payment_method['name']}")
    lines.append(f"الفئة: {CATEGORY_AR.get(payment_method['category'], payment_method['category'])}")
    lines.append("بيانات الحساب:")
    lines.append(format_payment_details(payment_method))
    if payment_method.get('notes'):
        lines.append(f"📝 ملاحظات: {payment_method['notes']}")

    return to_rtl("\n".join(lines))