from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QProgressBar, QWidget, QVBoxLayout)

from .. import logic, theme
from ..widgets import (CalendarHeatmap, Card, DonutPanel, KpiCard, bar_chart, base_chart, chart_view,
                       glyph_icon, icon_button, line_chart, scroll_page)

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class DashboardPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.vos = []
        outer, self.sa, self.body, lay = scroll_page()
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)

        # welcome / empty state
        self.empty = Card()
        el = QHBoxLayout()
        from ..widgets import app_logo_pixmap
        lg = QLabel()
        lg.setPixmap(app_logo_pixmap(84))
        el.addWidget(lg)
        txt = QLabel(f"<div style='font-size:15pt;font-weight:700;color:{theme.TITLE}'>Welcome to {theme.APP_NAME}</div>"
                     f"<div style='color:{theme.MUTED}'>No Variation Orders yet. Import your Excel workbook or add the "
                     f"first VO to see live charts here.</div>")
        txt.setTextFormat(Qt.RichText)
        el.addWidget(txt, 1)
        b1 = icon_button("Import Excel…", "import", primary=True)
        b1.clicked.connect(lambda: self.main.import_excel())
        b2 = icon_button("Add VO", "add")
        b2.clicked.connect(lambda: self.main.new_vo())
        el.addWidget(b1)
        el.addWidget(b2)
        self.empty.lay.addLayout(el)
        lay.addWidget(self.empty)

        top = QHBoxLayout()
        self.asof = QLabel()
        self.asof.setObjectName("PageSubtitle")
        top.addWidget(self.asof)
        top.addStretch(1)
        hint = QLabel("Tip: click any card, bar, slice or day to open those VOs")
        hint.setObjectName("CardHint")
        top.addWidget(hint)
        snap = icon_button("Save as image", "save", tooltip="Save this dashboard as a PNG image")
        snap.clicked.connect(self._snapshot)
        top.addWidget(snap)
        lay.addLayout(top)

        kg = QGridLayout()
        kg.setSpacing(14)
        defs = [
            ("total", "Total VOs", "register", theme.KPI_NAVY),
            ("approved", "Approved by GM", "check", theme.SUCCESS),
            ("pending", "In Progress", "clock", theme.INFO),
            ("pmu", "Files at PMU", "forward", theme.ORANGE),
            ("qs", "At QS Section", "people", theme.TEAL),
            ("await_voc", "Awaiting VOC Meeting", "calendar", theme.PURPLE),
            ("submitted", "Value Submitted (LKR)", "money", theme.INDIGO),
            ("overdue", "Overdue", "warning", theme.DANGER),
        ]
        self.kpi = {}
        for i, (key, title, icon, color) in enumerate(defs):
            c = KpiCard(title, icon, color)
            c.clicked.connect(lambda k=key: self._kpi_click(k))
            self.kpi[key] = c
            kg.addWidget(c, i // 4, i % 4)
        lay.addLayout(kg)

        band = Card()
        bl = QHBoxLayout()
        pl = QLabel("Overall approval progress  ")
        pl.setStyleSheet(f"font-weight: 600; color: {theme.TITLE};")
        self.prog = QProgressBar()
        self.prog.setTextVisible(False)
        self.prog.setFixedHeight(12)
        self.prog_val = QLabel()
        self.prog_val.setStyleSheet(f"font-weight: 700; color: {theme.SUCCESS}; font-size: 12pt;")
        bl.addWidget(pl)
        bl.addWidget(self.prog, 1)
        bl.addWidget(self.prog_val)
        band.lay.addLayout(bl)
        self.band_sub = QLabel()
        self.band_sub.setObjectName("CardHint")
        band.lay.addWidget(self.band_sub)
        lay.addWidget(band)

        g = QGridLayout()
        g.setSpacing(16)
        self.p_status = DonutPanel(300, "total VOs")
        self.p_status.sliceClicked.connect(lambda s: self.main.drill(f"Status: {s}", lambda v, s=s: v["_status"] == s))
        c1 = Card("VOs by File Status", "Where every Variation Order currently sits in the workflow.")
        c1.lay.addWidget(self.p_status)
        self.c_age = base_chart()
        c2 = Card("Pending Approval Duration", "Days since receipt for VOs not yet approved by GM (red = overdue).")
        c2.lay.addWidget(chart_view(self.c_age, 300))
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)

        self.c_month = base_chart()
        c3 = Card("Monthly Activity", "VOs received, taken to VOC meetings and approved by GM each month.")
        c3.lay.addWidget(chart_view(self.c_month, 300))
        g.addWidget(c3, 1, 0, 1, 2)

        self.c_backlog = base_chart()
        c7 = Card("Backlog Trend", "Open (not yet GM-approved) VOs at the end of each week – going down is good.")
        c7.lay.addWidget(chart_view(self.c_backlog, 280))
        self.c_value = base_chart(legend=False)
        c8 = Card("Value Awaiting Approval by Stage",
                  "LKR million of submitted value not yet approved by GM, by current file status – click a bar.")
        self.value_total = QLabel()
        self.value_total.setTextFormat(Qt.RichText)
        c8.head.addWidget(self.value_total)
        c8.lay.addWidget(chart_view(self.c_value, 280))
        g.addWidget(c7, 2, 0)
        g.addWidget(c8, 2, 1)

        self.c_stage = base_chart(legend=False)
        c4 = Card("Average Days per Workflow Stage", "Find the bottleneck – click a bar to see the slowest VOs.")
        c4.lay.addWidget(chart_view(self.c_stage, 280))
        self.p_type = DonutPanel(280, "VOs")
        self.p_type.sliceClicked.connect(lambda t: self.main.drill(f"Type: {t}", lambda v, t=t: (v["_type"] or "Other") == t))
        c5 = Card("VOs by Type", "SSR, EWO, EOT, Omission, PS and others.")
        c5.lay.addWidget(self.p_type)
        g.addWidget(c4, 3, 0)
        g.addWidget(c5, 3, 1)

        self.heat = CalendarHeatmap()
        self.heat.dayClicked.connect(lambda d: self.main.drill(
            f"VOC meeting on {d:%d %b %Y}", lambda v, d=d: logic.to_date(v.get("voc_date")) == d))
        self.heat_card = Card("VOC Meeting Calendar", "Each square is a day; darker = more VOs taken to the VOC meeting.")
        self.heat_card.lay.addWidget(self.heat)
        g.addWidget(self.heat_card, 4, 0, 1, 2)

        self.c_proj = base_chart()
        c6 = Card("Project Progress", "Approved vs in-progress VOs for each project – click a bar to open them.")
        self.proj_view = chart_view(self.c_proj, 380)
        c6.lay.addWidget(self.proj_view)
        g.addWidget(c6, 5, 0, 1, 2)

        act = Card("Recent Activity", "Latest changes made in WSP VO Management System (double-click to open the VO).")
        self.activity = QListWidget()
        self.activity.setStyleSheet("QListWidget { border: none; background: transparent; }"
                                    "QListWidget::item { padding: 6px; }")
        self.activity.setMinimumHeight(200)
        self.activity.itemDoubleClicked.connect(self._open_activity)
        act.lay.addWidget(self.activity)
        g.addWidget(act, 6, 0, 1, 2)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        self.grid_host = QWidget()
        self.grid_host.setObjectName("Transparent")
        self.grid_host.setLayout(g)
        lay.addWidget(self.grid_host)

    # ------------------------------------------------------------------
    def refresh(self, vos):
        self.vos = vos
        has = bool(self.main.vos_all)
        self.empty.setVisible(not has)
        self.update_view()

    def _kpi_click(self, k):
        m = self.main
        if k == "total":
            m.drill("All VOs in scope", None)
        elif k == "approved":
            m.drill("Approved by GM", lambda v: v["_status"] == logic.APPROVED)
        elif k == "pending":
            m.drill("In progress (not approved)", lambda v: v["_pending"])
        elif k == "submitted":
            m.go("projects")
        else:
            m.go("queues")
            m.pages["queues"].show_queue({"pmu": "pmu", "qs": "qs", "await_voc": "voc", "overdue": "overdue"}[k])

    def update_view(self):
        vos = self.vos
        k = logic.kpis(vos)
        total = k["total"] or 1
        self.asof.setText(f"As of {date.today():%d %B %Y} · {self.main.scope_text()}")
        self.kpi["total"].set(f"{k['total']:,}", f"{len({v.get('project') for v in vos})} projects")
        self.kpi["approved"].set(f"{k['approved']:,}", f"{k['approved'] / total * 100:.0f}% of all VOs")
        self.kpi["pending"].set(f"{k['pending']:,}", f"avg. {k['avg_age']:.0f} days pending")
        self.kpi["pmu"].set(f"{k['pmu']:,}", "returned for correction")
        self.kpi["qs"].set(f"{k['qs']:,}", "awaiting signatures")
        self.kpi["await_voc"].set(f"{k['await_voc']:,}", "for the next meeting")
        self.kpi["submitted"].set(logic.fmt_mn(k["submitted"]), f"approved {logic.fmt_mn(k['approved_amt'])}")
        self.kpi["overdue"].set(f"{k['overdue']:,}", f"{k['ministry']} need Ministry referral",
                                title=f"Overdue > {logic.OVERDUE_DAYS} days")
        pct = k["approved"] / total * 100 if k["total"] else 0
        self.prog.setValue(int(round(pct)))
        self.prog_val.setText(f"  {pct:.1f}%")
        self.band_sub.setText(f"{k['approved']} of {k['total']} VOs approved by GM · average approval cycle "
                              f"{k['avg_cycle']:.0f} days · {k['pending']} still in progress")

        self.p_status.set_data(logic.status_counts(vos), logic.STATUS_COLORS)

        hist = logic.age_histogram(vos)
        bins = logic.AGE_BINS
        over = [lo > logic.OVERDUE_DAYS for _, lo, hi in bins]
        ok = [v if not o else 0 for v, o in zip(hist.values(), over)]
        bad = [v if o else 0 for v, o in zip(hist.values(), over)]

        def age_click(i, _label):
            _, lo, hi = bins[i]
            self.main.drill(f"Pending {bins[i][0]} days", lambda v, lo=lo, hi=hi: v["_age"] is not None and lo <= v["_age"] <= hi)
        bar_chart(self.c_age, list(hist.keys()), [("Within limit", ok, theme.ACCENT), ("Overdue", bad, theme.DANGER)],
                  stacked=True, value_title="No. of VOs", on_click=age_click, legend_totals=True)

        y = self.main.global_year()
        rec, voc, appr = logic.monthly_summary(vos, y)
        keys = {"Received": "received_date", "Taken to VOC": "voc_date", "Approved by GM": "sig_gm"}

        def month_click(i, series):
            key = keys[series]
            self.main.drill(f"{series} in {MONTHS[i]}" + (f" {y}" if y else ""),
                            lambda v, key=key, m=i + 1: (lambda d: d is not None and d.month == m and (not y or d.year == y))(
                                logic.to_date(v.get(key))))
        bar_chart(self.c_month, MONTHS, [("Received", rec, theme.PRIMARY), ("Taken to VOC", voc, theme.AMBER),
                                         ("Approved by GM", appr, theme.SUCCESS)], value_title="No. of VOs",
                  on_click=month_click, legend_totals=True)

        labels, open_n, _ = logic.backlog_trend(vos, y)
        cats = [f"{d:%d %b}" if y else f"{d:%b %y}" for d in labels]
        line_chart(self.c_backlog, cats, [("Open VOs", open_n, theme.INFO)], value_title="Open VOs",
                   end_fmt=lambda v: f"{v:,.0f} open")

        pv = [(s, a, n) for s, (a, n) in logic.pending_value_by_status(vos).items() if n][::-1]
        stages = [s for s, _, _ in pv] or ["–"]
        mn = [a / 1e6 for _, a, _ in pv]
        self.value_total.setText(
            f"<span style='color:{theme.MUTED}'>Total&nbsp;</span><b style='color:{theme.TITLE}'>"
            f"LKR {sum(a for _, a, _ in pv) / 1e6:,.1f} Mn</b><span style='color:{theme.MUTED}'>"
            f" · {sum(n for _, _, n in pv)} VOs</span>")
        # one series per stage, so every bar can carry its status colour
        sets = [(s, [mn[i] if j == i else 0 for j in range(len(pv))], logic.STATUS_COLORS.get(s, theme.PURPLE))
                for i, (s, _, _) in enumerate(pv)] or [("–", [0], theme.PURPLE)]
        bar_chart(self.c_value, stages, sets, stacked=True, horizontal=True, legend=False, labels="total",
                  end_labels=[f"{a / 1e6:,.1f} Mn · {n} VO{'s' if n != 1 else ''}" for _, a, n in pv] or [""],
                  headroom=1.5, value_title="LKR Mn", value_fmt=lambda v: f"LKR {v:,.1f} Mn",
                  tip_categories=[f"{s} · {n} VO{'s' if n != 1 else ''}" for s, _, n in pv] or None,
                  on_click=lambda i, _s: pv and self.main.drill(
                      f"Awaiting approval · {pv[i][0]}", lambda v, s=pv[i][0]: v["_status"] == s))

        sd = logic.stage_durations(vos)
        names = list(sd.keys())[::-1]
        vals = [round(sd[n][0], 1) for n in names]

        def stage_click(i, _):
            label = names[i]
            a, b = next((x[1], x[2]) for x in logic.STAGE_SPANS if x[0] == label)
            self.main.drill(f"{label} (slowest first)", lambda v, a=a, b=b: bool(logic.to_date(v.get(a)) and logic.to_date(v.get(b))),
                            sort_key=lambda v, a=a, b=b: -((logic.to_date(v.get(b)) - logic.to_date(v.get(a))).days))
        bar_chart(self.c_stage, names, [("Average days", vals, theme.PURPLE)], horizontal=True, headroom=1.25,
                  label_fmt=lambda v: f"{v:.1f} d", on_click=stage_click, value_fmt=lambda v: f"{v:.1f} days")

        self.p_type.set_data(logic.type_counts(vos))

        hy = y or date.today().year
        self.heat.set_data(hy, logic.voc_calendar(vos, hy))
        self.heat_card.title_lbl.setText(f"VOC Meeting Calendar {hy}")

        ps = sorted(logic.project_summary(vos), key=lambda r: r["count"])
        self.proj_view.setMinimumHeight(max(320, 34 * len(ps) + 80))
        projects = [r["project"] for r in ps]

        def proj_click(i, series):
            p = projects[i]
            appr_only = series.startswith("Approved")
            self.main.drill(f"{p} · {series}", lambda v, p=p, a=appr_only: v.get("project") == p and
                            ((v["_status"] == logic.APPROVED) == a))
        bar_chart(self.c_proj, projects, [("Approved by GM", [r["approved_n"] for r in ps], theme.SUCCESS),
                                          ("In progress", [r["pending_n"] for r in ps], theme.AMBER)],
                  stacked=True, horizontal=True, on_click=proj_click, legend_totals=True)
        self._activity()

    def _activity(self):
        self.activity.clear()
        for h in self.main.db.recent_activity(14):
            ref = " ".join(str(x) for x in (h.get("project"), ("VO " + str(h["vo_no"])) if h.get("vo_no") else "") if x)
            det = (h.get("details") or "").split("\n")[0]
            it = QListWidgetItem(f"{h['action']} — {ref or det}    ·    {h['ts'].replace('T', ' ')[:16]}  ·  {h['user']}"
                                 + (f"\n{det}" if ref and det else ""))
            icon = {"Created": "add", "Updated": "edit", "Deleted": "delete", "Imported": "import",
                    "Attachment added": "attach", "Cleaned names": "merge"}.get(h["action"], "history")
            color = {"Created": theme.SUCCESS, "Deleted": theme.DANGER}.get(h["action"], theme.LINK)
            it.setIcon(glyph_icon(icon, color))
            it.setData(Qt.UserRole, h.get("vo_id") if h["action"] != "Deleted" else None)
            self.activity.addItem(it)
        if self.activity.count() == 0:
            self.activity.addItem("No activity yet – add or import VOs to get started.")

    def _open_activity(self, it):
        vid = it.data(Qt.UserRole)
        if vid and self.main.db.get_vo(vid):
            self.main.edit_vo(vid)

    def _snapshot(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, "Save dashboard image",
                                              f"WSP VO Dashboard {date.today():%Y-%m-%d}.png", "PNG image (*.png)")
        if path:
            self.grab_image().save(path, "PNG")
            self.main.toast("Dashboard image saved", open_path=path)

    def grab_image(self):
        from PySide6.QtCharts import QChart, QChartView
        from PySide6.QtWidgets import QApplication
        views = self.body.findChildren(QChartView)
        for v in views:
            v.chart().setAnimationOptions(QChart.NoAnimation)
        QApplication.processEvents()
        img = self.body.grab()
        for v in views:
            v.chart().setAnimationOptions(QChart.SeriesAnimations)
        return img
