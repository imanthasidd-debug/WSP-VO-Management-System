from __future__ import annotations

import json
from datetime import date

from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .. import exporter, reports, theme
from ..widgets import Card, DataTable, glyph_icon, icon_button
from . import fill_years, year_combo

COLUMNS = [("_linked", "Linked", "text"), ("entry_date", "Date", "text"), ("seq", "No.", "text"),
           ("project", "Project", "text"), ("contract_no", "Contract No.", "text"), ("vo_no", "VO No.", "text"),
           ("description", "Description", "text"), ("amount", "Amount", "text"), ("copies", "Copies", "text"),
           ("voc_dates", "VOC Meeting", "text"), ("comments", "Comments", "text"),
           ("comments_received", "Comments Received", "text"), ("officers_txt", "Officer Dates", "text"),
           ("sent_pmu", "Sent to PMU", "text")]


class ArchivePage(QWidget):
    """Read-only view of the yearly 'VO REGISTER' inward logs, linked to tracker VOs."""

    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 20)
        lay.setSpacing(10)
        bar = Card()
        r = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.setPlaceholderText("Search the inward VO register…")
        self.search.addAction(glyph_icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        r.addWidget(self.search, 1)
        self.year = year_combo()
        r.addWidget(self.year)
        self.link = QComboBox()
        self.link.addItems(["All entries", "Linked to a VO", "Not linked"])
        r.addWidget(self.link)
        for text, icon, fn in (("Print", "print", self._print), ("Export", "export", self.export)):
            b = icon_button(text, icon)
            b.clicked.connect(fn)
            r.addWidget(b)
        bar.lay.addLayout(r)
        self.info = QLabel()
        self.info.setObjectName("CardHint")
        bar.lay.addWidget(self.info)
        lay.addWidget(bar)
        self.dt = DataTable(COLUMNS, table_id="archive", totals=False,
                            widths={"_linked": 64, "entry_date": 90, "seq": 44, "project": 110, "contract_no": 210,
                                    "vo_no": 80, "description": 340, "amount": 120, "copies": 150, "officers_txt": 220},
                            empty_title="No register entries", empty_text="Import your workbook to fill the archive.")
        self.dt.activated.connect(self._open)
        lay.addWidget(self.dt, 1)
        self.search.textChanged.connect(self._apply)
        self.year.currentIndexChanged.connect(self._apply)
        self.link.currentIndexChanged.connect(self._apply)

    def refresh(self, _vos=None):
        rows = self.main.reg_rows
        for r in rows:
            try:
                off = json.loads(r.get("officers") or "{}")
            except Exception:
                off = {}
            r["officers_txt"] = "; ".join(f"{k}: {v}" for k, v in off.items())
            r["_year"] = r["year"]
            r["_linked"] = "✔ VO" if r.get("_vo_id") else ""
            r["_search"] = " ".join(str(v) for k, v in r.items() if v and not k.startswith("_")).lower()
        self.dt.set_rows(rows)
        fill_years(self.year, {r["year"] for r in rows})
        self._apply()

    def _apply(self):
        p = self.dt.proxy
        p.set_filter("_year", self.year.currentData(), refresh=False)
        i = self.link.currentIndex()
        p.predicate = None if i == 0 else (lambda r: bool(r.get("_vo_id"))) if i == 1 else (lambda r: not r.get("_vo_id"))
        p.set_text(self.search.text())
        n = p.rowCount()
        linked = sum(1 for r in self.main.reg_rows if r.get("_vo_id"))
        self.info.setText(f"{n} of {self.dt.model.rowCount()} register entries shown · {linked} linked to tracker VOs "
                          "(same contract + VO no.). Double-click a linked entry to open its VO.")

    def _open(self, r):
        if r.get("_vo_id"):
            self.main.edit_vo(r["_vo_id"])
        else:
            self.main.toast("This register entry is not linked to a tracker VO", kind="info")

    def _print(self):
        reports.print_preview(self, "VO Register (Archive)", [c for c in self.dt.visible_columns()], self.dt.visible_rows())

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", f"VO Register Archive {date.today():%Y-%m-%d}.xlsx", "Excel (*.xlsx)")
        if path:
            exporter.export_simple(path, "VO REGISTER (ARCHIVE)", COLUMNS, self.dt.visible_rows(), sheet="VO Register")
            self.main.toast("Archive exported", open_path=path)
