# shared/constants.py

# ═══════════════════════════════════════════════════
#  ORDER STATUSES
# ═══════════════════════════════════════════════════
ORDER_STATUS_AR = {
    'pending': '⏳ قيد الانتظار',
    'approved': '🔄 نشط',
    'completed': '✅ مكتمل',
    'cancelled': '❌ ملغي',
    'cancellation_requested': '⚠️ طلب إلغاء معلق',
}

ORDER_STATUS_EMOJI = {
    'pending': '⏳ بانتظار الموافقة',
    'approved': '🔄 نشط',
    'completed': '✅ مكتمل',
    'cancelled': '❌ ملغي',
    'cancellation_requested': '⚠️ طلب إلغاء معلق',
}

# ═══════════════════════════════════════════════════
#  COMPLAINT STATUSES
# ═══════════════════════════════════════════════════
COMPLAINT_STATUS_AR = {
    'pending_approval': '⏳ بانتظار الموافقة',
    'new': '🆕 جديدة',
    'in_progress': '⏳ قيد المعالجة',
    'resolved': '✅ محلولة',
    'rejected': '❌ مرفوضة',
}

# ═══════════════════════════════════════════════════
#  CHAT STATUSES
# ═══════════════════════════════════════════════════
CHAT_STATUS_AR = {
    'pending': '⏳ بانتظار الموافقة',
    'active': '🟢 نشطة',
    'paused': '⏸️ معلقة',
    'postponed': '⏸️ مؤجلة',
    'awaiting_both': '⏰ في انتظار الطرفين',
    'ended': '🛑 منتهية',
    'cancelled': '❌ ملغاة',
    'timeout_alerted': '⚠️ انتهت (عدم رد)',
    'stuck_alerted': '⚠️ انتهت (عدم اتفاق)',
}

CHAT_STATUS_EMOJI = {
    'pending': '⏳',
    'active': '🟢',
    'paused': '⏸️',
    'postponed': '⏸️',
    'awaiting_both': '⏰',
    'ended': '🛑',
    'cancelled': '❌',
    'timeout_alerted': '⚠️',
    'stuck_alerted': '⚠️',
}

# ═══════════════════════════════════════════════════
#  HOURS & SORT
# ═══════════════════════════════════════════════════
HOURS = ['الفجر', 'الظهر', 'العصر', 'المغرب', 'العشاء']
DEFAULT_SORT = "newest"

# ═══════════════════════════════════════════════════
#  PAYMENT CATEGORY
# ═══════════════════════════════════════════════════
CATEGORY_AR = {
    "bank": "🏦 بنكي",
    "wallet": "📱 محفظة إلكترونية",
    "electronic": "🌐 إلكتروني",
    "cash": "💵 كاش",
}
