# Admin/reports_utils/arabic_helper.py

import glob
import os

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt


# ═══════════════════════════════════════════════════
#  Font Discovery — System Fonts Only
# ═══════════════════════════════════════════════════
_FONT_PATTERNS = [
    # Linux — Noto Arabic (الأولوية)
    "/usr/share/fonts/truetype/noto/NotoSansArabic-*.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-*.otf",
    "/usr/share/fonts/opentype/noto/NotoSansArabic-*.otf",
    "/usr/share/fonts/truetype/google-noto/NotoSansArabic-*.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-*.ttf",
    # Linux — خطوط عربية بديلة
    "/usr/share/fonts/truetype/cairo/Cairo-*.ttf",
    "/usr/share/fonts/truetype/amiri/Amiri-*.ttf",
    # Linux — Noto Sans العام (تغطية عربية جزئية)
    "/usr/share/fonts/truetype/noto/NotoSans-*.ttf",
    "/usr/share/fonts/opentype/noto/NotoSans-*.otf",
    # User-local (Linux)
    os.path.expanduser("~/.local/share/fonts/**/*.ttf"),
    os.path.expanduser("~/.fonts/**/*.ttf"),
    # macOS
    "/Library/Fonts/NotoSansArabic*.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Tahoma.ttf",
    # Windows
    "C:/Windows/Fonts/NotoSansArabic*.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

for _pattern in _FONT_PATTERNS:
    for _f in glob.glob(_pattern, recursive=True):
        try:
            fm.fontManager.addfont(_f)
        except Exception:
            continue


# ═══════════════════════════════════════════════════
#  Pick Best Available Arabic Font
# ═══════════════════════════════════════════════════
_PREFERRED = [
    "Noto Sans Arabic",
    "Noto Naskh Arabic",
    "Cairo",
    "Amiri",
    "Noto Sans",
    "Tahoma",
    "Arial",
    "DejaVu Sans",
]

_available = {f.name for f in fm.fontManager.ttflist}
_family = [name for name in _PREFERRED if name in _available] or ["DejaVu Sans"]

plt.rcParams["font.family"] = _family
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["svg.fonttype"] = "path"
plt.rcParams["pdf.fonttype"] = 42


# ═══════════════════════════════════════════════════
#  Arabic Text Helper (matplotlib 3.8+ handles shaping natively)
# ═══════════════════════════════════════════════════
def ar(text: str) -> str:
    return text