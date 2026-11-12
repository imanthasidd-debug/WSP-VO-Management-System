"""Printing, PDF reports, meeting agenda and Outlook e-mail drafts."""
from __future__ import annotations

import html
import os
import subprocess
import tempfile
from collections import OrderedDict
from datetime import date, datetime

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF, Qt, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from . import logic, theme

CSS = """
body { font-family: 'Segoe UI'; font-size: 9pt; color: #0F172A; }
h1 { color: #0B1F3A; font-size: 16pt; margin: 0; }
h2 { color: #0E7490; font-size: 12pt; margin-top: 14px; margin-bottom: 4px; }
.sub { color: #64748B; font-size: 8.5pt; }
table.t { border-collapse: collapse; width: 100%; }
table.t th { background: #0B1F3A; color: white; padding: 4px 5px; text-align: left; font-size: 8pt; }
table.t td { border-bottom: 1px solid #DCE4EE; padding: 3px 5px; font-size: 8pt; vertical-align: top; }
td.num { text-align: right; }
.kpi td { padding: 6px 10px; border: 1px solid #DCE4EE; text-align: center; }
.kpi .v { font-size: 15pt; font-weight: bold; color: #0E7490; }
.kpi .l { font-size: 7.5pt; color: #64748B; }
.sig td { padding-top: 34px; border-top: none; text-align: center; color: #334155; }
"""


def _cell(kind, v):
    if kind == "date":
        return html.escape(logic.fmt_date(v))
    if kind in ("money", "mn"):
        n = logic.to_num(v)
        if n is None:
            return ""
        return logic.fmt_money(n / 1e6 if kind == "mn" else n)
    if kind == "pct":
        return "" if v is None else f"{v:.2f}%"
    if kind in ("int", "days"):
        return "" if v is None else (f"{int(v):,}" if not isinstance(v, str) else v)
    if kind in ("progress",):
        return f"{v}%" if v is not None else ""
    return html.escape(str(v if v is not None else "")).replace("\n", "<br>")


def html_table(columns, rows, totals=True):
    cols = [c for c in columns if c[2] not in ("flags",)]
    out = ["<table class='t' cellspacing='0'><tr>" + "".join(f"<th>{html.escape(c[1])}</th>" for c in cols) + "</tr>"]
    for i, r in enumerate(rows):
        bg = " style='background:#F5F8FB'" if i % 2 else ""
        out.append(f"<tr{bg}>" + "".join(
            f"<td class='{'num' if k in ('money', 'mn', 'int', 'days', 'pct') else ''}'>{_cell(k, r.get(key))}</td>"
            for key, _, k in cols) + "</tr>")
    if totals and rows:
        cells = []
        for j, (key, _, k) in enumerate(cols):
            if k in ("money", "mn"):
                s = sum(logic.to_num(r.get(key)) or 0 for r in rows)
                cells.append(f"<td class='num'><b>{logic.fmt_money(s / 1e6 if k == 'mn' else s)}</b></td>")
            elif j == 0:
                cells.append(f"<td><b>Total · {len(rows)}</b></td>")
            else:
                cells.append("<td></td>")
        out.append("<tr style='background:#E6EEF6'>" + "".join(cells) + "</tr>")
    out.append("</table>")
    return "".join(out)


def document(title, body_html, subtitle=None):
    sub = subtitle or f"{theme.ORG_NAME} · generated {datetime.now():%d %b %Y %H:%M} by {theme.APP_NAME}"
    return (f"<html><head><style>{CSS}</style></head><body><h1>{html.escape(title)}</h1>"
            f"<div class='sub'>{html.escape(sub)}</div>{body_html}</body></html>")


def _new_doc(html_text):
    doc = QTextDocument()
    doc.setDefaultStyleSheet(CSS)
    doc.setHtml(html_text)
    return doc


def write_pdf(path, html_text, landscape=False, images=None):
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    w.setResolution(110)
    w.setTitle(theme.APP_NAME)
    doc = _new_doc(html_text)
    for name, img in (images or {}).items():
        doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
    doc.setHtml(html_text)
    doc.setPageSize(QSizeF(w.width(), w.height()))
    doc.print_(w)


def print_preview(parent, title, columns, rows, landscape=True):
    from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
    printer = QPrinter(QPrinter.HighResolution)
    printer.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    printer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
    html_text = document(title, html_table(columns, rows))
    dlg = QPrintPreviewDialog(printer, parent)
    dlg.setWindowTitle(f"Print preview – {title}")
    dlg.resize(1100, 800)
    dlg.paintRequested.connect(lambda p: _new_doc(html_text).print_(p))
    dlg.exec()


def print_html(parent, title, html_text, landscape=False):
    from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
    printer = QPrinter(QPrinter.HighResolution)
    printer.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    dlg = QPrintPreviewDialog(printer, parent)
    dlg.setWindowTitle(f"Print preview – {title}")
    dlg.resize(1000, 800)
    dlg.paintRequested.connect(lambda p: _new_doc(html_text).print_(p))
    dlg.exec()


# ---------------------------------------------------------------------------
# management report (PDF)
# ---------------------------------------------------------------------------
QCOLS = [("project", "Project", "text"), ("vo_no", "VO", "text"), ("_type", "Type", "text"),
         ("vo_type_no", "No.", "text"), ("subject", "Subject", "text"), ("amt_lkr", "Amount (LKR)", "money"),
         ("_age", "Days", "days")]


def kpi_table(k):
    cells = [("Total VOs", k["total"]), ("Approved by GM", k["approved"]), ("In progress", k["pending"]),
             ("Files at PMU", k["pmu"]), ("At QS Section", k["qs"]), (f"Overdue > {logic.OVERDUE_DAYS} d", k["overdue"]),
             ("Submitted (LKR)", logic.fmt_mn(k["submitted"])), ("Approved (LKR)", logic.fmt_mn(k["approved_amt"]))]
    return ("<table class='kpi' cellspacing='0' width='100%'><tr>" +
            "".join(f"<td><div class='v'>{v}</div><div class='l'>{l}</div></td>" for l, v in cells) + "</tr></table>")


def management_report_html(vos, dashboard_img=None, scope=""):
    k = logic.kpis(vos)
    parts = [f"<div class='sub'>Scope: {html.escape(scope or 'All VOs')}</div>", "<h2>Key figures</h2>", kpi_table(k)]
    if dashboard_img is not None:
        parts.append("<h2>Dashboard</h2><img src='dash.png' width='700'>")
    sc = logic.status_counts(vos)
    parts.append("<h2>VOs by file status</h2>" + html_table(
        [("s", "File status", "text"), ("n", "VOs", "int")], [{"s": s, "n": n} for s, n in sc.items() if n], totals=False))
    for title, pred in ((f"Overdue VOs (pending more than {logic.OVERDUE_DAYS} days)", lambda v: v["_overdue"]),
                        ("At PMU for correction", lambda v: v["_pmu"]),
                        ("Returned to PMU while signing", lambda v: v["_ret_pmu"]),
                        ("At QS Section", lambda v: v["_qs"]),
                        (f"Ministry referral (cumulative > {logic.MINISTRY_PCT}%)", lambda v: v["_ministry"] and v["_pending"])):
        rows = sorted([v for v in vos if pred(v)], key=lambda v: -(v["_age"] or 0))
        parts.append(f"<h2>{title} – {len(rows)}</h2>" + (html_table(QCOLS, rows) if rows else "<div class='sub'>None 🎉</div>"))
    ps = logic.project_summary(vos)
    parts.append("<h2>Project-wise summary</h2>" + html_table(
        [("project", "Project", "text"), ("count", "VOs", "int"), ("approved_n", "Approved", "int"),
         ("approved", "Approved (LKR)", "money"), ("pending", "Pending (LKR)", "money"), ("pct", "% approved", "pct")],
        sorted(ps, key=lambda r: -r["total"])))
    return document("Variation Order Management Report", "".join(parts))


def save_management_pdf(path, vos, dashboard_img=None, scope=""):
    write_pdf(path, management_report_html(vos, dashboard_img, scope), images={"dash.png": dashboard_img} if dashboard_img else None)


# ---------------------------------------------------------------------------
# VOC meeting agenda
# ---------------------------------------------------------------------------
def agenda_html(meeting_date: date, venue: str, vos: list[dict], members=None):
    by_proj = OrderedDict()
    for v in sorted(vos, key=lambda v: (v.get("project") or "", logic.to_date(v.get("received_date")) or date.min)):
        by_proj.setdefault(v.get("project") or "–", []).append(v)
    parts = [f"<div class='sub'>Meeting date: <b>{meeting_date:%A, %d %B %Y}</b>"
             + (f" · Venue: <b>{html.escape(venue)}</b>" if venue else "") + f" · {len(vos)} Variation Order(s)</div>"]
    n = 1
    cols = [("_n", "#", "int"), ("vo_ref", "VO", "text"), ("contract_no", "Contract No.", "text"),
            ("contractor", "Contractor", "text"), ("subject", "Subject", "text"), ("amt_lkr", "Amount (LKR)", "money"),
            ("received_date", "Received", "date")]
    for proj, items in by_proj.items():
        rows = []
        for v in items:
            r = dict(v)
            r["_n"] = n
            r["vo_ref"] = logic.vo_reference(v)
            n += 1
            rows.append(r)
        parts.append(f"<h2>{html.escape(proj)} ({len(rows)})</h2>" + html_table(cols, rows))
    total = sum(logic.to_num(v.get("amt_lkr")) or 0 for v in vos)
    parts.append(f"<p><b>Total submitted value: LKR {logic.fmt_money(total)}</b></p>")
    members = members or ["CQS (P&D)", "AGM (P&D – W/NC/SE)", "DGM (F / COS)", "Addl. GM (WSP)"]
    parts.append("<h2>VOC members</h2><table class='t sig' width='100%'><tr>" +
                 "".join(f"<td>……………………………<br>{html.escape(m)}</td>" for m in members) + "</tr></table>")
    return document("VOC Meeting Agenda", "".join(parts))


# ---------------------------------------------------------------------------
# Outlook e-mail draft (never sends – the user reviews and sends)
# ---------------------------------------------------------------------------
def summary_email_html(vos):
    k = logic.kpis(vos)
    over = sorted([v for v in vos if v["_overdue"]], key=lambda v: -(v["_age"] or 0))[:25]

    def rows(lst):
        return "".join(
            f"<tr><td>{html.escape(v.get('project') or '')}</td><td>{html.escape(logic.vo_reference(v))}</td>"
            f"<td>{html.escape((v.get('subject') or '')[:90])}</td><td align='right'>{v.get('_age') or ''}</td>"
            f"<td>{html.escape(v['_status'])}</td></tr>" for v in lst)
    th = ("<tr style='background:#0B1F3A;color:white'><th align='left'>Project</th><th align='left'>VO</th>"
          "<th align='left'>Subject</th><th>Days</th><th align='left'>Status</th></tr>")
    return f"""<div style="font-family:Segoe UI,Arial;font-size:10pt;color:#0F172A">
<h2 style="color:#0B1F3A;margin-bottom:2px">Variation Order status – {date.today():%d %B %Y}</h2>
<div style="color:#64748B">Prepared with {theme.APP_NAME} · {theme.ORG_SHORT} WSP Section</div>
<table cellpadding="8" style="margin-top:12px;border-collapse:collapse"><tr>
<td style="background:#E0F2FE"><b style="font-size:16pt">{k['total']}</b><br>Total VOs</td>
<td style="background:#DCFCE7"><b style="font-size:16pt">{k['approved']}</b><br>Approved by GM</td>
<td style="background:#DBEAFE"><b style="font-size:16pt">{k['pending']}</b><br>In progress</td>
<td style="background:#FFEDD5"><b style="font-size:16pt">{k['pmu']}</b><br>Files at PMU</td>
<td style="background:#FEE2E2"><b style="font-size:16pt">{k['overdue']}</b><br>Overdue &gt; {logic.OVERDUE_DAYS} days</td>
</tr></table>
<p>Submitted value LKR {logic.fmt_money(k['submitted'])} · approved LKR {logic.fmt_money(k['approved_amt'])} ·
average approval time {k['avg_cycle']:.0f} days.</p>
<h3 style="color:#B91C1C">Longest-pending VOs</h3>
<table cellpadding="5" style="border-collapse:collapse;font-size:9pt">{th}{rows(over)}</table>
</div>"""


def outlook_draft(subject, html_body, to=""):
    """Opens a new Outlook message (not sent). Returns (ok, message)."""
    tmp = os.path.join(tempfile.gettempdir(), f"aquavo_mail_{datetime.now():%H%M%S}.html")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html_body)
    ps = ("$ErrorActionPreference='Stop'; $o = New-Object -ComObject Outlook.Application; $m = $o.CreateItem(0);"
          f"$m.Subject = '{subject.replace(chr(39), chr(39) * 2)}'; $m.To = '{to.replace(chr(39), '')}';"
          f"$m.HTMLBody = [IO.File]::ReadAllText('{tmp}'); $m.Display()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, timeout=60, creationflags=0x08000000)
        if r.returncode == 0:
            return True, "Outlook draft opened"
        return False, (r.stderr or r.stdout or "Outlook is not available").strip()[:400]
    except Exception as e:  # noqa: BLE001
        return False, str(e)
