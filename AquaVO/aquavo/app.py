"""Main window and application controller."""
from __future__ import annotations

import os
import sys
from datetime import date

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QSettings, QTimer, Qt, QUrl)
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QPushButton, QSplashScreen, QStackedWidget, QSystemTrayIcon, QToolButton,
                               QVBoxLayout, QWidget)

from . import db as dbm
from . import logic, theme, updater, webreport
from .db import Database
from .dialogs import ImportWizard, LoginDialog, ask, info
from .widgets import SETTINGS, Toast, app_logo_pixmap, glyph_icon, icon_button, splash_pixmap

PAGES = [  # key, label, icon, subtitle, section
    ("dashboard", "Dashboard", "dashboard", "Live overview of all Variation Orders", "OVERVIEW"),
    ("timeline", "Timeline", "timeline", "Where each VO spent its time – one bar per VO", "OVERVIEW"),
    ("weekly", "Weekly Monitor", "weekly", "Weekly VO receipts and VOC meeting activity", "OVERVIEW"),
    ("projects", "Project Summary", "project", "Approved vs pending value for each project", "OVERVIEW"),
    ("register", "VO Register", "register", "Search, filter, group, add and update Variation Orders", "WORK"),
    ("queues", "Work Queues", "queue", "Files waiting at each section – what needs action now", "WORK"),
    ("meetings", "Meeting Planner", "meeting", "Plan the next VOC meeting, print the agenda and record it", "WORK"),
    ("contracts", "Contracts", "contract", "Original contract values and cumulative % increase", "WORK"),
    ("archive", "Register Archive", "archive", "Yearly inward VO register (imported from Excel)", "DATA"),
    ("settings", "Data & Settings", "settings", "Import, reports, web dashboard, backup, users and updates", "DATA"),
]
SIDEBAR_W, SIDEBAR_MIN = 236, 70


def default_db_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AquaVO", "AquaVO.db")


class MainWindow(QMainWindow):
    def __init__(self, ctrl, db: Database, user: dict | None):
        super().__init__()
        self.ctrl = ctrl
        self.db = db
        self.user = user
        self.settings = QSettings(*SETTINGS)
        self.rebuilding = False
        self.setWindowTitle(f"{theme.APP_NAME} — {theme.APP_TAGLINE} · {theme.ORG_SHORT}")
        self.setWindowIcon(QIcon(app_logo_pixmap(256)))
        self.setMinimumSize(1180, 700)
        self.vos_all, self.vos, self.contracts, self.reg_rows, self.att_counts = [], [], [], [], {}
        self.dirty = set()
        self._data_version = self.db.data_version()

        central = QWidget()
        self.setCentralWidget(central)
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._sidebar())
        content = QWidget()
        content.setObjectName("ContentArea")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._header())
        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        h.addWidget(content, 1)

        from .pages.archive import ArchivePage
        from .pages.contracts import ContractsPage
        from .pages.dashboard import DashboardPage
        from .pages.meetings import MeetingsPage
        from .pages.projects import ProjectsPage
        from .pages.queues import QueuesPage
        from .pages.register import RegisterPage
        from .pages.settings import SettingsPage
        from .pages.timeline import TimelinePage
        from .pages.weekly import WeeklyPage
        classes = {"dashboard": DashboardPage, "timeline": TimelinePage, "weekly": WeeklyPage, "projects": ProjectsPage,
                   "register": RegisterPage, "queues": QueuesPage, "meetings": MeetingsPage, "contracts": ContractsPage,
                   "archive": ArchivePage, "settings": SettingsPage}
        self.pages = {}
        for key, *_ in PAGES:
            self.pages[key] = classes[key](self)
            self.stack.addWidget(self.pages[key])
        self.toast_w = Toast(self)

        QShortcut(QKeySequence("Ctrl+N"), self, activated=lambda: self.new_vo())
        QShortcut(QKeySequence("F5"), self, activated=self.reload)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        for i, (key, *_r) in enumerate(PAGES[:9]):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda k=key: self.go(k))

        self._tray()
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self._check_external)
        self.sync_timer.start(4000)
        self.web_timer = QTimer(self)
        self.web_timer.setSingleShot(True)
        self.web_timer.timeout.connect(lambda: self.publish_web(quiet=True))

        self.reload(publish=False)
        self.go(self.settings.value("last_page", "dashboard"))
        if self.settings.value("sidebar_collapsed", False, type=bool):
            self.toggle_sidebar(animate=False)

    # ------------------------------------------------------------------ chrome
    def _sidebar(self):
        sb = QFrame()
        sb.setObjectName("Sidebar")
        sb.setFixedWidth(SIDEBAR_W)
        self.sidebar = sb
        l = QVBoxLayout(sb)
        l.setContentsMargins(12, 14, 12, 12)
        l.setSpacing(3)
        brand = QHBoxLayout()
        self.logo = QLabel()
        self.logo.setPixmap(app_logo_pixmap(42))
        brand.addWidget(self.logo)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        self.brand_t = QLabel(theme.APP_NAME)
        self.brand_t.setObjectName("BrandTitle")
        self.brand_s = QLabel(f"{theme.ORG_SHORT} · VO Monitor")
        self.brand_s.setObjectName("BrandSub")
        bt.addWidget(self.brand_t)
        bt.addWidget(self.brand_s)
        brand.addLayout(bt, 1)
        l.addLayout(brand)
        self.side_toggle = QToolButton()
        self.side_toggle.setObjectName("SideToggle")
        self.side_toggle.setIcon(glyph_icon("menu", "#9FB6CF", 32))
        self.side_toggle.setToolTip("Collapse / expand the menu")
        self.side_toggle.setCursor(Qt.PointingHandCursor)
        self.side_toggle.clicked.connect(lambda: self.toggle_sidebar())
        l.addWidget(self.side_toggle, 0, Qt.AlignLeft)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self.nav_btns, self.sec_lbls = {}, []
        section = None
        for key, label, icon, _sub, sec in PAGES:
            if sec != section:
                section = sec
                if sec == "DATA":
                    l.addStretch(1)
                s = QLabel(sec)
                s.setStyleSheet("color: #5F7A98; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; padding: 8px 0 2px 10px;")
                self.sec_lbls.append(s)
                l.addWidget(s)
            b = QPushButton(f"  {label}".replace("&", "&&"))
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(glyph_icon(icon, "#9FB6CF", 32))
            b.setMinimumHeight(40)
            b.setToolTip(label)
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            b._label = label
            self.nav.addButton(b)
            self.nav_btns[key] = b
            l.addWidget(b)
        l.addSpacing(8)
        self.user_chip = QLabel()
        self.user_chip.setObjectName("UserChip")
        self.user_chip.setWordWrap(True)
        l.addWidget(self.user_chip)
        self.db_lbl = QLabel()
        self.db_lbl.setObjectName("SidebarFooter")
        self.db_lbl.setWordWrap(True)
        l.addWidget(self.db_lbl)
        return sb

    def _header(self):
        w = QWidget()
        w.setObjectName("ContentArea")
        hl = QHBoxLayout(w)
        hl.setContentsMargins(24, 16, 24, 8)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.page_title = QLabel()
        self.page_title.setObjectName("PageTitle")
        self.page_sub = QLabel()
        self.page_sub.setObjectName("PageSubtitle")
        col.addWidget(self.page_title)
        col.addWidget(self.page_sub)
        hl.addLayout(col, 1)
        fb = QFrame()
        fb.setObjectName("FilterBar")
        fl = QHBoxLayout(fb)
        fl.setContentsMargins(10, 4, 6, 4)
        fl.setSpacing(6)
        lbl = QLabel("FILTER")
        lbl.setObjectName("FilterLabel")
        fl.addWidget(lbl)
        self.f_year = QComboBox()
        self.f_year.setMinimumWidth(110)
        self.f_year.setToolTip("Year the VO was received – applies to every page")
        self.f_proj = QComboBox()
        self.f_proj.setMinimumWidth(170)
        self.f_proj.setToolTip("Project – applies to every page")
        fl.addWidget(self.f_year)
        fl.addWidget(self.f_proj)
        clr = QToolButton()
        clr.setIcon(glyph_icon("close", theme.MUTED, 28))
        clr.setToolTip("Clear the filter")
        clr.clicked.connect(lambda: (self.f_year.setCurrentIndex(0), self.f_proj.setCurrentIndex(0)))
        fl.addWidget(clr)
        hl.addWidget(fb)
        self.f_year.currentIndexChanged.connect(self.apply_filter)
        self.f_proj.currentIndexChanged.connect(self.apply_filter)
        self.theme_btn = QToolButton()
        self.theme_btn.setIcon(glyph_icon("moon" if theme.MODE == "light" else "sun", theme.LINK, 32))
        self.theme_btn.setIconSize(self.theme_btn.iconSize() * 1.2)
        self.theme_btn.setToolTip("Switch to dark mode" if theme.MODE == "light" else "Switch to light mode")
        self.theme_btn.clicked.connect(lambda: self.set_theme("dark" if theme.MODE == "light" else "light"))
        hl.addWidget(self.theme_btn)
        r = icon_button("Refresh", "refresh", tooltip="Reload data (F5)")
        r.clicked.connect(self.reload)
        self.b_new = icon_button("New VO", "add", primary=True, tooltip="Add a new Variation Order (Ctrl+N)")
        self.b_new.clicked.connect(lambda: self.new_vo())
        hl.addWidget(r)
        hl.addWidget(self.b_new)
        return w

    def toggle_sidebar(self, animate=True):
        collapsed = self.sidebar.width() < SIDEBAR_W - 10
        target = SIDEBAR_W if collapsed else SIDEBAR_MIN
        for b in self.nav_btns.values():
            b.setText("" if not collapsed else f"  {b._label}".replace("&", "&&"))
        for w in (self.brand_t, self.brand_s, self.db_lbl, *self.sec_lbls):
            w.setVisible(collapsed)
        self.user_chip.setVisible(collapsed)
        self.settings.setValue("sidebar_collapsed", not collapsed)
        if not animate:
            self.sidebar.setFixedWidth(target)
            return
        grp = QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            a = QPropertyAnimation(self.sidebar, prop, self)
            a.setDuration(220)
            a.setStartValue(self.sidebar.width())
            a.setEndValue(target)
            a.setEasingCurve(QEasingCurve.OutCubic)
            grp.addAnimation(a)
        grp.start()
        self._side_anim = grp

    def _tray(self):
        self.tray = QSystemTrayIcon(QIcon(app_logo_pixmap(64)), self)
        self.tray.setToolTip(f"{theme.APP_NAME} – VO Monitor")
        m = QMenu()
        m.addAction("Open AquaVO", self._raise)
        m.addAction("Overdue VOs", lambda: (self._raise(), self.go("queues"), self.pages["queues"].show_queue("overdue")))
        m.addSeparator()
        m.addAction("Exit", self.close)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self._raise() if r == QSystemTrayIcon.Trigger else None)
        self.tray.messageClicked.connect(lambda: (self._raise(), self.go("queues"), self.pages["queues"].show_queue("overdue")))
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _raise(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------------ roles
    def role(self):
        if not self.db.users_enabled():
            return "Admin"
        return (self.user or {}).get("role", "Viewer")

    def can_edit(self):
        return self.role() in ("Admin", "Editor")

    def is_admin(self):
        return self.role() == "Admin"

    def user_name(self):
        return dbm.current_user()

    # ------------------------------------------------------------------ data
    def reload(self, publish=True, external=False):
        today = date.today()
        logic.set_thresholds(self.db.get_meta("overdue_days"), self.db.get_meta("ministry_pct"))
        self.contracts = self.db.list_contracts()
        self.att_counts = self.db.attachment_counts()
        vos = [logic.enrich(v, today) for v in self.db.list_vos()]
        logic.apply_contracts(vos, self.contracts)
        for v in vos:
            v["_search"] = logic.search_text(v)
            v["_typeref"] = f"{v['_type']} {v.get('vo_type_no') or ''}".strip()
            v["_att"] = self.att_counts.get(v.get("id"), 0)
            v["_flags"] = (v["_att"] or 0) + len(v["_issues"]) + (1 if v["_ministry"] else 0)
            v["_issue_txt"] = "; ".join(v["_issues"])
        self.vos_all = vos
        self.reg_rows = logic.link_register(self.db.list_register(), vos)
        self._fill_filters()
        self._filter_vos()
        self.dirty = set(self.pages)
        self._refresh_current()
        self._update_status()
        self._data_version = self.db.data_version()
        self.b_new.setVisible(self.can_edit())
        if publish and self.db.get_meta("web_auto") == "1" and self.db.get_meta("web_folder"):
            self.web_timer.start(1500)

    def reload_later(self):
        QTimer.singleShot(0, self.reload)

    def _fill_filters(self):
        years = sorted({v["_year"] for v in self.vos_all if v["_year"]}, reverse=True)
        projs = sorted({v.get("project") for v in self.vos_all if v.get("project")})
        for cb, items, all_lbl in ((self.f_year, years, "All years"), (self.f_proj, projs, "All projects")):
            cur = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(all_lbl, None)
            for it in items:
                cb.addItem(str(it), it)
            i = cb.findData(cur)
            cb.setCurrentIndex(max(i, 0))
            cb.blockSignals(False)

    def global_year(self):
        return self.f_year.currentData()

    def global_project(self):
        return self.f_proj.currentData()

    def scope_text(self):
        parts = [str(self.global_year()) if self.global_year() else "All years",
                 self.global_project() or "all projects"]
        return " · ".join(parts)

    def _filter_vos(self):
        y, p = self.global_year(), self.global_project()
        self.vos = [v for v in self.vos_all if (not y or v["_year"] == y) and (not p or v.get("project") == p)]

    def apply_filter(self):
        self._filter_vos()
        self.dirty = set(self.pages)
        self._refresh_current()
        active = bool(self.global_year() or self.global_project())
        self.toast(f"Showing {len(self.vos)} VOs · {self.scope_text()}", kind="info", ms=1800) if active else None

    def _refresh_current(self):
        key = PAGES[self.stack.currentIndex()][0]
        self._refresh_page(key)

    def _refresh_page(self, key):
        if key in self.dirty:
            self.pages[key].refresh(self.vos)
            self.dirty.discard(key)

    def _update_status(self):
        u = self.user
        if u:
            self.user_chip.setText(f"<b>{u.get('full_name') or u['username']}</b><br><span style='color:#7DD3FC'>{u['role']}</span>")
        else:
            self.user_chip.setText(f"<b>{dbm.current_user()}</b><br><span style='color:#7DD3FC'>Windows account</span>")
        self.user_chip.setTextFormat(Qt.RichText)
        self.db_lbl.setText(f"● {len(self.vos_all)} VOs · {os.path.basename(self.db.path)}<br>v{theme.VERSION}")
        self.db_lbl.setTextFormat(Qt.RichText)
        self.db_lbl.setToolTip(self.db.path)

    def vo_by_id(self, vid):
        return next((v for v in self.vos_all if v.get("id") == vid), None)

    def _check_external(self):
        dv = self.db.data_version()
        if dv != self._data_version and dv != -1:
            self._data_version = dv
            if not QApplication.activeModalWidget():
                self.reload(publish=False)
                self.toast("Updated with changes made on another PC", kind="sync")

    # ------------------------------------------------------------------ navigation
    def go(self, key):
        keys = [p[0] for p in PAGES]
        if key not in keys:
            key = "dashboard"
        i = keys.index(key)
        self.stack.setCurrentIndex(i)
        self.nav_btns[key].setChecked(True)
        for k, b in self.nav_btns.items():
            b.setIcon(glyph_icon(PAGES[keys.index(k)][2], "white" if k == key else "#9FB6CF", 32))
        self.page_title.setText(PAGES[i][1])
        self.page_sub.setText(PAGES[i][3])
        self.settings.setValue("last_page", key)
        self._refresh_page(key)

    def drill(self, title, predicate, sort_key=None):
        self.go("register")
        self.pages["register"].set_drill(title, predicate, sort_key)

    def open_register(self, project=None):
        if project:
            self.drill(f"Project: {project}", lambda v, p=project: v.get("project") == p)
        else:
            self.go("register")

    def _focus_search(self):
        self.go("register")
        s = self.pages["register"].search
        s.setFocus()
        s.selectAll()

    # ------------------------------------------------------------------ actions
    def new_vo(self, template=None):
        if not self.can_edit():
            info(self, "Read-only", "Your account can view VOs but not add them.", kind="warning")
            return
        from .vo_dialog import VODialog
        data = None
        if template:
            data = {k: template.get(k) for k in ("project", "location", "contract_no", "contractor", "vo_type")}
            data["received_date"] = date.today().isoformat()
        VODialog(self, data).exec()

    def edit_vo(self, vo_id, nav_ids=None):
        vo = self.db.get_vo(vo_id)
        if not vo:
            return
        from .vo_dialog import VODialog
        VODialog(self, vo, nav_ids).exec()

    def plan_meeting(self, rows):
        self.go("meetings")
        self.pages["meetings"].plan(rows)

    def import_excel(self, path=None):
        if not self.can_edit():
            return
        ImportWizard(self, path).exec()

    def publish_web(self, show=False, quiet=False):
        folder = self.db.get_meta("web_folder")
        if not folder:
            if not quiet:
                info(self, "Choose a folder", "Pick a shared folder for the web dashboard in Data & Settings first.", kind="warning")
            return None
        try:
            path = webreport.publish(folder, self.vos_all)
        except Exception as e:  # noqa: BLE001
            if not quiet:
                info(self, "Could not publish", f"The web dashboard could not be written to<br>{folder}", kind="error", details=str(e))
            return None
        if not quiet:
            self.toast("Web dashboard published", open_path=path if show else None)
        return path

    def check_updates(self, quiet=True):
        u = updater.find_update(self.db.get_meta("update_folder"))
        if not u:
            if not quiet:
                info(self, "Up to date", f"You have the latest version ({theme.VERSION}).", kind="success")
            return
        v, path = u
        if ask(self, "Update available", f"AquaVO <b>{v}</b> is available (you have {theme.VERSION}).<br>"
               "Install it now? AquaVO will close and restart after the update.", yes="Install update"):
            updater.launch_installer(path)
            self.close()

    def dashboard_image(self):
        page = self.pages["dashboard"]
        self._refresh_page("dashboard")
        page.resize(self.stack.size())
        return page.grab_image()

    def set_theme(self, mode):
        if mode == theme.MODE:
            return
        self.settings.setValue("theme", mode)
        self.ctrl.rebuild(mode)

    def sign_out(self):
        self.ctrl.sign_out()

    def open_database(self, path):
        try:
            new = Database(path)
        except Exception as e:  # noqa: BLE001
            info(self, "Database", "Could not open the database.", kind="error", details=str(e))
            return
        self.db.close()
        self.db = new
        self.ctrl.db = new
        self.settings.setValue("db_path", path)
        self._data_version = new.data_version()
        self.reload()
        self.toast(f"Using database {os.path.basename(path)}")

    def toast(self, text, open_path=None, kind="ok", ms=3600):
        self.toast_w.show_msg(text + ("   (opening…)" if open_path else ""), ms=ms, kind=kind)
        if open_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(open_path))

    def startup_checks(self):
        if self.db.count() == 0 and self.can_edit():
            QTimer.singleShot(300, self._welcome)
            return
        if self.settings.value("notify", True, type=bool):
            over = sum(1 for v in self.vos_all if v["_overdue"])
            ret = sum(1 for v in self.vos_all if v["_ret_pmu"])
            if over or ret:
                self.tray.showMessage(f"{theme.APP_NAME} – action needed",
                                      f"{over} VO(s) overdue (> {logic.OVERDUE_DAYS} days) · {ret} returned to PMU while signing. "
                                      "Click to see them.", QIcon(app_logo_pixmap(64)), 9000)
        QTimer.singleShot(1500, lambda: self.check_updates(quiet=True))

    def _welcome(self):
        from .dialogs import choice
        r = choice(self, f"Welcome to {theme.APP_NAME}",
                   "Your database is empty. Import your existing Variation Order Excel workbook now?<br><br>"
                   f"<span style='color:{theme.MUTED}'>You can also start fresh and add VOs one by one.</span>",
                   [("cancel", "Start empty", "default"), ("import", "Import Excel workbook…", "primary")])
        if r == "import":
            self.import_excel()

    # ------------------------------------------------------------------ events
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            self.toast_w.reposition()

    def closeEvent(self, e):
        for p in self.pages.values():
            for dt in p.findChildren(QWidget):
                if hasattr(dt, "save_state") and hasattr(dt, "table_id"):
                    dt.save_state()
        self.sync_timer.stop()
        self.tray.hide()
        if not self.rebuilding:
            self.db.rolling_backup()
            if self.db.get_meta("web_auto") == "1" and self.web_timer.isActive():
                self.publish_web(quiet=True)
            self.db.close()
        super().closeEvent(e)


class Controller:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.db = None
        self.user = None

    def apply_theme(self, mode):
        theme.apply(mode)
        self.app.setStyleSheet(theme.QSS)
        theme.apply_palette(self.app)

    def start(self):
        s = QSettings(*SETTINGS)
        self.apply_theme(s.value("theme", "light"))
        splash = QSplashScreen(splash_pixmap())
        splash.show()
        splash.showMessage("  Opening database…", Qt.AlignBottom | Qt.AlignLeft, Qt.white)
        self.app.processEvents()
        path = os.environ.get("AQUAVO_DB") or s.value("db_path", "") or default_db_path()
        try:
            self.db = Database(path)
        except Exception:
            self.db = Database(default_db_path())
        if self.db.users_enabled():
            splash.close()
            if not self.login():
                return False
        else:
            splash.showMessage("  Loading Variation Orders…", Qt.AlignBottom | Qt.AlignLeft, Qt.white)
            self.app.processEvents()
        self.win = MainWindow(self, self.db, self.user)
        geo = s.value("geometry")
        if geo is not None:
            self.win.restoreGeometry(geo)
        else:
            self.win.resize(1480, 920)
        self.win.show()
        splash.finish(self.win)
        QTimer.singleShot(800, self.win.startup_checks)
        self.app.aboutToQuit.connect(lambda: QSettings(*SETTINGS).setValue("geometry", self.win.saveGeometry())
                                     if self.win else None)
        return True

    def login(self):
        d = LoginDialog(self.db)
        if not d.exec():
            return False
        self.user = d.user
        dbm.ACTIVE_USER = d.user["username"]
        return True

    def rebuild(self, mode=None):
        old = self.win
        geo = old.saveGeometry()
        page = old.settings.value("last_page", "dashboard")
        filt = (old.f_year.currentData(), old.f_proj.currentData())
        if mode:
            self.apply_theme(mode)
        old.rebuilding = True
        self.win = MainWindow(self, self.db, self.user)
        self.win.restoreGeometry(geo)
        for cb, val in ((self.win.f_year, filt[0]), (self.win.f_proj, filt[1])):
            i = cb.findData(val)
            if i > 0:
                cb.setCurrentIndex(i)
        self.win.go(page)
        self.win.show()
        old.close()
        old.deleteLater()

    def sign_out(self):
        self.win.hide()
        dbm.ACTIVE_USER = None
        self.user = None
        if self.db.users_enabled():
            if not self.login():
                self.win.close()
                return
        self.rebuild()


def run():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NWSDB.AquaVO.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(theme.APP_NAME)
    app.setOrganizationName("NWSDB")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(QIcon(app_logo_pixmap(256)))
    app.setQuitOnLastWindowClosed(True)
    theme.detect_icon_font()
    ctrl = Controller(app)
    if not ctrl.start():
        return 0
    w = ctrl.win
    if "--import" in sys.argv:
        w.import_excel(sys.argv[sys.argv.index("--import") + 1])
    if "--screenshot" in sys.argv:  # self-test: render, save a PNG and exit
        out = sys.argv[sys.argv.index("--screenshot") + 1]
        page = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv else "dashboard"
        w.go(page)
        QTimer.singleShot(3000, lambda: (w.grab().save(out), app.quit()))
    return app.exec()
