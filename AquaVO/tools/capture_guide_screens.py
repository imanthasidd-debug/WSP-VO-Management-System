"""Takes the screenshots used in the user guide (docs/guide_images).

Runs the program on a COPY of the local database with a separate, throw-away settings key, so nothing
in the real data or settings changes. A few VOs in the copy are put on a VOC agenda so the Meeting
Planner and the notification panel have something to show.

    python tools/capture_guide_screens.py [path-to-database]
"""
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "guide_images")
os.makedirs(OUT, exist_ok=True)

local = os.environ.get("LOCALAPPDATA", "")
src = sys.argv[1] if len(sys.argv) > 1 else next(
    p for p in (os.path.join(local, "WSP VO Management System", "WSP VO.db"), os.path.join(local, "AquaVO", "AquaVO.db"))
    if os.path.exists(p))
tmpdir = tempfile.mkdtemp(prefix="wspvo-guide-")
copy = os.path.join(tmpdir, "WSP VO.db")
s, d = sqlite3.connect(src), sqlite3.connect(copy)
s.backup(d)
s.close()
today = date.today()
nxt = today + timedelta(days={4: 3, 5: 2}.get(today.weekday(), 1))
ids = [r[0] for r in d.execute("SELECT id FROM vo WHERE (sig_gm IS NULL OR sig_gm='') ORDER BY received_date DESC LIMIT 6")]
for i, vid in enumerate(ids):   # demo: six recent files not yet taken to a meeting, three of them planned
    d.execute("UPDATE vo SET voc_date=NULL, pmu_return=NULL, pmu_back=NULL, sig_cqs=NULL, sig_agm=NULL, sig_dgm_f=NULL,"
              " sig_dgm_pd=NULL, sig_dgm_wsp=NULL, sign_return=NULL, sig_addl_gm=NULL, planned_voc=? WHERE id=?",
              (nxt.isoformat() if i < 3 else None, vid))
d.commit()
d.close()

os.environ["AQUAVO_DB"] = copy
os.environ["AQUAVO_SETTINGS"] = "WSPVO-guide-capture"
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from PySide6.QtCore import QDate, QPoint, QRect, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPen  # noqa: E402

QSettings("NWSDB", "WSPVO-guide-capture").clear()
QSettings("NWSDB", "WSPVO-guide-capture").setValue("notify/popups", False)
from aquavo import app as appmod  # noqa: E402

W, H = 1280, 780


def save(pm, name):
    pm.save(os.path.join(OUT, name + ".png"))
    print("saved", name)


def annotate(win, pm):
    """Numbered callouts on the main-window screenshot."""
    dpr = pm.devicePixelRatio()
    marks = [(win.nav_btns["dashboard"], "1"), (win.side_toggle, "2"), (win.f_year, "3"), (win.bell, "4"),
             (win.theme_btn, "5"), (win.b_new, "6"), (win.db_lbl, "7")]
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont("Segoe UI")
    f.setPixelSize(13)
    f.setBold(True)
    p.setFont(f)
    for w, n in marks:
        r = QRect(w.mapTo(win, QPoint(0, 0)), w.size())
        c = QPoint(r.right() - 4, r.top() + 2) if w is not win.db_lbl else QPoint(r.left() + 150, r.top() + 4)
        if w is win.nav_btns["dashboard"]:
            c = QPoint(r.right() - 16, r.center().y())
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QColor("#E11D48"))
        p.drawEllipse(c, 11, 11)
        p.drawText(QRect(c.x() - 11, c.y() - 11, 22, 22), Qt.AlignCenter, n)
    p.end()
    return pm


def run_steps(ctrl):
    win = ctrl.win
    win.resize(W, H)
    steps = []

    def page(key, name, extra=None):
        def go():
            win.go(key)
            if extra:
                extra()
        steps.append((go, 1300))          # charts animate, then their value labels fade in
        steps.append((lambda: save(win.grab(), name), 300))

    def card_of(w):
        while w is not None and w.objectName() != "Card":
            w = w.parentWidget()
        return w

    def chart_card(page_key, chart):
        from PySide6.QtCharts import QChartView
        view = next(v for v in win.pages[page_key].findChildren(QChartView) if v.chart() is chart)
        return card_of(view)

    def cards(names_and_cards):
        """Close-ups of chart cards; two cards in one picture when given as a pair."""
        for name, get in names_and_cards:
            ws = get()
            if not isinstance(ws, tuple):
                save(ws.grab(), name)
                continue
            r = ws[0].geometry().united(ws[1].geometry())
            save(ws[0].parentWidget().grab(r), name)

    steps.append((lambda: save(annotate(win, win.grab()), "main_window_callouts"), 300))
    page("dashboard", "dashboard")
    def dash():
        return win.pages["dashboard"]
    steps.append((lambda: cards([
        ("chart_status", lambda: card_of(dash().p_status)),
        ("chart_monthly", lambda: chart_card("dashboard", dash().c_month)),
        ("chart_value_stage", lambda: (chart_card("dashboard", dash().c_backlog), card_of(dash().value_total))),
    ]), 300))
    page("register", "register")
    page("queues", "queues")
    page("meetings", "meetings", lambda: win.pages["meetings"].mdate.setDate(QDate(nxt.year, nxt.month, nxt.day)))
    page("timeline", "timeline")
    page("weekly", "weekly")
    page("projects", "projects")
    steps.append((lambda: cards([("chart_projects", lambda: (card_of(win.pages["projects"].v1),
                                                             card_of(win.pages["projects"].v2)))]), 300))
    page("contracts", "contracts")
    page("archive", "archive")
    page("settings", "settings")
    steps.append((lambda: save(win.pages["settings"].c_notify.grab(), "settings_notifications"), 300))

    def vo_dialog():
        from aquavo.vo_dialog import VODialog
        v = next((v for v in win.vos_all if v["_status"] == "Signing"), win.vos_all[0])
        dlg = VODialog(win, win.db.get_vo(v["id"]))
        dlg.resize(1100, 720)
        dlg.show()
        QTimer.singleShot(900, lambda: (save(dlg.grab(), "vo_dialog"), dlg.tabs.setCurrentIndex(2)))
        QTimer.singleShot(1500, lambda: (save(dlg.grab(), "vo_dialog_signing"), dlg.tabs.setCurrentIndex(3)))
        QTimer.singleShot(2100, lambda: (save(dlg.grab(), "vo_dialog_timeline"), dlg.reject()))
    steps.append((vo_dialog, 2600))

    def importer():
        from aquavo.dialogs import ImportWizard
        dlg = ImportWizard(win)
        dlg.show()
        QTimer.singleShot(700, lambda: (save(dlg.grab(), "import_wizard"), dlg.reject()))
    steps.append((importer, 1200))

    def panel():
        win.go("dashboard")
        win.notifier.check(toast=False)
        win.open_notifications()
        QTimer.singleShot(600, lambda: (save(win.notify_panel.grab(), "bell_panel"), win.notify_panel.hide()))
    steps.append((panel, 1200))
    steps.append((lambda: save(win.grab(QRect(win.width() - 700, 0, 700, 80)), "header_tools"), 300))
    steps.append((win.close, 0))

    def run(i=0):
        if i < len(steps):
            fn, wait = steps[i]
            fn()
            QTimer.singleShot(wait, lambda: run(i + 1))
    QTimer.singleShot(2500, run)


orig = appmod.Controller.start


def start(self):
    ok = orig(self)
    run_steps(self)
    return ok


appmod.Controller.start = start
appmod.run()
QSettings("NWSDB", "WSPVO-guide-capture").clear()
shutil.rmtree(tmpdir, ignore_errors=True)
