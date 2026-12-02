from __future__ import annotations

import os
import subprocess
from datetime import date, datetime

from PySide6.QtCore import QSettings, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from .. import db as dbm
from .. import exporter, logic, notifications, reports, theme, updater, webreport
from ..dialogs import NameCleanupDialog, UsersDialog, ask, info
from ..widgets import SETTINGS, Card, app_logo_pixmap, glyph_label, icon_button, scroll_page


def card(icon, color, title, text):
    c = Card()
    h = QHBoxLayout()
    h.addWidget(glyph_label(icon, color, 22))
    t = QLabel(title)
    t.setObjectName("CardTitle")
    h.addWidget(t)
    h.addStretch(1)
    c.lay.addLayout(h)
    if text:
        d = QLabel(text)
        d.setWordWrap(True)
        d.setStyleSheet(f"color: {theme.TEXT_2};")
        c.lay.addWidget(d)
    return c


def row(*widgets, stretch=True):
    h = QHBoxLayout()
    for w in widgets:
        h.addWidget(w)
    if stretch:
        h.addStretch(1)
    return h


def path_label():
    l = QLabel()
    l.setWordWrap(True)
    l.setTextInteractionFlags(Qt.TextSelectableByMouse)
    l.setStyleSheet(f"background: {theme.CARD_2}; border: 1px solid {theme.BORDER}; border-radius: 6px; padding: 7px;"
                    "font-family: Consolas;")
    return l


class SettingsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        outer, sa, body, lay = scroll_page()
        self.sa = sa
        self._loading = False
        QVBoxLayout(self).addWidget(outer)
        self.layout().setContentsMargins(0, 0, 0, 0)
        g = QGridLayout()
        g.setSpacing(16)

        c_imp = card("import", theme.PRIMARY, "Import from Excel",
                     "Load VOs from your workbook (.xlsm / .xlsx) with a preview. Merge updates matching VOs and adds new "
                     "ones; Replace starts fresh. Runs in the background with a progress bar.")
        self.b_import = icon_button("Import Excel workbook…", "import", primary=True)
        self.b_import.clicked.connect(lambda: self.main.import_excel())
        c_imp.lay.addLayout(row(self.b_import))

        c_rep = card("doc", theme.SUCCESS, "Reports",
                     "Full Excel report rebuilds every sheet the old macros produced, with charts. The PDF management "
                     "report includes the dashboard and all action lists.")
        b1 = icon_button("Full Excel report…", "export", primary=True)
        b1.clicked.connect(self.full_report)
        b2 = icon_button("Tracker (Excel layout)…", "export")
        b2.setToolTip("All VOs in the same columns as the original '26 Variation' sheet")
        b2.clicked.connect(self.tracker_export)
        b3 = icon_button("Management report (PDF)…", "doc")
        b3.clicked.connect(self.pdf_report)
        b4 = icon_button("E-mail summary (Outlook)", "mail")
        b4.clicked.connect(self.email_summary)
        c_rep.lay.addLayout(row(b1, b2))
        c_rep.lay.addLayout(row(b3, b4))

        c_web = card("globe", theme.INFO, "Web dashboard (for management)",
                     "Publishes a read-only dashboard page to a shared folder. Anyone can open it in a browser – no "
                     "installation needed. It can update automatically whenever data changes.")
        self.web_path = path_label()
        c_web.lay.addWidget(self.web_path)
        self.web_auto = QCheckBox("Publish automatically after every change")
        bw1 = icon_button("Choose folder…", "folder")
        bw1.clicked.connect(self.choose_web)
        bw2 = icon_button("Publish now", "globe", primary=True)
        bw2.clicked.connect(lambda: self.main.publish_web(show=True))
        bw3 = icon_button("Open in browser", "open")
        bw3.clicked.connect(self.open_web)
        c_web.lay.addWidget(self.web_auto)
        c_web.lay.addLayout(row(bw1, bw2, bw3))
        self.web_auto.toggled.connect(lambda on: self.main.db.set_meta("web_auto", "1" if on else "0"))

        c_db = card("folder", theme.INDIGO, "Database",
                    "All data lives in one database file. Put it in a shared network folder so the whole section works "
                    "on the same data – WSP VO Management System notices changes made on other PCs and refreshes automatically.")
        self.db_path = path_label()
        c_db.lay.addWidget(self.db_path)
        bd = [icon_button(t, i) for t, i in (("Open / switch…", "folder"), ("Create new…", "add"), ("Show in Explorer", "search"))]
        bd[0].clicked.connect(self.switch_db)
        bd[1].clicked.connect(self.new_db)
        bd[2].clicked.connect(self.reveal)
        c_db.lay.addLayout(row(*bd))

        c_bk = card("save", theme.WARNING, "Backup & Restore",
                    "WSP VO Management System takes an automatic backup every day when it closes and keeps the last 7. You can also back up "
                    "manually or restore.")
        self.last_backup = QLabel()
        self.last_backup.setObjectName("CardHint")
        self.last_backup.setWordWrap(True)
        c_bk.lay.addWidget(self.last_backup)
        bk = icon_button("Backup now…", "save", primary=True)
        bk.clicked.connect(self.backup)
        self.b_restore = icon_button("Restore…", "history")
        self.b_restore.clicked.connect(self.restore)
        bo = icon_button("Open backups folder", "folder")
        bo.clicked.connect(lambda: self._open_folder(self.main.db.backups_dir))
        self.b_clear = icon_button("Clear all VO data…", "delete", danger=True)
        self.b_clear.clicked.connect(self.clear_all)
        c_bk.lay.addLayout(row(bk, self.b_restore, bo))
        c_bk.lay.addLayout(row(self.b_clear))

        c_dq = card("merge", theme.TEAL, "Data quality", "")
        self.dq = QLabel()
        self.dq.setTextFormat(Qt.RichText)
        self.dq.setWordWrap(True)
        c_dq.lay.addWidget(self.dq)
        bq1 = icon_button("Clean up names…", "merge", primary=True)
        bq1.clicked.connect(lambda: NameCleanupDialog(self.main).exec())
        bq2 = icon_button("Show date warnings", "warning")
        bq2.clicked.connect(lambda: (self.main.go("queues"), self.main.pages["queues"].show_queue("issues")))
        bq3 = icon_button("Contracts", "contract")
        bq3.clicked.connect(lambda: self.main.go("contracts"))
        c_dq.lay.addLayout(row(bq1, bq2, bq3))

        c_pref = card("settings", theme.PURPLE, "Preferences",
                      "Limits are shared by everyone using this database (Admins only). Theme is per PC.")
        pg = QGridLayout()
        pg.setHorizontalSpacing(12)
        pg.setVerticalSpacing(8)
        self.overdue = QSpinBox()
        self.overdue.setRange(10, 720)
        self.overdue.setSuffix(" days")
        self.ministry = QDoubleSpinBox()
        self.ministry.setRange(0.5, 100)
        self.ministry.setDecimals(2)
        self.ministry.setSuffix(" %")
        self.theme_cb = QComboBox()
        self.theme_cb.addItems(["Light", "Dark"])
        pg.addWidget(QLabel("Overdue after"), 0, 0)
        pg.addWidget(self.overdue, 0, 1)
        pg.addWidget(QLabel("Ministry referral above"), 1, 0)
        pg.addWidget(self.ministry, 1, 1)
        pg.addWidget(QLabel("Theme"), 2, 0)
        pg.addWidget(self.theme_cb, 2, 1)
        pg.setColumnStretch(2, 1)
        c_pref.lay.addLayout(pg)
        self.b_save_lim = icon_button("Apply limits", "accept")
        self.b_save_lim.clicked.connect(self.save_limits)
        c_pref.lay.addLayout(row(self.b_save_lim))
        self.theme_cb.activated.connect(lambda i: self.main.set_theme("dark" if i == 1 else "light"))

        self.c_notify = c_nt = card("bell", theme.DANGER, "Notifications",
                                    "Reminders at the important times – shown under the bell at the top and as Windows "
                                    "pop-ups. Settings are per PC.")
        self.n_popups = QCheckBox("Show Windows pop-up notifications")
        self.n_digest = QCheckBox("Daily summary at")
        self.n_time = QTimeEdit()
        self.n_time.setDisplayFormat("HH:mm")
        self.n_soon = QSpinBox()
        self.n_soon.setRange(0, 60)
        self.n_soon.setSuffix(" days before")
        self.n_soon.setSpecialValueText("Off")
        self.n_stuck = QSpinBox()
        self.n_stuck.setRange(0, 180)
        self.n_stuck.setSuffix(" days")
        self.n_stuck.setSpecialValueText("Off")
        ng = QGridLayout()
        ng.setHorizontalSpacing(12)
        ng.setVerticalSpacing(6)
        ng.addWidget(self.n_popups, 0, 0, 1, 3)
        ng.addWidget(self.n_digest, 1, 0)
        ng.addWidget(self.n_time, 1, 1)
        ng.addWidget(QLabel("Warn before a VO becomes overdue"), 2, 0)
        ng.addWidget(self.n_soon, 2, 1)
        ng.addWidget(QLabel("Remind when a file waits at PMU / QS over"), 3, 0)
        ng.addWidget(self.n_stuck, 3, 1)
        ng.setColumnStretch(2, 1)
        c_nt.lay.addLayout(ng)
        tell = QLabel("Tell me when…")
        tell.setStyleSheet(f"color: {theme.MUTED}; font-weight: 600; margin-top: 4px;")
        c_nt.lay.addWidget(tell)
        cg = QGridLayout()
        cg.setHorizontalSpacing(12)
        cg.setVerticalSpacing(4)
        self.n_cats = {}
        for i, (k, lbl) in enumerate(notifications.CATS):
            cb = QCheckBox(lbl)
            self.n_cats[k] = cb
            cg.addWidget(cb, i // 2, i % 2)
            cb.toggled.connect(self._save_notify)
        c_nt.lay.addLayout(cg)
        bn1 = icon_button("Show notifications", "bell", primary=True)
        bn1.clicked.connect(lambda: self.main.open_notifications())
        bn2 = icon_button("Send a test pop-up", "info")
        bn2.clicked.connect(lambda: self.main.notifier.test_popup())
        c_nt.lay.addLayout(row(bn1, bn2))
        for w in (self.n_popups, self.n_digest):
            w.toggled.connect(self._save_notify)
        self.n_time.timeChanged.connect(self._save_notify)
        self.n_soon.valueChanged.connect(self._save_notify)
        self.n_stuck.valueChanged.connect(self._save_notify)

        c_users = card("admin", theme.DANGER, "Users & Access",
                       "Optional sign-in with roles: Admin (everything), Editor (change VOs), Viewer (read-only).")
        self.users_lbl = QLabel()
        self.users_lbl.setTextFormat(Qt.RichText)
        self.users_lbl.setWordWrap(True)
        c_users.lay.addWidget(self.users_lbl)
        self.b_users = icon_button("Manage users…", "user", primary=True)
        self.b_users.clicked.connect(lambda: (UsersDialog(self.main).exec(), self.refresh()))
        self.b_signout = icon_button("Sign out", "lock")
        self.b_signout.clicked.connect(self.main.sign_out)
        c_users.lay.addLayout(row(self.b_users, self.b_signout))

        c_up = card("update", theme.ACCENT, "Updates",
                    "Put new 'WSP VO Management System Setup x.y.z.exe' installers in a shared folder – every PC is offered the update "
                    "automatically when WSP VO Management System starts.")
        self.up_path = path_label()
        c_up.lay.addWidget(self.up_path)
        self.b_up_folder = icon_button("Choose folder…", "folder")
        self.b_up_folder.clicked.connect(self.choose_update)
        bu = icon_button("Check now", "sync", primary=True)
        bu.clicked.connect(lambda: self.main.check_updates(quiet=False))
        c_up.lay.addLayout(row(self.b_up_folder, bu))

        cards = [c_imp, c_rep, c_web, c_db, c_bk, c_dq, c_pref, c_nt, c_users, c_up]
        for i, c in enumerate(cards):
            c.lay.addStretch(1)             # keep each card's content at the top when its row is taller
            g.addWidget(c, i // 2, i % 2)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)

        about = Card()
        al = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(app_logo_pixmap(84))
        al.addWidget(logo)
        txt = QLabel(f"<div style='font-size:16pt; font-weight:700; color:{theme.TITLE}'>{theme.APP_NAME}"
                     f" <span style='font-size:10pt; color:{theme.MUTED}'>v{theme.VERSION}</span></div>"
                     f"<div style='color:{theme.LINK}; font-weight:600'>{theme.APP_TAGLINE}</div>"
                     f"<div style='color:{theme.MUTED}'>{theme.ORG_NAME} ({theme.ORG_SHORT}) · WSP Section</div>"
                     f"<div style='color:{theme.FAINT}; font-size:8.5pt; margin-top:6px'>Keyboard: Ctrl+N new VO · Ctrl+F search · "
                     "F5 refresh · Ctrl+S save in a VO · Alt+←/→ previous/next VO</div>"
                     f"<div style='color:{theme.MUTED}; font-size:8.5pt; margin-top:8px'>"
                     "Developed by Eng. Imantha Dilshan</div>")
        txt.setTextFormat(Qt.RichText)
        al.addWidget(txt, 1)
        about.lay.addLayout(al)
        lay.addWidget(about)
        lay.addStretch(1)

    # ------------------------------------------------------------------ notifications
    def _load_notify(self):
        cfg = notifications.load_cfg()
        self._loading = True
        try:
            self.n_popups.setChecked(cfg["popups"])
            self.n_digest.setChecked(cfg["digest"])
            t = QTime.fromString(cfg["digest_time"], "HH:mm")
            self.n_time.setTime(t if t.isValid() else QTime(8, 30))
            self.n_soon.setValue(cfg["soon_days"])
            self.n_stuck.setValue(cfg["stuck_days"])
            for k, cb in self.n_cats.items():
                cb.setChecked(cfg["cats"].get(k, True))
            self.n_time.setEnabled(cfg["digest"])
        finally:
            self._loading = False

    def _save_notify(self, *_):
        if self._loading:
            return
        notifications.save_cfg(popups=self.n_popups.isChecked(), digest=self.n_digest.isChecked(),
                               digest_time=self.n_time.time().toString("HH:mm"), soon_days=self.n_soon.value(),
                               stuck_days=self.n_stuck.value(),
                               cats={k: cb.isChecked() for k, cb in self.n_cats.items()})
        self.n_time.setEnabled(self.n_digest.isChecked())
        self.main.notifier.check(toast=False)

    def show_notifications(self):
        """Scroll to the Notifications card (from the bell panel's gear)."""
        QTimer.singleShot(50, lambda: self.sa.ensureWidgetVisible(self.c_notify, 0, 40))

    # ------------------------------------------------------------------ refresh
    def refresh(self, _vos=None):
        db = self.main.db
        admin = self.main.is_admin()
        self.db_path.setText(db.path)
        lb = db.get_meta("last_backup")
        auto = sorted(os.listdir(db.backups_dir)) if os.path.isdir(db.backups_dir) else []
        self.last_backup.setText((f"Last manual backup: {lb}" if lb else "No manual backup yet.")
                                 + (f"<br>Automatic backups kept: {len([a for a in auto if dbm.is_auto_backup(a)])}"
                                    if auto else ""))
        self.last_backup.setTextFormat(Qt.RichText)
        wf = db.get_meta("web_folder") or ""
        self.web_path.setText(wf or "No folder chosen – choose a shared folder, e.g. \\\\server\\WSP\\VO Dashboard")
        self.web_auto.blockSignals(True)
        self.web_auto.setChecked(db.get_meta("web_auto") == "1")
        self.web_auto.blockSignals(False)
        self.up_path.setText(db.get_meta("update_folder") or "No update folder set.")
        self.overdue.setValue(logic.OVERDUE_DAYS)
        self.ministry.setValue(logic.MINISTRY_PCT)
        self.theme_cb.setCurrentIndex(1 if theme.MODE == "dark" else 0)
        self._load_notify()
        for w in (self.overdue, self.ministry, self.b_save_lim, self.b_restore, self.b_clear, self.b_up_folder, self.b_users):
            w.setEnabled(admin)
        self.b_import.setEnabled(self.main.can_edit())
        vos = self.main.vos_all
        issues = sum(1 for v in vos if v["_issues"])
        groups = sum(len(logic.similar_groups(db.value_counts(k))) for k in ("project", "location", "contractor", "contract_no"))
        no_val = sum(1 for c in self.main.contracts if not c.get("original_value"))
        self.dq.setText(f"<b style='color:{theme.WARNING if issues else theme.SUCCESS}'>{issues}</b> VO(s) with date-order warnings · "
                        f"<b style='color:{theme.WARNING if groups else theme.SUCCESS}'>{groups}</b> group(s) of similar names · "
                        f"<b>{no_val}</b> contract(s) without an original value")
        users = db.list_users()
        if db.users_enabled():
            u = self.main.user or {}
            self.users_lbl.setText(f"Sign-in is <b style='color:{theme.SUCCESS}'>ON</b> · {len(users)} user(s). "
                                   f"You are <b>{u.get('username')}</b> ({u.get('role')}).")
            self.b_signout.show()
        else:
            self.users_lbl.setText("Sign-in is <b>OFF</b> – anyone who opens the program can make changes. "
                                   "Add an Admin user to switch it on.")
            self.b_signout.hide()

    # ------------------------------------------------------------------ actions
    def _open_folder(self, folder):
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def full_report(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save full report", f"VO Monitoring Report {date.today():%Y-%m-%d}.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                exporter.export_full_report(path, self.main.vos, year=self.main.global_year() or date.today().year)
            finally:
                QApplication.restoreOverrideCursor()
            self.main.toast("Full report created", open_path=path)

    def tracker_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export tracker", f"VO Tracker {date.today():%Y-%m-%d}.xlsx", "Excel (*.xlsx)")
        if path:
            exporter.export_tracker(path, self.main.vos)
            self.main.toast("Tracker exported", open_path=path)

    def pdf_report(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save management report", f"VO Management Report {date.today():%Y-%m-%d}.pdf",
                                              "PDF (*.pdf)")
        if not path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            img = self.main.dashboard_image()
            reports.save_management_pdf(path, self.main.vos, img.toImage() if img else None, self.main.scope_text())
        finally:
            QApplication.restoreOverrideCursor()
        self.main.toast("PDF report saved", open_path=path)

    def email_summary(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, msg = reports.outlook_draft(f"Variation Order status – {date.today():%d %B %Y}",
                                            reports.summary_email_html(self.main.vos))
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.main.toast("Outlook draft opened – review and send it")
        else:
            info(self, "Outlook not available", "WSP VO Management System could not open Microsoft Outlook on this PC. Use the PDF "
                 "management report instead and attach it to an e-mail.", kind="warning", details=msg)

    def choose_web(self):
        d = QFileDialog.getExistingDirectory(self, "Folder for the web dashboard", self.main.db.get_meta("web_folder") or "")
        if d:
            self.main.db.set_meta("web_folder", d)
            self.main.publish_web(show=True)
            self.refresh()

    def open_web(self):
        f = self.main.db.get_meta("web_folder")
        if not f:
            info(self, "No folder yet", "Choose a folder for the web dashboard first.", kind="warning")
            return
        p = os.path.join(f, webreport.WEB_FILE)
        if not os.path.exists(p):
            self.main.publish_web()
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def choose_update(self):
        d = QFileDialog.getExistingDirectory(self, "Shared folder containing WSP VO Management System installers",
                                             self.main.db.get_meta("update_folder") or "")
        if d:
            self.main.db.set_meta("update_folder", d)
            self.refresh()

    def save_limits(self):
        self.main.db.set_meta("overdue_days", self.overdue.value())
        self.main.db.set_meta("ministry_pct", self.ministry.value())
        self.main.reload()
        self.main.toast("Limits updated for everyone")

    def switch_db(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open WSP VO Management System database", os.path.dirname(self.main.db.path),
                                              "WSP VO database (*.db *.sqlite)")
        if path:
            self.main.open_database(path)

    def new_db(self):
        path, _ = QFileDialog.getSaveFileName(self, "Create new WSP VO Management System database", "WSP VO.db", "WSP VO database (*.db)")
        if path:
            self.main.open_database(path)

    def reveal(self):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(self.main.db.path)])

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "Backup database", f"WSP VO Backup {datetime.now():%Y-%m-%d %H%M}.db",
                                              "Database (*.db)")
        if path:
            self.main.db.backup_to(path)
            self.main.db.set_meta("last_backup", f"{datetime.now():%d %b %Y %H:%M} → {path}")
            self.refresh()
            self.main.toast("Backup saved")

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore from backup", self.main.db.backups_dir, "Database (*.db *.sqlite)")
        if not path or not ask(self, "Restore backup", "Replace the current database with this backup?<br>A safety copy "
                               "of the current data is kept next to the database.", yes="Restore", danger=True):
            return
        cur = self.main.db.path
        safety = cur + f".before-restore-{datetime.now():%Y%m%d%H%M%S}"
        self.main.db.backup_to(safety)
        self.main.db.close()
        try:
            self.main.db.restore(path, cur)
        except Exception as e:  # noqa: BLE001
            info(self, "Restore failed", f"Your previous data is kept in:<br>{safety}", kind="error", details=str(e))
        self.main.open_database(cur)
        self.main.toast("Database restored")

    def clear_all(self):
        if ask(self, "Clear all data", "Delete <b>ALL</b> Variation Orders and their history from this database?<br>"
               "Tip: take a backup first. This cannot be undone.", yes="Delete everything", danger=True):
            self.main.db.delete_all_vos()
            self.main.reload()
