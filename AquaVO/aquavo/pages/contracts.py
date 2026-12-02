"""Contracts master list: original value → automatic cumulative % increase and Ministry flag."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import exporter, logic, reports, theme
from ..dialogs import ContractDialog
from ..widgets import Card, DataTable, bar_chart, base_chart, chart_view, icon_button, scroll_page

COLS = [("contract_no", "Contract No.", "text"), ("project", "Project", "text"), ("contractor", "Contractor", "text"),
        ("original_value", "Original Value", "money"), ("vo_count", "VOs", "int"), ("approved_value", "Approved VOs (LKR)", "money"),
        ("pending_value", "Pending VOs (LKR)", "money"), ("cum_pct", "Cum. % (approved)", "pct"),
        ("projected_pct", "If pending approved", "pct"), ("_status_txt", "Limit check", "text")]


class ContractsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        outer, sa, body, lay = scroll_page()
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)
        bar = Card()
        r = QHBoxLayout()
        self.info = QLabel()
        self.info.setTextFormat(Qt.RichText)
        self.info.setWordWrap(True)
        r.addWidget(self.info, 1)
        self.b_sync = icon_button("Add missing contracts", "sync", tooltip="Create a record for every contract number used by VOs")
        self.b_add = icon_button("New contract", "add", primary=True)
        b_print = icon_button("Print", "print")
        b_exp = icon_button("Export", "export")
        for b in (self.b_sync, b_print, b_exp, self.b_add):
            r.addWidget(b)
        bar.lay.addLayout(r)
        lay.addWidget(bar)
        c = Card("Contracts", "Enter each contract's original value once – WSP VO Management System then calculates the cumulative % increase "
                 "for every VO automatically (an entered % on a VO still takes priority). Double-click to edit.")
        self.dt = DataTable(COLS, table_id="contracts", widths={"contract_no": 260, "project": 110, "contractor": 200,
                                                                "_status_txt": 140},
                            empty_title="No contracts yet", empty_text="Click 'Add missing contracts' to create them from your VOs.")
        self.dt.setMinimumHeight(420)
        self.dt.activated.connect(self._edit)
        c.lay.addWidget(self.dt)
        lay.addWidget(c)
        cc = Card("Cumulative increase by contract", f"Red part = above the Ministry referral limit.")
        self.chart = base_chart()
        self.view = chart_view(self.chart, 360)
        cc.lay.addWidget(self.view)
        lay.addWidget(cc)
        self.b_add.clicked.connect(lambda: self._edit(None))
        self.b_sync.clicked.connect(self._sync)
        b_print.clicked.connect(lambda: reports.print_preview(self, "Contracts", self.dt.visible_columns(), self.dt.visible_rows()))
        b_exp.clicked.connect(self._export)

    def refresh(self, vos):
        rows = logic.contract_summary(vos, self.main.contracts)
        if self.main.global_project():
            rows = [r for r in rows if r.get("project") == self.main.global_project()]
        self.rows = rows
        self.dt.set_rows(rows)
        for b in (self.b_add, self.b_sync):
            b.setEnabled(self.main.can_edit())
        with_val = [r for r in rows if r.get("original_value")]
        over = [r for r in with_val if r["_ministry"]]
        self.info.setText(f"<b>{len(rows)}</b> contracts · <b>{len(with_val)}</b> with an original value · "
                          f"<b style='color:{theme.DANGER}'>{len(over)}</b> above the {logic.MINISTRY_PCT}% limit"
                          + ("" if with_val else f"<br><span style='color:{theme.WARNING}'>Add original values to "
                             "switch on automatic cumulative % and Ministry checks.</span>"))
        top = sorted(with_val, key=lambda r: r["cum_pct"] or 0)[-20:]
        lim = logic.MINISTRY_PCT
        names = [f"{r.get('project') or ''} · {str(r['contract_no'])[-22:]}" for r in top]
        self.view.setMinimumHeight(max(300, 30 * len(top) + 90))
        bar_chart(self.chart, names or ["–"],
                  [("Within limit", [round(min(r["cum_pct"] or 0, lim), 2) for r in top] or [0], theme.ACCENT),
                   ("Above limit", [round(max((r["cum_pct"] or 0) - lim, 0), 2) for r in top] or [0], theme.DANGER)],
                  stacked=True, horizontal=True, value_title="% of original value", labels="total",
                  total_fmt=lambda v: f"{v:.2f}%", headroom=1.2,
                  on_click=lambda i, s: self._edit(top[i]) if top else None, value_fmt=lambda v: f"{v:.2f}%")

    def _edit(self, row):
        c = None
        if row and row.get("id"):
            c = next((x for x in self.main.contracts if x["id"] == row["id"]), None)
        elif row:
            c = {k: row.get(k) for k in ("contract_no", "project", "location", "contractor")}
        d = ContractDialog(self.main, c, summary=row if row else None)
        if d.exec():
            self.main.reload()
            self.main.toast("Contract saved")

    def _sync(self):
        n = self.main.db.sync_contracts_from_vos()
        self.main.reload()
        self.main.toast(f"{n} contract(s) added")

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export contracts", f"Contracts {date.today():%Y-%m-%d}.xlsx", "Excel (*.xlsx)")
        if path:
            exporter.export_simple(path, "CONTRACTS – CUMULATIVE VARIATION", COLS, self.dt.visible_rows(), sheet="Contracts")
            self.main.toast("Contracts exported", open_path=path)
