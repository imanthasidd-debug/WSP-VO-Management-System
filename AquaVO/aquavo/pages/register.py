from __future__ import annotations

from collections import OrderedDict
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QMenu, QStackedWidget, QToolButton, QTreeView, QVBoxLayout, QWidget)

from .. import exporter, logic, reports, theme
from ..dialogs import ask
from ..widgets import Card, DataTable, glyph_icon, icon_button
from . import fill_combo

# all fields are available – extra ones hidden by default (right-click a header to show)
COLUMNS = [
    ("_flags", "", "flags"),
    ("received_date", "Received", "date"),
    ("project", "Project", "text"),
    ("vo_no", "VO No.", "text"),
    ("_typeref", "Type", "text"),
    ("subject", "Subject", "text"),
    ("amt_lkr", "Submitted (LKR)", "money"),
    ("_status", "File Status", "status"),
    ("_progress", "Progress", "progress"),
    ("_days", "Days", "days"),
    ("voc_date", "VOC Meeting", "date"),
    ("location", "Location", "text"),
    ("contractor", "Contractor", "text"),
    ("contract_no", "Contract No.", "text"),
    ("appr_lkr", "Approved (LKR)", "money"),
    ("_pct", "Cum. %", "pct"),
    ("planned_voc", "Planned VOC", "date"),
    ("cqs_copy", "Copy – CQS", "date"),
    ("agm_copy", "Copy – AGM", "date"),
    ("pmu_return", "Returned to PMU", "date"),
    ("pmu_back", "Back from PMU", "date"),
    ("sig_cqs", "Sig. CQS", "date"),
    ("sig_agm", "Sig. AGM", "date"),
    ("sig_dgm_f", "Sig. DGM (F)", "date"),
    ("sig_dgm_pd", "Sig. DGM (P&D)", "date"),
    ("sig_dgm_wsp", "Sig. DGM (WSP)", "date"),
    ("sign_return", "Returned (signing)", "date"),
    ("sig_addl_gm", "Sig. Addl. GM", "date"),
    ("sig_gm", "Sig. GM", "date"),
    ("ministry_date", "Sent to Ministry", "date"),
    ("sent_pmu", "Sent to PMU", "date"),
    ("remarks", "Remarks", "text"),
]
VISIBLE = {"_flags", "received_date", "project", "vo_no", "_typeref", "subject", "amt_lkr", "_status",
           "_progress", "_days", "voc_date", "location", "contractor", "contract_no"}
EDITABLE_DATES = {k for k, _, kind in COLUMNS if kind == "date"} - {"received_date"}

QUICK_STAGES = ["cqs_copy", "agm_copy", "voc_date", "pmu_return", "pmu_back", "sig_cqs", "sig_agm",
                "sig_dgm_f", "sig_dgm_pd", "sig_dgm_wsp", "sign_return", "sig_addl_gm", "sig_gm", "sent_pmu"]
GROUPS = [("None", None), ("Project", "project"), ("File status", "_status"), ("VO type", "_type"),
          ("Contract", "contract_no"), ("Contractor", "contractor"), ("Received month", "_ym")]


class RegisterPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.drill_sort = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 20)
        lay.setSpacing(10)

        bar = Card()
        r1 = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.setPlaceholderText("Search VO No., project, contract, contractor, subject…  (Ctrl+F)")
        self.search.addAction(glyph_icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(300)
        r1.addWidget(self.search, 2)
        self.status = QComboBox()
        self.status.setMinimumWidth(210)
        self.vtype = QComboBox()
        self.group = QComboBox()
        for label, key in GROUPS:
            self.group.addItem(f"Group: {label}", key)
        for w in (self.status, self.vtype, self.group):
            r1.addWidget(w)
        clr = icon_button("Clear", "filter")
        clr.clicked.connect(self.clear_filters)
        r1.addWidget(clr)
        bar.lay.addLayout(r1)

        r2 = QHBoxLayout()
        self.drill_chip = QWidget()
        dl = QHBoxLayout(self.drill_chip)
        dl.setContentsMargins(0, 0, 0, 0)
        self.drill_lbl = QLabel()
        self.drill_lbl.setObjectName("DrillChip")
        x = QToolButton()
        x.setText("✕")
        x.setToolTip("Remove this chart filter")
        x.clicked.connect(self.clear_drill)
        dl.addWidget(self.drill_lbl)
        dl.addWidget(x)
        self.drill_chip.hide()
        r2.addWidget(self.drill_chip)
        self.count = QLabel()
        self.count.setStyleSheet(f"color: {theme.MUTED};")
        r2.addWidget(self.count)
        r2.addStretch(1)
        self.b_cols = icon_button("Columns", "columns", tooltip="Show or hide columns (or right-click a column header)")
        self.b_copy = icon_button("Copy", "copy", tooltip="Copy selected rows (Ctrl+C) – paste into Excel or e-mail")
        self.b_print = icon_button("Print", "print")
        self.b_exp = icon_button("Export", "export", tooltip="Export the rows shown to Excel")
        self.b_edit = icon_button("Open", "edit")
        self.b_del = icon_button("Delete", "delete", danger=True)
        self.b_new = icon_button("New VO", "add", primary=True)
        for b in (self.b_cols, self.b_copy, self.b_print, self.b_exp, self.b_edit, self.b_del, self.b_new):
            r2.addWidget(b)
        bar.lay.addLayout(r2)
        lay.addWidget(bar)

        self.dt = DataTable(COLUMNS, table_id="register", hidden={c[0] for c in COLUMNS} - VISIBLE,
                            widths={"received_date": 96, "project": 110, "vo_no": 62, "_typeref": 84, "subject": 300,
                                    "amt_lkr": 125, "location": 130, "contractor": 170, "contract_no": 230, "remarks": 220},
                            empty_title="No Variation Orders match",
                            empty_text="Try clearing the search or filters, or add a new VO.")
        self.dt.model.editable = EDITABLE_DATES
        self.dt.model.on_edit = self._inline_edit
        self.table, self.model, self.proxy = self.dt.table, self.dt.model, self.dt.proxy
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.dt.activated.connect(lambda r: self.edit(r))
        self.table.sortByColumn(1, Qt.DescendingOrder)

        self.tree = QTreeView()
        self.tree.setAlternatingRowColors(True)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setUniformRowHeights(True)
        self.tree.doubleClicked.connect(self._tree_open)
        self.tmodel = QStandardItemModel()
        self.tree.setModel(self.tmodel)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.dt)
        self.stack.addWidget(self.tree)
        lay.addWidget(self.stack, 1)

        self.search.textChanged.connect(self._apply)
        for cb in (self.status, self.vtype):
            cb.currentIndexChanged.connect(self._apply)
        self.group.currentIndexChanged.connect(self._apply)
        self.b_new.clicked.connect(lambda: self.main.new_vo())
        self.b_edit.clicked.connect(lambda: self.edit())
        self.b_del.clicked.connect(self.delete)
        self.b_exp.clicked.connect(self.export)
        self.b_print.clicked.connect(self.print_view)
        self.b_copy.clicked.connect(self.copy)
        self.b_cols.clicked.connect(lambda: self.dt.column_menu(self.b_cols.mapToGlobal(self.b_cols.rect().bottomLeft())))

    # ------------------------------------------------------------------
    def refresh(self, vos):
        att = self.main.att_counts
        for v in vos:
            v["_search"] = logic.search_text(v)
            v["_typeref"] = f"{v['_type']} {v.get('vo_type_no') or ''}".strip()
            v["_att"] = att.get(v.get("id"), 0)
            v["_flags"] = (v["_att"] or 0) + len(v["_issues"])
            d = logic.to_date(v.get("received_date"))
            v["_ym"] = f"{d:%Y-%m %B}" if d else "–"
        self.model.can_edit = self.main.can_edit()
        for b in (self.b_new, self.b_del):
            b.setVisible(self.main.can_edit())
        self.model.set_rows(vos)
        fill_combo(self.status, ["In progress (not approved)", "Overdue", "Has date-order warnings",
                                 "Has attachments"] + logic.STATUS_ORDER, "All statuses")
        fill_combo(self.vtype, sorted({v["_type"] for v in vos if v["_type"]}), "All types")
        self._apply()

    def clear_filters(self):
        for cb in (self.status, self.vtype):
            cb.setCurrentIndex(0)
        self.group.setCurrentIndex(0)
        self.search.clear()
        self.clear_drill()

    def set_drill(self, title, predicate, sort_key=None):
        self.clear_filters()
        self.proxy.drill = predicate
        self.drill_sort = sort_key
        self.drill_lbl.setText(f"  {title}")
        self.drill_chip.setVisible(predicate is not None)
        self._apply()
        if sort_key:
            self.table.sortByColumn(9, Qt.DescendingOrder)

    def clear_drill(self):
        self.proxy.drill = None
        self.drill_sort = None
        self.drill_chip.hide()
        self._apply()

    def set_status_filter(self, status):
        self.clear_filters()
        if status == "pending":
            self.status.setCurrentText("In progress (not approved)")
        elif status:
            self.status.setCurrentText(status)

    def _apply(self):
        p = self.proxy
        st = self.status.currentText() if self.status.currentIndex() > 0 else None
        special = {"In progress (not approved)": lambda r: r["_pending"], "Overdue": lambda r: r["_overdue"],
                   "Has date-order warnings": lambda r: bool(r["_issues"]), "Has attachments": lambda r: bool(r.get("_att"))}
        if st in special:
            p.set_filter("_status", None, refresh=False)
            p.predicate = special[st]
        else:
            p.predicate = None
            p.set_filter("_status", st, refresh=False)
        p.set_filter("_type", self.vtype.currentText() if self.vtype.currentIndex() > 0 else None, refresh=False)
        p.set_text(self.search.text())
        rows = self.dt.visible_rows()
        amt = sum(logic.to_num(r.get("amt_lkr")) or 0 for r in rows)
        self.count.setText(f"Showing <b>{len(rows)}</b> of {self.model.rowCount()} VOs · <b>LKR {logic.fmt_mn(amt)}</b>")
        self.count.setToolTip("Tip: date columns are editable – select a date cell and click it again (or press F2). "
                              "Right-click a column header to show more columns." if self.model.can_edit else "")
        key = self.group.currentData()
        if key:
            self._build_tree(key, rows)
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)

    # ---------------------------------------------------------------- grouping
    def _build_tree(self, key, rows):
        cols = [c for c in self.dt.visible_columns() if c[2] not in ("progress", "flags")]
        m = self.tmodel
        m.clear()
        m.setHorizontalHeaderLabels([c[1] for c in cols])
        groups = OrderedDict()
        order = (lambda r: logic.STATUS_ORDER.index(r["_status"])) if key == "_status" else (lambda r: str(r.get(key) or "~"))
        for r in sorted(rows, key=order):
            groups.setdefault(r.get(key) or "–", []).append(r)
        bold = QFont()
        bold.setBold(True)
        for g, items in groups.items():
            amt = sum(logic.to_num(r.get("amt_lkr")) or 0 for r in items)
            appr = sum(1 for r in items if r["_status"] == logic.APPROVED)
            head = [QStandardItem(f"{g}   ({len(items)} VOs · {appr} approved · LKR {logic.fmt_mn(amt)})")]
            head[0].setFont(bold)
            head[0].setForeground(QColor(logic.STATUS_COLORS.get(g, theme.TITLE)))
            head += [QStandardItem("") for _ in cols[1:]]
            for it in head:
                it.setEditable(False)
            for r in items:
                row = []
                for k, _, kind in cols:
                    v = r.get(k)
                    if kind == "date":
                        txt = logic.fmt_date(v)
                    elif kind == "money":
                        txt = logic.fmt_money(v)
                    elif kind == "pct":
                        txt = "" if v is None else f"{v:.2f}%"
                    else:
                        txt = "" if v is None else str(v).replace("\n", " ")
                    it = QStandardItem(txt)
                    it.setData(r.get("id"), Qt.UserRole)
                    if kind in ("money", "days", "pct", "int"):
                        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    if kind == "status":
                        it.setForeground(QColor(logic.STATUS_COLORS.get(v, theme.TEXT)))
                        it.setFont(bold)
                    row.append(it)
                head[0].appendRow(row)
            m.appendRow(head)
        for i in range(m.rowCount()):
            self.tree.setFirstColumnSpanned(i, self.tree.rootIndex(), True)
        for i, (k, _, kind) in enumerate(cols):
            self.tree.setColumnWidth(i, {"subject": 320}.get(k, self.dt.WIDTHS.get(kind, 130)))
        self.tree.setColumnWidth(0, max(self.tree.columnWidth(0), 150))
        if len(groups) <= 6:
            self.tree.expandAll()

    def _tree_open(self, idx):
        vid = idx.siblingAtColumn(0).data(Qt.UserRole) or idx.data(Qt.UserRole)
        if vid:
            self.main.edit_vo(vid, nav_ids=[r["id"] for r in self.dt.visible_rows()])

    # ---------------------------------------------------------------- actions
    def selected(self):
        return self.dt.selected_rows()

    def edit(self, rec=None):
        rec = rec or (self.selected() or [None])[0]
        if rec:
            self.main.edit_vo(rec["id"], nav_ids=[r["id"] for r in self.dt.visible_rows()])

    def delete(self):
        sel = self.selected()
        if not sel or not self.main.can_edit():
            return
        if ask(self, "Delete VOs", f"Delete <b>{len(sel)}</b> selected VO(s) permanently?<br>Attachments are removed too. "
               "This cannot be undone.", yes="Delete", danger=True):
            for r in sel:
                self.main.db.delete_vo(r["id"], commit=False)
            self.main.db.conn.commit()
            self.main.reload()
            self.main.toast(f"{len(sel)} VO(s) deleted")

    def export(self):
        rows = self.dt.visible_rows()
        path, _ = QFileDialog.getSaveFileName(self, "Export VO register", f"VO Register {date.today():%Y-%m-%d}.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            exporter.export_tracker(path, rows)
            self.main.toast(f"Exported {len(rows)} VOs", open_path=path)

    def print_view(self):
        cols = [c for c in self.dt.visible_columns() if c[2] not in ("progress", "flags")]
        title = "VO Register" + (f" – {self.drill_lbl.text().strip()}" if self.drill_chip.isVisible() else "")
        reports.print_preview(self, title, cols, self.dt.visible_rows())

    def copy(self):
        n = self.dt.copy_selection()
        self.main.toast(f"Copied {n} row(s) – paste into Excel or an e-mail", kind="info")

    def _inline_edit(self, rec, key, value):
        if not self.main.can_edit():
            return False
        self.main.db.update_vo(rec["id"], {key: value})
        self.main.toast(f"{logic.FIELD_LABEL.get(key, key)} updated for {logic.vo_reference(rec)}")
        self.main.reload_later()
        return True

    def _menu(self, pos):
        sel = self.selected()
        if not sel:
            return
        m = QMenu(self)
        m.addAction(glyph_icon("edit", theme.LINK), "Open / Edit", lambda: self.edit(sel[0]))
        m.addAction(glyph_icon("copy", theme.LINK), "Copy rows", self.copy)
        if self.main.can_edit():
            if len(sel) == 1:
                m.addAction(glyph_icon("add", theme.LINK), "Duplicate as new VO", lambda: self.main.new_vo(template=sel[0]))
            sub = m.addMenu(glyph_icon("calendar", theme.LINK), f"Set today's date for {len(sel)} VO(s)…")
            for k in QUICK_STAGES:
                sub.addAction(logic.FIELD_LABEL[k], lambda k=k: self._quick(sel, k))
            m.addAction(glyph_icon("meeting", theme.LINK), "Add to meeting plan…", lambda: self.main.plan_meeting(sel))
            m.addSeparator()
            m.addAction(glyph_icon("delete", theme.DANGER), "Delete", self.delete)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _quick(self, sel, key):
        n = self.main.db.bulk_set([r["id"] for r in sel], key, date.today().isoformat())
        self.main.reload()
        self.main.toast(f"'{logic.FIELD_LABEL[key]}' set to today for {n} VO(s)")
