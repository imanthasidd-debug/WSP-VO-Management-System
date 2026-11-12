from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from .. import exporter, logic, reports, theme
from ..widgets import Card, DataTable, glyph_icon, icon_button

BASE = [("_flags", "", "flags"), ("project", "Project", "text"), ("location", "Location", "text"),
        ("contract_no", "Contract No.", "text"), ("contractor", "Contractor M/s", "text"),
        ("vo_no", "VO No.", "text"), ("_type", "VO Type", "text"), ("vo_type_no", "Type No.", "text"),
        ("subject", "Subject of the Variation Order", "text")]


def queues():
    return [
        ("qs", "At QS Section", theme.TEAL, "people",
         "Approved VO sent to CQS for signature, but not yet forwarded to AGM or higher.",
         lambda v: v["_qs"], [("sig_cqs", "Sent to CQS", "date"), ("_age", "Days", "days")]),
        ("pmu", "At PMU for Correction", theme.ORANGE, "forward",
         "Returned to PMU after the VOC meeting and corrected file not yet received back.",
         lambda v: v["_pmu"], [("pmu_return", "Sent Date to PMU", "date"), ("_age", "Days", "days")]),
        ("ret", "Returned while Signing", theme.DANGER, "warning",
         "Files returned to PMU during the signing process and not yet re-submitted.",
         lambda v: v["_ret_pmu"], [("sign_return", "Returned Date", "date"), ("_age", "Days", "days")]),
        ("voc", "Awaiting VOC Meeting", theme.PURPLE, "calendar",
         "VOs that have not yet been taken to a VOC meeting – plan them on the Meeting Planner page.",
         lambda v: v["_await_voc"], [("planned_voc", "Planned VOC", "date"), ("received_date", "Received", "date"),
                                     ("amt_lkr", "Amount (LKR)", "money"), ("_age", "Days", "days")]),
        ("overdue", f"Overdue (> {logic.OVERDUE_DAYS} days)", theme.DANGER, "clock",
         "VOs pending GM approval for longer than the overdue limit (set in Data & Settings).",
         lambda v: v["_overdue"], [("_status", "File Status", "status"), ("_age", "Days Pending", "days")]),
        ("ministry", f"Ministry Referral (> {logic.MINISTRY_PCT}%)", theme.INDIGO, "flag",
         "Cumulative increase exceeds the limit – the file must be sent to the Ministry.",
         lambda v: v["_ministry"], [("_pct", "Cum. %", "pct"), ("ministry_date", "Sent to Ministry", "date"),
                                    ("_status", "File Status", "status")]),
        ("issues", "Date Warnings", theme.WARNING, "warning",
         "VOs whose workflow dates are out of order (e.g. signed before the VOC meeting) – usually typing mistakes.",
         lambda v: bool(v["_issues"]), [("_issue_txt", "Warning", "text"), ("_status", "File Status", "status")]),
    ]


class QueuesPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 20)
        lay.setSpacing(12)
        self.tabs = QTabWidget()
        self.tables = {}
        self.defs = queues()
        for key, title, color, icon, desc, pred, extra in self.defs:
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(0, 10, 0, 0)
            info = Card()
            il = QHBoxLayout()
            cnt = QLabel()
            cnt.setStyleSheet(f"font-size: 22pt; font-weight: 700; color: {color};")
            il.addWidget(cnt)
            il.addSpacing(12)
            col = QVBoxLayout()
            tl = QLabel(title)
            tl.setObjectName("CardTitle")
            lbl = QLabel(desc)
            lbl.setWordWrap(True)
            lbl.setObjectName("CardHint")
            col.addWidget(tl)
            col.addWidget(lbl)
            il.addLayout(col, 1)
            for text, ic, fn in (("Print", "print", self.print_q), ("Export", "export", self.export)):
                b = icon_button(text, ic)
                b.clicked.connect(lambda _=False, k=key, fn=fn: fn(k))
                il.addWidget(b)
            info.lay.addLayout(il)
            wl.addWidget(info)
            dt = DataTable(BASE + extra, table_id=f"queue_{key}", hidden={"location", "contractor"},
                           widths={"project": 100, "contract_no": 210, "vo_no": 60, "_type": 80, "vo_type_no": 66,
                                   "subject": 360, "_issue_txt": 420},
                           empty_title="Nothing waiting here 🎉", empty_text="No VOs are in this queue right now.",
                           totals=key in ("voc", "overdue"))
            dt.activated.connect(lambda r, d=dt: self.main.edit_vo(r["id"], nav_ids=[x["id"] for x in d.visible_rows()]))
            dt.proxy.predicate = pred
            wl.addWidget(dt, 1)
            self.tables[key] = (dt, cnt, title, color, tl)
            self.tabs.addTab(w, glyph_icon(icon, color), title)
        lay.addWidget(self.tabs, 1)

    def refresh(self, vos):
        self.defs = queues()
        for v in vos:
            v["_issue_txt"] = "; ".join(v["_issues"])
            v.setdefault("_att", self.main.att_counts.get(v.get("id"), 0))
            v.setdefault("_flags", 0)
        for i, (key, title, color, icon, desc, pred, extra) in enumerate(self.defs):
            dt, cnt, _, _, tl = self.tables[key]
            dt.proxy.predicate = pred
            dt.set_rows(vos)
            n = dt.proxy.rowCount()
            cnt.setText(str(n))
            tl.setText(title)
            self.tabs.setTabText(i, f"{title}  ({n})")
            dt.table.sortByColumn(len(BASE) + len(extra) - 1, Qt.DescendingOrder)

    def show_queue(self, key):
        keys = [q[0] for q in self.defs]
        if key in keys:
            self.tabs.setCurrentIndex(keys.index(key))

    def print_q(self, key):
        dt, cnt, title, color, tl = self.tables[key]
        reports.print_preview(self, f"VOs – {tl.text()}", [c for c in dt.visible_columns() if c[2] != "flags"],
                              dt.visible_rows())

    def export(self, key):
        dt, cnt, title, color, tl = self.tables[key]
        rows = dt.visible_rows()
        name = tl.text().split("(")[0].strip()
        path, _ = QFileDialog.getSaveFileName(self, "Export", f"{name} {date.today():%Y-%m-%d}.xlsx", "Excel (*.xlsx)")
        if path:
            cols = [c for c in dt.visible_columns() if c[2] != "flags"]
            exporter.export_simple(path, f"VARIATION ORDERS – {tl.text().upper()}", cols, rows,
                                   color=color.lstrip("#"), sheet=name[:31])
            self.main.toast(f"Exported {len(rows)} VOs", open_path=path)
