"""Add / edit Variation Order pop-up."""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QCompleter, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from . import logic, theme
from .dialogs import AppDialog, ask, choice, info
from .widgets import (Banner, Card, DataTable, DateField, Stepper, VOTimeline, glyph_icon, icon_button)


class NumberEdit(QLineEdit):
    """Numeric text field: accepts '1,234.50' or '-5000', shows thousands separators."""

    def __init__(self, placeholder="0.00", decimals=2):
        super().__init__()
        self.decimals = decimals
        self.setPlaceholderText(placeholder)
        self.editingFinished.connect(self._reformat)

    def _reformat(self):
        n = self.value()
        if n is not None:
            self.setText(f"{n:,.{self.decimals}f}")
            self.setStyleSheet("")
        elif self.text().strip():
            self.setStyleSheet(f"border: 1.5px solid {theme.DANGER};")
        else:
            self.setStyleSheet("")

    def value(self):
        t = self.text().strip()
        return logic.to_num(t) if t else None

    def set_value(self, n):
        self.setText("" if n is None else f"{n:,.{self.decimals}f}")


def money_box(prefix=""):
    return NumberEdit(f"{prefix} 0.00".strip())


class Fact(QFrame):
    def __init__(self, title, color):
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(0)
        t = QLabel(title.upper())
        t.setObjectName("KpiTitle")
        self.v = QLabel("–")
        self.v.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {color};")
        self.s = QLabel("")
        self.s.setObjectName("KpiSub")
        lay.addWidget(t)
        lay.addWidget(self.v)
        lay.addWidget(self.s)

    def set(self, v, s=""):
        self.v.setText(v)
        self.s.setText(s)


class VODialog(AppDialog):
    def __init__(self, main, vo: dict | None = None, nav_ids=None):
        super().__init__(main, "Variation Order", "", icon="doc", key="vo", size=(1180, 860))
        self.main = main
        self.db = main.db
        self.nav_ids = list(nav_ids or [])
        self.deleted = False
        self.saved_any = False
        self.read_only = not main.can_edit()
        self.inputs: dict = {}

        # header extras: prev / next
        self.b_prev = icon_button("", "left", kind="header", tooltip="Previous VO in the list (Alt+←)")
        self.pos_lbl = QLabel()
        self.pos_lbl.setStyleSheet("color: #A5D8E6;")
        self.b_next = icon_button("", "right", kind="header", tooltip="Next VO in the list (Alt+→)")
        self.status_lbl = QLabel()
        for w in (self.status_lbl, self.b_prev, self.pos_lbl, self.b_next):
            self.header_right.addWidget(w)
        self.b_prev.clicked.connect(lambda: self._nav(-1))
        self.b_next.clicked.connect(lambda: self._nav(1))

        # stepper + facts
        top = Card()
        self.stepper = Stepper()
        top.lay.addWidget(self.stepper)
        facts = QHBoxLayout()
        facts.setSpacing(10)
        self.f_sub = Fact("Submitted", theme.INDIGO)
        self.f_app = Fact("Approved", theme.SUCCESS)
        self.f_days = Fact("Days", theme.INFO)
        self.f_pct = Fact("Cumulative %", theme.PURPLE)
        self.f_att = Fact("Attachments", theme.TEAL)
        for f in (self.f_sub, self.f_app, self.f_days, self.f_pct, self.f_att):
            facts.addWidget(f)
        top.lay.addLayout(facts)
        self.body.addWidget(top)

        self.banner_ro = Banner("info")
        self.banner_warn = Banner("warn")
        self.body.addWidget(self.banner_ro)
        self.body.addWidget(self.banner_warn)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._tab_details()), glyph_icon("doc", theme.LINK), "General Details")
        self.tabs.addTab(self._scroll(self._tab_review()), glyph_icon("people", theme.LINK), "Review && VOC Meeting")
        self.tabs.addTab(self._scroll(self._tab_signing()), glyph_icon("edit", theme.LINK), "Signing && Approval")
        self.timeline = VOTimeline()
        tl_card = Card("Timeline", "Every recorded step with the days taken between steps (red = more than 30 days).")
        tl_card.lay.addWidget(self.timeline)
        tlw = QWidget()
        tll = QVBoxLayout(tlw)
        tll.setContentsMargins(4, 10, 4, 4)
        tll.addWidget(tl_card)
        tll.addStretch(1)
        self.tabs.addTab(self._scroll(tlw), glyph_icon("timeline", theme.LINK), "Timeline")
        self.tabs.addTab(self._tab_attachments(), glyph_icon("attach", theme.LINK), "Attachments")
        self.tabs.addTab(self._tab_register(), glyph_icon("archive", theme.LINK), "Inward Register")
        self.tabs.addTab(self._tab_history(), glyph_icon("history", theme.LINK), "History")
        self.body.addWidget(self.tabs, 1)

        # footer
        self.b_del = self.add_button("Delete", "delete", kind="danger", slot=self._delete, left=True)
        hint = QLabel("Ctrl+S save · Esc close · Alt+←/→ previous/next")
        hint.setObjectName("CardHint")
        self.footer_left.addWidget(hint)
        self.add_button("Close", slot=self.reject)
        self.b_save_new = self.add_button("Save && New", "add", slot=lambda: self._save(then_new=True))
        self.b_save = self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._save)
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self._nav(-1))
        QShortcut(QKeySequence("Alt+Right"), self, activated=lambda: self._nav(1))

        for w in self.inputs.values():
            if isinstance(w, DateField):
                w.changed.connect(self._refresh_status)
            elif isinstance(w, QComboBox):
                w.editTextChanged.connect(self._refresh_status)
            elif isinstance(w, (QLineEdit,)):
                w.textChanged.connect(self._refresh_status)
            elif isinstance(w, QPlainTextEdit):
                w.textChanged.connect(self._refresh_status)
        self.load(vo)

    # ------------------------------------------------------------ builders
    def _scroll(self, w):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.NoFrame)
        w.setObjectName("TabBody")
        w.setStyleSheet("#TabBody { background: transparent; }")
        sa.viewport().setAutoFillBackground(False)
        sa.setWidget(w)
        return sa

    def _combo(self, key):
        cb = QComboBox()
        cb.setEditable(True)
        cb.addItem("")
        cb.addItems(self.db.distinct(key))
        cb.setInsertPolicy(QComboBox.NoInsert)
        comp = cb.completer()
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setCompletionMode(QCompleter.PopupCompletion)
        return cb

    def _add(self, form, key, widget, label=None):
        self.inputs[key] = widget
        lbl = QLabel(label or logic.FIELD_LABEL.get(key, key))
        lbl.setStyleSheet(f"color: {theme.TEXT_2}; font-weight: 500;")
        form.addRow(lbl, widget)

    @staticmethod
    def _form():
        f = QFormLayout()
        f.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(10)
        return f

    def _grid(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(4, 10, 4, 4)
        g.setSpacing(14)
        return w, g

    def _tab_details(self):
        w, g = self._grid()
        c1 = Card("Contract & Project")
        f = self._form()
        self._add(f, "received_date", DateField())
        self._add(f, "project", self._combo("project"))
        self._add(f, "location", self._combo("location"))
        self._add(f, "contract_no", self._combo("contract_no"))
        self._add(f, "contractor", self._combo("contractor"))
        c1.lay.addLayout(f)
        c1.lay.addStretch(1)
        c2 = Card("Variation Order Reference")
        f2 = self._form()
        self._add(f2, "vo_no", QLineEdit())
        tcb = QComboBox()
        tcb.setEditable(True)
        types = ["", "SSR", "EWO", "EOT", "Omission", "PS", "VO", "Claim", "Price Adj."]
        for t in self.db.distinct("vo_type"):
            t = logic.norm_type(t)
            if t not in types:
                types.append(t)
        tcb.addItems(types)
        self._add(f2, "vo_type", tcb)
        self._add(f2, "vo_type_no", QLineEdit())
        subj = QPlainTextEdit()
        subj.setMinimumHeight(96)
        self._add(f2, "subject", subj, "Subject")
        c2.lay.addLayout(f2)
        c3 = Card("Submitted Amounts")
        f3 = self._form()
        self._add(f3, "amt_lkr", money_box("LKR"), "LKR")
        self._add(f3, "amt_usd", money_box("USD"), "USD")
        self._add(f3, "amt_jpy", money_box("JPY"), "JPY")
        c3.lay.addLayout(f3)
        c4 = Card("Remarks")
        rem = QPlainTextEdit()
        rem.setPlaceholderText("Any notes about this VO (optional)…")
        self.inputs["remarks"] = rem
        c4.lay.addWidget(rem)
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        g.addWidget(c3, 1, 0)
        g.addWidget(c4, 1, 1)
        g.setRowStretch(2, 1)
        return w

    def _tab_review(self):
        w, g = self._grid()
        c1 = Card("Copies to VOC Members", "Date the VO copy was sent to each VOC member.")
        f = self._form()
        self._add(f, "cqs_copy", DateField(), "CQS")
        self._add(f, "agm_copy", DateField(), "AGM (P&D – W/NC/SE)")
        self._add(f, "dgm_copy", DateField(allow_na=True), "DGM (F / COS)")
        c1.lay.addLayout(f)
        c1.lay.addStretch(1)
        c2 = Card("VOC Meeting & PMU Corrections")
        f2 = self._form()
        self._add(f2, "planned_voc", DateField(), "Planned VOC meeting")
        self._add(f2, "voc_date", DateField(), "VOC Meeting Date")
        self._add(f2, "pmu_return", DateField(allow_na=True), "Returned to PMU for correction")
        self._add(f2, "pmu_back", DateField(allow_na=True), "Corrected VO received from PMU")
        c2.lay.addLayout(f2)
        c3 = Card("Approved Amounts")
        f3 = self._form()
        self._add(f3, "appr_lkr", money_box("LKR"), "LKR")
        self._add(f3, "appr_usd", money_box("USD"), "USD")
        self._add(f3, "appr_jpy", money_box("JPY"), "JPY")
        c3.lay.addLayout(f3)
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        g.addWidget(c3, 1, 0)
        g.setRowStretch(2, 1)
        return w

    def _tab_signing(self):
        w, g = self._grid()
        c1 = Card("Approved VO Sent for Signature", "Record the date the file was sent to each signatory.")
        f = self._form()
        self._add(f, "sig_cqs", DateField(), "CQS")
        self._add(f, "sig_agm", DateField(), "AGM (P&D – W/NC/SE)")
        self._add(f, "sig_dgm_f", DateField(), "DGM (F / COS / PC / CAM)")
        self._add(f, "sig_dgm_pd", DateField(), "DGM (P&D)")
        self._add(f, "sig_dgm_wsp", DateField(), "DGM (WSP)")
        self._add(f, "sig_addl_gm", DateField(), "Addl. GM (WSP)")
        self._add(f, "sig_gm", DateField(), "GM")
        c1.lay.addLayout(f)
        c1.lay.addStretch(1)
        c2 = Card("Returns & Finalisation")
        f2 = self._form()
        self._add(f2, "sign_return", DateField(allow_na=True), "Returned to PMU while signing")
        pct = NumberEdit("e.g. 8.25 (percent) – leave blank to calculate")
        self._add(f2, "cum_pct", pct, "Cumulative % increased")
        self.ministry_hint = QLabel()
        self.ministry_hint.setWordWrap(True)
        f2.addRow("", self.ministry_hint)
        self._add(f2, "ministry_date", DateField(allow_na=True), "File sent to Ministry")
        self._add(f2, "sent_pmu", DateField(), "Approved VO sent to PMU")
        c2.lay.addLayout(f2)
        c2.lay.addStretch(1)
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        g.setRowStretch(1, 1)
        return w

    def _tab_attachments(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        card = Card("Documents", "Scanned letters, BOQ sheets, approvals… Files are copied into the shared "
                    "'AquaVO Attachments' folder next to the database. Drag files here or use Add.")
        self.att_list = QListWidget()
        self.att_list.setIconSize(self.att_list.iconSize() * 1.4)
        self.att_list.setAcceptDrops(True)
        self.att_list.setDragDropMode(QListWidget.DropOnly)
        self.att_list.itemDoubleClicked.connect(self._open_att)
        self.att_list.dragEnterEvent = self._drag_enter
        self.att_list.dragMoveEvent = self._drag_enter
        self.att_list.dropEvent = self._drop
        card.lay.addWidget(self.att_list, 1)
        row = QHBoxLayout()
        self.b_att_add = icon_button("Add files…", "attach", primary=True)
        self.b_att_add.clicked.connect(self._add_att)
        b_open = icon_button("Open", "open")
        b_open.clicked.connect(lambda: self._open_att(self.att_list.currentItem()))
        b_folder = icon_button("Open folder", "folder")
        b_folder.clicked.connect(self._open_att_folder)
        self.b_att_del = icon_button("Remove", "delete", danger=True)
        self.b_att_del.clicked.connect(self._del_att)
        for b in (self.b_att_add, b_open, b_folder):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.b_att_del)
        card.lay.addLayout(row)
        lay.addWidget(card, 1)
        return w

    def _tab_register(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        self.reg_table = DataTable([("entry_date", "Date", "text"), ("vo_no", "VO No.", "text"),
                                    ("copies", "Copies", "text"), ("voc_dates", "VOC Meeting", "text"),
                                    ("comments", "Comments", "text"), ("officers_txt", "Officer dates", "text"),
                                    ("sent_pmu", "Sent to PMU", "text")], totals=False, stretch_key="officers_txt",
                                   empty_title="No register entries linked",
                                   empty_text="Entries from the yearly VO REGISTER with the same contract and VO no. appear here.")
        card = Card("Inward VO Register entries", "Matched automatically on contract number + VO number.")
        card.lay.addWidget(self.reg_table, 1)
        lay.addWidget(card, 1)
        return w

    def _tab_history(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        self.hist = QListWidget()
        self.hist.setWordWrap(True)
        self.hist.setStyleSheet("QListWidget::item { padding: 10px; }")
        lay.addWidget(self.hist)
        return w

    # --------------------------------------------------------------- load
    def load(self, vo):
        self.vo = dict(vo) if vo else {}
        self.vo_id = self.vo.get("id")
        self.loaded_updated = self.vo.get("updated_at")
        self.enriched = self.main.vo_by_id(self.vo_id) if self.vo_id else None
        for k, w in self.inputs.items():
            v = self.vo.get(k)
            if isinstance(w, DateField):
                w.set_value(v)
            elif isinstance(w, QComboBox):
                w.setEditText("" if v is None else str(v))
            elif isinstance(w, NumberEdit):
                n = logic.to_num(v)
                if k == "cum_pct" and n is not None and abs(n) <= 1.5:
                    n = n * 100
                w.set_value(n)
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText("" if v is None else str(v))
            elif isinstance(w, QLineEdit):
                w.setText("" if v is None else str(v))
        self._apply_read_only()
        self._load_side()
        self._snapshot = self.collect()
        self._refresh_status()
        self._update_nav()
        self.tabs.setTabEnabled(4, bool(self.vo_id))
        self.tabs.setTabEnabled(5, bool(self.vo_id))
        self.tabs.setTabEnabled(6, bool(self.vo_id))
        self.b_del.setVisible(bool(self.vo_id) and not self.read_only)

    def _apply_read_only(self):
        ro = self.read_only
        for w in self.inputs.values():
            if isinstance(w, DateField):
                w.set_read_only(ro)
            elif isinstance(w, QComboBox):
                w.setEnabled(not ro)
            elif isinstance(w, (QLineEdit, QPlainTextEdit)):
                w.setReadOnly(ro)
        for b in (self.b_save, self.b_save_new):
            b.setVisible(not ro)
        self.b_att_add.setEnabled(not ro)
        self.b_att_del.setEnabled(not ro)
        self.banner_ro.set_text("<b>Read-only</b> – your account can view VOs but not change them." if ro else "")

    def _load_side(self):
        # attachments
        self.att_list.clear()
        atts = self.db.list_attachments(self.vo_id) if self.vo_id else []
        for a in atts:
            it = QListWidgetItem(f"{a['filename']}\n{a['size'] / 1024:,.0f} KB · added {a['added_at'][:10]} by {a['added_by']}")
            it.setData(Qt.UserRole, a)
            ext = os.path.splitext(a["filename"])[1].lower()
            it.setIcon(glyph_icon("doc" if ext in (".pdf", ".doc", ".docx") else "attach", theme.LINK))
            self.att_list.addItem(it)
        if not atts:
            it = QListWidgetItem("No documents yet – drop files here or click 'Add files…'" if self.vo_id
                                 else "Save the VO first, then attach documents.")
            it.setFlags(Qt.NoItemFlags)
            self.att_list.addItem(it)
        self.tabs.setTabText(4, f"Attachments ({len(atts)})")
        self.f_att.set(str(len(atts)), "documents")
        # register
        regs = (self.enriched or {}).get("_reg") or []
        for r in regs:
            try:
                off = json.loads(r.get("officers") or "{}")
            except Exception:
                off = {}
            r["officers_txt"] = "; ".join(f"{k}: {v}" for k, v in off.items())
        self.reg_table.set_rows(regs)
        self.tabs.setTabText(5, f"Inward Register ({len(regs)})")
        # history
        self.hist.clear()
        if self.vo_id:
            for h in self.db.history(self.vo_id):
                it = QListWidgetItem(f"{h['action']}  ·  {h['ts'].replace('T', '  ')}  ·  {h['user']}\n{h['details'] or ''}")
                icon = {"Created": "add", "Updated": "edit", "Attachment added": "attach"}.get(h["action"], "history")
                it.setIcon(glyph_icon(icon, theme.LINK))
                self.hist.addItem(it)
        if self.hist.count() == 0:
            self.hist.addItem("No history recorded yet.")

    # --------------------------------------------------------------- data
    def collect(self) -> dict:
        out = {}
        for k, w in self.inputs.items():
            if isinstance(w, DateField):
                out[k] = w.value()
            elif isinstance(w, QComboBox):
                out[k] = w.currentText().strip() or None
            elif isinstance(w, NumberEdit):
                out[k] = w.value()
                if k == "cum_pct" and out[k] is not None:
                    out[k] = round(out[k] / 100, 6)
            elif isinstance(w, QPlainTextEdit):
                out[k] = w.toPlainText().strip() or None
            elif isinstance(w, QLineEdit):
                out[k] = w.text().strip() or None
        if out.get("vo_type"):
            out["vo_type"] = logic.norm_type(out["vo_type"])
        return out

    def dirty(self):
        return not self.read_only and self.collect() != self._snapshot

    def _refresh_status(self, *_):
        d = self.collect()
        st = logic.compute_status(d)
        color = logic.STATUS_COLORS[st]
        c = QColor(color).lighter(150)
        self.status_lbl.setText(f"●  {st}")
        self.status_lbl.setStyleSheet(f"background: rgba(255,255,255,0.12); color: {c.name()}; border-radius: 13px;"
                                      f" padding: 6px 12px; font-weight: 700;")
        self.stepper.set_status(st)
        ref = logic.vo_reference(d) or "New Variation Order"
        self.set_title(("Edit · " if self.vo_id else "New · ") + ref,
                       " · ".join(x for x in (d.get("project"), d.get("location"), d.get("contract_no"), d.get("contractor")) if x)
                       or "Fill in the details below")
        # facts
        self.f_sub.set(f"LKR {logic.fmt_mn(d.get('amt_lkr'))}" if d.get("amt_lkr") is not None else "–",
                       " · ".join(x for x in (f"USD {logic.fmt_money(d['amt_usd'])}" if d.get("amt_usd") else "",
                                              f"JPY {logic.fmt_money(d['amt_jpy'])}" if d.get("amt_jpy") else "") if x))
        self.f_app.set(f"LKR {logic.fmt_mn(d.get('appr_lkr'))}" if d.get("appr_lkr") is not None else "–",
                       "approved by GM" if st == logic.APPROVED else "not yet approved")
        tmp = logic.enrich(dict(d))
        if tmp["_age"] is not None:
            self.f_days.set(f"{tmp['_age']} days", "pending since receipt")
            self.f_days.v.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: "
                                        f"{theme.DANGER if tmp['_overdue'] else theme.INFO};")
        else:
            self.f_days.v.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {theme.SUCCESS if tmp['_cycle'] is not None else theme.INFO};")
            if tmp["_cycle"] is not None:
                self.f_days.set(f"{tmp['_cycle']} days", "receipt → GM approval")
            else:
                self.f_days.set("–", "")
        entered = d.get("cum_pct")
        calc = (self.enriched or {}).get("_cum_calc")
        if entered is not None:
            pct, src = entered * 100, "entered"
        elif calc is not None:
            pct, src = calc, "calculated from contract value"
        else:
            pct, src = None, "add contract value on Contracts page"
        self.f_pct.set("–" if pct is None else f"{pct:.2f}%", src)
        over = pct is not None and pct > logic.MINISTRY_PCT
        self.f_pct.v.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {theme.DANGER if over else theme.PURPLE};")
        if over:
            self.ministry_hint.setText(f"⚠ Cumulative increase is {pct:.2f}% (> {logic.MINISTRY_PCT}%). "
                                       "This file must be sent to the Ministry.")
            self.ministry_hint.setStyleSheet(f"color: {theme.DANGER}; font-weight: 600;")
        else:
            extra = f" Calculated from the contract: {calc:.2f}%." if calc is not None else ""
            self.ministry_hint.setText(f"Files above {logic.MINISTRY_PCT}% cumulative increase go to the Ministry.{extra}")
            self.ministry_hint.setStyleSheet(f"color: {theme.MUTED};")
        self.banner_warn.set_items("Please check these dates", tmp["_issues"])
        self.timeline.set_vo(d)

    def _update_nav(self):
        has = self.vo_id in self.nav_ids
        i = self.nav_ids.index(self.vo_id) if has else -1
        self.b_prev.setVisible(has)
        self.b_next.setVisible(has)
        self.pos_lbl.setVisible(has)
        if has:
            self.pos_lbl.setText(f"{i + 1} of {len(self.nav_ids)}")
            self.b_prev.setEnabled(i > 0)
            self.b_next.setEnabled(i < len(self.nav_ids) - 1)

    def _confirm_leave(self) -> bool:
        if not self.dirty():
            return True
        r = choice(
            self, "Unsaved changes", "You have changed this VO. Save the changes first?",
            [("cancel", "Cancel", "default"), ("discard", "Discard", "danger"), ("save", "Save", "primary")],
            kind="warning")
        if r == "save":
            return self._save(close=False)
        return r == "discard"

    def _nav(self, step):
        if self.vo_id not in self.nav_ids:
            return
        i = self.nav_ids.index(self.vo_id) + step
        if not 0 <= i < len(self.nav_ids) or not self._confirm_leave():
            return
        vo = self.db.get_vo(self.nav_ids[i])
        if vo:
            self.load(vo)

    def reject(self):
        if self._confirm_leave():
            if self.saved_any:
                super().accept()
            else:
                super().reject()

    def closeEvent(self, e):
        if self._confirm_leave():
            e.accept()
            if self.saved_any:
                self.setResult(1)
        else:
            e.ignore()

    def _save(self, close=True, then_new=False):
        if self.read_only:
            return False
        d = self.collect()
        if not d.get("received_date"):
            info(self, "Missing date", "Please enter the date the VO was received by WSP.", kind="warning")
            self.tabs.setCurrentIndex(0)
            return False
        if not d.get("project"):
            info(self, "Missing project", "Please enter the project.", kind="warning")
            self.tabs.setCurrentIndex(0)
            return False
        dups = self.db.find_duplicates(d, exclude_id=self.vo_id)
        if dups and not ask(self, "Possible duplicate",
                            "Another VO with the same contract, VO number and type already exists:<br>"
                            + "<br>".join(f"• {x['project']} · {logic.vo_reference(x)} · received {logic.fmt_date(x['received_date'])}"
                                          for x in dups[:4]) + "<br><br>Save anyway?", yes="Save anyway", kind="warning"):
            return False
        if self.vo_id:
            cur = self.db.get_vo(self.vo_id)
            if cur and cur.get("updated_at") != self.loaded_updated and not ask(
                    self, "Changed by someone else",
                    f"This VO was changed by <b>{cur.get('updated_by')}</b> at {str(cur.get('updated_at')).replace('T', ' ')} "
                    "after you opened it.<br>Overwrite their changes with yours?", yes="Overwrite", danger=True):
                return False
            self.db.update_vo(self.vo_id, d)
        else:
            self.vo_id = self.db.insert_vo(d)
        self.saved_any = True
        self.main.reload()
        self.main.toast("Variation Order saved")
        if then_new:
            tmpl = {k: d.get(k) for k in ("project", "location", "contract_no", "contractor", "vo_type")}
            tmpl["received_date"] = d.get("received_date")
            self.load(tmpl)
            return True
        if close:
            super().accept()
        else:
            self.load(self.db.get_vo(self.vo_id))
        return True

    def _delete(self):
        n_att = len(self.db.list_attachments(self.vo_id))
        extra = f"<br>Its {n_att} attachment(s) will also be removed." if n_att else ""
        if ask(self, "Delete VO", f"Delete <b>{logic.vo_reference(self.vo) or 'this VO'}</b> permanently?{extra}"
               "<br>This cannot be undone.", yes="Delete", danger=True):
            self.db.delete_vo(self.vo_id)
            self.deleted = True
            self.saved_any = True
            self._snapshot = self.collect()
            self.main.reload()
            super().accept()

    # -------------------------------------------------------- attachments
    def _drag_enter(self, e):
        if e.mimeData().hasUrls() and self.vo_id and not self.read_only:
            e.acceptProposedAction()

    def _drop(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self._attach(files)

    def _add_att(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Attach documents", os.path.expanduser("~"))
        self._attach(files)

    def _attach(self, files):
        if not files or not self.vo_id:
            return
        for f in files:
            if os.path.isfile(f):
                try:
                    self.db.add_attachment(self.vo_id, f)
                except OSError as ex:
                    info(self, "Could not attach", f"{os.path.basename(f)}: {ex}", kind="error")
        self._load_side()
        self.saved_any = True
        self.main.toast(f"{len(files)} file(s) attached")

    def _open_att(self, it):
        a = it.data(Qt.UserRole) if it else None
        if a:
            if os.path.exists(a["path"]):
                QDesktopServices.openUrl(QUrl.fromLocalFile(a["path"]))
            else:
                info(self, "File missing", f"The file was not found:<br>{a['path']}", kind="warning")

    def _open_att_folder(self):
        folder = os.path.join(self.db.attachments_dir, str(self.vo_id)) if self.vo_id else self.db.attachments_dir
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _del_att(self):
        it = self.att_list.currentItem()
        a = it.data(Qt.UserRole) if it else None
        if a and ask(self, "Remove attachment", f"Remove <b>{a['filename']}</b>? The copied file is deleted.",
                     yes="Remove", danger=True):
            self.db.delete_attachment(a["id"])
            self._load_side()
            self.saved_any = True
