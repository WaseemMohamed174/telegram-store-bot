# Admin/reports_utils/chart_generator.py
import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle, Wedge
from matplotlib.colors import to_rgb
import numpy as np

from .arabic_helper import ar


# ═══════════════════════════════════════════════════
#  Colors & Dimensions
# ═══════════════════════════════════════════════════
BG = "#1b212c"
HEADER_BG = "#232a38"
CARD = "#262d3c"
CARD_SOFT = "#2d3547"
GRID = "#3a4254"
TXT = "#e8ebf2"
TXT_SOFT = "#b4bccd"
TXT_TICK = "#7d869a"

BLUE = "#5470c6"
TEAL = "#4db6a0"
ORANGE = "#e8a04c"
CORAL = "#e0674f"
GREEN = "#10b981"
PURPLE = "#8b5cf6"
PINK = "#ec4899"
RED = "#ef4444"
INDIGO = "#4f46e5"

SERIES_COLORS = [INDIGO, GREEN, ORANGE, PINK, TEAL, RED, PURPLE, BLUE]

WIDTH = 1200
DPI = 100
SAVE_DPI = 200
PX = 0.72

PAD = 24
HEADER_H = 72
KPI_H = 130
KPI_GAP = 14
PANEL_PAD = 20
PANEL_HEADER_H = 56
CELL_H = 124
CELL_GAP = 12


# ═══════════════════════════════════════════════════
#  Text Helper (matplotlib 3.8+ handles Arabic natively)
# ═══════════════════════════════════════════════════
def _t(s):
    if s is None:
        return ""
    return str(s)


def pt(px):
    return px * PX


# ═══════════════════════════════════════════════════
#  Layout Primitives
# ═══════════════════════════════════════════════════
def make_canvas(width, height, dpi=DPI):
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=BG)
    bg = fig.add_axes([0, 0, 1, 1])
    bg.set_xlim(0, width)
    bg.set_ylim(height, 0)
    bg.axis("off")
    bg.set_facecolor(BG)
    return fig, bg


def rounded_rect(bg, x, y, w, h, color, r=8, z=1, ec="none", lw=0):
    bg.add_patch(FancyBboxPatch(
        (x + r, y + r), w - 2 * r, h - 2 * r,
        boxstyle=f"round,pad={r},rounding_size={r}",
        fc=color, ec=ec, lw=lw, zorder=z,
    ))


def text(bg, x, y, s, size, color=TXT, ha="center", va="center",
         weight="normal", z=5):
    bg.text(x, y, _t(s), fontsize=pt(size), color=color, ha=ha, va=va,
            fontweight=weight, zorder=z)


def tint(color, a=0.18):
    c = np.array(to_rgb(color))
    base = np.array(to_rgb(CARD))
    return tuple(base * (1 - a) + c * a)


def px_axes(fig, x, y, w, h, canvas_w, canvas_h):
    ax = fig.add_axes([x / canvas_w, 1 - (y + h) / canvas_h, w / canvas_w, h / canvas_h])
    ax.set_facecolor("none")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0, colors=TXT_TICK, labelsize=pt(11))
    return ax


# ═══════════════════════════════════════════════════
#  High-Level Blocks
# ═══════════════════════════════════════════════════
def draw_header(bg, x, y, w, title, subtitle="", icon=""):
    bg.add_patch(Rectangle((x, y), w, HEADER_H, fc=HEADER_BG, ec="none", zorder=1))
    title_text = f"{icon} {title}".strip() if icon else title
    text(bg, x + 28, y + 26, title_text, 20, TXT, ha="left", weight="bold")
    if subtitle:
        text(bg, x + 28, y + 50, subtitle, 11.5, TXT_SOFT, ha="left")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    text(bg, x + w - 28, y + HEADER_H / 2, now, 11, TXT_SOFT, ha="right")


def draw_kpi_card(bg, x, y, w, h, icon, label, value, accent, trend=None):
    rounded_rect(bg, x, y, w, h, CARD, r=10)

    icon_size = 42
    icon_x = x + w - icon_size - 14
    icon_y = y + 14
    rounded_rect(bg, icon_x, icon_y, icon_size, icon_size, tint(accent, 0.28), r=8)
    text(bg, icon_x + icon_size / 2, icon_y + icon_size / 2, icon, 16, TXT, weight="bold")

    if trend is not None:
        arrow = "▲" if trend >= 0 else "▼"
        col = GREEN if trend >= 0 else RED
        text(bg, x + 16, y + 22, f"{arrow} {abs(trend):.1f}%", 10, col, ha="left", weight="bold")

    text(bg, x + 16, y + h - 48, str(value), 21, TXT, ha="left", weight="bold")
    text(bg, x + 16, y + h - 22, label, 11, TXT_SOFT, ha="left")


def draw_kpi_row(bg, x, y, w, kpis):
    n = len(kpis)
    if n == 0:
        return
    card_w = (w - KPI_GAP * (n - 1)) / n
    for i, k in enumerate(kpis):
        cx = x + i * (card_w + KPI_GAP)
        draw_kpi_card(
            bg, cx, y, card_w, KPI_H,
            k.get("icon", ""),
            k.get("label", ""),
            k.get("value", ""),
            k.get("accent", INDIGO),
            k.get("trend"),
        )


def draw_panel(bg, x, y, w, h, heading, subheading="", count=None):
    rounded_rect(bg, x, y, w, h, CARD, r=12)
    text(bg, x + 22, y + 24, heading, 14.5, TXT, ha="left", weight="bold")
    if subheading:
        text(bg, x + 22, y + 44, subheading, 11, TXT_SOFT, ha="left")
    if count is not None:
        badge = str(count)
        bw = max(72, len(badge) * 9 + 24)
        bx = x + w - bw - 20
        by = y + 14
        rounded_rect(bg, bx, by, bw, 28, CARD_SOFT, r=8)
        text(bg, bx + bw / 2, by + 14, badge, 11.5, TXT_SOFT, weight="bold")


def draw_footer(bg, x, y, w):
    text(bg, x + w / 2, y,
         "تم إنشاء هذا التقرير تلقائيًا بواسطة نظام إدارة المتجر",
         9.5, TXT_TICK, ha="center")


# ═══════════════════════════════════════════════════
#  Cells Grid
# ═══════════════════════════════════════════════════
def cells_grid_height(count, columns=4):
    if count <= 0:
        return 0
    rows = (count + columns - 1) // columns
    return rows * CELL_H + (rows - 1) * CELL_GAP


def draw_cells_grid(bg, x, y, w, cells, columns=4):
    n = len(cells)
    if n == 0:
        return
    gap = CELL_GAP
    card_w = (w - gap * (columns - 1)) / columns
    for i, cell in enumerate(cells):
        row = i // columns
        col = i % columns
        cx = x + col * (card_w + gap)
        cy = y + row * (CELL_H + gap)
        _draw_cell_card(bg, cx, cy, card_w, CELL_H, cell)


def _draw_cell_card(bg, x, y, w, h, cell):
    faded = cell.get("faded", False)
    bg_color = CARD_SOFT if not faded else "#232936"
    rounded_rect(bg, x, y, w, h, bg_color, r=10)

    rank = cell.get("rank", "")
    title = cell.get("title", "")
    tag = cell.get("tag", "")
    stats = cell.get("stats", [])

    rank_color = INDIGO if not faded else TXT_TICK
    rounded_rect(bg, x + 12, y + 14, 28, 28, tint(rank_color, 0.25), r=8)
    text(bg, x + 26, y + 28, str(rank), 12, TXT, weight="bold")

    text(bg, x + 50, y + 24, str(title)[:24], 12.5,
         TXT if not faded else TXT_TICK, ha="left", weight="bold")

    if tag:
        tag_display = f"📂 الفئة: {str(tag)[:18]}"
        tag_w = min(w - 24, len(tag_display) * 7 + 20)
        rounded_rect(bg, x + 12, y + 50, tag_w, 22, CARD, r=6)
        text(bg, x + 22, y + 61, tag_display, 10, TXT_SOFT, ha="left")

    if stats:
        n = len(stats)
        col_w = (w - 24) / n
        y_value = y + h - 32
        y_label = y + h - 14
        for i, s in enumerate(stats):
            sx = x + 12 + i * col_w + col_w / 2
            col = s.get("color", TXT)
            text(bg, sx, y_value, str(s.get("value", "")), 13, col, weight="bold")
            text(bg, sx, y_label, str(s.get("label", "")), 9.5, TXT_TICK)


# ═══════════════════════════════════════════════════
#  Chart Primitives
# ═══════════════════════════════════════════════════
def draw_donut(ax, labels, values, colors):
    if not values or sum(values) == 0:
        return
    wedges, texts, autotexts = ax.pie(
        values, colors=colors, startangle=90, counterclock=False,
        radius=1, wedgeprops=dict(width=0.36, edgecolor="none"),
        autopct="%1.0f%%", pctdistance=0.82,
        textprops=dict(color="white", fontsize=pt(10)),
    )
    for t in autotexts:
        t.set_color("white")
        t.set_fontsize(pt(10))
    ax.set_aspect("equal")
    ax.set_xlim(-1.05, 1.05)
    ax.set_ylim(-1.05, 1.05)


def draw_horizontal_bars(ax, labels, series, colors, legend_labels):
    n = len(labels)
    n_series = len(series)
    if n == 0:
        return
    total_h = 0.78
    bar_h = total_h / n_series
    ys = np.arange(n)

    for si in range(n_series):
        offset = -total_h / 2 + bar_h / 2 + si * bar_h
        ax.barh(ys + offset, series[si], height=bar_h * 0.9,
                color=colors[si], label=_t(legend_labels[si]), zorder=3, clip_on=False)

    ax.set_yticks(ys)
    ax.set_yticklabels([_t(s) for s in labels])
    ax.tick_params(axis="y", pad=10)
    ax.tick_params(axis="x", pad=8)
    ax.xaxis.grid(True, color=GRID, linestyle=(0, (1, 4)), linewidth=1.1, zorder=0)
    ax.set_axisbelow(True)


def draw_vertical_bars(ax, labels, values, colors):
    if not values:
        return
    xs = np.arange(len(labels))
    ax.bar(xs, values, color=colors, zorder=3, clip_on=False, width=0.7)
    ax.set_xticks(xs)
    ax.set_xticklabels([_t(s) for s in labels], rotation=45, ha="right")
    ax.tick_params(axis="x", pad=8)
    ax.tick_params(axis="y", pad=4)
    ax.yaxis.grid(True, color=GRID, linestyle=(0, (1, 4)), linewidth=1.1, zorder=0)
    ax.set_axisbelow(True)


def draw_area_line(ax, xs, ys, color, label, fill=True):
    if fill:
        ax.fill_between(xs, ys, min(ys) * 0.95 if min(ys) > 0 else 0,
                        color=color, alpha=0.28, lw=0, zorder=2)
    ax.plot(xs, ys, color=color, lw=2, label=_t(label), zorder=3)


def draw_line(ax, xs, ys, color, label, dashed=False, fill=False):
    if fill:
        ax.fill_between(xs, ys, 0, color=color, alpha=0.25, lw=0, zorder=2)
    ax.plot(xs, ys, color=color, lw=2, label=_t(label), zorder=3,
            linestyle="--" if dashed else "-")


def style_axes(ax, x_labels=None):
    ax.tick_params(length=0, colors=TXT_TICK, labelsize=pt(10))
    for s in ax.spines.values():
        s.set_visible(False)
    if x_labels:
        ax.set_xticks(np.arange(len(x_labels)))
        ax.set_xticklabels([_t(s) for s in x_labels], rotation=45, ha="right")


# ═══════════════════════════════════════════════════
#  Public Helpers
# ═══════════════════════════════════════════════════
def _save(fig, output_path):
    try:
        fig.savefig(output_path, dpi=SAVE_DPI, facecolor=BG)
    finally:
        plt.close(fig)


def _build_kpis(kpis):
    return kpis if kpis else []


# ═══════════════════════════════════════════════════
#  Worker no-op (توافق مع main.py)
# ═══════════════════════════════════════════════════
def start_chart_worker():
    pass


def shutdown_chart_worker():
    pass


def html_to_image(html: str, output_path: str, width: int = 1220):
    pass


# ═══════════════════════════════════════════════════
#  Generic Line Chart
# ═══════════════════════════════════════════════════
def generate_line_chart(data, title, xlabel, ylabel, output_path):
    if not data:
        return

    labels = [str(k) for k in data.keys()]
    values = list(data.values())

    width = 1000
    header_h = HEADER_H
    panel_h = 420
    height = header_h + PAD + panel_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "عرض بياني عام", icon="📊")

    py = header_h + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, panel_h, ylabel)

    ax = px_axes(fig, PAD + 40, py + PANEL_HEADER_H + 10,
                 width - 2 * PAD - 60, panel_h - PANEL_HEADER_H - 30,
                 width, height)

    xs = np.arange(len(labels))
    draw_line(ax, xs, values, BLUE, ylabel, fill=True)
    style_axes(ax, labels)
    ax.set_ylim(0, max(values) * 1.15 if max(values) > 0 else 1)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


# ═══════════════════════════════════════════════════
#  1) Sales Report
# ═══════════════════════════════════════════════════
def generate_sales_line_chart(daily_sales, title, output_path,
                              payment_distribution=None, kpis=None,
                              period_name=None, **kwargs):
    if not daily_sales:
        return

    dates = list(daily_sales.keys())
    totals = [daily_sales[d]['total'] for d in dates]
    orders_ct = [daily_sales[d]['orders'] for d in dates]

    total_sales = sum(totals)
    total_orders = sum(orders_ct)
    avg_order = (total_sales / total_orders) if total_orders else 0
    best_day = max(daily_sales.items(), key=lambda kv: kv[1]['total'])[0] if daily_sales else "-"

    kpi_data = kpis if kpis else [
        {"icon": "💰", "label": "إجمالي المبيعات", "value": f"{total_sales:,.0f}", "accent": GREEN},
        {"icon": "📦", "label": "عدد الطلبات", "value": f"{total_orders:,}", "accent": BLUE},
        {"icon": "🧾", "label": "متوسط قيمة الطلب", "value": f"{avg_order:,.0f}", "accent": INDIGO},
        {"icon": "🔥", "label": "أفضل يوم مبيعًا", "value": best_day, "accent": ORANGE},
    ]

    has_payment = bool(payment_distribution)
    width = WIDTH
    header_h = HEADER_H
    kpi_section_h = KPI_H + PAD

    line_h = 400
    donut_h = 340
    pay_cards_h = 180 if has_payment else 0

    cells_cols = 4
    cells_count = len(dates)
    cells_h = cells_grid_height(cells_count, cells_cols) + PANEL_HEADER_H + PANEL_PAD * 2

    if has_payment:
        panels_h = line_h + PAD + max(donut_h, pay_cards_h) + PAD + cells_h
    else:
        panels_h = line_h + PAD + cells_h

    height = header_h + PAD + kpi_section_h + panels_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "تحليل المبيعات والطلبات وطرق الدفع", icon="💰")

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD

    draw_panel(bg, PAD, py, width - 2 * PAD, line_h, "المبيعات اليومية",
               subheading="المبيعات (يسار) وعدد الطلبات (يمين)")

    ax_line = px_axes(fig, PAD + 70, py + PANEL_HEADER_H + 16,
                      width - 2 * PAD - 140, line_h - PANEL_HEADER_H - 50,
                      width, height)
    xs = np.arange(len(dates))
    draw_line(ax_line, xs, totals, GREEN, "إجمالي المبيعات", fill=True)
    ax_line.set_ylim(0, max(totals) * 1.18 if totals else 1)
    style_axes(ax_line, dates)

    ax_line2 = ax_line.twinx()
    ax_line2.set_facecolor("none")
    for s in ax_line2.spines.values():
        s.set_visible(False)
    ax_line2.plot(xs, orders_ct, color=RED, lw=2, linestyle="--",
                  label=_t("عدد الطلبات"), zorder=4)
    ax_line2.tick_params(length=0, colors=TXT_TICK, labelsize=pt(10))
    ax_line2.set_ylim(0, max(orders_ct) * 1.3 if orders_ct else 1)

    lines1, labels1 = ax_line.get_legend_handles_labels()
    lines2, labels2 = ax_line2.get_legend_handles_labels()
    ax_line.legend(lines1 + lines2, labels1 + labels2,
                   loc="upper right", facecolor=CARD_SOFT,
                   edgecolor=GRID, labelcolor=TXT, fontsize=pt(9.5))

    py += line_h + PAD

    if has_payment:
        half_w = (width - 2 * PAD - PAD) / 2
        draw_panel(bg, PAD, py, half_w, donut_h, "توزيع طرق الدفع")
        ax_donut = px_axes(fig, PAD + 30, py + PANEL_HEADER_H + 10,
                           half_w - 60, donut_h - PANEL_HEADER_H - 40,
                           width, height)
        pay_labels = list(payment_distribution.keys())
        pay_values = [v.get('total', v) if isinstance(v, dict) else v
                      for v in payment_distribution.values()]
        colors = SERIES_COLORS[:max(len(pay_labels), 1)]
        draw_donut(ax_donut, pay_labels, pay_values, colors)
        if pay_labels:
            ax_donut.legend(
                [_t(p) for p in pay_labels],
                loc="lower center", bbox_to_anchor=(0.5, -0.12),
                ncol=min(len(pay_labels), 3), frameon=False,
                labelcolor=TXT, fontsize=pt(9.5),
            )

        pay_x = PAD + half_w + PAD
        draw_panel(bg, pay_x, py, half_w, donut_h, "تفاصيل طرق الدفع",
                   count=f"{len(pay_labels)} طريقة")
        _draw_payment_list(bg, pay_x + 16, py + PANEL_HEADER_H + 10,
                           half_w - 32, donut_h - PANEL_HEADER_H - 30,
                           payment_distribution)

        py += donut_h + PAD

    cells = []
    for d in dates:
        cells.append({
            "rank": "📅",
            "title": d,
            "tag": "",
            "stats": [
                {"value": daily_sales[d]['orders'], "label": "طلب", "color": BLUE},
                {"value": f"{daily_sales[d]['total']:,.0f}", "label": "إجمالي", "color": GREEN},
            ],
        })

    _draw_cells_panel(bg, fig, PAD, py, width - 2 * PAD, "🧾 تفاصيل المبيعات اليومية",
                      f"{len(dates)} يوم", cells, cols=cells_cols)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


def _draw_payment_list(bg, x, y, w, h, payment_distribution):
    items = list(payment_distribution.items())
    if not items:
        text(bg, x + w / 2, y + h / 2, "لا توجد بيانات", 11, TXT_TICK)
        return
    row_h = min(48, h / max(len(items), 1))
    for i, (name, v) in enumerate(items):
        ry = y + i * row_h
        rounded_rect(bg, x, ry, w, row_h - 6, CARD_SOFT, r=8)
        text(bg, x + 14, ry + (row_h - 6) / 2,
             f"💳 {name}", 11.5, TXT, ha="left", weight="bold")
        count_v = v.get('count', '') if isinstance(v, dict) else ''
        total_v = v.get('total', v) if isinstance(v, dict) else v
        right = f"{count_v} طلب | {total_v:,.0f}" if count_v != '' else f"{total_v:,.0f}"
        text(bg, x + w - 14, ry + (row_h - 6) / 2, right, 11, GREEN,
             ha="right", weight="bold")


def _draw_cells_panel(bg, fig, x, y, w, heading, count_label, cells, cols=4):
    total_h = cells_grid_height(len(cells), cols) + PANEL_HEADER_H + PANEL_PAD * 2
    draw_panel(bg, x, y, w, total_h, heading, count=count_label)
    draw_cells_grid(bg, x + PANEL_PAD, y + PANEL_HEADER_H + 10,
                    w - 2 * PANEL_PAD, cells, columns=cols)


# ═══════════════════════════════════════════════════
#  2) Products Report
# ═══════════════════════════════════════════════════
def generate_products_bar_chart(data, title, output_path, top_n=10,
                                kpis=None, report_type=None, **kwargs):
    if not data:
        return

    if report_type is None:
        first = data[0] if data else {}
        report_type = 'by_category' if 'products' in first else 'top_selling'

    valid_data = [it for it in data if it]
    if not valid_data:
        return

    def _disp(it):
        return it.get('name') or it.get('category') or '-'

    if report_type == 'by_category':
        sorted_data = sorted(valid_data, key=lambda x: x.get('qty_sold', 0), reverse=True)[:top_n]
        names = [it.get('category', _disp(it)) for it in sorted_data]
        qty = [it.get('qty_sold', 0) for it in sorted_data]
        revenue = [round(it.get('revenue', 0), 2) for it in sorted_data]

        total_qty = sum(it.get('qty_sold', 0) for it in valid_data)
        total_rev = sum(it.get('revenue', 0) for it in valid_data)
        top_name = names[0] if names else "-"

        kpi_data = kpis if kpis else [
            {"icon": "📂", "label": "عدد الفئات", "value": str(len(valid_data)), "accent": PURPLE},
            {"icon": "🔢", "label": "إجمالي الكمية", "value": f"{total_qty:,}", "accent": BLUE},
            {"icon": "💵", "label": "إجمالي الإيراد", "value": f"{total_rev:,.0f}", "accent": GREEN},
            {"icon": "🏆", "label": "الفئة الأفضل", "value": top_name, "accent": ORANGE},
        ]
        panel_heading = "المقارنة حسب الفئة (كمية / إيراد)"
        cells_heading = "📋 تفاصيل الفئات"
        icon = "📂"
        subtitle = "الأداء التفصيلي للفئات حسب الكمية والإيراد"
        tag_of = lambda it: f"{len(it.get('products', []) or [])} منتج"
    else:
        sorted_data = sorted(valid_data,
                             key=lambda x: x.get('qty_sold', x.get('revenue', 0)),
                             reverse=True)[:top_n]
        names = [_disp(it) for it in sorted_data]
        qty = [it.get('qty_sold', 0) for it in sorted_data]
        revenue = [round(it.get('revenue', 0), 2) for it in sorted_data]

        total_qty = sum(it.get('qty_sold', 0) for it in valid_data)
        total_rev = sum(it.get('revenue', 0) for it in valid_data)
        top_name = names[0] if names else "-"

        kpi_data = kpis if kpis else [
            {"icon": "🔢", "label": "إجمالي الكمية المباعة", "value": f"{total_qty:,}", "accent": BLUE},
            {"icon": "💵", "label": "إجمالي الإيراد", "value": f"{total_rev:,.0f}", "accent": GREEN},
            {"icon": "🏆", "label": "المنتج الأبرز", "value": top_name, "accent": ORANGE},
            {"icon": "📦", "label": "عدد المعروض", "value": str(len(sorted_data)), "accent": PURPLE},
        ]
        panel_heading = "أداء المنتجات (كمية / إيراد)"
        cells_heading = "📋 التفاصيل الكاملة"
        icon = "📦"
        subtitle = "الأداء التفصيلي حسب الكمية والإيراد"
        tag_of = lambda it: it.get('category', '-')

    width = WIDTH
    header_h = HEADER_H
    chart_h = max(380, 46 * len(names) + 110)
    cells_cols = 4
    cells_h = cells_grid_height(len(sorted_data), cells_cols) + PANEL_HEADER_H + PANEL_PAD * 2
    height = header_h + PAD + KPI_H + PAD + chart_h + PAD + cells_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, subtitle, icon=icon)

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, chart_h, panel_heading,
               count=f"{len(sorted_data)} عنصر")

    ax = px_axes(fig, PAD + 180, py + PANEL_HEADER_H + 16,
                 width - 2 * PAD - 260, chart_h - PANEL_HEADER_H - 50,
                 width, height)
    draw_horizontal_bars(ax, names, [qty, revenue],
                         [INDIGO, GREEN], ["الكمية", "الإيراد"])
    ax.set_xlim(0, max(max(qty), max(revenue)) * 1.25 if qty or revenue else 1)
    ax.legend(loc="lower right", facecolor=CARD_SOFT, edgecolor=GRID,
              labelcolor=TXT, fontsize=pt(10))

    py += chart_h + PAD

    cells = []
    for i, it in enumerate(sorted_data):
        cells.append({
            "rank": i + 1,
            "title": _disp(it)[:24],
            "tag": tag_of(it),
            "stats": [
                {"value": f"{it.get('qty_sold', 0):,}", "label": "مباع", "color": BLUE},
                {"value": f"{it.get('revenue', 0):,.0f}", "label": "إيراد", "color": GREEN},
            ],
        })

    _draw_cells_panel(bg, fig, PAD, py, width - 2 * PAD, cells_heading,
                      f"{len(sorted_data)} عنصر", cells, cols=cells_cols)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


# ═══════════════════════════════════════════════════
#  3) Low Stock Report
# ═══════════════════════════════════════════════════
def generate_low_stock_bar_chart(data, title, output_path, kpis=None,
                                 threshold=None, next_product=None, **kwargs):
    if not data:
        return

    below = list(data)
    above = [next_product] if next_product else []

    quantities_below = [d.get('quantity', 0) for d in below]
    top_sold_below = max(below, key=lambda x: x.get('qty_sold', 0))['name'] if below else "-"
    thr = threshold if threshold is not None else (max(quantities_below) if quantities_below else 0)

    kpi_data = kpis if kpis else [
        {"icon": "⚠️", "label": "منتجات تحت الحد", "value": str(len(below)), "accent": RED},
        {"icon": "📉", "label": "أقل كمية متبقية",
         "value": str(min(quantities_below)) if quantities_below else "0", "accent": ORANGE},
        {"icon": "🎚️", "label": "الحد الأدنى الحالي", "value": str(thr), "accent": BLUE},
        {"icon": "🔥", "label": "الأعلى طلبًا وسط المنخفض", "value": top_sold_below, "accent": PURPLE},
    ]

    width = WIDTH
    header_h = HEADER_H
    chart_h = max(340, 42 * (len(below) + len(above)) + 110)
    cells_cols = 4
    cells_h = cells_grid_height(len(below) + len(above), cells_cols) + PANEL_HEADER_H + PANEL_PAD * 2
    height = header_h + PAD + KPI_H + PAD + chart_h + PAD + cells_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "متابعة المنتجات القريبة من النفاد", icon="📉")

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, chart_h, "الكميات المتبقية مقابل الحد الأدنى")

    all_items = below + above
    names = [d['name'] for d in all_items]
    quantities = [d.get('quantity', 0) for d in all_items]
    bar_colors = [ORANGE] * len(below) + (["#d1d5db"] if above else [])

    ax = px_axes(fig, PAD + 180, py + PANEL_HEADER_H + 16,
                 width - 2 * PAD - 260, chart_h - PANEL_HEADER_H - 50,
                 width, height)
    ys = np.arange(len(names))
    ax.barh(ys, quantities, height=0.7, color=bar_colors, zorder=3, clip_on=False)
    ax.axvline(thr, color=RED, linestyle="--", lw=2, zorder=4,
               label=_t(f"الحد الأدنى ({thr})"))
    ax.set_yticks(ys)
    ax.set_yticklabels([_t(s) for s in names])
    ax.tick_params(axis="y", pad=10)
    ax.tick_params(axis="x", pad=8)
    ax.xaxis.grid(True, color=GRID, linestyle=(0, (1, 4)), linewidth=1.1, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlim(0, max(quantities + [thr]) * 1.2 if quantities else 1)
    ax.legend(loc="lower right", facecolor=CARD_SOFT, edgecolor=GRID,
              labelcolor=TXT, fontsize=pt(10))

    py += chart_h + PAD

    cells = []
    for i, d in enumerate(below):
        cells.append({
            "rank": i + 1,
            "title": d['name'][:24],
            "tag": d.get('category', '-'),
            "stats": [
                {"value": d.get('quantity', 0), "label": "متبقي", "color": RED},
                {"value": d.get('qty_sold', 0), "label": "مباع", "color": BLUE},
                {"value": d.get('price', 0), "label": "السعر", "color": GREEN},
            ],
        })
    for d in above:
        cells.append({
            "rank": "…",
            "title": d['name'][:24],
            "tag": "التالي",
            "faded": True,
            "stats": [
                {"value": d.get('quantity', 0), "label": "متبقي", "color": TXT_SOFT},
                {"value": d.get('qty_sold', 0), "label": "مباع", "color": TXT_SOFT},
                {"value": d.get('price', 0), "label": "السعر", "color": TXT_SOFT},
            ],
        })

    if not cells:
        cells = [{"rank": "✅", "title": "لا يوجد منتجات تحت الحد", "tag": "", "stats": []}]

    sub = "المنتج الباهت = التالي المتوقع يكسر الحد الأدنى" if above else ""
    _draw_cells_panel(bg, fig, PAD, py, width - 2 * PAD, "📋 تفاصيل المنتجات",
                      f"{len(below)} منتج تحت الحد", cells, cols=cells_cols)
    if sub:
        text(bg, PAD + PANEL_PAD, py + PANEL_HEADER_H + cells_grid_height(len(cells), cells_cols) + PANEL_PAD * 2 - 6,
             sub, 10, TXT_TICK, ha="left")

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


# ═══════════════════════════════════════════════════
#  4) Peak Hours Report
# ═══════════════════════════════════════════════════
def generate_peak_hours_bar_chart(data, title, output_path, by='hour',
                                  kpis=None, **kwargs):
    if not data:
        return

    if by == 'hour':
        labels = [f"{item['hour']:02d}:00" for item in data]
        icon = "🕐"
    else:
        labels = [item['period'] for item in data]
        icon = "🌙"

    values = [item['order_count'] for item in data]
    max_val = max(values) if values else 0
    total = sum(values)

    top = max(data, key=lambda x: x['order_count']) if data else None
    top_label = (
        f"{top['hour']:02d}:00" if by == 'hour' and top else
        top['period'] if top else "-"
    )

    kpi_data = kpis if kpis else [
        {"icon": "🔥", "label": "أعلى وقت نشاطًا", "value": top_label, "accent": PURPLE},
        {"icon": "📦", "label": "إجمالي الطلبات", "value": f"{total:,}", "accent": BLUE},
        {"icon": "📊", "label": "عدد أعلى فترة", "value": f"{max_val:,} طلب", "accent": ORANGE},
    ]

    width = WIDTH
    header_h = HEADER_H
    chart_h = 460
    height = header_h + PAD + KPI_H + PAD + chart_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "معرفة أكثر الأوقات ازدحامًا بالطلبات", icon=icon)

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, chart_h, "توزيع الطلبات حسب الوقت")

    ax = px_axes(fig, PAD + 50, py + PANEL_HEADER_H + 16,
                 width - 2 * PAD - 80, chart_h - PANEL_HEADER_H - 60,
                 width, height)

    colors = [PURPLE if v == max_val and max_val > 0 else tint(PURPLE, 0.35) for v in values]
    xs = np.arange(len(labels))
    ax.bar(xs, values, color=colors, zorder=3, width=0.7)
    for xi, vi in zip(xs, values):
        if vi > 0:
            ax.text(xi, vi + max_val * 0.02, str(vi), ha="center", va="bottom",
                    fontsize=pt(9), color=TXT)
    ax.set_xticks(xs)
    ax.set_xticklabels([_t(s) for s in labels],
                       rotation=60 if len(labels) > 8 else 0,
                       ha="right" if len(labels) > 8 else "center")
    ax.set_ylim(0, max_val * 1.15 if max_val > 0 else 1)
    ax.yaxis.grid(True, color=GRID, linestyle=(0, (1, 4)), linewidth=1.1, zorder=0)
    ax.set_axisbelow(True)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


# ═══════════════════════════════════════════════════
#  5) Employee Performance Report
# ═══════════════════════════════════════════════════
def generate_employee_bar_chart(stats, title, output_path, kpis=None, **kwargs):
    if not stats:
        return

    names = [s['name'] for s in stats]
    approved = [s.get('approved', 0) for s in stats]
    delivered = [s.get('delivered', 0) for s in stats]
    processed = [s.get('processed', 0) for s in stats]
    resolved = [s.get('resolved', 0) for s in stats]
    totals = [s.get('total', 0) for s in stats]

    top = stats[0] if stats else None

    kpi_data = kpis if kpis else [
        {"icon": "🏆", "label": "الموظف الأفضل",
         "value": top['name'] if top else "-", "accent": ORANGE},
        {"icon": "🔢", "label": "إجمالي الإنجازات",
         "value": f"{sum(totals):,}", "accent": BLUE},
        {"icon": "👥", "label": "عدد الموظفين",
         "value": str(len(stats)), "accent": PURPLE},
    ]

    width = WIDTH
    header_h = HEADER_H
    chart_h = max(380, 62 * len(names) + 130)
    cells_cols = 3
    cells_h = cells_grid_height(len(stats), cells_cols) + PANEL_HEADER_H + PANEL_PAD * 2
    height = header_h + PAD + KPI_H + PAD + chart_h + PAD + cells_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "تفصيل نشاط كل موظف عبر الفترة المحددة", icon="👥")

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, chart_h, "مقارنة أداء الموظفين حسب النوع")

    ax = px_axes(fig, PAD + 180, py + PANEL_HEADER_H + 16,
                 width - 2 * PAD - 260, chart_h - PANEL_HEADER_H - 50,
                 width, height)
    draw_horizontal_bars(
        ax, names,
        [approved, delivered, processed, resolved],
        [BLUE, GREEN, ORANGE, PURPLE],
        ["موافقات", "تسليمات", "شكاوى عولجت", "شكاوى حُلّت"],
    )
    ax.set_xlim(0, max(max(approved or [0]), max(delivered or [0]),
                       max(processed or [0]), max(resolved or [0])) * 1.25 or 1)
    ax.legend(loc="lower right", facecolor=CARD_SOFT, edgecolor=GRID,
              labelcolor=TXT, fontsize=pt(9.5), ncol=2)

    py += chart_h + PAD

    cells = []
    for i, s in enumerate(stats):
        role_tag = "أدمن" if s.get('role') == 'admin' else "موظف"
        cells.append({
            "rank": i + 1,
            "title": s['name'][:24],
            "tag": role_tag,
            "stats": [
                {"value": s.get('approved', 0), "label": "موافقات", "color": BLUE},
                {"value": s.get('delivered', 0), "label": "تسليمات", "color": GREEN},
                {"value": s.get('total', 0), "label": "الإجمالي", "color": ORANGE},
            ],
        })

    _draw_cells_panel(bg, fig, PAD, py, width - 2 * PAD, "📋 تفاصيل كل موظف",
                      f"{len(stats)} موظف", cells, cols=cells_cols)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)


# ═══════════════════════════════════════════════════
#  7) Reviews & Wishlist Report
# ═══════════════════════════════════════════════════
def generate_reviews_wishlist_chart(data, title, output_path, top_n=15,
                                    kpis=None, **kwargs):
    if not data:
        return

    filtered = [
        d for d in data
        if d.get('review_count', 0) > 0 or d.get('wishlist_count', 0) > 0
    ] or list(data)

    sorted_data = sorted(
        filtered,
        key=lambda x: (x.get('avg_rating', 0), x.get('review_count', 0), x.get('wishlist_count', 0)),
        reverse=True,
    )[:top_n]

    names = [d.get('name', '-') for d in sorted_data]
    reviews_count = [d.get('review_count', 0) for d in sorted_data]
    wishlist_count = [d.get('wishlist_count', 0) for d in sorted_data]

    total_reviewed = len([d for d in data if d.get('review_count', 0) > 0])
    total_reviews = sum(d.get('review_count', 0) for d in data)
    total_wishlist = sum(d.get('wishlist_count', 0) for d in data)
    best_product = sorted_data[0]['name'] if sorted_data else '-'

    kpi_data = kpis if kpis else [
        {"icon": "📦", "label": "منتجات مُقيّمة", "value": f"{total_reviewed:,}", "accent": PURPLE},
        {"icon": "⭐", "label": "إجمالي التقييمات", "value": f"{total_reviews:,}", "accent": ORANGE},
        {"icon": "❤️", "label": "إجمالي المفضلات", "value": f"{total_wishlist:,}", "accent": RED},
        {"icon": "🏆", "label": "المنتج الأبرز", "value": best_product, "accent": INDIGO},
    ]

    width = WIDTH
    header_h = HEADER_H
    chart_h = max(440, 44 * len(names) + 120)
    cells_cols = 4
    cells_h = cells_grid_height(len(sorted_data), cells_cols) + PANEL_HEADER_H + PANEL_PAD * 2
    height = header_h + PAD + KPI_H + PAD + chart_h + PAD + cells_h + PAD + 40

    fig, bg = make_canvas(width, height)
    draw_header(bg, 0, 0, width, title, "تقييمات العملاء وعدد الإضافات للمفضلة", icon="⭐")

    ky = header_h + PAD
    draw_kpi_row(bg, PAD, ky, width - 2 * PAD, kpi_data)

    py = ky + KPI_H + PAD
    draw_panel(bg, PAD, py, width - 2 * PAD, chart_h,
               "عدد التقييمات والمفضلات لكل منتج")

    ax = px_axes(fig, PAD + 180, py + PANEL_HEADER_H + 16,
                 width - 2 * PAD - 260, chart_h - PANEL_HEADER_H - 50,
                 width, height)
    draw_horizontal_bars(ax, names, [reviews_count, wishlist_count],
                         [PURPLE, RED], ["عدد التقييمات ⭐", "عدد المفضلات ❤️"])
    ax.set_xlim(0, max(max(reviews_count or [0]), max(wishlist_count or [0])) * 1.25 or 1)
    ax.legend(loc="lower right", facecolor=CARD_SOFT, edgecolor=GRID,
              labelcolor=TXT, fontsize=pt(10))

    py += chart_h + PAD

    cells = []
    for i, d in enumerate(sorted_data):
        cells.append({
            "rank": i + 1,
            "title": d.get('name', '-')[:24],
            "tag": d.get('category', '-'),
            "stats": [
                {"value": f"{d.get('avg_rating', 0):.2f}", "label": "⭐ متوسط", "color": ORANGE},
                {"value": d.get('review_count', 0), "label": "تقييم", "color": PURPLE},
                {"value": d.get('wishlist_count', 0), "label": "مفضلة", "color": RED},
            ],
        })

    _draw_cells_panel(bg, fig, PAD, py, width - 2 * PAD,
                      "📋 تفاصيل التقييمات والمفضلة",
                      f"{len(sorted_data)} منتج", cells, cols=cells_cols)

    draw_footer(bg, 0, height - 16, width)
    _save(fig, output_path)
