
# default_data.py

import json
import random
from datetime import datetime, timedelta

random.seed(42)


# ═══════════════════════════════════════════════════
#  1) العملاء - 80 عميل (8 محظورين + 72 عادي)
# ═══════════════════════════════════════════════════
_BLOCKED_CLIENTS = [
    {"user_id": 2846317213, "name": "أحمد علي",          "gender": "رجل",  "phone": "01011111111", "location": "القاهرة"},
    {"user_id": 4502387665, "name": "منى حسن",           "gender": "امرأة", "phone": "01022222222", "location": "الجيزة"},
    {"user_id": 1281241943, "name": "هالة سمير",         "gender": "امرأة", "phone": "01100000000", "location": "الفيوم"},
    {"user_id": 1058682846, "name": "طارق فؤاد",         "gender": "رجل",  "phone": "01155555555", "location": "قنا"},
    {"user_id": 3263119785, "name": "هند وليد",          "gender": "امرأة", "phone": "01200000000", "location": "الطور"},
    {"user_id": 7301369453, "name": "نجلاء عبد الحميد",  "gender": "امرأة", "phone": "01300000000", "location": "القليوبية"},
    {"user_id": 4768366722, "name": "ثروت سامح",         "gender": "رجل",  "phone": "01511111111", "location": "المنصورة"},
    {"user_id": 1912140441, "name": "صالح مراد",         "gender": "رجل",  "phone": "01233334444", "location": "قنا"},
]

_NAMES_MALE = [
    "خالد يوسف", "محمد السيد", "عمر خالد", "يوسف إبراهيم", "كريم مصطفى",
    "حسن عبد الرحمن", "مصطفى كمال", "عمرو سعيد", "زياد هشام", "إسلام عرفة",
    "محمد فتحي", "أيمن جمال", "وائل رمضان", "مازن أشرف", "باسم نبيل",
    "حازم عبد الغني", "داود رؤوف", "رامي عزمي", "سيف الدين مختار", "طارق نجيب",
    "عادل فهيم", "أحمد فتحي", "محمود رمضان", "أنس صابر", "زيد نعمان",
    "بلال عمران", "حمزة رشاد", "أسامة فهمي", "خليل بديع", "معاذ زهير",
    "نزار لطفي", "ثامر ياسر", "راشد نبهان", "مؤيد سليم", "جواد كريم",
    "حاتم رفعت",
]

_NAMES_FEMALE = [
    "سارة محمود", "فاطمة عبد الله", "ليلى أحمد", "نورهان طارق", "سلمى عادل",
    "دينا شريف", "إيمان رجب", "مريم ناصر", "شيماء عبد العزيز", "رشا سامي",
    "هبة صلاح", "آية سليمان", "تقى حسين", "جيهان فاروق", "خديجة مهدي",
    "ذكرى لطفي", "زينب شوقي", "شهد عصام", "ضحى عبد العليم", "ظريفة حمدي",
    "غادة كمال", "أمل حاتم", "بشرى وليد", "تسنيم منير", "جنى فايز",
    "حلا ثروت", "دعاء سمير", "رهف عصام", "سجى مأمون", "لمى بهاء",
    "ندى وائل", "هديل ناجي", "وفاء سعد", "ياسمين صابر", "زهرة مصطفى",
    "جميلة عدنان",
]

_CITIES = [
    "القاهرة", "الجيزة", "الإسكندرية", "طنطا", "المنصورة",
    "أسيوط", "الزقازيق", "بورسعيد", "السويس", "بنها",
    "دمنهور", "كفر الشيخ", "شبين الكوم", "سوهاج", "الأقصر",
    "أسوان", "العريش", "الغردقة", "مرسى مطروح", "المنيا",
    "بني سويف", "الوادي الجديد", "البحر الأحمر", "الدقهلية", "الشرقية",
    "الغربية", "الفيوم", "قنا", "القليوبية",
]

_ALL_CLIENTS = []

for i, c in enumerate(_BLOCKED_CLIENTS):
    _ALL_CLIENTS.append({
        **c,
        "credit_balance": round(random.uniform(20, 320), 2),
        "is_blocked": 1,
    })

_used_ids = {c["user_id"] for c in _ALL_CLIENTS}


def _gen_user_id():
    while True:
        uid = random.randint(100_000_000, 9_999_999_999)
        if uid not in _used_ids:
            _used_ids.add(uid)
            return uid


def _gen_phone():
    return "01" + "".join(str(random.randint(0, 9)) for _ in range(9))


_male_pool = list(_NAMES_MALE)
_female_pool = list(_NAMES_FEMALE)

for _ in range(72):
    is_male = random.random() < 0.5
    if is_male:
        name = _male_pool.pop(random.randrange(len(_male_pool))) if _male_pool else f"عميل {_}"
        gender = "رجل"
    else:
        name = _female_pool.pop(random.randrange(len(_female_pool))) if _female_pool else f"عميلة {_}"
        gender = "امرأة"

    _ALL_CLIENTS.append({
        "user_id": _gen_user_id(),
        "name": name,
        "gender": gender,
        "phone": _gen_phone(),
        "location": random.choice(_CITIES),
        "credit_balance": round(random.uniform(0, 400), 2),
        "is_blocked": 0,
    })

DUMMY_CLIENTS = _ALL_CLIENTS


# ═══════════════════════════════════════════════════
#  2) الموظفون - 8 موظفين
# ═══════════════════════════════════════════════════
DEFAULT_EMPLOYEES = [
    {"user_id": 2883290795, "name": "محمود الشاذلي",     "gender": "رجل",  "phone": "01000000001", "location": "القاهرة"},
    {"user_id": 7011165043, "name": "سارة عبد الرحمن",   "gender": "امرأة", "phone": "01000000002", "location": "الجيزة"},
    {"user_id": 5130002177, "name": "أيمن حمدي",         "gender": "رجل",  "phone": "01000000003", "location": "الإسكندرية"},
    {"user_id": 3231575764, "name": "هبة مصطفى",         "gender": "امرأة", "phone": "01000000004", "location": "طنطا"},
    {"user_id": 8472105693, "name": "محمد عبد الجواد",   "gender": "رجل",  "phone": "01000000005", "location": "المنصورة"},
    {"user_id": 5918230477, "name": "نهى محمد",          "gender": "امرأة", "phone": "01000000006", "location": "أسوان"},
    {"user_id": 6039248715, "name": "أحمد صلاح",         "gender": "رجل",  "phone": "01000000007", "location": "الغردقة"},
    {"user_id": 4128375960, "name": "منة الله كامل",     "gender": "امرأة", "phone": "01000000008", "location": "بورسعيد"},
]


# ═══════════════════════════════════════════════════
#  3) المنتجات - 38 منتج في 5 فئات
# ═══════════════════════════════════════════════════
DEFAULT_PRODUCTS = {
    "عطور": {
        "استرونجر":       {"price": 20, "quantity": 8,  "description": "عطر رجالي قوي بثبات عالي، مناسب للسهرات والمناسبات.",   "images": [], "videos": [], "is_active": True},
        "بلاتينيوم":      {"price": 15, "quantity": 12, "description": "عطر فخم بمزيج من العنبر والمسك، يدوم طوال اليوم.",       "images": [], "videos": [], "is_active": True},
        "عطر المسك":      {"price": 12, "quantity": 7,  "description": "مسك أبيض نقي برائحة هادئة، مثالي للاستخدام اليومي.",   "images": [], "videos": [], "is_active": True},
        "عطر العود":      {"price": 18, "quantity": 5,  "description": "عود كمبودي بروح شرقية أصيلة.",                        "images": [], "videos": [], "is_active": False},
        "عطر العنبر":     {"price": 14, "quantity": 10, "description": "عنبر نقي برائحة دافئة وجذابة.",                       "images": [], "videos": [], "is_active": True},
        "عطر الياسمين":   {"price": 11, "quantity": 15, "description": "ياسمين منعش برائحة زهرية خفيفة.",                     "images": [], "videos": [], "is_active": True},
        "عطر الورد":      {"price": 9,  "quantity": 20, "description": "ورد طبيعي برائحة رومانسية ناعمة.",                    "images": [], "videos": [], "is_active": True},
        "عطر الفانيليا":  {"price": 13, "quantity": 6,  "description": "فانيليا حلوة برائحة دافئة ومريحة.",                   "images": [], "videos": [], "is_active": True},
        "عطر اللافندر":   {"price": 16, "quantity": 9,  "description": "لافندر مهدئ للأعصاب برائحة عشبية منعشة.",             "images": [], "videos": [], "is_active": False},
        "عطر الليمون":    {"price": 10, "quantity": 25, "description": "ليمون منعش برائحة حمضية نظيفة.",                      "images": [], "videos": [], "is_active": True},
        "عطر النعناع":    {"price": 8,  "quantity": 30, "description": "نعناع بارد برائحة منعشة وخفيفة.",                     "images": [], "videos": [], "is_active": True},
        "عطر الباتشولي":  {"price": 22, "quantity": 4,  "description": "باتشولي خشبي برائحة غامضة وعميقة.",                   "images": [], "videos": [], "is_active": False},
        "عطر الزعفران":   {"price": 25, "quantity": 3,  "description": "زعفران فاخر برائحة شرقية مميزة.",                     "images": [], "videos": [], "is_active": True},
        "عطر خشب الصندل": {"price": 28, "quantity": 2,  "description": "خشب الصندل الأصيل برائحة خشبية هادئة.",               "images": [], "videos": [], "is_active": False},
        "عطر الفل":       {"price": 12, "quantity": 11, "description": "فل مصري أصيل برائحة زهرية فواحة.",                    "images": [], "videos": [], "is_active": False},
    },
    "ساعات": {
        "ساعة كلاسيك":  {"price": 150, "quantity": 10, "description": "ساعة يد كلاسيكية بحزام جلد فاخر.",       "images": [], "videos": [], "is_active": True},
        "ساعة رياضية":  {"price": 200, "quantity": 15, "description": "ساعة رقمية مقاومة للماء.",                "images": [], "videos": [], "is_active": False},
        "ساعة ذهبية":   {"price": 500, "quantity": 3,  "description": "ساعة فاخرة مطلية بالذهب عيار 18.",       "images": [], "videos": [], "is_active": True},
        "ساعة أطفال":   {"price": 90,  "quantity": 18, "description": "ساعة ملوّنة للأطفال بشخصيات كرتونية.",    "images": [], "videos": [], "is_active": True},
        "ساعة ذكية":    {"price": 350, "quantity": 7,  "description": "ساعة ذكية بشاشة AMOLED وتتبع صحي.",       "images": [], "videos": [], "is_active": True},
    },
    "حقائب": {
        "حقيبة جلد":     {"price": 180, "quantity": 9,  "description": "حقيبة يد جلد طبيعي بتصميم عصري.",         "images": [], "videos": [], "is_active": True},
        "حقيبة ظهر":     {"price": 120, "quantity": 25, "description": "حقيبة ظهر عملية للمدار والجامعة.",        "images": [], "videos": [], "is_active": True},
        "حقيبة لابتوب":  {"price": 220, "quantity": 6,  "description": "حقيبة لابتوب مقاومة للماء بحجم 15 إنش.",   "images": [], "videos": [], "is_active": True},
        "حقيبة سفر":     {"price": 300, "quantity": 4,  "description": "حقيبة سفر كبيرة بعجلات دوّارة.",          "images": [], "videos": [], "is_active": True},
        "حقيبة كتف":     {"price": 95,  "quantity": 20, "description": "حقيبة كتف صغيرة أنيقة للخروج.",           "images": [], "videos": [], "is_active": True},
        "محفظة جلد":     {"price": 60,  "quantity": 35, "description": "محفظة جلد طبيعي بجيوب متعددة.",           "images": [], "videos": [], "is_active": True},
    },
    "إكسسوارات": {
        "سلسلة فضة":  {"price": 150, "quantity": 12, "description": "سلسلة فضة عيار 925 بتصميم بسيط.",  "images": [], "videos": [], "is_active": True},
        "خاتم ذهب":   {"price": 800, "quantity": 2,  "description": "خاتم ذهب عيار 21 بتصميم كلاسيكي.", "images": [], "videos": [], "is_active": True},
        "أسورة":      {"price": 75,  "quantity": 22, "description": "أسورة فضة بخرز ملوّن.",             "images": [], "videos": [], "is_active": True},
        "حلق":        {"price": 45,  "quantity": 30, "description": "حلق بسيط مناسب لكل الأوقات.",        "images": [], "videos": [], "is_active": True},
        "نظارة شمس":  {"price": 130, "quantity": 8,  "description": "نظارة شمس UV400 حماية كاملة.",      "images": [], "videos": [], "is_active": True},
        "قبعة":       {"price": 55,  "quantity": 40, "description": "قبعة قطنية بمقاس قابل للتعديل.",     "images": [], "videos": [], "is_active": True},
    },
    "مستحضرات تجميل": {
        "كريم مرطب":       {"price": 65,  "quantity": 18, "description": "كريم مرطب للبشرة الجافة 100 مل.",   "images": [], "videos": [], "is_active": True},
        "سيروم فيتامين C": {"price": 120, "quantity": 10, "description": "سيروم مركّز لتفتيح البشرة.",         "images": [], "videos": [], "is_active": True},
        "ماسك طين":        {"price": 45,  "quantity": 28, "description": "ماسك طين لتنظيف المسام.",            "images": [], "videos": [], "is_active": True},
        "أحمر شفاه":       {"price": 55,  "quantity": 40, "description": "أحمر شفاه مطفي بثبات طويل.",         "images": [], "videos": [], "is_active": True},
        "كريم أساس":       {"price": 130, "quantity": 15, "description": "كريم أساس بتغطية متوسطة.",           "images": [], "videos": [], "is_active": True},
        "مزيل عرق":        {"price": 35,  "quantity": 50, "description": "مزيل عرق 48 ساعة.",                  "images": [], "videos": [], "is_active": True},
    },
}


# ═══════════════════════════════════════════════════
#  4) طرق الدفع - 6
# ═══════════════════════════════════════════════════
DEFAULT_PAYMENT_METHODS = [
    {"category": "cash",       "name": "كاش عند الاستلام", "account_details": {}, "notes": "الدفع نقداً عند استلام الطلب", "is_active": 1},
    {"category": "wallet",     "name": "فودافون كاش",       "account_details": {"wallet_name": "فودافون كاش", "wallet_number": "01013290374"}, "notes": "متاح في مصر", "is_active": 1},
    {"category": "wallet",     "name": "أورنج موني",        "account_details": {"wallet_name": "أورنج موني",  "wallet_number": "01234567890"}, "notes": "متاح في مصر", "is_active": 1},
    {"category": "bank",       "name": "بنك مصر",           "account_details": {"bank_name": "بنك مصر", "account_name": "وسيم محمد", "account_number": "123456789", "iban": "EG123456789"}, "notes": "حساب جاري", "is_active": 1},
    {"category": "bank",       "name": "البنك الأهلي المصري","account_details": {"bank_name": "البنك الأهلي", "account_name": "وسيم محمد", "account_number": "987654321", "iban": "EG987654321"}, "notes": "حساب توفير", "is_active": 1},
    {"category": "electronic", "name": "PayPal",            "account_details": {"gateway_name": "PayPal", "email": "wassim@example.com"}, "notes": "للعملاء الدوليين", "is_active": 1},
]


# ═══════════════════════════════════════════════════
#  5) الطلبات - 220 طلب
# ═══════════════════════════════════════════════════
now = datetime.now()

_ALERT_TRIGGER_STATUSES = {"pending", "approved"}

_ALL_PRODUCTS_FLAT = [
    (cat, pname, pdata["price"])
    for cat, prods in DEFAULT_PRODUCTS.items()
    for pname, pdata in prods.items()
    if pdata.get("is_active", True)
]

_CLIENT_IDS = [c["user_id"] for c in DUMMY_CLIENTS if c.get("is_blocked", 0) == 0]
_EMPLOYEE_IDS = [e["user_id"] for e in DEFAULT_EMPLOYEES]
_TRACKER_IDS = _EMPLOYEE_IDS

_STATUS_POOL = (
    ["completed"] * 15 +
    ["pending"] * 3 +
    ["approved"] * 2 +
    ["cancelled"] * 2 +
    ["cancellation_requested"] * 1
)

_PAYMENT_POOL = [1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6]

_HOUR_WEIGHTS = [1] * 24
for _h in [10, 11, 12, 13, 14, 19, 20, 21, 22, 23]:
    _HOUR_WEIGHTS[_h] = 8

_PAST_DAY_WEIGHTS = [max(1, 60 - d) for d in range(60)]
_PAST_DAYS_RANGE = 60
_FUTURE_DAYS_RANGE = 365

DEFAULT_ORDERS = []

for _i in range(220):
    _status = random.choice(_STATUS_POOL)

    if _status in _ALERT_TRIGGER_STATUSES:
        _base_dt = now + timedelta(days=random.randint(1, _FUTURE_DAYS_RANGE))
    else:
        _days_ago = random.choices(range(_PAST_DAYS_RANGE), weights=_PAST_DAY_WEIGHTS)[0]
        _base_dt = now - timedelta(days=_days_ago)

    _hour = random.choices(range(24), weights=_HOUR_WEIGHTS)[0]
    _order_dt = _base_dt.replace(
        hour=_hour,
        minute=random.randint(0, 59),
        second=random.randint(0, 59),
        microsecond=0,
    )

    _payment_id = random.choice(_PAYMENT_POOL)

    _chosen = random.sample(_ALL_PRODUCTS_FLAT, min(random.randint(1, 4), len(_ALL_PRODUCTS_FLAT)))

    _items = {}
    _total = 0.0
    for _cat, _pname, _price in _chosen:
        _qty = random.randint(1, 3)
        _items.setdefault(_cat, {})[_pname] = {"quantity": _qty, "price": _price}
        _total += _qty * _price

    _approved_by = random.choice(_TRACKER_IDS) if _status in ("approved", "completed", "cancelled", "cancellation_requested") else None
    _delivered_by = random.choice(_TRACKER_IDS) if _status == "completed" else None
    _cancelled_by = random.choice(_TRACKER_IDS) if _status == "cancelled" else None

    DEFAULT_ORDERS.append({
        "user_id": random.choice(_CLIENT_IDS),
        "items": json.dumps(_items, ensure_ascii=False),
        "total_price": round(_total, 2),
        "payment_method_id": _payment_id,
        "status": _status,
        "created_at": _order_dt.isoformat(),
        "delivery_location": random.choice(_CITIES),
        "delivery_code": "",
        "client_order_message_id": None,
        "approved_by_user_id": _approved_by,
        "delivered_by_user_id": _delivered_by,
        "cancelled_by_user_id": _cancelled_by,
    })


# ═══════════════════════════════════════════════════
#  6) العروض - 20 عرض (12 عام + 8 خاص)
# ═══════════════════════════════════════════════════
_OFFER_TEXTS_PUBLIC = [
    "🔥 خصم 20% على جميع العطور لفترة محدودة",
    "💎 عروض حصرية على الساعات الفاخرة",
    "🎁 اشترِ 2 واحصل على الثالث مجاناً",
    "⚡ تخفيضات نهاية الأسبوع وصلت 30%",
    "🌟 مفاجآت يوم الجمعة! خصومات تصل 40%",
    "🛍️ كل الحقائب عليها خصم 15%",
    "💄 جديد مستحضرات التجميل بأقل الأسعار",
    "🎉 عيد ميلاد المتجر! خصومات ضخمة",
    "🚚 توصيل مجاني للطلبات فوق 200 جنيه",
    "💝 هدية مع كل طلب فوق 300 جنيه",
    "🏷️ تصفية الموسم! خصم 50% على إكسسوارات مختارة",
    "✨ عطور جديدة وصلت بأقل من السعر المعتاد",
]

_OFFER_TEXTS_PRIVATE = [
    "🌸 عرض خاص للبنات: خصم 30% على العطور النسائية",
    "👨 عرض للرجال: خصم على العطر الرجالي الفاخر",
    "💎 عرض VIP: خصم 40% لأصحاب الطلبات فوق 200",
    "🕙 عرض مسائي: خصم إضافي بعد الساعة 9 مساءً",
    "🌟 عملاءنا المميزون: هدية مع كل طلب",
    "🎯 عرض لعملاء القاهرة فقط: خصم 25%",
    "🏆 لأكثر العملاء شراءً: خصم خاص جداً",
    "💌 مفاجأة خاصة لك من المتجر",
]

DEFAULT_OFFERS = []

for _i, _txt in enumerate(_OFFER_TEXTS_PUBLIC):
    _days_ago = random.randint(0, 20)
    _dt = (now - timedelta(days=_days_ago)).replace(hour=random.randint(10, 20), minute=0)
    _is_active = _i < 8
    _end_time = (now + timedelta(days=random.randint(1, 15))).isoformat() if _is_active else None

    DEFAULT_OFFERS.append({
        "type": "public",
        "schedule_type": "immediate" if _is_active else "scheduled",
        "schedule_time": None if _is_active else (now + timedelta(days=random.randint(1, 7))).isoformat(),
        "text": _txt,
        "description": "",
        "media": [],
        "products": [],
        "target_criteria": {},
        "status": "active" if _is_active else "draft",
        "categories": [],
        "end_time": _end_time,
        "created_at": _dt.isoformat(),
        "updated_at": _dt.isoformat(),
    })

for _i, _txt in enumerate(_OFFER_TEXTS_PRIVATE):
    _days_ago = random.randint(0, 15)
    _dt = (now - timedelta(days=_days_ago)).replace(hour=random.randint(10, 22), minute=0)
    _is_active = _i < 5

    _criteria_choices = [
        {"gender": "امرأة"},
        {"gender": "رجل"},
        {"avg_price_min": 200},
        {"purchase_hours": ["العشاء"]},
        {"purchase_rate_min": 3},
    ]
    _criteria = random.choice(_criteria_choices)

    DEFAULT_OFFERS.append({
        "type": "private",
        "schedule_type": "immediate" if _is_active else "scheduled",
        "schedule_time": None if _is_active else (now + timedelta(days=random.randint(1, 5))).isoformat(),
        "text": _txt,
        "description": "",
        "media": [],
        "products": [],
        "target_criteria": _criteria,
        "status": "active" if _is_active else "draft",
        "categories": random.choice([[], ["عطور"], ["ساعات"]]),
        "end_time": (now + timedelta(days=random.randint(1, 10))).isoformat() if _is_active else None,
        "created_at": _dt.isoformat(),
        "updated_at": _dt.isoformat(),
    })


# ═══════════════════════════════════════════════════
#  7) الشكاوى - 60 شكوى
# ═══════════════════════════════════════════════════
_COMPLAINT_TEXTS = [
    "المنتج وصل متأخر يومين عن الميعاد المتفق عليه.",
    "العطر ليس بنفس الرائحة المعروضة في الصور.",
    "طلب استبدال منتج تالف.",
    "الدفع بالكاش غير مريح، أريد طريقة أخرى.",
    "استفسار عن منتج جديد غير موجود في القائمة.",
    "المنتج انكسر أثناء الشحن.",
    "تجربة سيئة مع المندوب، تأخر كثيراً.",
    "لم يصبح الطلب متاحًا في القائمة بعد الدفع.",
    "تأخر استرداد الفلوس بعد الإلغاء.",
    "المنتج وصل مختلف عن الصورة تماماً.",
    "طلب تحسين التغليف، المنتج وصل بدون حماية.",
    "أين رمز التتبع الخاص بطلبي؟",
    "أريد إلغاء الطلب الأخير من فضلكم.",
    "المنتج أصلي؟ أحتاج تأكيد قبل الشراء.",
    "الكمية وصلت ناقصة عن المطلوب.",
    "اللون مختلف عن الصور المعروضة.",
    "المنتج وصل بحالة سيئة جداً.",
    "خدمة العملاء بطيئة في الرد.",
    "لم أستلم إشعار الشحن حتى الآن.",
    "المنتج مرتفع السعر مقارنة بجودته.",
    "الطلب وصل بدون الفاتورة.",
    "أريد تغيير عنوان التوصيل.",
    "المنتج له رائحة غريبة، هل هو أصلي؟",
    "طلب متأخر لأكثر من أسبوع.",
    "المبلغ المخصوم أكثر من سعر المنتج.",
    "لا يوجد رد على رسائلي منذ يومين.",
    "المنتج وصل بمواصفات مختلفة عن الموقع.",
    "طلب تعديل على الأوردر قبل الشحن.",
    "الغلاف الخارجي للمنتج تمزق.",
    "هل يمكن الدفع عند الاستلام في محافظتي؟",
    "التوصيل للمناطق النائية بطيء جداً.",
    "المنتج جميل لكن المقاس غير مناسب.",
    "أريد استرداد المبلغ كاملاً.",
    "كود الخصم لا يعمل معي.",
    "طلبي وصل مرتين، أرجو حل المشكلة.",
    "المنتج المستلم به عيب مصنعي.",
    "أريد استبدال المنتج بمنتج آخر.",
    "المندوب كان غير مهذب معي.",
    "التطبيق يعطي رسالة خطأ عند الطلب.",
    "لم أستلم المكافآت رغم إتمام الطلب.",
    "سعر الشحن مرتفع جداً.",
    "المنتج ليس بجودة الصور.",
    "لم يصلني إشعار بالطلب الجديد.",
    "أريد إضافة منتج لطلبي الحالي.",
    "الطلب وصل متأخر عن الوقت المحدد.",
    "المنتج به خدوش على السطح.",
    "أحتاج فاتورة ضريبية لطلبي.",
    "المبلغ المسترد ناقص.",
    "لا يمكنني تتبع طلبي في التطبيق.",
    "المنتج المستلم أصغر من المتوقع.",
    "أريد خدمة أسرع للتوصيل.",
    "المنتج لم يعد متوفراً بعد طلبي.",
    "أحتاج تواصل مع المدير المباشر.",
    "التغليف غير مناسب للهدايا.",
    "طلب وصل بدون بطاقة المعايدة.",
    "الدفع الإلكتروني لا يعمل بشكل صحيح.",
    "لم يتم خصم النقاط من حسابي.",
    "المنتج تالف من الداخل.",
    "أريد إرجاع المنتج واستبداله.",
    "المنتج وصل في الوقت المحدد لكن الحالة سيئة.",
]

_COMPLAINT_STATUSES = ["resolved"] * 6 + ["in_progress"] * 3 + ["new"] * 2

DEFAULT_COMPLAINTS = []

for _i in range(60):
    _days_ago = random.choices(range(30), weights=[max(1, 30 - d) for d in range(30)])[0]
    _created = (now - timedelta(days=_days_ago)).replace(hour=random.randint(9, 22), minute=random.randint(0, 59))
    _updated = _created + timedelta(hours=random.randint(1, 48))

    _status = random.choice(_COMPLAINT_STATUSES)

    _processed_by = random.choice(_TRACKER_IDS) if _status in ("in_progress", "resolved") else None
    _resolved_by = random.choice(_TRACKER_IDS) if _status == "resolved" else None

    DEFAULT_COMPLAINTS.append({
        "user_id": random.choice(_CLIENT_IDS),
        "text": random.choice(_COMPLAINT_TEXTS),
        "status": _status,
        "created_at": _created.isoformat(),
        "updated_at": _updated.isoformat(),
        "processed_by_user_id": _processed_by,
        "resolved_by_user_id": _resolved_by,
    })


# ═══════════════════════════════════════════════════
#  8) شرائح العملاء - 6
# ═══════════════════════════════════════════════════
DEFAULT_SEGMENTS = [
    {"name": "بنات",              "criteria": json.dumps({"gender": "امرأة"}),      "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
    {"name": "ولاد",              "criteria": json.dumps({"gender": "رجل"}),       "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
    {"name": "أغنياء (VIP)",      "criteria": json.dumps({"avg_price_min": 150}), "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
    {"name": "مشتري متكررين",    "criteria": json.dumps({"purchase_rate_min": 3}), "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
    {"name": "مشتري مسائيين",    "criteria": json.dumps({"purchase_hours": ["العشاء"]}), "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
    {"name": "عملاء الاقتصاد",    "criteria": json.dumps({"avg_price_max": 50}),  "excluded_user_ids": json.dumps([]), "included_user_ids": json.dumps([])},
]


