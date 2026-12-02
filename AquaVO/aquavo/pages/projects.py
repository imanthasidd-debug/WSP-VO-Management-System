from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import exporter, logic, reports, theme
from ..widgets import Card, DataTable, bar_chart, base_chart, chart_view, icon_button, scroll_page

COLUMNS = [("project", "Project", "text"), ("count", "No. of VOs", "int"),
           ("approved_n", "Approved", "int"), ("pending_n", "In Progress", "int"),
           ("approved", "Approved (LKR)", "money"), ("pending", "Pending (LKR)", "money"),
           ("total", "Total Submitted (LKR)", "money"), ("pct", "% Approved", "pct"),
           ("avg_cycle", "Avg. Approval Days", "days")]


class ProjectsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        outer, sa, body, lay = scroll_page()
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        self.scope = QLabel()
        self.scope.setObjectName("PageSubtitle")
        top.addWidget(self.scope)
        top.addStretch(1)
        for text, icon, fn in (("Print", "print", self._print), ("Export to Excel", "export", self.export)):
            b = icon_button(text, icon)
            b.clicked.connect(fn)
            top.addWidget(b)
        lay.addLayout(top)

        c0 = Card("Project-wise VO Summary", "Approved = VOs signed by GM. Double-click a project to open its VOs.")
        self.dt = DataTable(COLUMNS, table_id="projects", stretch_key="project",
                            widths={"count": 90, "approved_n": 85, "pending_n": 95, "approved": 150, "pending": 150,
                                    "total": 170, "pct": 95, "avg_cycle": 140})
        self.dt.setMinimumHeight(440)
        self.dt.activated.connect(lambda r: self.main.drill(f"Project: {r['project']}",
                                                            lambda v, p=r["project"]: v.get("project") == p))
        c0.lay.addWidget(self.dt)
        lay.addWidget(c0)

        g = QGridLayout()
        g.setSpacing(16)
        self.c_val = base_chart()
        c1 = Card("Value by Project (LKR Mn)", "Approved vs pending submitted value. Click a bar to see the VOs.")
        self.v1 = chart_view(self.c_val, 420)
        c1.lay.addWidget(self.v1)
        self.c_cycle = base_chart(legend=False)
        c2 = Card("Average Approval Time by Project (days)", "From receipt at WSP to GM signature.")
        self.v2 = chart_view(self.c_cycle, 420)
        c2.lay.addWidget(self.v2)
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        lay.addLayout(g)

    def refresh(self, vos):
        self.scope.setText(self.main.scope_text())
        ps = logic.project_summary(vos)
        self.dt.set_rows(ps)
        self.dt.table.sortByColumn(6, Qt.DescendingOrder)
        ps_sorted = sorted(ps, key=lambda r: r["total"])
        h = max(380, 30 * len(ps) + 90)
        self.v1.setMinimumHeight(h)
        self.v2.setMinimumHeight(h)
        names = [r["project"] for r in ps_sorted]

        def val_click(i, series):
            p = names[i]
            a = series == "Approved"
            self.main.drill(f"{p} · {series}", lambda v, p=p, a=a: v.get("project") == p and ((v["_status"] == logic.APPROVED) == a))
        bar_chart(self.c_val, names,
                  [("Approved", [r["approved"] / 1e6 for r in ps_sorted], theme.SUCCESS),
                   ("Pending", [r["pending"] / 1e6 for r in ps_sorted], theme.AMBER)],
                  stacked=True, horizontal=True, on_click=val_click, value_fmt=lambda v: f"LKR {v:,.1f} Mn",
                  label_fmt=lambda v: f"{v:,.1f}", total_fmt=lambda v: f"{v:,.1f} Mn", legend_totals=True,
                  headroom=1.25)
        cyc = sorted([r for r in ps if r["avg_cycle"]], key=lambda r: r["avg_cycle"])
        cnames = [r["project"] for r in cyc]
        bar_chart(self.c_cycle, cnames, [("Avg days", [round(r["avg_cycle"]) for r in cyc], theme.PRIMARY)],
                  horizontal=True, label_fmt=lambda v: f"{v:,.0f} d", headroom=1.2,
                  on_click=lambda i, s: self.main.drill(f"{cnames[i]} · approved", lambda v, p=cnames[i]: v.get("project") == p
                                                        and v["_status"] == logic.APPROVED),
                  value_fmt=lambda v: f"{v:.0f} days")

    def _print(self):
        reports.print_preview(self, "Project-wise VO Summary", COLUMNS, self.dt.visible_rows())

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", f"Project Wise VO Summary {date.today():%Y-%m-%d}.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            exporter.export_simple(path, "PROJECT-WISE VARIATION ORDER SUMMARY (LKR)", COLUMNS, self.dt.visible_rows(),
                                   color="2980B9", sheet="Project Summary")
            self.main.toast("Project summary exported", open_path=path)
