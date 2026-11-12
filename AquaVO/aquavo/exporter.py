"""Excel exports (styled, with native Excel charts)."""
from __future__ import annotations

from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import logic, theme

NAVY = "182B49"
BLUE = "2980B9"
GREEN = "27AE60"
ORANGE = "D35400"
RED = "C0392B"
TEAL = "0E7490"
ZEBRA = "F5F7FA"
THIN = Side(style="thin", color="D2D7DC")


def _hex(c):
    return c.lstrip("#").upper()


def _banner(ws, text, ncols, color=NAVY, row=1):
    ws.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=max(ncols, 1))
    c = ws.cell(row, 1, text)
    c.font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", fgColor=color)
    c.alignment = Alignment(horizontal="center", vertical="center")


def _header(ws, row, headers, color=NAVY):
    for i, h in enumerate(headers, 1):
        c = ws.cell(row, i, h)
        c.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=color)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
    ws.row_dimensions[row].height = 32


def _xl_value(kind, v):
    if v is None or v == "":
        return None
    if kind == "date":
        if isinstance(v, str) and v.lower() == "n/a":
            return "n/a"
        d = logic.to_date(v)
        return datetime(d.year, d.month, d.day) if d else v
    if kind in ("money", "mn", "pct", "int", "days"):
        n = logic.to_num(v)
        if kind == "mn" and n is not None:
            return n / 1e6
        return n
    return v


def write_table(ws, start_row, columns, rows, header_color=NAVY):
    """columns: (key, header, kind). Returns last row index."""
    _header(ws, start_row, [c[1] for c in columns], header_color)
    r = start_row
    for i, rec in enumerate(rows):
        r = start_row + 1 + i
        for j, (key, _, kind) in enumerate(columns, 1):
            c = ws.cell(r, j, _xl_value(kind, rec.get(key)))
            c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
            c.alignment = Alignment(vertical="top", wrap_text=kind == "text",
                                    horizontal="center" if kind in ("date", "status") else None)
            if kind == "date":
                c.number_format = "dd-mmm-yyyy"
            elif kind in ("money", "mn"):
                c.number_format = "#,##0.00;[Red]-#,##0.00"
            elif kind == "pct":
                c.number_format = "0.00"
            elif kind == "status" and rec.get(key) in logic.STATUS_COLORS:
                c.font = Font(bold=True, color=_hex(logic.STATUS_COLORS[rec[key]]))
            if i % 2 == 1:
                c.fill = PatternFill("solid", fgColor=ZEBRA)
    widths = {"date": 13, "money": 17, "mn": 13, "int": 9, "status": 30, "pct": 10, "days": 10, "text": 24}
    for j, (key, header, kind) in enumerate(columns, 1):
        w = widths.get(kind, 16)
        if key in ("subject", "description"):
            w = 55
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = ws.cell(start_row + 1, 1)
    return r


def export_simple(path, title, columns, rows, color=NAVY, sheet="Report"):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31]
    _banner(ws, title, len(columns), color)
    ws.cell(3, 1, f"Generated {datetime.now():%d %b %Y %H:%M} · {theme.APP_NAME} · {theme.ORG_SHORT}").font = \
        Font(italic=True, color="64748B")
    last = write_table(ws, 4, columns, rows, color)
    ws.cell(last + 2, 1, f"TOTAL RECORDS: {len(rows)}").font = Font(bold=True, color=_hex(theme.PRIMARY))
    wb.save(path)


TRACKER_COLUMNS = [(k, logic.EXCEL_HEADERS[i], kind) for i, (k, _, kind, _) in enumerate(logic.FIELDS)] + [
    ("_status", "File Status", "status"), ("_age", "Time Duration for approving", "days")]

QUEUE_COLUMNS = [("project", "Project", "text"), ("location", "Location", "text"),
                 ("contract_no", "Contract No.", "text"), ("contractor", "Contractor M/s", "text"),
                 ("vo_no", "VO No.", "text"), ("vo_type", "VO Type", "text"),
                 ("vo_type_no", "VO Type No.", "text"), ("subject", "Subject of the Variation Order", "text")]


def export_tracker(path, vos, year_label="All"):
    """Same column layout as the original '26 Variation' sheet (round-trip compatible)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "VO Tracker"
    write_table(ws, 1, TRACKER_COLUMNS, vos, NAVY)
    ws.row_dimensions[1].height = 75
    wb.save(path)


def export_full_report(path, vos, year=None):
    """Rebuilds every sheet the original macros produced – in one click."""
    wb = Workbook()
    k = logic.kpis(vos)
    gen = f"Generated {datetime.now():%d %b %Y %H:%M} by {theme.APP_NAME}"

    # ---- Dashboard ----
    ws = wb.active
    ws.title = "VO Dashboard"
    _banner(ws, "VARIATION ORDER MONITORING DASHBOARD" + (f" — {year}" if year else ""), 12)
    ws.cell(3, 1, gen).font = Font(italic=True, color="64748B")
    cards = [("TOTAL VARIATION ORDERS", k["total"], BLUE), ("APPROVED BY GM", k["approved"], GREEN),
             ("FILES CURRENTLY IN PMU", k["pmu"], ORANGE), ("VOS AT QS SECTION", k["qs"], TEAL),
             ("AWAITING VOC MEETING", k["await_voc"], "8E44AD"),
             (f"OVERDUE (> {logic.OVERDUE_DAYS} DAYS)", k["overdue"], RED)]
    for i, (t, v, col) in enumerate(cards):
        c0 = 1 + i * 2
        ws.merge_cells(start_row=5, start_column=c0, end_row=5, end_column=c0 + 1)
        ws.merge_cells(start_row=6, start_column=c0, end_row=7, end_column=c0 + 1)
        a = ws.cell(5, c0, t)
        a.font = Font(size=9, bold=True, color="FFFFFF")
        a.fill = PatternFill("solid", fgColor=col)
        a.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        b = ws.cell(6, c0, v)
        b.font = Font(size=22, bold=True, color=col)
        b.fill = PatternFill("solid", fgColor=ZEBRA)
        b.alignment = Alignment(horizontal="center", vertical="center")
    for c in range(1, 13):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.row_dimensions[5].height = 30

    # status table + doughnut
    _header(ws, 10, ["File Status", "Count"], BLUE)
    sc = logic.status_counts(vos)
    r = 10
    for s, n in sc.items():
        r += 1
        ws.cell(r, 1, s)
        ws.cell(r, 2, n)
    ws.column_dimensions["A"].width = 34
    ch = DoughnutChart()
    ch.title = "VOs by File Status"
    ch.add_data(Reference(ws, min_col=2, min_row=10, max_row=r), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=11, max_row=r))
    ch.height, ch.width = 8.5, 13
    ws.add_chart(ch, "D10")

    # histogram
    hr = r + 3
    _header(ws, hr, ["Approval Duration (Days)", "Frequency"], BLUE)
    hist = logic.age_histogram(vos)
    rr = hr
    for lbl, n in hist.items():
        rr += 1
        ws.cell(rr, 1, lbl)
        ws.cell(rr, 2, n)
    bc = BarChart()
    bc.type = "col"
    bc.title = "Pending Approval Duration (Histogram)"
    bc.y_axis.title = "Number of VOs"
    bc.x_axis.title = "Days pending"
    bc.add_data(Reference(ws, min_col=2, min_row=hr, max_row=rr), titles_from_data=True)
    bc.set_categories(Reference(ws, min_col=1, min_row=hr + 1, max_row=rr))
    bc.legend = None
    bc.dataLabels = DataLabelList()
    bc.dataLabels.showVal = True
    bc.height, bc.width = 8.5, 13
    ws.add_chart(bc, f"D{hr}")

    # stage duration
    sr = rr + 3
    _header(ws, sr, ["Workflow Stage", "Average Days", "VOs measured"], BLUE)
    s2 = sr
    for lbl, (avg, n) in logic.stage_durations(vos).items():
        s2 += 1
        ws.cell(s2, 1, lbl)
        ws.cell(s2, 2, round(avg, 1))
        ws.cell(s2, 3, n)

    # ---- tracker ----
    wt = wb.create_sheet("VO Tracker")
    write_table(wt, 1, TRACKER_COLUMNS, vos, NAVY)
    wt.row_dimensions[1].height = 75

    # ---- queues (macro sheets) ----
    def queue_sheet(name, title, color, pred, extra=None):
        w = wb.create_sheet(name)
        cols = QUEUE_COLUMNS + ([extra] if extra else [])
        rows = [v for v in vos if pred(v)]
        _banner(w, title, len(cols), color)
        last = write_table(w, 4, cols, rows, NAVY)
        w.cell(last + 2, 1, f"TOTAL: {len(rows)}").font = Font(bold=True, color=color)

    queue_sheet("QS Section VOs", "VARIATION ORDERS CURRENTLY AT QS SECTION", GREEN, lambda v: v["_qs"])
    queue_sheet("PMU Section VOs", "VARIATION ORDERS CURRENTLY AT PMU SECTION FOR CORRECTION", ORANGE,
                lambda v: v["_pmu"], ("pmu_return", "Sent Date to PMU", "date"))
    queue_sheet("Returned PMU Section VOs", "VARIATION ORDERS RETURNED TO PMU SECTION", RED,
                lambda v: v["_ret_pmu"], ("sign_return", "Returned Date to PMU", "date"))
    queue_sheet("Overdue VOs", f"VARIATION ORDERS PENDING MORE THAN {logic.OVERDUE_DAYS} DAYS", RED,
                lambda v: v["_overdue"], ("_age", "Days Pending", "days"))

    # ---- weekly ----
    yr = year or date.today().year
    rec, voc, appr = logic.weekly_summary(vos, yr)
    ww = wb.create_sheet("Weekly VO Summary")
    _banner(ww, f"WEEKLY VARIATION ORDER & VOC MEETING MONITORING TABLE — YEAR {yr}", 54)
    _header(ww, 5, ["Metric / Activity Description"] + [f"Wk {i}" for i in range(1, 53)] + [f"Total ({yr})"], BLUE)
    for i, (lbl, arr) in enumerate((("Files Received by WSP Section", rec),
                                    ("VOs Taken to VOC Meetings", voc),
                                    ("VOs Approved by GM", appr)), start=6):
        ww.cell(i, 1, lbl).font = Font(bold=True)
        for wk, n in enumerate(arr, start=2):
            ww.cell(i, wk, n).alignment = Alignment(horizontal="center")
        ww.cell(i, 54, f"=SUM(B{i}:BA{i})").font = Font(bold=True)
    ww.column_dimensions["A"].width = 34
    for c in range(2, 54):
        ww.column_dimensions[get_column_letter(c)].width = 6.5
    ww.column_dimensions[get_column_letter(54)].width = 14
    lc = LineChart()
    lc.title = f"Weekly Activity {yr}"
    lc.add_data(Reference(ww, min_col=1, max_col=53, min_row=6, max_row=8), from_rows=True, titles_from_data=True)
    lc.set_categories(Reference(ww, min_col=2, max_col=53, min_row=5))
    lc.height, lc.width = 9, 30
    ww.add_chart(lc, "A11")

    # ---- project summary ----
    wp = wb.create_sheet("Project Wise VO Summary")
    _banner(wp, "PROJECT-WISE VARIATION ORDER SUMMARY (LKR)", 8)
    ps = logic.project_summary(vos)
    cols = [("project", "Project Name", "text"), ("count", "No. of VOs", "int"),
            ("approved_n", "Approved (No.)", "int"), ("pending_n", "Pending (No.)", "int"),
            ("approved", "Approved VOs (LKR)", "money"), ("pending", "Pending VOs (LKR)", "money"),
            ("total", "Total Submitted (LKR)", "money"), ("pct", "% Approved", "pct")]
    last = write_table(wp, 4, cols, ps, BLUE)
    t = last + 1
    wp.cell(t, 1, "GRAND TOTAL").font = Font(bold=True)
    for j, col in zip(range(2, 8), "BCDEFG"):
        c = wp.cell(t, j, f"=SUM({col}5:{col}{last})")
        c.font = Font(bold=True)
        c.number_format = "#,##0.00" if j >= 5 else "0"
        c.fill = PatternFill("solid", fgColor="DCE6F2")
    wp.cell(t, 8, f"=IF(G{t}>0,E{t}/G{t}*100,0)").number_format = "0.00"
    wp.cell(t, 1).fill = PatternFill("solid", fgColor="DCE6F2")
    pc = BarChart()
    pc.type = "bar"
    pc.grouping = "stacked"
    pc.overlap = 100
    pc.title = "Approved vs Pending VOs by Project (count)"
    pc.add_data(Reference(wp, min_col=3, max_col=4, min_row=4, max_row=last), titles_from_data=True)
    pc.set_categories(Reference(wp, min_col=1, min_row=5, max_row=last))
    pc.height, pc.width = 10, 18
    wp.add_chart(pc, f"J4")

    wb.save(path)
