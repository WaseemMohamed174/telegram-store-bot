# shared/excel_generator.py

from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# ═══════════════════════════════════════════════════
#  Styles
# ═══════════════════════════════════════════════════
HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=12, name="Calibri")
CELL_FONT = Font(size=11, name="Calibri")
CENTER = Alignment(horizontal="center", vertical="center", readingOrder=2)
RIGHT = Alignment(horizontal="right", vertical="center", readingOrder=2, wrap_text=False)
THIN = Side(border_style="thin", color="C0C0C0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


# ═══════════════════════════════════════════════════
#  Core Writer
# ═══════════════════════════════════════════════════
def _write_excel(filename: str, headers: List[str], rows: List[List],
                 sheet_title: str = "Report") -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.sheet_view.rightToLeft = True

    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = BORDER

    for row in rows:
        ws.append(list(row))

    for r in range(2, ws.max_row + 1):
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = CELL_FONT
            cell.alignment = RIGHT
            cell.border = BORDER

    for col_idx in range(1, len(headers) + 1):
        max_len = len(str(headers[col_idx - 1]))
        for r in range(2, ws.max_row + 1):
            v = ws.cell(row=r, column=col_idx).value
            if v is not None:
                max_len = max(max_len, len(str(v)))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 45)

    ws.row_dimensions[1].height = 26
    for r in range(2, ws.max_row + 1):
        ws.row_dimensions[r].height = 22

    wb.save(filename)


# ═══════════════════════════════════════════════════
#  Sales
# ═══════════════════════════════════════════════════
def generate_sales_excel(data: dict, filename: str) -> None:
    headers = ['Order ID', 'Date', 'Total', 'Payment Method']
    rows = [
        [o['id'], o['created_at'][:10], o['total_price'], o.get('payment_name') or 'غير محدد']
        for o in data['orders']
    ]
    _write_excel(filename, headers, rows, "المبيعات")


# ═══════════════════════════════════════════════════
#  Products
# ═══════════════════════════════════════════════════
def generate_products_excel(data: list, filename: str) -> None:
    headers = ['Product', 'Category', 'Qty Sold', 'Revenue', 'Current Stock']
    rows = [
        [i['name'], i['category'], i['qty_sold'], i['revenue'], i.get('quantity', 0)]
        for i in data
    ]
    _write_excel(filename, headers, rows, "المنتجات")


# ═══════════════════════════════════════════════════
#  Low Stock
# ═══════════════════════════════════════════════════
def generate_low_stock_excel(data: list, filename: str) -> None:
    headers = ['Product', 'Category', 'Quantity', 'Qty Sold', 'Price']
    rows = [
        [i['name'], i['category'], i['quantity'], i['qty_sold'], i['price']]
        for i in data
    ]
    _write_excel(filename, headers, rows, "المخزون المنخفض")


# ═══════════════════════════════════════════════════
#  Peak Hours
# ═══════════════════════════════════════════════════
def generate_peak_hours_excel(data: list, filename: str, by: str = 'hour') -> None:
    if by == 'hour':
        headers = ['Hour', 'Order Count']
        rows = [[i['hour'], i['order_count']] for i in data]
    else:
        headers = ['Period', 'Order Count']
        rows = [[i['period'], i['order_count']] for i in data]
    _write_excel(filename, headers, rows, "أوقات الذروة")


# ═══════════════════════════════════════════════════
#  Employees
# ═══════════════════════════════════════════════════
def generate_employee_excel(stats: list, filename: str) -> None:
    headers = ['User ID', 'Name', 'Role', 'Approved', 'Delivered',
               'Cancelled', 'Processed', 'Resolved', 'Total']
    rows = [
        [
            i['user_id'], i['name'], i['role'],
            i['approved'], i['delivered'], i['cancelled'],
            i['processed'], i['resolved'], i['total'],
        ]
        for i in stats
    ]
    _write_excel(filename, headers, rows, "الموظفون")


# ═══════════════════════════════════════════════════
#  Reviews & Wishlist
# ═══════════════════════════════════════════════════
def generate_reviews_wishlist_excel(data: list, filename: str) -> None:
    headers = ['Product', 'Category', 'Avg Rating', 'Reviews Count', 'Wishlist Count']
    rows = [
        [
            i.get('name', ''),
            i.get('category', ''),
            round(i.get('avg_rating', 0), 2),
            i.get('review_count', 0),
            i.get('wishlist_count', 0),
        ]
        for i in data
    ]
    _write_excel(filename, headers, rows, "التقييمات والمفضلة")