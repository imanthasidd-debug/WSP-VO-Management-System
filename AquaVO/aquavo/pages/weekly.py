from __future__ import annotations

from datetime import date, timedelta
from itertools import accumulate

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QLabel, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import logic, reports, theme
from ..widgets import Card, KpiCard, bar_chart, base_chart, chart_view, icon_button, line_chart, scroll_page


class WeeklyPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.vos = []
        outer, sa, body, lay = scroll_page()
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        self.year_lbl = QLabel()
        self.year_lbl.setObjectName("PageSubtitle")
        top.addWidget(self.year_lbl)
        top.addStretch(1)
        pb = icon_button("Print table", "print")
        pb.clicked.connect(self._print)
        top.addWidget(pb)
        lay.addLayout(top)

        kg = QGridLayout()
        kg.setSpacing(14)
        self.k_rec = KpiCard("Files received", "import", theme.PRIMARY)
        self.k_voc = KpiCard("Taken to VOC meetings", "people", theme.WARNING)
        self.k_app = KpiCard("Approved by GM", "check", theme.SUCCESS)
        self.k_wk = KpiCard("This week", "calendar", theme.PURPLE)
        for i, k in enumerate((self.k_rec, self.k_voc, self.k_app, self.k_wk)):
            kg.addWidget(k, 0, i)
        self.k_rec.clicked.connect(lambda: self._drill_year("received_date", "Received"))
        self.k_voc.clicked.connect(lambda: self._drill_year("voc_date", "Taken to VOC"))
        self.k_app.clicked.connect(lambda: self._drill_year("sig_gm", "Approved by GM"))
        self.k_wk.clicked.connect(lambda: self._drill_week(date.today().isocalendar()[1] - 1, "Received"))
        lay.addLayout(kg)

        self.c_week = base_chart()
        c1 = Card("Weekly Activity", "Files received by WSP section vs VOs taken to VOC meetings, per ISO week. Click a bar.")
        c1.lay.addWidget(chart_view(self.c_week, 320))
        lay.addWidget(c1)
        self.c_cum = base_chart()
        c2 = Card("Cumulative Progress", "Running totals through the year – the gap between the lines is the backlog.")
        c2.lay.addWidget(chart_view(self.c_cum, 300))
        lay.addWidget(c2)

        c3 = Card("Weekly Monitoring Table", "Darker cells = busier weeks. The current week is outlined in bold.")
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setMinimumHeight(170)
        self.table.cellDoubleClicked.connect(self._cell)
        c3.lay.addWidget(self.table)
        lay.addWidget(c3)

    def year(self):
        y = self.main.global_year()
        if y:
            return y
        years = [v["_year"] for v in self.vos if v["_year"]]
        return max(years) if years else date.today().year

    def refresh(self, vos):
        self.vos = vos
        self.update_view()

    def _drill_year(self, key, label):
        y = self.year()
        self.main.drill(f"{label} in {y}", lambda v, k=key: (lambda d: bool(d and d.year == y))(logic.to_date(v.get(k))))

    def _drill_week(self, i, series):
        key = {"Files received": "received_date", "Received": "received_date", "Taken to VOC": "voc_date",
               "VOs Approved by GM": "sig_gm"}.get(series, "received_date")
        y, wk = self.year(), i + 1
        self.main.drill(f"{series} · week {wk} of {y}",
                        lambda v, k=key: (lambda d: bool(d and d.isocalendar()[0] == y and d.isocalendar()[1] == wk))(
                            logic.to_date(v.get(k))))

    def update_view(self):
        y = self.year()
        self.year_lbl.setText(f"Monitoring year {y}" + ("" if self.main.global_year() else
                                                         "  ·  choose a year in the top filter to change it"))
        rec, voc, appr = logic.weekly_summary(self.vos, y)
        self.data = (rec, voc, appr)
        weeks = [str(i) for i in range(1, 53)]
        sparse = [str(i) if (i - 1) % 4 == 0 else "​" * i for i in range(1, 53)]
        bar_chart(self.c_week, sparse, [("Files received", rec, theme.PRIMARY), ("Taken to VOC", voc, theme.AMBER)],
                  value_title="No. of VOs (week number below)", on_click=self._drill_week, legend_totals=True,
                  tip_categories=[f"Week {i} of {y}" for i in range(1, 53)])
        line_chart(self.c_cum, weeks, [("Received (cumulative)", list(accumulate(rec)), theme.PRIMARY),
                                       ("Taken to VOC (cumulative)", list(accumulate(voc)), theme.AMBER),
                                       ("Approved by GM (cumulative)", list(accumulate(appr)), theme.SUCCESS)],
                   value_title="Cumulative VOs")
        cur_wk = date.today().isocalendar()[1] if y == date.today().year else None
        self.k_rec.set(sum(rec), f"in {y}")
        self.k_voc.set(sum(voc), f"in {y}")
        self.k_app.set(sum(appr), f"in {y}")
        if cur_wk and cur_wk <= 52:
            self.k_wk.set(f"Wk {cur_wk}", f"{rec[cur_wk - 1]} received · {voc[cur_wk - 1]} to VOC")
        else:
            self.k_wk.set("–", "")
        t = self.table
        rows = [("Files Received by WSP Section", rec), ("VOs Taken to VOC Meetings", voc), ("VOs Approved by GM", appr)]
        t.setColumnCount(54)
        t.setRowCount(len(rows))
        t.setHorizontalHeaderLabels(["Metric"] + [f"Wk {i}" for i in range(1, 53)] + [f"Total {y}"])
        t.verticalHeader().setVisible(False)
        bold = QFont()
        bold.setBold(True)
        base = QColor(theme.PRIMARY if theme.MODE == "light" else theme.ACCENT)
        for r, (lbl, arr) in enumerate(rows):
            it = QTableWidgetItem(lbl)
            it.setFont(bold)
            t.setItem(r, 0, it)
            mx = max(arr) or 1
            for c, n in enumerate(arr, start=1):
                it = QTableWidgetItem(str(n) if n else "·")
                it.setTextAlignment(Qt.AlignCenter)
                if n:
                    col = QColor(base)
                    col.setAlpha(int(40 + 180 * n / mx))
                    it.setBackground(col)
                    if n / mx > 0.55:
                        it.setForeground(QColor("white"))
                if cur_wk == c:
                    it.setFont(bold)
                t.setItem(r, c, it)
            tot = QTableWidgetItem(str(sum(arr)))
            tot.setFont(bold)
            tot.setTextAlignment(Qt.AlignCenter)
            tot.setBackground(QColor(theme.SUCCESS).lighter(170) if theme.MODE == "light" else QColor("#14532D"))
            t.setItem(r, 53, tot)
        t.setColumnWidth(0, 230)
        for c in range(1, 53):
            t.setColumnWidth(c, 46)
        t.setColumnWidth(53, 90)
        if cur_wk:
            t.scrollToItem(t.item(0, min(cur_wk + 4, 52)))

    def _cell(self, r, c):
        if 1 <= c <= 52:
            self._drill_week(c - 1, ["Files received", "Taken to VOC", "VOs Approved by GM"][r])

    def _print(self):
        rec, voc, appr = self.data
        y = self.year()
        cols = [("m", "Metric", "text")] + [(f"w{i}", f"{i}", "int") for i in range(1, 53)] + [("t", "Total", "int")]
        rows = []
        for lbl, arr in (("Received", rec), ("To VOC", voc), ("Approved", appr)):
            d = {"m": lbl, "t": sum(arr)}
            d.update({f"w{i + 1}": n for i, n in enumerate(arr)})
            rows.append(d)
        reports.print_preview(self, f"Weekly VO Monitoring {y}", cols, rows)
