import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

wb = Workbook()

BLUE_HEADER = PatternFill('solid', fgColor='1F4E79')
RED_HEADER = PatternFill('solid', fgColor='C0392B')
BLUE2_HEADER = PatternFill('solid', fgColor='2E86C1')
WHITE_FONT = Font(name='Arial', bold=True, color='FFFFFF', size=11)
GREEN_FILL = PatternFill('solid', fgColor='C6EFCE')
YELLOW_FILL = PatternFill('solid', fgColor='FFEB9C')
RED_FILL = PatternFill('solid', fgColor='FFC7CE')
LIGHT_GRAY = PatternFill('solid', fgColor='F2F2F2')
BORDER = Border(
    left=Side(style='thin', color='D9D9D9'),
    right=Side(style='thin', color='D9D9D9'),
    top=Side(style='thin', color='D9D9D9'),
    bottom=Side(style='thin', color='D9D9D9'),
)
AR_ALIGN = Alignment(horizontal='right', vertical='center', wrap_text=True, readingOrder=2)
AR_CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True, readingOrder=2)
CELL_FONT = Font(name='Arial', size=10)

db_names = [
    'موظّف-002',
    'موظّف-004',
    'موظّف-009',
    'موظّف-011',
    'موظّف-012',
    'موظّف-014',
    'موظّف-016',
    'موظّف-019',
    'موظّف-022',
    'موظّف-027',
    'موظّف-029',
    'موظّف-033',
    'موظّف-048',
    'موظّف-057',
    'موظّف-064',
    'موظّف-066',
    'سفيان احمد محمد مسيف',
    'موظّف-074',
    'موظّف-080',
    'موظّف-084',
    'موظّف-089',
    'موظّف-090',
    'موظّف-094',
    'موظّف-095',
    'موظّف-096',
    'موظّف-099',
    'موظّف-101',
    'موظّف-103',
    'موظّف-105',
    'موظّف-109',
    'موظّف-115',
    'موظّف-116',
    'موظّف-118',
    'موظّف-119',
    'موظّف-123',
    'موظّف-124',
    'موظّف-127',
    'موظّف-128',
    'موظّف-130',
    'موظّف-131',
    'موظّف-138',
    'موظّف-140',
    'موظّف-142',
    'موظّف-153',
    'موظّف-156',
    'موظّف-158',
    'موظّف-160',
    'موظّف-161',
    'موظّف-168',
    'موظّف-169',
    'موظّف-176',
    'موظّف-178',
    'موظّف-181',
    'موظّف-183',
    'موظّف-185',
    'موظّف-190',
    'موظّف-192',
    'موظّف-195',
    'موظّف-197',
    'موظّف-199',
    'موظّف-201',
    'موظّف-204',
    'موظّف-205',
    'موظّف-210',
    'موظّف-212',
    'موظّف-213',
]

rows = [
    ('موظّف-135', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-167', 'موظّف-168', '75%', ''),
    ('موظّف-003', 'موظّف-004', '50%', ''),
    ('موظّف-013', 'موظّف-012', '100%', ''),
    ('موظّف-001', 'موظّف-002', '75%', ''),
    ('موظّف-122', 'موظّف-124', '50%', 'تحقق من التطابق'),
    ('موظّف-121', 'موظّف-123', '40%', ''),
    ('موظّف-174', 'موظّف-176', '40%', 'اسم مختصر جداً'),
    ('موظّف-175', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-018', 'موظّف-019', '75%', ''),
    ('موظّف-058', 'موظّف-057', '75%', ''),
    ('موظّف-102', 'موظّف-103', '75%', ''),
    ('موظّف-006', 'موظّف-022', '50%', 'مدرس لغة عربية'),
    ('موظّف-211', 'موظّف-212', '50%', ''),
    ('موظّف-104', 'موظّف-105', '75%', ''),
    ('موظّف-196', 'موظّف-197', '75%', ''),
    ('موظّف-077', 'موظّف-080', '50%', ''),
    ('موظّف-010', 'موظّف-011', '50%', ''),
    ('موظّف-147', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-198', 'موظّف-199', '75%', ''),
    ('موظّف-129', 'موظّف-130', '50%', ''),
    ('موظّف-155', 'موظّف-156', '75%', ''),
    ('موظّف-184', 'موظّف-185', '75%', ''),
    ('موظّف-141', 'موظّف-140', '60%', ''),
    ('موظّف-026', 'موظّف-027', '50%', ''),
    ('سفيان أحمد مسيف', 'سفيان احمد محمد مسيف', '75%', ''),
    ('موظّف-180', 'موظّف-181', '50%', ''),
    ('موظّف-087', '', '0%', 'يحتاج تحديد يدوي - هل هو راجه أو الاحزم؟'),
    ('موظّف-021', '', '0%', 'منسق الأحياء - غير موجود كمعلم بالمنصة'),
    ('موظّف-100', 'موظّف-101', '67%', ''),
    ('موظّف-143', 'موظّف-142', '75%', ''),
    ('موظّف-111', 'موظّف-116', '40%', ''),
    ('موظّف-050', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-209', 'موظّف-210', '75%', ''),
    ('موظّف-106', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-017', 'موظّف-014', '50%', ''),
    ('موظّف-075', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-047', 'موظّف-048', '75%', ''),
    ('موظّف-084', 'موظّف-084', '100%', ''),
    ('موظّف-177', 'موظّف-178', '75%', ''),
    ('موظّف-085', 'موظّف-090', '40%', ''),
    ('موظّف-068', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-063', 'موظّف-064', '50%', ''),
    ('موظّف-073', 'موظّف-074', '75%', ''),
    ('موظّف-152', 'موظّف-153', '75%', ''),
    ('موظّف-162', 'موظّف-161', '75%', ''),
    ('موظّف-117', 'موظّف-118', '100%', ''),
    ('موظّف-149', 'موظّف-169', '50%', ''),
    ('موظّف-126', 'موظّف-127', '60%', ''),
    ('موظّف-137', 'موظّف-138', '50%', ''),
    ('موظّف-028', 'موظّف-029', '50%', ''),
    ('موظّف-036', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-119', 'موظّف-119', '100%', ''),
    ('موظّف-032', 'موظّف-033', '60%', ''),
    ('موظّف-157', 'موظّف-158', '75%', ''),
    ('موظّف-194', 'موظّف-195', '75%', ''),
    ('موظّف-159', 'موظّف-160', '75%', ''),
    ('موظّف-114', 'موظّف-115', '50%', ''),
    ('موظّف-125', 'موظّف-128', '50%', ''),
    ('موظّف-108', 'موظّف-109', '50%', ''),
    ('موظّف-015', 'موظّف-016', '60%', ''),
    ('موظّف-083', 'موظّف-095', '50%', ''),
    ('موظّف-098', 'موظّف-099', '50%', ''),
    ('موظّف-144', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-065', 'موظّف-066', '75%', ''),
    ('موظّف-193', 'موظّف-192', '50%', ''),
    ('موظّف-007', 'موظّف-009', '50%', 'تحقق - قد يكون شخص مختلف'),
    ('موظّف-215', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-214', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-081', 'موظّف-094', '100%', ''),
    ('موظّف-041', '', '0%', 'غير موجود في المنصة'),
    ('موظّف-207', 'موظّف-205', '50%', ''),
    ('موظّف-189', 'موظّف-190', '50%', ''),
    ('موظّف-082', 'موظّف-096', '50%', ''),
    ('موظّف-200', 'موظّف-201', '40%', ''),
]

# ============ SHEET 1: المطابقة ============
ws1 = wb.active
ws1.title = 'المطابقة'
ws1.sheet_view.rightToLeft = True

headers = ['رقم', 'اسم المعلم في الجدول (PDF)', 'الاسم المقترح من المنصة', 'نسبة التطابق', 'التأكيد', 'الاسم الصحيح (اختر من القائمة)', 'ملاحظات']
col_widths = [6, 35, 42, 14, 18, 42, 35]

for c, (h, w) in enumerate(zip(headers, col_widths), 1):
    cell = ws1.cell(row=1, column=c, value=h)
    cell.font = WHITE_FONT
    cell.fill = BLUE_HEADER
    cell.alignment = AR_CENTER
    cell.border = BORDER
    ws1.column_dimensions[get_column_letter(c)].width = w

ws1.freeze_panes = 'A2'

for i, (pdf, db, pct, note) in enumerate(rows, 1):
    r = i + 1
    ws1.cell(row=r, column=1, value=i).alignment = AR_CENTER
    ws1.cell(row=r, column=1).font = CELL_FONT
    ws1.cell(row=r, column=1).border = BORDER

    ws1.cell(row=r, column=2, value=pdf).alignment = AR_ALIGN
    ws1.cell(row=r, column=2).font = CELL_FONT
    ws1.cell(row=r, column=2).border = BORDER

    ws1.cell(row=r, column=3, value=db).alignment = AR_ALIGN
    ws1.cell(row=r, column=3).font = CELL_FONT
    ws1.cell(row=r, column=3).border = BORDER

    pct_cell = ws1.cell(row=r, column=4, value=pct)
    pct_cell.alignment = AR_CENTER
    pct_cell.font = Font(name='Arial', size=10, bold=True)
    pct_cell.border = BORDER
    pct_val = int(pct.replace('%', '')) if '%' in pct else 0
    if pct_val >= 75:
        pct_cell.fill = GREEN_FILL
    elif pct_val >= 40:
        pct_cell.fill = YELLOW_FILL
    else:
        pct_cell.fill = RED_FILL

    for c in [5, 6]:
        ws1.cell(row=r, column=c).alignment = AR_ALIGN
        ws1.cell(row=r, column=c).font = CELL_FONT
        ws1.cell(row=r, column=c).border = BORDER

    ws1.cell(row=r, column=7, value=note).alignment = AR_ALIGN
    ws1.cell(row=r, column=7).font = CELL_FONT
    ws1.cell(row=r, column=7).border = BORDER

    if i % 2 == 0:
        for c in [1, 2, 3, 5, 6, 7]:
            ws1.cell(row=r, column=c).fill = LIGHT_GRAY

dv_confirm = DataValidation(type='list', formula1='"صحيح,خاطئ,يحتاج تعديل"', allow_blank=True)
dv_confirm.error = 'اختر من القائمة'
ws1.add_data_validation(dv_confirm)
dv_confirm.add(f'E2:E{len(rows)+1}')

dv_db = DataValidation(type='list', formula1=f"'كل_المعلمين'!$A$2:$A${len(db_names)+1}", allow_blank=True)
ws1.add_data_validation(dv_db)
dv_db.add(f'F2:F{len(rows)+1}')

# ============ SHEET 2: غير موجودين بالمنصة ============
ws2 = wb.create_sheet('غير_موجودين_بالمنصة')
ws2.sheet_view.rightToLeft = True

unmatched_pdf = [(i+1, r[0], r[3]) for i, r in enumerate(rows) if r[1] == '']
headers2 = ['رقم في الجدول', 'اسم المعلم في الجدول', 'ملاحظات', 'الإجراء المطلوب']
col_widths2 = [14, 35, 35, 25]

for c, (h, w) in enumerate(zip(headers2, col_widths2), 1):
    cell = ws2.cell(row=1, column=c, value=h)
    cell.font = WHITE_FONT
    cell.fill = RED_HEADER
    cell.alignment = AR_CENTER
    cell.border = BORDER
    ws2.column_dimensions[get_column_letter(c)].width = w

ws2.freeze_panes = 'A2'
for i, (num, name, note) in enumerate(unmatched_pdf, 1):
    ws2.cell(row=i+1, column=1, value=num).alignment = AR_CENTER
    ws2.cell(row=i+1, column=1).font = CELL_FONT
    ws2.cell(row=i+1, column=1).border = BORDER
    ws2.cell(row=i+1, column=2, value=name).alignment = AR_ALIGN
    ws2.cell(row=i+1, column=2).font = CELL_FONT
    ws2.cell(row=i+1, column=2).border = BORDER
    ws2.cell(row=i+1, column=3, value=note).alignment = AR_ALIGN
    ws2.cell(row=i+1, column=3).font = CELL_FONT
    ws2.cell(row=i+1, column=3).border = BORDER
    ws2.cell(row=i+1, column=4).alignment = AR_ALIGN
    ws2.cell(row=i+1, column=4).font = CELL_FONT
    ws2.cell(row=i+1, column=4).border = BORDER

dv_action = DataValidation(type='list', formula1='"إضافة للمنصة,ربط باسم موجود,تجاهل"', allow_blank=True)
ws2.add_data_validation(dv_action)
dv_action.add(f'D2:D{len(unmatched_pdf)+1}')

# ============ SHEET 3: كل المعلمين (reference for dropdown) ============
ws3 = wb.create_sheet('كل_المعلمين')
ws3.sheet_view.rightToLeft = True

ws3.cell(row=1, column=1, value='اسم المعلم في المنصة').font = WHITE_FONT
ws3.cell(row=1, column=1).fill = BLUE2_HEADER
ws3.cell(row=1, column=1).alignment = AR_CENTER
ws3.cell(row=1, column=1).border = BORDER
ws3.column_dimensions['A'].width = 45

ws3.cell(row=1, column=2, value='حالة الربط بالجدول').font = WHITE_FONT
ws3.cell(row=1, column=2).fill = BLUE2_HEADER
ws3.cell(row=1, column=2).alignment = AR_CENTER
ws3.cell(row=1, column=2).border = BORDER
ws3.column_dimensions['B'].width = 25

ws3.freeze_panes = 'A2'

matched_db = set(r[1] for r in rows if r[1])
for i, name in enumerate(db_names, 1):
    ws3.cell(row=i+1, column=1, value=name).alignment = AR_ALIGN
    ws3.cell(row=i+1, column=1).font = CELL_FONT
    ws3.cell(row=i+1, column=1).border = BORDER

    status = 'مرتبط' if name in matched_db else 'بدون جدول'
    ws3.cell(row=i+1, column=2, value=status).alignment = AR_CENTER
    ws3.cell(row=i+1, column=2).font = CELL_FONT
    ws3.cell(row=i+1, column=2).border = BORDER
    if status == 'بدون جدول':
        ws3.cell(row=i+1, column=1).fill = YELLOW_FILL
        ws3.cell(row=i+1, column=2).fill = YELLOW_FILL

output = 'D:/shschool_mvp/teacher_matching.xlsx'
wb.save(output)
print(f'Done: {output}')
