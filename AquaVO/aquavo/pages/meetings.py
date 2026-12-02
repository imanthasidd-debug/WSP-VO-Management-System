"""VOC Meeting Planner: build the agenda, print/PDF/e-mail it, and record the meeting in one step."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QVBoxLayout, QWidget)

from .. import logic, reports, theme
from ..dialogs import ask, info
from ..widgets import CalendarHeatmap, Card, DataTable, icon_button, scroll_page

COLS = [("_flags", "", "flags"), ("project", "Project", "text"), ("_typeref", "VO", "text"),
        ("subject", "Subject", "text"), ("amt_lkr", "Amount (LKR)", "money"), ("received_date", "Received", "date"),
        ("_age", "Days", "days"), ("contract_no", "Contract No.", "text")]


def next_weekday(d, weekday=1):
    return d + timedelta(days=(weekday - d.weekday()) % 7 or 7)


class MeetingsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.vos = []
        outer, sa, self.body, lay = scroll_page()
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)

        top = Card()
        tl = QHBoxLayout()
        tl.addWidget(QLabel("Meeting date:"))
        self.mdate = QDateEdit()
        self.mdate.setCalendarPopup(True)
        self.mdate.setDisplayFormat("ddd, dd MMM yyyy")
        nd = next_weekday(date.today())
        self.mdate.setDate(QDate(nd.year, nd.month, nd.day))
        self.mdate.setMinimumWidth(170)
        tl.addWidget(self.mdate)
        tl.addSpacing(12)
        tl.addWidget(QLabel("Venue:"))
        self.venue = QLineEdit(self.main.db.get_meta("voc_venue", "Board Room, NWSDB Head Office"))
        self.venue.setMinimumWidth(240)
        tl.addWidget(self.venue)
        tl.addSpacing(12)
        tl.addWidget(QLabel("Planned meetings:"))
        self.planned = QComboBox()
        self.planned.setMinimumWidth(200)
        tl.addWidget(self.planned)
        tl.addStretch(1)
        top.lay.addLayout(tl)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        top.lay.addWidget(self.summary)
        lay.addWidget(top)

        g = QGridLayout()
        g.setSpacing(16)
        c1 = Card("Candidates – not yet taken to a VOC meeting",
                  "Select VOs (Ctrl/Shift-click) and press 'Add to agenda'. Oldest first.")
        self.cand = DataTable(COLS, table_id="meet_cand", hidden={"contract_no"}, totals=True,
                              widths={"subject": 260, "project": 100, "_typeref": 80},
                              empty_title="All VOs have been to a VOC meeting", empty_text="Nothing waiting 🎉")
        self.cand.setMinimumHeight(380)
        self.cand.activated.connect(lambda r: self.main.edit_vo(r["id"]))
        c1.lay.addWidget(self.cand, 1)
        b_add = icon_button("Add to agenda", "right", primary=True)
        b_add.clicked.connect(self.add_selected)
        b_all = icon_button("Add all", "add")
        b_all.clicked.connect(self.add_all)
        r1 = QHBoxLayout()
        r1.addStretch(1)
        r1.addWidget(b_all)
        r1.addWidget(b_add)
        c1.lay.addLayout(r1)

        c2 = Card("Agenda", "VOs planned for the selected meeting date.")
        self.agenda = DataTable(COLS, table_id="meet_agenda", hidden={"contract_no", "_age"}, totals=True,
                                widths={"subject": 260, "project": 100, "_typeref": 80},
                                empty_title="Agenda is empty", empty_text="Add VOs from the candidates list.")
        self.agenda.setMinimumHeight(380)
        self.agenda.activated.connect(lambda r: self.main.edit_vo(r["id"]))
        c2.lay.addWidget(self.agenda, 1)
        r2 = QHBoxLayout()
        b_rm = icon_button("Remove", "left")
        b_rm.clicked.connect(self.remove_selected)
        r2.addWidget(b_rm)
        r2.addStretch(1)
        self.b_pdf = icon_button("Agenda PDF", "doc")
        self.b_pdf.clicked.connect(self.agenda_pdf)
        self.b_print = icon_button("Print", "print")
        self.b_print.clicked.connect(self.print_agenda)
        self.b_mail = icon_button("E-mail", "mail", tooltip="Open an Outlook draft with the agenda")
        self.b_mail.clicked.connect(self.mail_agenda)
        self.b_held = icon_button("Meeting held – record date", "check", primary=True,
                                  tooltip="Sets the VOC Meeting Date of every VO on the agenda to the meeting date")
        self.b_held.clicked.connect(self.mark_held)
        for b in (self.b_pdf, self.b_print, self.b_mail, self.b_held):
            r2.addWidget(b)
        c2.lay.addLayout(r2)
        self.edit_buttons = [b_add, b_all, b_rm, self.b_held]
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        hc = Card("VOC meetings held", "Darker days had more VOs. Click a day to open those VOs.")
        self.heat = CalendarHeatmap()
        self.heat.dayClicked.connect(lambda d: self.main.drill(
            f"VOC meeting on {d:%d %b %Y}", lambda v, d=d: logic.to_date(v.get("voc_date")) == d))
        hc.lay.addWidget(self.heat)
        self.recent = QLabel()
        self.recent.setTextFormat(Qt.RichText)
        self.recent.setWordWrap(True)
        hc.lay.addWidget(self.recent)
        lay.addWidget(hc)

        self.mdate.dateChanged.connect(lambda *_: self.update_view())
        self.planned.activated.connect(self._pick_planned)
        self.venue.editingFinished.connect(lambda: self.main.db.set_meta("voc_venue", self.venue.text()))

    def meeting_date(self) -> date:
        q = self.mdate.date()
        return date(q.year(), q.month(), q.day())

    def refresh(self, vos):
        self.vos = vos
        for b in self.edit_buttons:
            b.setEnabled(self.main.can_edit())
        self.update_view()

    def update_view(self):
        md = self.meeting_date()
        iso = md.isoformat()
        vos = self.main.vos_all
        cand = [v for v in vos if v["_await_voc"] and v.get("planned_voc") != iso]
        agenda = [v for v in vos if v.get("planned_voc") == iso]
        self.cand.set_rows(cand)
        self.cand.table.sortByColumn(5, Qt.AscendingOrder)
        self.agenda.set_rows(agenda)
        self.agenda.table.sortByColumn(1, Qt.AscendingOrder)
        planned = Counter(v.get("planned_voc") for v in vos if v.get("planned_voc"))
        self.planned.blockSignals(True)
        self.planned.clear()
        self.planned.addItem("– choose –", None)
        for d_iso, n in sorted(planned.items(), reverse=True):
            d = logic.to_date(d_iso)
            held = sum(1 for v in vos if v.get("planned_voc") == d_iso and logic.to_date(v.get("voc_date")) == d)
            self.planned.addItem(f"{d:%d %b %Y} · {n} VO(s)" + (" · held" if held == n else ""), d_iso)
        self.planned.blockSignals(False)
        amt = sum(logic.to_num(v.get("amt_lkr")) or 0 for v in agenda)
        held = agenda and all(logic.to_date(v.get("voc_date")) == md for v in agenda)
        self.summary.setText(
            f"<span style='font-size:12pt'><b>{len(agenda)}</b> VO(s) on the agenda for <b>{md:%A, %d %B %Y}</b> · "
            f"LKR {logic.fmt_money(amt)}</span>"
            + (f"  <span style='color:{theme.SUCCESS}; font-weight:600'>✔ meeting recorded</span>" if held else "")
            + f"<br><span style='color:{theme.MUTED}'>{len(cand)} other VO(s) are still waiting for a VOC meeting.</span>")
        y = md.year
        cal = logic.voc_calendar(vos, y)
        self.heat.set_data(y, cal)
        last = sorted(Counter(logic.to_date(v.get("voc_date")) for v in vos if logic.to_date(v.get("voc_date"))).items(),
                      reverse=True)[:8]
        self.recent.setText("<b>Recent meetings:</b> " + " · ".join(f"{d:%d %b %Y} ({n})" for d, n in last) if last else "")

    def _pick_planned(self, i):
        d = logic.to_date(self.planned.itemData(i))
        if d:
            self.mdate.setDate(QDate(d.year, d.month, d.day))

    def _set_planned(self, rows, value):
        if not rows:
            return
        n = self.main.db.bulk_set([r["id"] for r in rows], "planned_voc", value)
        self.main.reload()
        self.main.toast(f"{n} VO(s) {'added to' if value else 'removed from'} the agenda")

    def add_selected(self):
        self._set_planned(self.cand.selected_rows(), self.meeting_date().isoformat())

    def add_all(self):
        rows = self.cand.visible_rows()
        if rows and ask(self, "Add all", f"Add all <b>{len(rows)}</b> waiting VOs to the agenda?", yes="Add all"):
            self._set_planned(rows, self.meeting_date().isoformat())

    def remove_selected(self):
        self._set_planned(self.agenda.selected_rows(), None)

    def _agenda_html(self):
        rows = self.agenda.visible_rows()
        if not rows:
            info(self, "Agenda is empty", "Add VOs to the agenda first.", kind="warning")
            return None
        return reports.agenda_html(self.meeting_date(), self.venue.text().strip(), rows)

    def agenda_pdf(self):
        h = self._agenda_html()
        if not h:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save agenda", f"VOC Agenda {self.meeting_date():%Y-%m-%d}.pdf", "PDF (*.pdf)")
        if path:
            reports.write_pdf(path, h)
            self.main.toast("Agenda PDF saved", open_path=path)

    def print_agenda(self):
        h = self._agenda_html()
        if h:
            reports.print_html(self, "VOC Agenda", h)

    def mail_agenda(self):
        h = self._agenda_html()
        if not h:
            return
        ok, msg = reports.outlook_draft(f"VOC Meeting Agenda – {self.meeting_date():%d %B %Y}", h)
        if ok:
            self.main.toast("Outlook draft opened – review and send it")
        else:
            info(self, "Outlook not available", "WSP VO Management System could not open Microsoft Outlook. Save the agenda as PDF and "
                 "attach it to an e-mail instead.", kind="warning", details=msg)

    def mark_held(self):
        rows = self.agenda.visible_rows()
        md = self.meeting_date()
        if not rows:
            return
        if md > date.today() and not ask(self, "Future date", f"{md:%d %b %Y} is in the future. Record it anyway?",
                                         yes="Record", kind="warning"):
            return
        if ask(self, "Record VOC meeting", f"Set the <b>VOC Meeting Date</b> of {len(rows)} VO(s) to "
               f"<b>{md:%d %B %Y}</b>?", yes="Record meeting"):
            n = self.main.db.bulk_set([r["id"] for r in rows], "voc_date", md.isoformat())
            self.main.reload()
            self.main.toast(f"VOC meeting recorded for {n} VO(s)")

    def plan(self, rows):
        """Called from the register's context menu."""
        self._set_planned([r for r in rows], self.meeting_date().isoformat())
