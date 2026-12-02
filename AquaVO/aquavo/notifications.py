"""Notification system: works out what needs attention, remembers what each PC has already been told,
pops up Windows notifications at the important moments and shows everything in the bell panel.

Important moments
  * a VO becomes overdue, or is about to (warning N days before the limit)
  * VOC meeting reminders: a week before, the working day before, on the day, and afterwards
    when the meeting date has not been recorded yet
  * a file is returned to PMU while signing
  * a VO needs Ministry referral (cumulative % above the limit) and has not been sent yet
  * an approved VO has not been sent to PMU after 3 days
  * a file waits at PMU (correction) or at the QS section longer than N days
  * a daily summary at a set time (default 08:30)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from PySide6.QtCore import QObject, QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from . import logic, theme
from .widgets import SETTINGS, glyph_icon

# category key, label shown in settings
CATS = [
    ("overdue", "A VO becomes overdue"),
    ("soon", "A VO will become overdue soon"),
    ("meeting", "VOC meeting reminders"),
    ("returned", "A file is returned to PMU while signing"),
    ("ministry", "A VO needs Ministry referral"),
    ("send_pmu", "An approved VO is not yet sent to PMU"),
    ("stuck", "A file waits too long at PMU / QS"),
]
# standing conditions: on the very first run they are recorded silently (no flood of old alerts)
STANDING = {"overdue", "returned", "ministry", "send_pmu", "stuck"}
LEVEL_ORDER = {"high": 0, "medium": 1, "info": 2}
STYLE = {  # icon, colour
    "overdue": ("clock", theme.DANGER), "soon": ("clock", theme.WARNING), "meeting": ("calendar", theme.PURPLE),
    "returned": ("warning", theme.DANGER), "ministry": ("flag", theme.INDIGO), "send_pmu": ("forward", theme.TEAL),
    "stuck": ("history", theme.ORANGE),
}


@dataclass
class Note:
    key: str
    cat: str
    level: str
    title: str
    text: str
    vo_ids: list = field(default_factory=list)
    action: str = "drill"          # "drill" = show these VOs, "meetings" = open the Meeting Planner
    seen: str = ""                 # when this PC first saw it ("YYYY-MM-DD HH:MM")
    read: bool = False


# ---------------------------------------------------------------------------------------------- settings
def load_cfg() -> dict:
    s = QSettings(*SETTINGS)
    legacy = s.value("notify", True, type=bool)
    return {
        "popups": s.value("notify/popups", legacy, type=bool),
        "digest": s.value("notify/digest", True, type=bool),
        "digest_time": str(s.value("notify/digest_time", "08:30")),
        "soon_days": s.value("notify/soon_days", 7, type=int),
        "stuck_days": s.value("notify/stuck_days", 14, type=int),
        "cats": {c: s.value(f"notify/cat_{c}", True, type=bool) for c, _ in CATS},
    }


def save_cfg(**kw):
    s = QSettings(*SETTINGS)
    for k, v in kw.items():
        if k == "cats":
            for c, on in v.items():
                s.setValue(f"notify/cat_{c}", bool(on))
        else:
            s.setValue(f"notify/{k}", v)
    s.sync()


# ---------------------------------------------------------------------------------------------- rules
def _ref(v) -> str:
    bits = [v.get("project") or "", v.get("_vo_ref") or (f"VO {v['vo_no']}" if v.get("vo_no") else "")]
    s = " · ".join(b for b in bits if b)
    subj = (v.get("subject") or "").strip()
    if subj:
        s += f" – {subj[:60]}{'…' if len(subj) > 60 else ''}"
    return s or f"VO #{v.get('id')}"


def _next_working_gap(today: date) -> int:
    """Days from today to the next working day (Mon–Fri)."""
    return {4: 3, 5: 2}.get(today.weekday(), 1)


def build(vos, today: date, cfg: dict) -> list[Note]:
    notes: list[Note] = []
    od, soon, stuck = logic.OVERDUE_DAYS, cfg["soon_days"], cfg["stuck_days"]
    fd = logic.fmt_date
    for v in vos:
        vid = v.get("id")
        ref = _ref(v)
        rd = logic.to_date(v.get("received_date"))
        age = v.get("_age")
        if v["_overdue"]:
            notes.append(Note(f"overdue:{vid}", "overdue", "high", "VO is overdue",
                              f"{ref} has been pending {age} days (limit {od}).", [vid]))
        elif v["_pending"] and age is not None and rd and soon > 0:
            left = od + 1 - age
            if 0 < left <= soon:
                notes.append(Note(f"soon:{vid}", "soon", "medium",
                                  f"Overdue in {left} day{'s' if left != 1 else ''}",
                                  f"{ref} – pending {age} days, becomes overdue on {fd(rd + timedelta(days=od + 1))}.",
                                  [vid]))
        if v["_ret_pmu"]:
            notes.append(Note(f"ret:{vid}:{v.get('sign_return')}", "returned", "high",
                              "Returned to PMU while signing",
                              f"{ref} was returned on {fd(v.get('sign_return'))} and is not re-submitted yet.", [vid]))
        if v["_ministry"] and not logic.has(v.get("ministry_date")):
            pct = v.get("_pct")
            notes.append(Note(f"ministry:{vid}", "ministry", "high", "Ministry referral needed",
                              f"{ref} – cumulative increase {pct:.2f}% is above {logic.MINISTRY_PCT}%; "
                              "file not yet sent to the Ministry.", [vid]))
        gm = logic.to_date(v.get("sig_gm"))
        if v["_status"] == logic.APPROVED and gm and not logic.has(v.get("sent_pmu")):
            n = (today - gm).days
            if n >= 3:
                notes.append(Note(f"send:{vid}", "send_pmu", "medium", "Approved VO not sent to PMU",
                                  f"{ref} was approved on {fd(gm)} – not sent to PMU after {n} days.", [vid]))
        if stuck > 0:
            pr = logic.to_date(v.get("pmu_return"))
            if v["_pmu"] and pr and (today - pr).days > stuck:
                notes.append(Note(f"pmu:{vid}:{pr}", "stuck", "medium", "Waiting at PMU for correction",
                                  f"{ref} has been at PMU for {(today - pr).days} days (since {fd(pr)}).", [vid]))
            qs = logic.to_date(v.get("sig_cqs"))
            if v["_qs"] and qs and (today - qs).days > stuck:
                notes.append(Note(f"qs:{vid}:{qs}", "stuck", "medium", "Waiting at the QS section",
                                  f"{ref} has been at the QS section for {(today - qs).days} days (since {fd(qs)}).",
                                  [vid]))
    # VOC meetings planned on the Meeting Planner and not recorded yet
    agenda: dict[date, list] = {}
    for v in vos:
        d = logic.to_date(v.get("planned_voc"))
        if d and not logic.has(v.get("voc_date")):
            agenda.setdefault(d, []).append(v.get("id"))
    for d, ids in sorted(agenda.items()):
        n, delta, day = len(ids), (d - today).days, d.strftime("%A %d %b")
        what = f"{n} VO{'s' if n != 1 else ''} on the agenda"
        if delta == 0:
            notes.append(Note(f"meet:{d}:day", "meeting", "high", "VOC meeting today", f"{what}.", ids, "meetings"))
        elif 0 < delta <= _next_working_gap(today):
            notes.append(Note(f"meet:{d}:before", "meeting", "high", f"VOC meeting {'tomorrow' if delta == 1 else 'on ' + d.strftime('%A')}",
                              f"{day} – {what}. Prepare the agenda and files.", ids, "meetings"))
        elif 0 < delta <= 7:
            notes.append(Note(f"meet:{d}:week", "meeting", "info", f"VOC meeting on {day}", f"{what}.", ids, "meetings"))
        elif delta < 0:
            notes.append(Note(f"meet:{d}:record", "meeting", "medium", "Record the VOC meeting",
                              f"The meeting planned for {day} is not recorded yet for {n} VO{'s' if n != 1 else ''}. "
                              "Open the Meeting Planner and click 'Meeting held'.", ids, "meetings"))
    return [n for n in notes if cfg["cats"].get(n.cat, True)]


def summary(vos, today: date) -> list[tuple]:
    """(label, count, queue key or 'meetings', colour) for the summary chips / daily digest."""
    meet_today = sum(1 for v in vos if logic.to_date(v.get("planned_voc")) == today and not logic.has(v.get("voc_date")))
    items = [
        ("Overdue", sum(1 for v in vos if v["_overdue"]), "overdue", theme.DANGER),
        ("Returned while signing", sum(1 for v in vos if v["_ret_pmu"]), "ret", theme.DANGER),
        ("Not yet sent to Ministry", sum(1 for v in vos if v["_ministry"] and not logic.has(v.get("ministry_date"))),
         "ministry", theme.INDIGO),
        ("At PMU", sum(1 for v in vos if v["_pmu"]), "pmu", theme.ORANGE),
        ("At QS section", sum(1 for v in vos if v["_qs"]), "qs", theme.TEAL),
        ("Awaiting VOC", sum(1 for v in vos if v["_await_voc"]), "voc", theme.PURPLE),
    ]
    if meet_today:
        items.insert(0, ("On today's VOC agenda", meet_today, "meetings", theme.PURPLE))
    return items


# ---------------------------------------------------------------------------------------------- engine
class Notifier(QObject):
    changed = Signal()

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.notes: list[Note] = []
        self.ready = False          # becomes True after the first check (start-up)
        s = QSettings(*SETTINGS)
        try:
            self.state = json.loads(s.value("notify/state", "{}") or "{}")
        except Exception:
            self.state = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check(toast=True))
        self.timer.start(60_000)     # time-based reminders (meeting day, overdue, daily summary)

    def _save(self):
        s = QSettings(*SETTINGS)
        s.setValue("notify/state", json.dumps(self.state))
        s.sync()

    # -- main entry -----------------------------------------------------------------------------------
    def check(self, toast=True):
        """Recompute; remember new alerts; optionally pop up new ones and the daily summary."""
        self.ready = True
        try:
            self._check(toast)
        except Exception:
            from .runtime import LOG
            LOG.exception("Notification check failed")

    def _check(self, toast):
        cfg = load_cfg()
        today = date.today()
        notes = build(self.main.vos_all, today, cfg)
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        s = QSettings(*SETTINGS)
        first = not s.value("notify/baseline", False, type=bool)
        new = []
        for n in notes:
            st = self.state.get(n.key)
            if st is None:
                quiet = first and n.cat in STANDING
                st = self.state[n.key] = {"t": now, "r": 1 if quiet else 0, "b": 1 if quiet else 0}
                if not quiet:
                    new.append(n)
            n.seen, n.read = st["t"], bool(st.get("r"))
        if first:
            s.setValue("notify/baseline", True)
        live = {n.key for n in notes}
        cutoff = (today - timedelta(days=120)).isoformat()
        for k in [k for k, st in self.state.items() if k not in live and st.get("t", "")[:10] < cutoff]:
            del self.state[k]
        self.notes = notes
        self._save()

        digest = toast and cfg["popups"] and cfg["digest"] and self._digest_due(cfg, today, s)
        if digest:
            s.setValue("notify/last_digest", today.isoformat())
            self._popup_digest(today, new)
        elif toast and cfg["popups"] and new:
            self._popup_new(new)
        self.changed.emit()

    def _digest_due(self, cfg, today, s) -> bool:
        if s.value("notify/last_digest", "") == today.isoformat():
            return False
        try:
            hh, mm = (int(x) for x in cfg["digest_time"].split(":")[:2])
        except Exception:
            hh, mm = 8, 30
        return datetime.now().time() >= datetime.now().replace(hour=hh, minute=mm).time()

    # -- what the panel shows ---------------------------------------------------------------------------
    def visible(self) -> list[Note]:
        """Alerts for the panel: unread ones, plus read ones from the last 14 days (not the silent first-run ones)."""
        recent = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
        out = [n for n in self.notes if not self.state.get(n.key, {}).get("b") and (not n.read or n.seen >= recent)]
        out.sort(key=lambda n: n.seen or "", reverse=True)                        # newest first …
        out.sort(key=lambda n: (n.read, LEVEL_ORDER.get(n.level, 3)))            # … within unread/importance
        return out

    def unread(self) -> int:
        return sum(1 for n in self.visible() if not n.read)

    def mark_read(self, keys):
        for k in keys:
            if k in self.state:
                self.state[k]["r"] = 1
        for n in self.notes:
            if n.key in keys:
                n.read = True
        self._save()
        self.changed.emit()

    def mark_all_read(self):
        self.mark_read([n.key for n in self.visible()])

    # -- pop-ups ----------------------------------------------------------------------------------------
    def _popup_new(self, new):
        new = sorted(new, key=lambda n: LEVEL_ORDER.get(n.level, 3))
        title = new[0].title if len(new) == 1 else f"{len(new)} new alerts"
        lines = [f"• {n.title}: {n.text}" if len(new) > 1 else n.text for n in new[:3]]
        if len(new) > 3:
            lines.append(f"…and {len(new) - 3} more. Click to see them all.")
        self.main.notify_popup(title, "\n".join(lines))

    def _popup_digest(self, today, new):
        phrase = {"overdue": "overdue", "ret": "returned while signing", "ministry": "need Ministry referral",
                  "pmu": "at PMU", "qs": "at QS section", "voc": "awaiting VOC", "meetings": "on today's VOC agenda"}
        meet = [n for n in self.notes if n.cat == "meeting" and n.level == "high"]
        parts = [f"{c} {phrase.get(k, lbl)}" for lbl, c, k, _col in summary(self.main.vos_all, today)
                 if c and not (meet and k == "meetings")]
        lines = []
        if meet:
            lines.append(" · ".join(f"{n.title} ({len(n.vo_ids)} VOs)" for n in meet[:2]))
        lines.append(" · ".join(parts[:4]) or "Nothing waiting – all clear.")
        if new:
            lines.append(f"{len(new)} new alert{'s' if len(new) != 1 else ''} since last time.")
        greet = "Good morning" if datetime.now().hour < 12 else "Today"
        self.main.notify_popup(f"{greet} – your VO summary", "\n".join(lines))

    def test_popup(self):
        self.main.notify_popup(f"{theme.APP_NAME}", "Notifications are working. You will be told about overdue "
                                                     "VOs, meetings and returned files here.", force_windows=True)


# ---------------------------------------------------------------------------------------------- UI
def _fmt_seen(seen: str) -> str:
    try:
        t = datetime.strptime(seen, "%Y-%m-%d %H:%M")
    except Exception:
        return ""
    d = (date.today() - t.date()).days
    if d == 0:
        return f"Today {t:%H:%M}"
    if d == 1:
        return f"Yesterday {t:%H:%M}"
    return f"{d} days ago"


class BellButton(QToolButton):
    """Header bell with an unread-count badge."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIcon(glyph_icon("bell", theme.LINK, 32))
        self.setIconSize(self.iconSize() * 1.2)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Notifications")
        self.badge = QLabel(self)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setStyleSheet(f"background: {theme.DANGER}; color: white; border-radius: 8px; font-size: 7.5pt;"
                                 "font-weight: 700; padding: 0 4px;")
        self.badge.hide()

    def set_count(self, n: int):
        self.badge.setText("99+" if n > 99 else str(n))
        self.badge.setVisible(n > 0)
        self.badge.adjustSize()
        self.badge.setFixedHeight(16)
        self.badge.setMinimumWidth(16)
        self.badge.move(self.width() - self.badge.width() + 2, 0)
        self.setToolTip(f"Notifications – {n} unread" if n else "Notifications")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.badge.move(self.width() - self.badge.width() + 2, 0)


class _Item(QFrame):
    def __init__(self, panel, note: Note):
        super().__init__()
        self.panel, self.note = panel, note
        self.setObjectName("NoteItem")
        self.setCursor(Qt.PointingHandCursor)
        bg = theme.rgba(theme.ACCENT, 0.07) if not note.read else "transparent"
        self.setStyleSheet(f"#NoteItem {{ background: {bg}; border-radius: 8px; }}"
                           f"#NoteItem:hover {{ background: {theme.HOVER}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        h.setSpacing(10)
        icon, col = STYLE.get(note.cat, ("info", theme.ACCENT))
        ic = QLabel(theme.ICONS.get(icon, ""))
        ic.setFixedSize(30, 30)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background: {theme.rgba(col, 0.15)}; color: {col}; border-radius: 15px;"
                         f"font-family: '{theme.ICON_FONT}'; font-size: 14px;")
        h.addWidget(ic, 0, Qt.AlignTop)
        col_l = QVBoxLayout()
        col_l.setSpacing(1)
        top = QHBoxLayout()
        t = QLabel(note.title)
        t.setStyleSheet(f"color: {theme.TITLE}; font-weight: {700 if not note.read else 500}; background: transparent;")
        top.addWidget(t, 1)
        when = QLabel(_fmt_seen(note.seen))
        when.setStyleSheet(f"color: {theme.FAINT}; font-size: 8pt; background: transparent;")
        top.addWidget(when)
        if not note.read:
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {theme.ACCENT}; font-size: 8pt; background: transparent;")
            top.addWidget(dot)
        col_l.addLayout(top)
        txt = QLabel(note.text)
        txt.setWordWrap(True)
        txt.setStyleSheet(f"color: {theme.TEXT_2}; font-size: 9pt; background: transparent;")
        col_l.addWidget(txt)
        h.addLayout(col_l, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.panel.open_note(self.note)
        super().mouseReleaseEvent(e)


class NotificationPanel(QFrame):
    """Drop-down panel under the bell: today's summary + the list of alerts."""

    def __init__(self, main, notifier: Notifier):
        super().__init__(main, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.main, self.n = main, notifier
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(470)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("NotifyBox")
        box.setStyleSheet(f"#NotifyBox {{ background: {theme.CARD}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}")
        outer.addWidget(box)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(8)
        head = QHBoxLayout()
        t = QLabel("Notifications")
        t.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {theme.TITLE}; background: transparent;")
        head.addWidget(t)
        self.count_lbl = QLabel()
        self.count_lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        head.addWidget(self.count_lbl)
        head.addStretch(1)
        self.b_read = QPushButton("Mark all as read")
        self.b_read.setObjectName("Link")
        self.b_read.setCursor(Qt.PointingHandCursor)
        self.b_read.clicked.connect(lambda: (self.n.mark_all_read(), self.populate()))
        head.addWidget(self.b_read)
        gear = QToolButton()
        gear.setIcon(glyph_icon("settings", theme.MUTED, 28))
        gear.setToolTip("Notification settings")
        gear.setCursor(Qt.PointingHandCursor)
        gear.clicked.connect(self._settings)
        head.addWidget(gear)
        lay.addLayout(head)

        sub = QLabel("TODAY AT A GLANCE")
        sub.setStyleSheet(f"color: {theme.FAINT}; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; background: transparent;")
        lay.addWidget(sub)
        self.chips = QGridLayout()
        self.chips.setSpacing(6)
        lay.addLayout(self.chips)

        sub2 = QLabel("ALERTS")
        sub2.setStyleSheet(sub.styleSheet())
        lay.addWidget(sub2)
        self.sa = QScrollArea()
        self.sa.setWidgetResizable(True)
        self.sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sa.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.list_w = QWidget()
        self.list_w.setStyleSheet("background: transparent;")
        self.list_l = QVBoxLayout(self.list_w)
        self.list_l.setContentsMargins(0, 0, 4, 0)
        self.list_l.setSpacing(4)
        self.sa.setWidget(self.list_w)
        lay.addWidget(self.sa, 1)
        foot = QLabel()
        foot.setObjectName("CardHint")
        foot.setStyleSheet("background: transparent;")
        self.foot = foot
        lay.addWidget(foot)

    def populate(self):
        while self.chips.count():
            w = self.chips.takeAt(0).widget()
            if w:
                w.deleteLater()
        today = date.today()
        for i, (lbl, c, key, col) in enumerate(x for x in summary(self.main.vos_all, today)):
            b = QPushButton(f"{c}  {lbl}")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: {theme.rgba(col, 0.12 if c else 0.05)}; color: {col if c else theme.FAINT};"
                            f" border: none; border-radius: 8px; padding: 6px 8px; font-weight: 600; text-align: left; }}"
                            f"QPushButton:hover {{ background: {theme.rgba(col, 0.22)}; }}")
            b.clicked.connect(lambda _=False, k=key: self._queue(k))
            self.chips.addWidget(b, i // 2, i % 2)
        while self.list_l.count():
            it = self.list_l.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        notes = self.n.visible()
        unread = sum(1 for x in notes if not x.read)
        self.count_lbl.setText(f"· {unread} unread" if unread else "")
        self.b_read.setVisible(unread > 0)
        if not notes:
            e = QLabel("You're all caught up.\nNew alerts about overdue VOs, VOC meetings and returned files appear here.")
            e.setAlignment(Qt.AlignCenter)
            e.setWordWrap(True)
            e.setStyleSheet(f"color: {theme.MUTED}; padding: 24px; background: transparent;")
            self.list_l.addWidget(e)
        for note in notes[:60]:
            self.list_l.addWidget(_Item(self, note))
        self.list_l.addStretch(1)
        cfg = load_cfg()
        self.foot.setText(("Windows pop-ups on" if cfg["popups"] else "Windows pop-ups off")
                          + (f" · daily summary at {cfg['digest_time']}" if cfg["digest"] else "")
                          + f" · checked {datetime.now():%H:%M}")
        h = min(620, 250 + max(1, min(len(notes), 6)) * 74)
        self.setFixedHeight(h)

    def show_under(self, anchor):
        self.populate()
        p = anchor.mapToGlobal(QPoint(anchor.width() - self.width(), anchor.height() + 6))
        scr = (anchor.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        p.setX(max(scr.left() + 8, min(p.x(), scr.right() - self.width() - 8)))
        p.setY(min(p.y(), scr.bottom() - self.height() - 8))
        self.move(p)
        self.show()

    def open_note(self, note: Note):
        self.n.mark_read([note.key])
        self.hide()
        if note.action == "meetings":
            self.main.go("meetings")
        else:
            ids = set(note.vo_ids)
            if len(ids) == 1:
                self.main.edit_vo(next(iter(ids)))
            else:
                self.main.drill(note.title, lambda v, ids=ids: v.get("id") in ids)

    def _queue(self, key):
        self.hide()
        if key == "meetings":
            self.main.go("meetings")
        else:
            self.main.go("queues")
            self.main.pages["queues"].show_queue(key)

    def _settings(self):
        self.hide()
        self.main.go("settings")
        self.main.pages["settings"].show_notifications()
