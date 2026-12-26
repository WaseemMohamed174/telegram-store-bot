<p align="center">
  <img src="docs/assets/banner.png" alt="بوت المتجر: متجر إلكتروني كامل جوه تيليجرام" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/aiogram-3.x-26A5E4?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT">
</p>

<div dir="rtl">

بوت تيليجرام بيشغّل متجر كامل بالعربي: العميل بيتصفح ويطلب من جوه الشات، وفريق المتجر بيدير المنتجات والطلبات والعملاء من نفس البوت.

## رحلة الطلب

</div>

<p align="center">
  <img src="docs/assets/workflow.gif" alt="رحلة الطلب: من تصفح المنتجات لحد التسليم، مع مسارات الرفض والإلغاء" width="100%">
</p>

<p align="center">
  <a href="docs/assets/workflow-60fps.webp">نسخة 60 إطار</a> ·
  <a href="docs/assets/workflow.svg">صورة ثابتة</a>
</p>

<div dir="rtl">

## المميزات

**للعميل**

- تصفح الفئات والمنتجات، وبحث، وفرز
- أكتر من سلة، وكوبونات خصم، وتذكير بالسلة المتروكة
- متابعة الطلبات، وتأكيد الاستلام، وطلب الإلغاء
- عروض، وتقييمات، وشكاوى، ومحادثة مع الموظف من خلال البوت

**لفريق المتجر**

- إدارة المنتجات والفئات والعروض والكوبونات وطرق الدفع
- موافقة أو رفض الطلبات من جروب الإدارة
- المخزون بيتخصم عند الموافقة وبيرجع عند الإلغاء
- صلاحيات منفصلة للموظفين، وتقسيم للعملاء، وحظر
- تقارير برسوم بيانية وملفات Excel، وتصدير سجل المحادثات
- ملخص يومي الساعة 9 الصبح، وتنبيهات للطلبات والمحادثات المتأخرة

## التشغيل

محتاج Python 3.11 أو أحدث، وبوت من [@BotFather](https://t.me/BotFather)، وجروب للإدارة، وقناة للعروض (والبوت مضاف فيهم).

</div>

```bash
git clone https://github.com/WaseemMohamed174/telegram-store-bot.git
cd telegram-store-bot
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp stores/example/config.example.json stores/example/config.json
# افتح config.json واملأ بياناتك

cd stores/example
python3 ../../core/main.py
```

<div dir="rtl">

| المفتاح | معناه |
|---|---|
| `bot_token` | التوكن من BotFather |
| `admin.user_id` | رقم حسابك على تيليجرام |
| `admin_group_id` | رقم جروب الإدارة (بيبدأ بـ `-100`) |
| `channel_id` | رقم قناة العروض |
| `admin_password` | باسورد العمليات الحساسة |

كل متجر له مجلد لوحده جوه `stores/` فيه الإعدادات وقاعدة البيانات واللوج.

> [!WARNING]
> أول تشغيل بيملأ قاعدة البيانات ببيانات **تجريبية** (عملاء وموظفين ومنتجات وطرق دفع وطلبات). راجع `core/default_data.py` وفضّيه قبل ما تشغّل متجر حقيقي.

> [!NOTE]
> فيه عداد كريدت قيمته الافتراضية 25، وكل موافقة على طلب جديد بتخصم واحد. لما يخلص الشراء بيقف. القيمة في جدول `settings` بالمفتاح `credits_total`.

## هيكل المشروع

</div>

```text
core/
├── main.py           # نقطة التشغيل والمهام المجدولة
├── database.py       # SQLite
├── default_data.py   # البيانات التجريبية
├── keyboards.py
├── Admin/            # لوحة الإدارة والتقارير
├── Client/           # واجهة العميل
├── Chat/             # المحادثة بين العميل والموظف
├── Anonymous/        # التسجيل
└── shared/           # أدوات مشتركة
stores/example/       # نموذج الإعدادات
docs/                 # البانر ومخطط الـ workflow
tests/                # اختبار تشغيل سريع
```

<div dir="rtl">

## المساهمة والترخيص

شوف [دليل المساهمة](CONTRIBUTING.md) و[سياسة الأمان](SECURITY.md). المشروع تحت [رخصة MIT](LICENSE).

المخطط معمول بمهارة [Archify](https://github.com/tt-a1i/archify)، ونسخته التفاعلية في `docs/workflow/order-workflow.html` (نزّلها وافتحها في المتصفح).

</div>
