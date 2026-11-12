"""Gantt-style timeline: one bar per VO, coloured by the time spent in each workflow stage."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QScrollArea, QToolTip, QVBoxLayout, QWidget)

from .. import logic, theme
from ..widgets import Card, ufont

SEGMENTS = [  # (from key, to key, label, colour)
    ("received_date", "voc_date", "Receipt → VOC meeting", "#0891B2"),
    ("voc_date", "_sign_start", "VOC → signing (incl. PMU corrections)", "#EA580C"),
    ("_sign_start", "sig_addl_gm", "Signing (CQS → DGMs)", "#2563EB"),
    ("sig_addl_gm", "sig_gm", "Addl. GM → GM", "#0D9488"),
]
LABEL_W = 300
ROW_H = 26


def _segments(v, today):
    d = {k: logic.to_date(v.get(k)) for k in ("received_date", "voc_date", "sig_addl_gm", "sig_gm")}
    sig = [logic.to_date(v.get(k)) for k in ("sig_cqs", "sig_agm", "sig_dgm_f", "sig_dgm_pd", "sig_dgm_wsp")]
    sig = [s for s in sig if s]
    d["_sign_start"] = min(sig) if sig else None
    out = []
    start = d["received_date"]
    if not start:
        return out, None
    cur = start
    for a, b, label, col in SEGMENTS:
        if d.get(a) is None and a != "received_date":
            continue
        s = d.get(a) or cur
        e = d.get(b)
        if e is None:
            out.append((max(s, cur), today, label, col, True))
            return out, today
        if e >= s:
            out.append((max(s, cur), e, label, col, False))
            cur = e
    return out, cur


class Ruler(QWidget):
    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        self.setFixedHeight(28)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.canvas
        if not c.start:
            return
        p.setFont(ufont(8))
        x0, w = LABEL_W, self.width() - LABEL_W - 16
        span = max((c.end - c.start).days, 1)
        d = date(c.start.year, c.start.month, 1)
        step = 1 if span < 500 else 3
        while d <= c.end:
            x = x0 + w * (d - c.start).days / span
            if x >= x0:
                p.setPen(QColor(theme.AXIS))
                p.drawLine(QPointF(x, 18), QPointF(x, 28))
                p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(x + 3, 2, 60, 16), Qt.AlignLeft | Qt.AlignVCenter, d.strftime("%b %y"))
            m = d.month - 1 + step
            d = date(d.year + m // 12, m % 12 + 1, 1)
        p.setPen(QColor(theme.TITLE))
        p.setFont(ufont(8.5, QFont.DemiBold))
        p.drawText(QRectF(8, 2, LABEL_W - 16, 24), Qt.AlignLeft | Qt.AlignVCenter, f"{len(c.rows)} Variation Orders")


class Canvas(QWidget):
    clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.rows = []
        self.start = self.end = None
        self.setMouseTracking(True)

    def set_rows(self, rows):
        today = date.today()
        self.rows = []
        for v in rows:
            segs, _ = _segments(v, today)
            if segs:
                self.rows.append((v, segs))
        if self.rows:
            self.start = min(s[0][0] for _, s in self.rows)
            self.end = max(today, max(s[-1][1] for _, s in self.rows)) + timedelta(days=5)
        else:
            self.start = self.end = None
        self.setMinimumHeight(max(200, len(self.rows) * ROW_H + 10))
        self.update()

    def sizeHint(self):
        return QSize(900, max(200, len(self.rows) * ROW_H + 10))

    def _x(self, d):
        w = self.width() - LABEL_W - 16
        return LABEL_W + w * (d - self.start).days / max((self.end - self.start).days, 1)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "No VOs with a received date in this scope.")
            return
        today = date.today()
        vis = e.rect()
        first = max(0, vis.top() // ROW_H - 1)
        last = min(len(self.rows), vis.bottom() // ROW_H + 2)
        # month grid
        d = date(self.start.year, self.start.month, 1)
        p.setPen(QPen(QColor(theme.GRID), 1))
        while d <= self.end:
            x = self._x(d)
            if x >= LABEL_W:
                p.drawLine(QPointF(x, vis.top()), QPointF(x, vis.bottom()))
            m = d.month
            d = date(d.year + m // 12, m % 12 + 1, 1)
        tx = self._x(today)
        p.setPen(QPen(QColor(theme.DANGER), 1.5, Qt.DashLine))
        p.drawLine(QPointF(tx, vis.top()), QPointF(tx, vis.bottom()))
        f1, f2 = ufont(8.5, QFont.DemiBold), ufont(8)
        for i in range(first, last):
            v, segs = self.rows[i]
            y = i * ROW_H
            if i % 2:
                p.fillRect(QRectF(0, y, self.width(), ROW_H), QColor(theme.ZEBRA))
            p.setFont(f1)
            p.setPen(QColor(logic.STATUS_COLORS[v["_status"]]))
            p.drawText(QRectF(8, y, 14, ROW_H), Qt.AlignCenter, "●")
            p.setPen(QColor(theme.TITLE))
            p.drawText(QRectF(24, y, 120, ROW_H), Qt.AlignLeft | Qt.AlignVCenter, v.get("project") or "–")
            p.setFont(f2)
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(130, y, LABEL_W - 136, ROW_H), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(logic.vo_reference(v) + "  " + (v.get("subject") or ""), Qt.ElideRight, LABEL_W - 140))
            for s, e2, label, col, open_ in segs:
                x1, x2 = self._x(s), max(self._x(e2), self._x(s) + 2)
                r = QRectF(x1, y + 6, x2 - x1, ROW_H - 12)
                c = QColor(col)
                if open_:
                    c.setAlpha(150)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawRoundedRect(r, 3, 3)
                if open_:
                    p.setBrush(QBrush(QColor(255, 255, 255, 90), Qt.BDiagPattern))
                    p.drawRoundedRect(r, 3, 3)
            if v["_status"] == logic.APPROVED:
                ex = self._x(segs[-1][1])
                p.setBrush(QColor(theme.SUCCESS))
                p.drawEllipse(QPointF(ex, y + ROW_H / 2), 4, 4)
            elif v["_age"] is not None:
                p.setPen(QColor(theme.DANGER if v["_overdue"] else theme.MUTED))
                p.setFont(f2)
                p.drawText(QRectF(self._x(today) + 4, y, 60, ROW_H), Qt.AlignLeft | Qt.AlignVCenter, f"{v['_age']}d")

    def _hit(self, pos):
        i = int(pos.y() // ROW_H)
        if 0 <= i < len(self.rows):
            return i
        return None

    def mouseMoveEvent(self, e):
        i = self._hit(e.position())
        if i is None:
            QToolTip.hideText()
            return
        v, segs = self.rows[i]
        lines = [f"<b>{v.get('project')} · {logic.vo_reference(v)}</b>", f"<i>{(v.get('subject') or '')[:90]}</i>",
                 f"Status: <b>{v['_status']}</b>"]
        for s, e2, label, col, open_ in segs:
            lines.append(f"<span style='color:{col}'>■</span> {label}: {(e2 - s).days} days"
                         + (" (still waiting)" if open_ else ""))
        lines.append("<i style='color:#7DD3FC'>Click to open</i>")
        self.setCursor(Qt.PointingHandCursor)
        QToolTip.showText(e.globalPosition().toPoint(), "<br>".join(lines))

    def mouseReleaseEvent(self, e):
        i = self._hit(e.position())
        if i is not None:
            self.clicked.emit(i)


class TimelinePage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.vos = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 20)
        lay.setSpacing(10)
        bar = Card()
        r = QHBoxLayout()
        r.addWidget(QLabel("Show:"))
        self.scope = QComboBox()
        self.scope.addItems(["In progress", "All VOs", "Approved by GM", "Overdue only"])
        r.addWidget(self.scope)
        r.addWidget(QLabel("Sort by:"))
        self.sort = QComboBox()
        self.sort.addItems(["Days pending (longest first)", "Received date (newest first)", "Received date (oldest first)", "Project"])
        r.addWidget(self.sort)
        r.addStretch(1)
        hint = QLabel("Hover a bar for details · click to open the VO · hatched = still waiting")
        hint.setObjectName("CardHint")
        r.addWidget(hint)
        bar.lay.addLayout(r)
        r2 = QHBoxLayout()
        r2.setSpacing(18)
        for label, col in [(s[2], s[3]) for s in SEGMENTS]:
            lb = QLabel(f"<span style='color:{col}; font-size:12pt'>■</span> {label}")
            lb.setTextFormat(Qt.RichText)
            r2.addWidget(lb)
        lb = QLabel(f"<span style='color:{theme.DANGER}; font-weight:700'>┆</span> today  ·  "
                    f"<span style='color:{theme.SUCCESS}'>●</span> approved")
        lb.setTextFormat(Qt.RichText)
        r2.addWidget(lb)
        r2.addStretch(1)
        bar.lay.addLayout(r2)
        lay.addWidget(bar)
        card = Card()
        card.lay.setContentsMargins(6, 6, 6, 6)
        self.canvas = Canvas()
        self.ruler = Ruler(self.canvas)
        card.lay.addWidget(self.ruler)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(self.canvas)
        card.lay.addWidget(sa, 1)
        lay.addWidget(card, 1)
        self.scope.currentIndexChanged.connect(self.update_view)
        self.sort.currentIndexChanged.connect(self.update_view)
        self.canvas.clicked.connect(self._open)

    def refresh(self, vos):
        self.vos = vos
        self.update_view()

    def update_view(self):
        s = self.scope.currentIndex()
        pred = [lambda v: v["_pending"], lambda v: True, lambda v: v["_status"] == logic.APPROVED,
                lambda v: v["_overdue"]][s]
        rows = [v for v in self.vos if pred(v)]
        k = self.sort.currentIndex()
        if k == 0:
            rows.sort(key=lambda v: -(v["_days"] or 0))
        elif k == 1:
            rows.sort(key=lambda v: v.get("received_date") or "", reverse=True)
        elif k == 2:
            rows.sort(key=lambda v: v.get("received_date") or "")
        else:
            rows.sort(key=lambda v: (v.get("project") or "", v.get("received_date") or ""))
        self.canvas.set_rows(rows)
        self.ruler.update()

    def _open(self, i):
        ids = [v["id"] for v, _ in self.canvas.rows]
        self.main.edit_vo(ids[i], nav_ids=ids)
