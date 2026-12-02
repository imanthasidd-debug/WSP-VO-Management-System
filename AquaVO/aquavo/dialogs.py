"""Consistent pop-up windows: AppDialog frame, message boxes, wizards and managers."""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QSettings, Qt, QThread, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox,
                               QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QScrollArea, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import importer, logic, theme
from .widgets import (SETTINGS, Banner, Card, DataTable, DateField, app_logo_pixmap, glyph_icon,
                      glyph_label, icon_button)


# ---------------------------------------------------------------------------
# AppDialog – the common frame for every pop-up
# ---------------------------------------------------------------------------
class AppDialog(QDialog):
    def __init__(self, parent=None, title="", subtitle="", icon="doc", key=None, size=(760, 520),
                 scroll=False, resizable=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(glyph_icon(icon, theme.PRIMARY))
        flags = Qt.Dialog | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
        if resizable:
            flags |= Qt.WindowMaximizeButtonHint
        self.setWindowFlags(flags)
        self.key = key
        self._size = size
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # header band
        self.header = QFrame()
        self.header.setObjectName("DialogHeader")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(22, 16, 22, 16)
        hl.setSpacing(14)
        badge = QLabel(theme.ICONS.get(icon, icon))
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(46, 46)
        badge.setStyleSheet(f"background: rgba(255,255,255,0.12); color: #67E8F9; border-radius: 23px;"
                            f"font-family: '{theme.ICON_FONT}'; font-size: 20px;")
        self.badge = badge
        hl.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("DialogTitle")
        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("DialogSub")
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setVisible(bool(subtitle))
        col.addWidget(self.title_lbl)
        col.addWidget(self.sub_lbl)
        hl.addLayout(col, 1)
        self.header_right = QHBoxLayout()
        self.header_right.setSpacing(8)
        hl.addLayout(self.header_right)
        root.addWidget(self.header)

        # body
        body_host = QWidget()
        body_host.setObjectName("DialogBody")
        self.body = QVBoxLayout(body_host)
        self.body.setContentsMargins(22, 18, 22, 18)
        self.body.setSpacing(12)
        if scroll:
            sa = QScrollArea()
            sa.setWidgetResizable(True)
            sa.setFrameShape(QFrame.NoFrame)
            sa.setWidget(body_host)
            root.addWidget(sa, 1)
        else:
            root.addWidget(body_host, 1)

        # footer
        foot = QFrame()
        foot.setObjectName("DialogFooter")
        self.footer = QHBoxLayout(foot)
        self.footer.setContentsMargins(18, 12, 18, 12)
        self.footer.setSpacing(8)
        self.footer_left = QHBoxLayout()
        self.footer_left.setSpacing(8)
        self.footer.addLayout(self.footer_left)
        self.footer.addStretch(1)
        root.addWidget(foot)
        self._restore_geometry()

    def set_title(self, title, subtitle=None):
        self.title_lbl.setText(title)
        self.setWindowTitle(title)
        if subtitle is not None:
            self.sub_lbl.setText(subtitle)
            self.sub_lbl.setVisible(bool(subtitle))

    def add_button(self, text, icon=None, kind="default", slot=None, left=False, default=False):
        b = icon_button(text, icon or "", kind=kind) if icon else QPushButton(text)
        if not icon:
            b.setObjectName({"primary": "Primary", "danger": "Danger", "dangersolid": "DangerSolid"}.get(kind, ""))
            b.setCursor(Qt.PointingHandCursor)
        b.setMinimumWidth(96)
        if slot:
            b.clicked.connect(slot)
        (self.footer_left if left else self.footer).addWidget(b)
        if default:
            b.setDefault(True)
            b.setAutoDefault(True)
        else:
            b.setAutoDefault(False)
        return b

    # geometry: remembered per dialog, clamped to the screen, centred on the parent
    def _restore_geometry(self):
        scr = (self.parentWidget().screen() if self.parentWidget() else QGuiApplication.primaryScreen()).availableGeometry()
        w, h = self._size
        if self.key:
            s = QSettings(*SETTINGS)
            v = s.value(f"dialogs/{self.key}/size")
            if v is not None:
                try:
                    w, h = int(v.width()), int(v.height())
                except Exception:
                    pass
        w = min(w, int(scr.width() * 0.94))
        h = min(h, int(scr.height() * 0.92))
        self.resize(w, h)
        par = self.parentWidget()
        if par is not None:
            c = par.window().frameGeometry().center()
        else:
            c = scr.center()
        x = max(scr.left(), min(c.x() - w // 2, scr.right() - w))
        y = max(scr.top(), min(c.y() - h // 2, scr.bottom() - h))
        self.move(x, y)

    def done(self, r):
        if self.key and not self.isMaximized():
            QSettings(*SETTINGS).setValue(f"dialogs/{self.key}/size", self.size())
        super().done(r)


# ---------------------------------------------------------------------------
# message boxes
# ---------------------------------------------------------------------------
KINDS = {
    "question": ("info", theme.ACCENT), "info": ("info", theme.ACCENT), "success": ("check", "#4ADE80"),
    "warning": ("warning", "#FBBF24"), "danger": ("delete", "#F87171"), "error": ("warning", "#F87171"),
}


class MessageDialog(AppDialog):
    def __init__(self, parent, title, text, kind="info", buttons=(("OK", "accept", "primary"),), details=None,
                 subtitle=""):
        icon, col = KINDS.get(kind, KINDS["info"])
        super().__init__(parent, title, subtitle, icon=icon, size=(520, 260), resizable=False)
        self.badge.setStyleSheet(f"background: rgba(255,255,255,0.12); color: {col}; border-radius: 23px;"
                                 f"font-family: '{theme.ICON_FONT}'; font-size: 20px;")
        self.result_key = None
        lbl = QLabel(text)
        lbl.setObjectName("MsgText")
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.RichText)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        lbl.setOpenExternalLinks(True)
        self.body.addWidget(lbl)
        if details:
            tog = QPushButton("Show details")
            tog.setObjectName("Link")
            box = QPlainTextEdit(details)
            box.setReadOnly(True)
            box.setMaximumHeight(160)
            box.hide()
            tog.clicked.connect(lambda: (box.setVisible(not box.isVisible()),
                                         tog.setText("Hide details" if box.isVisible() else "Show details"),
                                         self.adjustSize()))
            self.body.addWidget(tog, 0, Qt.AlignLeft)
            self.body.addWidget(box)
        self.body.addStretch(1)
        for i, (label, key, role) in enumerate(buttons):
            self.add_button(label, kind=role, slot=lambda _=False, k=key: self._pick(k),
                            default=(role in ("primary", "dangersolid")))
        self.setMinimumWidth(460)
        self.adjustSize()
        self.resize(max(self.width(), 500), self.height())
        self._restore_center()

    def _restore_center(self):
        par = self.parentWidget()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        c = par.window().frameGeometry().center() if par else scr.center()
        self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)

    def _pick(self, key):
        self.result_key = key
        self.accept() if key != "cancel" else self.reject()


def ask(parent, title, text, yes="Yes", no="Cancel", kind="question", danger=False) -> bool:
    d = MessageDialog(parent, title, text, kind="danger" if danger else kind,
                      buttons=((no, "cancel", "default"), (yes, "yes", "dangersolid" if danger else "primary")))
    d.exec()
    return d.result_key == "yes"


def info(parent, title, text, kind="info", details=None):
    d = MessageDialog(parent, title, text, kind=kind, buttons=(("OK", "ok", "primary"),), details=details)
    d.exec()


def choice(parent, title, text, options, kind="question") -> str | None:
    """options: list of (key, label, role). Returns key or None when cancelled."""
    d = MessageDialog(parent, title, text, kind=kind, buttons=tuple((l, k, r) for k, l, r in options))
    d.exec()
    return d.result_key if d.result_key != "cancel" else None


# ---------------------------------------------------------------------------
# background worker helper
# ---------------------------------------------------------------------------
class Worker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args

    def run(self):
        # Cyclic garbage collection must never run in a worker thread: it could finalise Qt objects
        # that belong to the GUI thread (crash). Pause it for the duration of the job.
        import gc
        was = gc.isenabled()
        gc.disable()
        try:
            self.finished.emit(self.fn(self, *self.args))
        except Exception as e:  # noqa: BLE001
            import traceback
            self.failed.emit(f"{e}\n\n{traceback.format_exc()}")
        finally:
            if was:
                gc.enable()


class _Relay(QObject):
    """Lives in the GUI thread so worker signals are delivered (queued) to the GUI thread."""
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)


def run_in_thread(owner, fn, *args, on_done=None, on_fail=None, on_progress=None):
    th = QThread(owner)
    wk = Worker(fn, *args)
    relay = _Relay(owner)
    wk.moveToThread(th)
    th.started.connect(wk.run)
    wk.progress.connect(relay.progress)
    wk.finished.connect(relay.finished)
    wk.failed.connect(relay.failed)
    if on_progress:
        relay.progress.connect(on_progress)
    if on_done:
        relay.finished.connect(on_done)
    if on_fail:
        relay.failed.connect(on_fail)
    wk.finished.connect(th.quit)
    wk.failed.connect(th.quit)
    owner._threads = getattr(owner, "_threads", []) + [(th, wk, relay)]
    th.start()
    return th


# ---------------------------------------------------------------------------
# Import wizard
# ---------------------------------------------------------------------------
def _read_job(worker, path):
    worker.progress.emit(0, 0, "Reading workbook…")
    return importer.read_workbook(path)


def _import_job(worker, db_path, res, mode, include_reg, user):
    from . import db as dbm
    dbm.ACTIVE_USER = user
    db = dbm.Database(db_path)
    try:
        rows = res.tracker_rows
        added = updated = 0
        total = len(rows) + (1 if include_reg else 0)
        if mode == "replace":
            db.delete_all_vos()
            for i, r in enumerate(rows):
                db.insert_vo(r, log=False, commit=False)
                added += 1
                if i % 10 == 0:
                    worker.progress.emit(i, total, f"Importing VO {i + 1} of {len(rows)}")
        else:
            idx = db.match_index()
            for i, r in enumerate(rows):
                mid = idx.get(db._match_key(r))
                if mid:
                    if db.update_vo(mid, r, commit=False):
                        updated += 1
                else:
                    idx[db._match_key(r)] = db.insert_vo(r, log=False, commit=False)
                    added += 1
                if i % 10 == 0:
                    worker.progress.emit(i, total, f"Merging VO {i + 1} of {len(rows)}")
        reg = 0
        if include_reg:
            worker.progress.emit(len(rows), total, "Archiving register sheets…")
            for y, rr in res.registers.items():
                db.replace_register_year(y, rr, commit=False)
                reg += len(rr)
        db.sync_contracts_from_vos()
        db._log(None, "Imported", f"{os.path.basename(res.path)}: {added} added, {updated} updated, {reg} register rows")
        db.conn.commit()
        worker.progress.emit(total, total, "Done")
        return added, updated, reg
    finally:
        db.close()


class ImportWizard(AppDialog):
    def __init__(self, main, path=None):
        super().__init__(main, "Import from Excel", "Bring VOs from your existing workbook into WSP VO Management System",
                         icon="import", key="import", size=(900, 640))
        self.main = main
        self.res = None
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)

        # page 0 – choose
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        c = Card("1 · Choose the workbook", "Supports .xlsm and .xlsx. WSP VO Management System reads the tracker sheet (header "
                 "'VO Received by WSP Date' in A1, e.g. '26 Variation') and every yearly 'VO REGISTER' sheet.")
        row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Select an Excel workbook…")
        self.path_edit.setReadOnly(True)
        br = icon_button("Browse…", "folder")
        br.clicked.connect(self._browse)
        row.addWidget(self.path_edit, 1)
        row.addWidget(br)
        c.lay.addLayout(row)
        self.read_bar = QProgressBar()
        self.read_bar.setRange(0, 0)
        self.read_bar.hide()
        self.read_lbl = QLabel()
        self.read_lbl.setObjectName("Muted")
        c.lay.addWidget(self.read_bar)
        c.lay.addWidget(self.read_lbl)
        l0.addWidget(c)
        l0.addStretch(1)
        self.stack.addWidget(p0)

        # page 1 – preview + options
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setWordWrap(True)
        sc = Card("2 · Preview")
        sc.lay.addWidget(self.summary)
        self.preview = DataTable([("received_date", "Received", "date"), ("project", "Project", "text"),
                                  ("vo_no", "VO No.", "text"), ("vo_type", "Type", "text"),
                                  ("vo_type_no", "Type No.", "text"), ("subject", "Subject", "text"),
                                  ("amt_lkr", "Amount (LKR)", "money"), ("_status", "Status", "status")],
                                 totals=False, stretch_key="subject")
        self.preview.setMinimumHeight(220)
        sc.lay.addWidget(self.preview, 1)
        l1.addWidget(sc, 1)
        oc = Card("3 · How should the data be imported?")
        self.rb_merge = QRadioButton("Merge – update VOs that already exist and add new ones (recommended)")
        self.rb_replace = QRadioButton("Replace – delete all current VOs and history, then import")
        self.rb_merge.setChecked(True)
        self.cb_reg = QCheckBox("Also import the yearly 'VO REGISTER' sheets into the Register Archive")
        self.cb_reg.setChecked(True)
        for w in (self.rb_merge, self.rb_replace, self.cb_reg):
            oc.lay.addWidget(w)
        self.warn = Banner("warn")
        oc.lay.addWidget(self.warn)
        self.rb_replace.toggled.connect(lambda on: self.warn.set_items(
            "Replace removes existing data", ["All current VOs and their change history will be deleted first.",
                                              "Tip: take a backup from Data & Settings before replacing."]) if on else self.warn.hide())
        l1.addWidget(oc)
        self.stack.addWidget(p1)

        # page 2 – progress / result
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        pc = Card("Importing…")
        self.run_bar = QProgressBar()
        self.run_bar.setFixedHeight(14)
        self.run_lbl = QLabel()
        self.run_lbl.setObjectName("Muted")
        self.result = QLabel()
        self.result.setTextFormat(Qt.RichText)
        self.result.setWordWrap(True)
        pc.lay.addWidget(self.run_bar)
        pc.lay.addWidget(self.run_lbl)
        pc.lay.addWidget(self.result)
        self.pc = pc
        l2.addWidget(pc)
        l2.addStretch(1)
        self.stack.addWidget(p2)

        self.b_back = self.add_button("Back", "left", slot=lambda: self.stack.setCurrentIndex(0), left=True)
        self.b_cancel = self.add_button("Cancel", slot=self.reject)
        self.b_next = self.add_button("Import", "import", kind="primary", slot=self._start, default=True)
        self._update_buttons()
        self.stack.currentChanged.connect(lambda *_: self._update_buttons())
        if path:
            self._load(path)

    def done(self, r):
        for th, *_ in getattr(self, "_threads", []):
            if th.isRunning():
                th.quit()
                th.wait(30000)
        super().done(r)

    def _update_buttons(self):
        i = self.stack.currentIndex()
        self.b_back.setVisible(i == 1)
        self.b_next.setVisible(i == 1)
        self.b_next.setEnabled(self.res is not None and bool(self.res.tracker_rows or self.res.registers))

    def _browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select the VO Excel workbook", os.path.expanduser("~"),
                                           "Excel workbooks (*.xlsm *.xlsx)")
        if p:
            self._load(p)

    def _load(self, path):
        self.path_edit.setText(path)
        self.read_bar.show()
        self.read_lbl.setText("Reading the workbook – large files can take a few seconds…")
        run_in_thread(self, _read_job, path, on_done=self._loaded, on_fail=self._failed)

    def _failed(self, msg):
        self.read_bar.hide()
        self.read_lbl.setText("")
        info(self, "Could not read the workbook", "The file could not be read. Is it open and locked, or damaged?",
             kind="error", details=msg)

    def _loaded(self, res):
        self.read_bar.hide()
        res.path = self.path_edit.text()
        self.res = res
        rows = [logic.enrich(dict(r)) for r in res.tracker_rows]
        self.preview.set_rows(rows)
        reg = ", ".join(f"{y}: {len(r)}" for y, r in sorted(res.registers.items())) or "none found"
        warn = f"<br><span style='color:{theme.WARNING}'>{'<br>'.join(res.warnings)}</span>" if res.warnings else ""
        self.summary.setText(
            f"<b style='font-size:12pt'>{len(res.tracker_rows)}</b> Variation Orders found in "
            f"<b>{', '.join(res.tracker_sheets) or '–'}</b> · Register archive: {reg} · "
            f"Database currently holds <b>{self.main.db.count()}</b> VOs.{warn}")
        self.cb_reg.setEnabled(bool(res.registers))
        self.stack.setCurrentIndex(1)
        self._update_buttons()

    def _start(self):
        mode = "replace" if self.rb_replace.isChecked() else "merge"
        if mode == "replace" and not ask(self, "Replace all data?",
                                         "All existing VOs and their history will be deleted and replaced by the "
                                         "workbook data. This cannot be undone.", yes="Replace", danger=True):
            return
        self.stack.setCurrentIndex(2)
        self.b_cancel.setEnabled(False)
        self.run_bar.setRange(0, 0)
        from . import db as dbm
        run_in_thread(self, _import_job, self.main.db.path, self.res, mode, self.cb_reg.isChecked() and bool(self.res.registers),
                      dbm.current_user(), on_progress=self._prog, on_done=self._done, on_fail=self._run_failed)

    def _prog(self, i, n, text):
        if n:
            self.run_bar.setRange(0, n)
            self.run_bar.setValue(i)
        self.run_lbl.setText(text)

    def _done(self, r):
        added, updated, reg = r
        self.pc.title_lbl and self.pc.title_lbl.setText("Import complete")
        self.run_bar.setRange(0, 1)
        self.run_bar.setValue(1)
        self.run_lbl.setText("")
        self.result.setText(f"<span style='font-size:12pt'>✔ <b>{added}</b> VOs added · <b>{updated}</b> updated"
                            f" · <b>{reg}</b> register entries archived.</span><br>"
                            f"<span style='color:{theme.MUTED}'>Contracts were created automatically for every contract "
                            f"number – add their original values on the Contracts page to calculate cumulative %.</span>")
        self.b_cancel.setEnabled(True)
        self.b_cancel.setText("Close")
        self.b_cancel.clicked.disconnect()
        self.b_cancel.clicked.connect(self.accept)
        self.main.reload()

    def _run_failed(self, msg):
        self.b_cancel.setEnabled(True)
        info(self, "Import failed", "Something went wrong while importing. No partial changes were committed.",
             kind="error", details=msg)


# ---------------------------------------------------------------------------
# Name clean-up
# ---------------------------------------------------------------------------
class NameCleanupDialog(AppDialog):
    FIELDS = [("project", "Project"), ("location", "Location"), ("contractor", "Contractor"),
              ("contract_no", "Contract No."), ("vo_type", "VO Type")]

    def __init__(self, main):
        super().__init__(main, "Clean up names", "Merge different spellings of the same name so charts and "
                         "filters stay accurate", icon="merge", key="cleanup", size=(860, 600))
        self.main = main
        top = QHBoxLayout()
        top.addWidget(QLabel("Field:"))
        self.field = QComboBox()
        for k, l in self.FIELDS:
            self.field.addItem(l, k)
        top.addWidget(self.field)
        top.addStretch(1)
        self.hint = QLabel()
        self.hint.setObjectName("Muted")
        top.addWidget(self.hint)
        self.body.addLayout(top)
        row = QHBoxLayout()
        left = Card("Suggested duplicates", "Names that differ only by case, spaces or punctuation.")
        self.groups = QListWidget()
        left.lay.addWidget(self.groups)
        right = Card("All values", "Tick two or more values to merge, then choose the correct name below.")
        self.values = QListWidget()
        right.lay.addWidget(self.values)
        row.addWidget(left, 1)
        row.addWidget(right, 1)
        self.body.addLayout(row, 1)
        bot = QHBoxLayout()
        bot.addWidget(QLabel("Merge ticked values into:"))
        self.target = QComboBox()
        self.target.setEditable(True)
        self.target.setMinimumWidth(320)
        bot.addWidget(self.target, 1)
        self.body.addLayout(bot)
        self.add_button("Close", slot=self.accept)
        self.b_merge = self.add_button("Merge selected", "merge", kind="primary", slot=self._merge)
        if not main.can_edit():
            self.b_merge.setEnabled(False)
        self.field.currentIndexChanged.connect(self._load)
        self.groups.itemClicked.connect(self._pick_group)
        self.values.itemChanged.connect(self._sync_target)
        self._load()

    def _load(self):
        key = self.field.currentData()
        counts = self.main.db.value_counts(key)
        self.counts = counts
        self.values.blockSignals(True)
        self.values.clear()
        for v, n in counts.items():
            it = QListWidgetItem(f"{v}   ({n})")
            it.setData(Qt.UserRole, v)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.values.addItem(it)
        self.values.blockSignals(False)
        self.groups.clear()
        gs = logic.similar_groups(counts)
        for g in gs:
            it = QListWidgetItem("  ⟷  ".join(f"{v} ({counts[v]})" for v in g))
            it.setData(Qt.UserRole, g)
            it.setIcon(glyph_icon("merge", theme.WARNING))
            self.groups.addItem(it)
        if not gs:
            self.groups.addItem("No obvious duplicates found 🎉")
        self.hint.setText(f"{len(counts)} distinct values · {len(gs)} suggested group(s)")
        self._sync_target()

    def _pick_group(self, it):
        g = it.data(Qt.UserRole)
        if not g:
            return
        for i in range(self.values.count()):
            v = self.values.item(i)
            v.setCheckState(Qt.Checked if v.data(Qt.UserRole) in g else Qt.Unchecked)
        self.target.setCurrentText(g[0])

    def _checked(self):
        return [self.values.item(i).data(Qt.UserRole) for i in range(self.values.count())
                if self.values.item(i).checkState() == Qt.Checked]

    def _sync_target(self, *_):
        cur = self.target.currentText()
        self.target.clear()
        vals = sorted(self._checked(), key=lambda v: -self.counts.get(v, 0))
        self.target.addItems(vals)
        if cur in vals:
            self.target.setCurrentText(cur)

    def _merge(self):
        vals = self._checked()
        new = self.target.currentText().strip()
        if len(vals) < 2 and not (len(vals) == 1 and new and new != vals[0]):
            info(self, "Select values", "Tick at least two values to merge (or one value to rename).", kind="warning")
            return
        n = sum(self.counts.get(v, 0) for v in vals)
        if not ask(self, "Merge names", f"Change <b>{n}</b> VO(s) from<br>{'<br>'.join('• ' + v for v in vals)}"
                   f"<br>to <b>{new}</b>?", yes="Merge"):
            return
        changed = self.main.db.rename_values(self.field.currentData(), vals, new)
        self.main.reload()
        self._load()
        self.main.toast(f"Merged names – {changed} VO(s) updated")


# ---------------------------------------------------------------------------
# Contract editor
# ---------------------------------------------------------------------------
class ContractDialog(AppDialog):
    def __init__(self, main, contract: dict | None, summary: dict | None = None):
        c = contract or {}
        super().__init__(main, "Edit Contract" if c.get("id") else "New Contract",
                         c.get("contract_no") or "Original contract value is used to calculate cumulative % increase",
                         icon="contract", key="contract", size=(720, 600))
        self.main = main
        self.c = c
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setVerticalSpacing(10)
        form.setHorizontalSpacing(14)
        self.f = {}
        for key, label in (("contract_no", "Contract No."), ("project", "Project"), ("location", "Location"),
                           ("contractor", "Contractor (M/s)")):
            cb = QComboBox()
            cb.setEditable(True)
            cb.addItem("")
            cb.addItems(main.db.distinct(key))
            cb.setCurrentText(c.get(key) or "")
            self.f[key] = cb
            form.addRow(label, cb)
        from .vo_dialog import NumberEdit
        self.f["original_value"] = NumberEdit("Original contract sum (incl. contingencies if applicable)")
        self.f["original_value"].set_value(logic.to_num(c.get("original_value")))
        form.addRow("Original value", self.f["original_value"])
        cur = QComboBox()
        cur.addItems(["LKR", "USD", "JPY", "EUR"])
        cur.setCurrentText(c.get("currency") or "LKR")
        self.f["currency"] = cur
        form.addRow("Currency", cur)
        for key, label in (("start_date", "Commencement date"), ("completion_date", "Completion date")):
            df = DateField()
            df.set_value(c.get(key))
            self.f[key] = df
            form.addRow(label, df)
        notes = QPlainTextEdit(c.get("notes") or "")
        notes.setMaximumHeight(90)
        self.f["notes"] = notes
        form.addRow("Notes", notes)
        card = Card()
        card.lay.addLayout(form)
        self.body.addWidget(card)
        if summary:
            s = Card("Variation summary")
            pct = summary.get("cum_pct")
            col = theme.DANGER if summary.get("_ministry") else theme.SUCCESS
            s.lay.addWidget(QLabel(
                f"{summary['vo_count']} VO(s) · approved LKR {logic.fmt_money(summary['approved_value'])} · "
                f"pending LKR {logic.fmt_money(summary['pending_value'])}<br>"
                f"Cumulative increase: <b style='color:{col}'>{'–' if pct is None else f'{pct:.2f}%'}</b>"
                f" (limit {logic.MINISTRY_PCT}%)"))
            self.body.addWidget(s)
        self.body.addStretch(1)
        if c.get("id") and main.can_edit():
            self.add_button("Delete", "delete", kind="danger", slot=self._delete, left=True)
        self.add_button("Cancel", slot=self.reject)
        sb = self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        sb.setEnabled(main.can_edit())

    def _save(self):
        d = {"id": self.c.get("id")}
        for k, w in self.f.items():
            if isinstance(w, QComboBox):
                d[k] = w.currentText().strip() or None
            elif isinstance(w, DateField):
                d[k] = w.value()
            elif isinstance(w, QPlainTextEdit):
                d[k] = w.toPlainText().strip() or None
            else:
                d[k] = w.value()
        if not d.get("contract_no"):
            info(self, "Contract number needed", "Please enter the contract number.", kind="warning")
            return
        try:
            self.main.db.save_contract(d)
        except Exception as e:  # noqa: BLE001
            info(self, "Could not save", str(e), kind="error")
            return
        self.accept()

    def _delete(self):
        if ask(self, "Delete contract", "Remove this contract record? VOs are not affected.", yes="Delete", danger=True):
            self.main.db.delete_contract(self.c["id"])
            self.accept()


# ---------------------------------------------------------------------------
# Users & login
# ---------------------------------------------------------------------------
class UserEditDialog(AppDialog):
    def __init__(self, parent, db, user=None):
        u = user or {}
        super().__init__(parent, "Edit user" if u.get("id") else "Add user", "Admins manage users and settings · "
                         "Editors change VOs · Viewers can only look", icon="user", size=(560, 460), resizable=False)
        self.db, self.u = db, u
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.username = QLineEdit(u.get("username") or "")
        self.full = QLineEdit(u.get("full_name") or "")
        self.role = QComboBox()
        from .db import ROLES
        self.role.addItems(ROLES)
        self.role.setCurrentText(u.get("role") or "Editor")
        self.active = QCheckBox("Account active")
        self.active.setChecked(bool(u.get("active", 1)))
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        if u.get("id"):
            self.pw1.setPlaceholderText("Leave blank to keep the current password")
        form.addRow("User name", self.username)
        form.addRow("Full name", self.full)
        form.addRow("Role", self.role)
        form.addRow("", self.active)
        form.addRow("Password", self.pw1)
        form.addRow("Confirm password", self.pw2)
        card = Card()
        card.lay.addLayout(form)
        self.body.addWidget(card)
        self.body.addStretch(1)
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save", "save", kind="primary", slot=self._save, default=True)

    def _save(self):
        if not self.username.text().strip():
            info(self, "User name needed", "Please enter a user name.", kind="warning")
            return
        if self.pw1.text() != self.pw2.text():
            info(self, "Passwords differ", "The two passwords do not match.", kind="warning")
            return
        if not self.u.get("id") and len(self.pw1.text()) < 6:
            info(self, "Password too short", "Use at least 6 characters.", kind="warning")
            return
        try:
            self.db.save_user({"id": self.u.get("id"), "username": self.username.text(), "full_name": self.full.text(),
                               "role": self.role.currentText(), "active": self.active.isChecked()},
                              self.pw1.text() or None)
        except Exception as e:  # noqa: BLE001
            info(self, "Could not save user", str(e), kind="error")
            return
        self.accept()


class UsersDialog(AppDialog):
    def __init__(self, main):
        super().__init__(main, "Users & Access", "When at least one active user exists, WSP VO Management System asks everyone to "
                         "sign in. With no users, sign-in is off and anyone can make changes.",
                         icon="admin", key="users", size=(820, 560))
        self.main = main
        self.table = DataTable([("username", "User name", "text"), ("full_name", "Full name", "text"),
                                ("role", "Role", "text"), ("active_txt", "Status", "text"),
                                ("last_login", "Last sign-in", "text")], totals=False, stretch_key="full_name",
                               empty_title="No users yet", empty_text="Add an Admin user to switch on sign-in.")
        self.table.activated.connect(lambda r: self._edit(r))
        self.body.addWidget(self.table, 1)
        note = Banner("info")
        note.set_text("Sign-in controls who can change data inside WSP VO Management System. It does not encrypt the database file – "
                      "protect the shared folder with Windows permissions as well.")
        self.body.addWidget(note)
        self.add_button("Add user", "add", slot=lambda: self._edit(None), left=True)
        self.add_button("Edit", "edit", slot=lambda: self._sel() and self._edit(self._sel()), left=True)
        self.add_button("Delete", "delete", kind="danger", slot=self._delete, left=True)
        self.add_button("Close", kind="primary", slot=self.accept, default=True)
        self._load()

    def _sel(self):
        s = self.table.selected_rows()
        return s[0] if s else None

    def _load(self):
        rows = self.main.db.list_users()
        for r in rows:
            r["active_txt"] = "Active" if r["active"] else "Disabled"
            r["last_login"] = (r.get("last_login") or "").replace("T", " ")
        self.table.set_rows(rows)

    def _edit(self, u):
        if not self.main.db.users_enabled() and u is None:
            info(self, "First user", "The first user you add should be an <b>Admin</b>. After saving, WSP VO Management System will ask "
                 "for sign-in the next time it starts.")
        d = UserEditDialog(self, self.main.db, u)
        if d.exec():
            self._load()

    def _delete(self):
        u = self._sel()
        if not u:
            return
        admins = [x for x in self.main.db.list_users() if x["role"] == "Admin" and x["active"]]
        if u["role"] == "Admin" and len(admins) == 1 and len(self.main.db.list_users()) > 1:
            info(self, "Keep an Admin", "You cannot delete the last Admin while other users exist.", kind="warning")
            return
        if ask(self, "Delete user", f"Delete user <b>{u['username']}</b>?", yes="Delete", danger=True):
            self.main.db.delete_user(u["id"])
            self._load()


class LoginDialog(AppDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent, f"Sign in to {theme.APP_NAME}", f"{theme.ORG_NAME}", icon="lock",
                         size=(520, 400), resizable=False)
        self.db = db
        self.user = None
        logo = QLabel()
        logo.setPixmap(app_logo_pixmap(64))
        logo.setAlignment(Qt.AlignCenter)
        self.body.addWidget(logo)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.username = QLineEdit(QSettings(*SETTINGS).value("last_user", "") or "")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow("User name", self.username)
        form.addRow("Password", self.password)
        self.body.addLayout(form)
        self.err = QLabel()
        self.err.setStyleSheet(f"color: {theme.DANGER}; font-weight: 600;")
        self.body.addWidget(self.err)
        self.body.addStretch(1)
        self.add_button("Exit", slot=self.reject)
        self.add_button("Sign in", "lock", kind="primary", slot=self._login, default=True)
        (self.password if self.username.text() else self.username).setFocus()

    def _login(self):
        u = self.db.verify_user(self.username.text(), self.password.text())
        if not u:
            self.err.setText("Incorrect user name or password.")
            self.password.selectAll()
            self.password.setFocus()
            return
        QSettings(*SETTINGS).setValue("last_user", u["username"])
        self.user = u
        self.accept()
