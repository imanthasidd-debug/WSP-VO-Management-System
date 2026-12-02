"""Reusable UI building blocks: cards, KPI tiles, smart tables, delegates, charts, timelines."""
from __future__ import annotations

import logging
import math
import os
import time
from datetime import date, timedelta

from PySide6.QtCharts import (QAbstractBarSeries, QBarCategoryAxis, QBarSeries, QBarSet, QChart,
                              QChartView, QHorizontalBarSeries, QHorizontalStackedBarSeries, QLegend,
                              QLineSeries, QPieSeries, QStackedBarSeries, QValueAxis)
from PySide6.QtCore import (QAbstractTableModel, QDate, QEasingCurve, QEvent, QMargins, QModelIndex,
                            QPointF, QPropertyAnimation, QRectF, QSettings, QSortFilterProxyModel, Qt,
                            QSize, QTimer, Signal)
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QFontMetricsF, QIcon, QKeySequence,
                           QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDateEdit, QFrame,
                               QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGraphicsView, QHBoxLayout,
                               QHeaderView, QLabel, QMenu, QPushButton, QSizePolicy, QStyle,
                               QStyledItemDelegate, QTableView, QToolButton, QToolTip, QVBoxLayout,
                               QWidget)

from . import logic, theme

# Per-PC settings key (registry HKCU\Software\NWSDB\AquaVO – internal name kept so existing settings
# survive the rename). AQUAVO_SETTINGS lets tests use a separate, throw-away key.
SETTINGS = ("NWSDB", os.environ.get("AQUAVO_SETTINGS") or "AquaVO")


def ufont(size: float, weight=None) -> QFont:
    f = QFont("Segoe UI")
    f.setPointSizeF(size)
    if weight is not None:
        f.setWeight(weight)
    return f


# ---------------------------------------------------------------------------
# icons / logo
# ---------------------------------------------------------------------------
_icon_cache: dict = {}


def glyph_icon(name: str, color: str | None = None, size: int = 32) -> QIcon:
    color = color or theme.TEXT
    key = (name, color, size, theme.ICON_FONT)
    if key in _icon_cache:
        return _icon_cache[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont(theme.ICON_FONT)
    f.setPixelSize(int(size * 0.70))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignCenter, theme.ICONS.get(name, name))
    p.end()
    ic = QIcon(pm)
    _icon_cache[key] = ic
    return ic


def glyph_label(name: str, color: str, px: int = 18) -> QLabel:
    lb = QLabel(theme.ICONS.get(name, name))
    lb.setStyleSheet(f"color: {color}; background: transparent; font-family: '{theme.ICON_FONT}'; font-size: {px}px;")
    return lb


def glyph_html(name: str, color: str, px: int = 14) -> str:
    return (f"<span style=\"font-family:'{theme.ICON_FONT}'; font-size:{px}px; color:{color}\">"
            f"{theme.ICONS.get(name, name)}</span>")


def app_logo_pixmap(size=256) -> QPixmap:
    """AquaVO logo: a water drop with a check mark on a gradient tile."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size
    r = QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor("#0B1F3A"))
    g.setColorAt(1, QColor("#0E7490"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(r, s * 0.22, s * 0.22)
    path = QPainterPath()
    cx, top, bottom = s * 0.5, s * 0.16, s * 0.80
    rad = s * 0.24
    path.moveTo(cx, top)
    path.cubicTo(cx + s * 0.05, top + s * 0.12, cx + rad, bottom - rad * 1.25, cx + rad, bottom - rad)
    path.arcTo(QRectF(cx - rad, bottom - 2 * rad, 2 * rad, 2 * rad), 0, -180)
    path.cubicTo(cx - rad, bottom - rad * 1.25, cx - s * 0.05, top + s * 0.12, cx, top)
    dg = QLinearGradient(QPointF(cx, top), QPointF(cx, bottom))
    dg.setColorAt(0, QColor("#67E8F9"))
    dg.setColorAt(1, QColor("#06B6D4"))
    p.setBrush(dg)
    p.drawPath(path)
    pen = QPen(QColor("white"), s * 0.055, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    ck = QPainterPath()
    ck.moveTo(cx - s * 0.11, bottom - rad * 0.95)
    ck.lineTo(cx - s * 0.025, bottom - rad * 0.55)
    ck.lineTo(cx + s * 0.12, bottom - rad * 1.35)
    p.drawPath(ck)
    p.end()
    return pm


def splash_pixmap(w=560, h=320) -> QPixmap:
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#0B1F3A"))
    g.setColorAt(1, QColor("#0E5A73"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, w, h), 18, 18)
    # decorative waves
    for i, a in enumerate((26, 18, 12)):
        wave = QPainterPath()
        y0 = h * (0.70 + i * 0.08)
        wave.moveTo(0, y0)
        for x in range(0, w + 40, 40):
            wave.quadTo(x + 20, y0 - 14 + i * 4, x + 40, y0)
        wave.lineTo(w, h)
        wave.lineTo(0, h)
        wave.closeSubpath()
        p.setBrush(QColor(6, 182, 212, a))
        p.drawPath(wave)
    p.drawPixmap(40, 64, app_logo_pixmap(120))
    p.setPen(QColor("white"))
    f = ufont(19, QFont.Bold)
    p.setFont(f)
    p.drawText(QRectF(184, 56, w - 200, 68), Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap, theme.APP_NAME)
    p.setPen(QColor("#7DD3FC"))
    p.setFont(ufont(11, QFont.DemiBold))
    p.drawText(QRectF(186, 124, w - 200, 24), Qt.AlignLeft, theme.APP_TAGLINE)
    p.setPen(QColor("#A5C8DD"))
    p.setFont(ufont(9))
    p.drawText(QRectF(186, 150, w - 200, 22), Qt.AlignLeft, f"{theme.ORG_NAME}")
    p.drawText(QRectF(24, h - 34, w - 48, 20), Qt.AlignRight, f"Version {theme.VERSION}")
    p.end()
    return pm


def shadow(w: QWidget, blur=18, dy=3):
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setColor(QColor(5, 20, 45, theme.SHADOW_ALPHA))
    eff.setOffset(0, dy)
    w.setGraphicsEffect(eff)


# ---------------------------------------------------------------------------
# cards, buttons, banners, toast
# ---------------------------------------------------------------------------
class Card(QFrame):
    clicked = Signal()

    def __init__(self, title: str | None = None, hint: str | None = None, parent=None, clickable=False):
        super().__init__(parent)
        self.setObjectName("Card")
        self._clickable = clickable
        if clickable:
            self.setProperty("clickable", "true")
            self.setCursor(Qt.PointingHandCursor)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(8)
        self.head = QHBoxLayout()
        self.title_lbl = None
        if title:
            self.title_lbl = QLabel(title)
            self.title_lbl.setObjectName("CardTitle")
            self.head.addWidget(self.title_lbl)
            self.head.addStretch(1)
            self.lay.addLayout(self.head)
            if hint:
                h = QLabel(hint)
                h.setObjectName("CardHint")
                h.setWordWrap(True)
                self.lay.addWidget(h)
        shadow(self)

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class KpiCard(QFrame):
    clicked = Signal()

    def __init__(self, title: str, icon: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setProperty("clickable", "true")
        self.setCursor(Qt.PointingHandCursor)
        self.color = color
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 14, 14)
        lay.setSpacing(12)
        badge = QLabel(theme.ICONS.get(icon, icon))
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(44, 44)
        badge.setStyleSheet(f"background: {theme.rgba(color, 0.15)}; color: {color}; border-radius: 22px;"
                            f"font-family: '{theme.ICON_FONT}'; font-size: 19px;")
        lay.addWidget(badge, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.t = QLabel(title.upper())
        self.t.setObjectName("KpiTitle")
        self.v = QLabel("–")
        self.v.setObjectName("KpiValue")
        self.v.setStyleSheet(f"color: {color};")
        self.s = QLabel("")
        self.s.setObjectName("KpiSub")
        col.addWidget(self.t)
        col.addWidget(self.v)
        col.addWidget(self.s)
        lay.addLayout(col, 1)
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Click to see these VOs")
        shadow(self)

    def set(self, value, sub="", title=None):
        self.v.setText(str(value))
        self.s.setText(sub)
        if title:
            self.t.setText(title.upper())

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(0, 12, 4, self.height() - 24), 2, 2)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


def icon_button(text: str, icon: str, primary=False, danger=False, tooltip=None, kind=None) -> QPushButton:
    kind = kind or ("primary" if primary else "danger" if danger else "default")
    b = QPushButton(text)
    color = {"primary": "white", "danger": theme.DANGER, "dangersolid": "white"}.get(kind, theme.LINK)
    b.setIcon(glyph_icon(icon, color, 32))
    b.setObjectName({"primary": "Primary", "danger": "Danger", "dangersolid": "DangerSolid",
                     "ghost": "Ghost", "header": "HeaderBtn"}.get(kind, ""))
    if kind == "header":
        b.setIcon(glyph_icon(icon, "white", 32))
    b.setCursor(Qt.PointingHandCursor)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def tool_button(icon: str, tooltip: str, color=None, size=18) -> QToolButton:
    tb = QToolButton()
    tb.setIcon(glyph_icon(icon, color or theme.LINK, 32))
    tb.setIconSize(QSize(size, size))
    tb.setToolTip(tooltip)
    tb.setCursor(Qt.PointingHandCursor)
    return tb


class Banner(QFrame):
    """Inline warning / info message box used inside pages and dialogs."""

    def __init__(self, kind="warn", parent=None):
        super().__init__(parent)
        self.setObjectName("BannerWarn" if kind == "warn" else "BannerInfo")
        color = theme.WARNING if kind == "warn" else theme.LINK
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        lay.addWidget(glyph_label("warning" if kind == "warn" else "info", color, 18), 0, Qt.AlignTop)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setStyleSheet(f"color: {theme.TEXT_2};")
        lay.addWidget(self.text, 1)
        self.hide()

    def set_items(self, title, items, max_items=5):
        if not items:
            self.hide()
            return
        more = f"<br><i>+ {len(items) - max_items} more…</i>" if len(items) > max_items else ""
        self.text.setText(f"<b>{title}</b><br>" + "<br>".join(f"• {i}" for i in items[:max_items]) + more)
        self.show()

    def set_text(self, html):
        self.text.setText(html)
        self.setVisible(bool(html))


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(f"QFrame {{ background: {theme.SIDEBAR}; border: 1px solid {theme.rgba(theme.ACCENT, 0.6)};"
                           f" border-radius: 10px; }} QLabel {{ color: white; background: transparent; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 18, 10)
        lay.setSpacing(10)
        self.icon = glyph_label("check", theme.ACCENT, 16)
        self.lbl = QLabel()
        lay.addWidget(self.icon)
        lay.addWidget(self.lbl)
        self.eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.eff)
        self.anim = QPropertyAnimation(self.eff, b"opacity", self)
        self.anim.setDuration(260)
        self.anim.finished.connect(self._anim_done)
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fade_out)

    def show_msg(self, text, ms=3600, kind="ok"):
        icon, col = {"ok": ("check", theme.ACCENT), "warn": ("warning", theme.AMBER),
                     "info": ("info", theme.ACCENT), "sync": ("sync", theme.ACCENT)}.get(kind, ("check", theme.ACCENT))
        self.icon.setText(theme.ICONS[icon])
        self.icon.setStyleSheet(f"color: {col}; font-family: '{theme.ICON_FONT}'; font-size: 16px;")
        self.lbl.setText(text)
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.show()
        self.anim.stop()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    def reposition(self):
        p = self.parentWidget()
        self.move(p.width() - self.width() - 28, p.height() - self.height() - 28)

    def _fade_out(self):
        self.anim.stop()
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _anim_done(self):
        if self.eff.opacity() < 0.05:
            self.hide()


# ---------------------------------------------------------------------------
# table model / proxy / delegates
# ---------------------------------------------------------------------------
NUMERIC = ("money", "mn", "int", "pct", "days")


class DictTableModel(QAbstractTableModel):
    """columns: (key, header, kind); kind in text, date, money, mn, int, status, progress, days, pct, flags."""

    def __init__(self, columns, rows=None, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.rows = rows or []
        self.editable: set = set()
        self.can_edit = True
        self.on_edit = None

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.columns[section][1]
            if role == Qt.ToolTipRole and self.columns[section][0] in self.editable and self.can_edit:
                return "Editable – select a cell and click it again (or press F2) to change the date"
        return None

    def row(self, r):
        return self.rows[r]

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.can_edit and self.columns[index.column()][0] in self.editable:
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        rec = self.rows[index.row()]
        key = self.columns[index.column()][0]
        if self.on_edit and self.on_edit(rec, key, value):
            rec[key] = value
            self.dataChanged.emit(index, index)
            return True
        return False

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        rec = self.rows[index.row()]
        key, _, kind = self.columns[index.column()]
        v = rec.get(key)
        if role == Qt.DisplayRole:
            if kind == "date":
                return logic.fmt_date(v)
            if kind == "money":
                return logic.fmt_money(v) if not isinstance(v, str) else v
            if kind == "mn":
                return logic.fmt_money((logic.to_num(v) or 0) / 1e6, 2) if v is not None else ""
            if kind == "pct":
                return "" if v is None else (f"{v:.2f}%" if not isinstance(v, str) else v)
            if kind in ("int", "days"):
                return "" if v is None else (f"{int(v):,}" if not isinstance(v, str) else v)
            if kind in ("progress", "flags"):
                return ""
            if v is None:
                return ""
            return str(v).replace("\n", " ")
        if role == Qt.EditRole:
            return v
        if role == Qt.ToolTipRole:
            if kind == "text" and v and len(str(v)) > 30:
                return str(v)
            if kind == "status":
                return v
            if kind == "flags":
                tips = []
                if rec.get("_att"):
                    tips.append(f"{rec['_att']} attachment(s)")
                if rec.get("_issues"):
                    tips.append("Date-order warnings:\n• " + "\n• ".join(rec["_issues"]))
                return "\n".join(tips) or None
        if role == Qt.TextAlignmentRole:
            if kind in NUMERIC:
                return int(Qt.AlignRight | Qt.AlignVCenter)
            if kind in ("date", "status"):
                return int(Qt.AlignCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ForegroundRole:
            if kind == "days" and isinstance(v, (int, float)) and rec.get("_pending", True):
                if v > logic.OVERDUE_DAYS:
                    return QColor(theme.DANGER)
                if v > logic.OVERDUE_DAYS / 2:
                    return QColor(theme.WARNING)
            if kind in ("money", "mn") and (logic.to_num(v) or 0) < 0:
                return QColor(theme.DANGER)
            if kind == "pct" and isinstance(v, (int, float)) and v > logic.MINISTRY_PCT:
                return QColor(theme.DANGER)
            if key in self.editable and self.can_edit:
                return QColor(theme.LINK)
        if role == Qt.FontRole:
            if kind == "days" and isinstance(v, (int, float)) and v > logic.OVERDUE_DAYS and rec.get("_pending", True):
                f = QFont()
                f.setBold(True)
                return f
            if rec.get("_bold"):
                f = QFont()
                f.setBold(True)
                return f
        if role == Qt.UserRole:  # sort key
            if kind == "date":
                d = logic.to_date(v)
                return d.isoformat() if d else ""
            if kind in NUMERIC:
                n = logic.to_num(v)
                return n if n is not None else -1e18
            if kind == "status":
                return logic.STATUS_ORDER.index(v) if v in logic.STATUS_ORDER else -1
            if kind == "progress":
                return rec.get("_progress", 0)
            if kind == "flags":
                return (rec.get("_att") or 0) + 100 * len(rec.get("_issues") or [])
            return str(v or "").lower()
        if role == Qt.UserRole + 1:
            return rec
        return None


class VOFilterProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.filters: dict = {}
        self.predicate = None
        self.drill = None
        self.setSortRole(Qt.UserRole)

    def set_text(self, t):
        self.text = (t or "").strip().lower()
        self.invalidateFilter()

    def set_filter(self, key, value, refresh=True):
        if value in (None, "", "All"):
            self.filters.pop(key, None)
        else:
            self.filters[key] = value
        if refresh:
            self.invalidateFilter()

    def filterAcceptsRow(self, src_row, src_parent):
        rec = self.sourceModel().row(src_row)
        for k, val in self.filters.items():
            if str(rec.get(k)) != str(val):
                return False
        if self.predicate and not self.predicate(rec):
            return False
        if self.drill and not self.drill(rec):
            return False
        if self.text:
            hay = rec.get("_search")
            if hay is None:
                hay = " ".join(str(v) for k, v in rec.items() if not k.startswith("_") and v).lower()
            return all(tok in hay for tok in self.text.split())
        return True

    def lessThan(self, a, b):
        va, vb = a.data(Qt.UserRole), b.data(Qt.UserRole)
        try:
            return va < vb
        except TypeError:
            return str(va) < str(vb)


class StatusDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        status = index.data(Qt.DisplayRole)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.SEL))
        if status:
            color = QColor(logic.STATUS_COLORS.get(status, theme.MUTED))
            f = QFont(option.font)
            f.setPointSizeF(8.5)
            f.setBold(True)
            painter.setFont(f)
            fm = painter.fontMetrics()
            maxw = option.rect.width() - 12
            text = fm.elidedText(status, Qt.ElideRight, maxw - 22)
            w = min(fm.horizontalAdvance(text) + 24, maxw)
            h = fm.height() + 8
            r = QRectF(option.rect.center().x() - w / 2, option.rect.center().y() - h / 2, w, h)
            bg = QColor(color)
            bg.setAlpha(34 if theme.MODE == "light" else 60)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(r, h / 2, h / 2)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(r.left() + 9, r.center().y()), 3, 3)
            painter.setPen(color.darker(115) if theme.MODE == "light" else color.lighter(135))
            painter.drawText(r.adjusted(16, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, text)
        painter.restore()


class ProgressDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        rec = index.data(Qt.UserRole + 1)
        pct = rec.get("_progress", 0)
        color = QColor(logic.STATUS_COLORS.get(rec.get("_status"), theme.ACCENT))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.SEL))
        r = option.rect.adjusted(8, 0, -42, 0)
        bar = QRectF(r.left(), r.center().y() - 3, max(r.width(), 4), 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.TRACK))
        painter.drawRoundedRect(bar, 3, 3)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * pct / 100, bar.height()), 3, 3)
        f = QFont(option.font)
        f.setPointSizeF(8.5)
        painter.setFont(f)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(option.rect.adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter, f"{pct}%")
        painter.restore()


class FlagsDelegate(QStyledItemDelegate):
    """Small icons: paper-clip for attachments, warning for date-order issues, flag for Ministry."""

    def paint(self, painter, option, index):
        rec = index.data(Qt.UserRole + 1)
        painter.save()
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.SEL))
        f = QFont(theme.ICON_FONT)
        f.setPixelSize(13)
        painter.setFont(f)
        x = option.rect.left() + 6
        y = option.rect.top()
        h = option.rect.height()
        for show, icon, col in ((rec.get("_att"), "attach", theme.LINK),
                                (rec.get("_issues"), "warning", theme.WARNING),
                                (rec.get("_ministry"), "flag", theme.INDIGO)):
            if show:
                painter.setPen(QColor(col))
                painter.drawText(QRectF(x, y, 18, h), Qt.AlignCenter, theme.ICONS[icon])
                x += 18
        painter.restore()


class DateEditDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        de = QDateEdit(parent)
        de.setCalendarPopup(True)
        de.setDisplayFormat("dd MMM yyyy")
        return de

    def setEditorData(self, editor, index):
        d = logic.to_date(index.data(Qt.EditRole)) or date.today()
        editor.setDate(QDate(d.year, d.month, d.day))

    def setModelData(self, editor, model, index):
        q = editor.date()
        model.setData(index, date(q.year(), q.month(), q.day()).isoformat(), Qt.EditRole)


# ---------------------------------------------------------------------------
# DataTable: table + totals footer + empty state + column chooser + copy + saved layout
# ---------------------------------------------------------------------------
class DataTable(QWidget):
    activated = Signal(dict)

    WIDTHS = {"date": 100, "money": 130, "mn": 100, "int": 80, "status": 215, "progress": 115,
              "days": 66, "pct": 76, "text": 140, "flags": 58}

    def __init__(self, columns, table_id=None, hidden=(), widths=None, totals=True,
                 empty_title="Nothing to show", empty_text="No records match the current filters.",
                 stretch_key=None, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.table_id = table_id
        self.default_hidden = set(hidden)
        self.widths = widths or {}
        self.stretch_key = stretch_key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.model = DictTableModel(columns)
        self.proxy = VOFilterProxy()
        self.proxy.setSourceModel(self.model)
        tv = QTableView()
        self.table = tv
        tv.setModel(self.proxy)
        tv.setSortingEnabled(True)
        tv.setAlternatingRowColors(True)
        tv.setSelectionBehavior(QAbstractItemView.SelectRows)
        tv.setSelectionMode(QAbstractItemView.ExtendedSelection)
        tv.setEditTriggers(QAbstractItemView.EditKeyPressed | QAbstractItemView.SelectedClicked)
        tv.verticalHeader().setVisible(False)
        tv.verticalHeader().setDefaultSectionSize(34)
        tv.setShowGrid(False)
        tv.setWordWrap(False)
        tv.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        tv.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        hh = tv.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSectionsMovable(True)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.customContextMenuRequested.connect(lambda pos: self.column_menu(hh.mapToGlobal(pos)))
        self._delegates = [StatusDelegate(tv), ProgressDelegate(tv), FlagsDelegate(tv), DateEditDelegate(tv)]
        for i, (key, _, kind) in enumerate(columns):
            if kind == "status":
                tv.setItemDelegateForColumn(i, self._delegates[0])
            elif kind == "progress":
                tv.setItemDelegateForColumn(i, self._delegates[1])
            elif kind == "flags":
                tv.setItemDelegateForColumn(i, self._delegates[2])
            elif kind == "date":
                tv.setItemDelegateForColumn(i, self._delegates[3])
        lay.addWidget(tv, 1)

        # totals footer
        self.footer = None
        if totals:
            self.fmodel = DictTableModel(columns, [{}])
            ft = QTableView()
            ft.setObjectName("Footer")
            ft.setModel(self.fmodel)
            ft.horizontalHeader().setVisible(False)
            ft.verticalHeader().setVisible(False)
            ft.verticalHeader().setDefaultSectionSize(30)
            ft.setFixedHeight(34)
            ft.setShowGrid(False)
            ft.setFocusPolicy(Qt.NoFocus)
            ft.setSelectionMode(QAbstractItemView.NoSelection)
            ft.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            ft.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            ft.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
            self.footer = ft
            lay.addWidget(ft)
            hh.sectionResized.connect(lambda i, o, n: ft.setColumnWidth(i, n))
            hh.sectionMoved.connect(lambda *_: self._sync_footer_layout())
            tv.horizontalScrollBar().valueChanged.connect(ft.horizontalScrollBar().setValue)
            tv.verticalScrollBar().rangeChanged.connect(lambda *_: self._sync_footer_margin())

        # empty overlay
        self.empty = QLabel(tv.viewport())
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setTextFormat(Qt.RichText)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.set_empty_text(empty_title, empty_text)
        tv.viewport().installEventFilter(self)
        tv.installEventFilter(self)

        for sig in (self.proxy.modelReset, self.proxy.layoutChanged, self.proxy.rowsInserted, self.proxy.rowsRemoved):
            sig.connect(self._after_change)
        tv.doubleClicked.connect(self._double)
        sc = QShortcut(QKeySequence.Copy, tv)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.copy_selection)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.save_state)
        self._apply_defaults()
        self.restore_state()
        hh.sectionResized.connect(lambda *_: self._save_timer.start(800))
        hh.sectionMoved.connect(lambda *_: self._save_timer.start(800))

    # ------------------------------------------------------------- state
    def _sig(self):
        return "|".join(c[0] for c in self.columns)

    def _apply_defaults(self):
        hh = self.table.horizontalHeader()
        for i, (key, _, kind) in enumerate(self.columns):
            self.table.setColumnWidth(i, self.widths.get(key, self.WIDTHS.get(kind, 120)))
            self.table.setColumnHidden(i, key in self.default_hidden)
            if key == self.stretch_key:
                hh.setSectionResizeMode(i, QHeaderView.Stretch)
        self._sync_footer_layout()

    def restore_state(self):
        if not self.table_id:
            return
        s = QSettings(*SETTINGS)
        if s.value(f"tables/{self.table_id}/sig") == self._sig():
            st = s.value(f"tables/{self.table_id}/state")
            if st is not None:
                self.table.horizontalHeader().restoreState(st)
        self._sync_footer_layout()

    def save_state(self):
        if not self.table_id:
            return
        s = QSettings(*SETTINGS)
        s.setValue(f"tables/{self.table_id}/sig", self._sig())
        s.setValue(f"tables/{self.table_id}/state", self.table.horizontalHeader().saveState())

    def reset_layout(self):
        hh = self.table.horizontalHeader()
        for i in range(len(self.columns)):
            vi = hh.visualIndex(i)
            if vi != i:
                hh.moveSection(vi, i)
        self._apply_defaults()
        self.save_state()

    def _sync_footer_layout(self):
        if not self.footer:
            return
        hh = self.table.horizontalHeader()
        fh = self.footer.horizontalHeader()
        for i in range(len(self.columns)):
            self.footer.setColumnHidden(i, self.table.isColumnHidden(i))
            self.footer.setColumnWidth(i, self.table.columnWidth(i))
        for v in range(hh.count()):
            l = hh.logicalIndex(v)
            fv = fh.visualIndex(l)
            if fv != v:
                fh.moveSection(fv, v)
        if self.stretch_key:
            for i, c in enumerate(self.columns):
                if c[0] == self.stretch_key:
                    fh.setSectionResizeMode(i, QHeaderView.Stretch)
        self._sync_footer_margin()

    def _sync_footer_margin(self):
        if not self.footer:
            return
        sb = self.table.verticalScrollBar()
        w = sb.width() if sb.isVisible() or sb.maximum() > 0 else 0
        self.footer.setContentsMargins(0, 0, w, 0)

    # ------------------------------------------------------------- data
    def set_rows(self, rows):
        self.model.set_rows(rows)

    def set_empty_text(self, title, text, icon="search"):
        self.empty.setText(
            f"<div style='text-align:center'>{glyph_html(icon, theme.FAINT, 34)}<br>"
            f"<span style='font-size:12pt; font-weight:600; color:{theme.TEXT_2}'>{title}</span><br>"
            f"<span style='color:{theme.MUTED}'>{text}</span></div>")

    def visible_rows(self):
        p = self.proxy
        return [p.index(i, 0).data(Qt.UserRole + 1) for i in range(p.rowCount())]

    def selected_rows(self):
        rows = sorted({self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.row(r) for r in rows]

    def visible_columns(self):
        hh = self.table.horizontalHeader()
        out = []
        for v in range(hh.count()):
            l = hh.logicalIndex(v)
            if not self.table.isColumnHidden(l):
                out.append(self.columns[l])
        return out

    def _double(self, idx):
        rec = self.proxy.data(idx, Qt.UserRole + 1)
        if rec is not None:
            self.activated.emit(rec)

    def _after_change(self, *a):
        n = self.proxy.rowCount()
        self.empty.setVisible(n == 0)
        self._place_empty()
        self.refresh_footer()

    def _place_empty(self):
        vp = self.table.viewport()
        self.empty.setGeometry(0, 0, vp.width(), vp.height())

    def eventFilter(self, obj, ev):
        if obj is self.table.viewport() and ev.type() == QEvent.Resize:
            self._place_empty()
        if obj is self.table and ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Delete:
            idx = self.table.currentIndex()
            if idx.isValid():
                key = self.columns[self.proxy.mapToSource(idx).column()][0]
                if key in self.model.editable and self.model.can_edit:
                    self.proxy.setData(idx, None, Qt.EditRole)
                    return True
        return super().eventFilter(obj, ev)

    def refresh_footer(self):
        if not self.footer:
            return
        rows = self.visible_rows()
        tot = {}
        label_done = False
        for key, _, kind in self.columns:
            if kind in ("money", "mn"):
                tot[key] = sum(logic.to_num(r.get(key)) or 0 for r in rows)
            elif kind == "int" and key not in ("vo_type_no",):
                vals = [logic.to_num(r.get(key)) for r in rows if logic.to_num(r.get(key)) is not None]
                tot[key] = sum(vals) if vals else None
            elif kind == "days":
                vals = [r.get(key) for r in rows if isinstance(r.get(key), (int, float))]
                tot[key] = f"avg {sum(vals) / len(vals):.0f}" if vals else ""
        for key, _, kind in self.visible_columns():
            if kind not in NUMERIC and kind not in ("flags", "progress", "status") and not label_done:
                tot[key] = f"Σ {len(rows):,} rows"
                label_done = True
        tot["_bold"] = True
        self.fmodel.set_rows([tot])
        self._sync_footer_layout()

    # ------------------------------------------------------------- menus / copy
    def column_menu(self, global_pos):
        m = QMenu(self)
        m.addSection("Show columns")
        for i, (key, label, kind) in enumerate(self.columns):
            a = m.addAction(label.replace("\n", " "))
            a.setCheckable(True)
            a.setChecked(not self.table.isColumnHidden(i))
            a.toggled.connect(lambda on, i=i: self._toggle_col(i, on))
        m.addSeparator()
        m.addAction(glyph_icon("refresh", theme.LINK), "Reset to default layout", self.reset_layout)
        m.exec(global_pos)

    def _toggle_col(self, i, on):
        self.table.setColumnHidden(i, not on)
        if on and self.table.columnWidth(i) < 30:
            self.table.setColumnWidth(i, self.WIDTHS.get(self.columns[i][2], 120))
        self._sync_footer_layout()
        self.refresh_footer()
        self.save_state()

    def copy_selection(self):
        rows = self.selected_rows() or self.visible_rows()
        cols = [c for c in self.visible_columns() if c[2] not in ("progress", "flags")]
        lines = ["\t".join(c[1].replace("\n", " ") for c in cols)]
        for r in rows:
            vals = []
            for key, _, kind in cols:
                v = r.get(key)
                if kind == "date":
                    v = logic.fmt_date(v)
                elif kind == "money":
                    v = "" if v is None else f"{logic.to_num(v) or 0:.2f}"
                vals.append("" if v is None else str(v).replace("\n", " ").replace("\t", " "))
            lines.append("\t".join(vals))
        QApplication.clipboard().setText("\n".join(lines))
        return len(rows)


# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------
class ChartView(QChartView):
    def __init__(self, chart, min_h=280):
        super().__init__(chart)
        self.setRenderHint(QPainter.Antialiasing)
        self.setMinimumHeight(min_h)
        self.setStyleSheet("background: transparent;")
        self.setMouseTracking(True)
        # value labels are painted over the whole chart, so any change repaints all of it
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        paint_value_labels(painter, self.chart())


# ---------------------------------------------------------------------------
# value labels painted on top of charts (bars, line end-points, doughnut slices)
# Labels are skipped when they would not fit, so dense charts stay readable.
# ---------------------------------------------------------------------------
_LOG = logging.getLogger(__name__)


def _ink(color) -> QColor:
    """Readable text colour on top of a filled shape."""
    c = QColor(color)
    lum = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) / 255
    return QColor("#0F172A") if lum > 0.6 else QColor("white")


def _safe_update(chart):
    try:
        chart._lbl_wait = False
        chart.update()
    except RuntimeError:      # chart already deleted
        pass


def _set_labels(chart, spec, key):
    """Stores the label spec; when the data changed, labels fade in after the series animation."""
    chart._labels = spec
    if getattr(chart, "_lbl_key", None) != key:
        chart._lbl_key = key
        chart._lbl_t0 = time.monotonic()
        chart._lbl_wait = False
    chart.update()


def _labels_alpha(chart) -> float:
    if chart.animationOptions() == QChart.NoAnimation:
        return 1.0
    t = time.monotonic() - getattr(chart, "_lbl_t0", 0.0) - chart.animationDuration() / 1000 * 0.8
    if t < 0:
        if not getattr(chart, "_lbl_wait", False):
            chart._lbl_wait = True
            QTimer.singleShot(int(-t * 1000) + 15, lambda c=chart: _safe_update(c))
        return 0.0
    a = min(1.0, t / 0.22)
    if a < 1.0:
        QTimer.singleShot(30, lambda c=chart: _safe_update(c))
    return a


def paint_value_labels(p: QPainter, chart):
    spec = getattr(chart, "_labels", None)
    if not spec or getattr(chart, "_lbl_broken", False):
        return
    alpha = _labels_alpha(chart)
    if alpha <= 0:
        return
    p.save()
    try:
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setOpacity(alpha)
        p.setTransform(chart.sceneTransform(), True)       # paint in chart coordinates
        {"bar": _paint_bar_labels, "line": _paint_line_labels, "pie": _paint_pie_labels}[spec["type"]](p, chart, spec)
    except Exception:
        chart._lbl_broken = True                              # never break the chart itself
        _LOG.exception("Chart value labels failed")
    finally:
        p.restore()


def _paint_bar_labels(p, chart, spec):
    series = getattr(chart, "_series", None)
    if series is None or not series.barSets():
        return
    horiz, stacked, n = spec["horizontal"], spec["stacked"], spec["ncat"]
    sets = spec["sets"]
    k = len(sets)
    bw = series.barWidth()
    vfmt, tfmt, ends = spec["fmt"], spec["total_fmt"], spec["end_labels"]
    bounds = chart.rect().adjusted(2, 2, -2, -2)
    pa = chart.plotArea()
    f_val, f_tot = ufont(7.5, QFont.DemiBold), ufont(8, QFont.Bold)
    fm_val, fm_tot = QFontMetricsF(f_val), QFontMetricsF(f_tot)
    c_out, c_tot = QColor(theme.TEXT_2), QColor(theme.TITLE)

    def pt(v, c):
        return chart.mapToPosition(QPointF(v, c) if horiz else QPointF(c, v), series)

    def box(a, b, c0, c1):
        return QRectF(pt(a, c0), pt(b, c1)).normalized()

    d = pt(0, 1) - pt(0, 0)
    cat_px = abs(d.y() if horiz else d.x())

    def draw(r, s, font, color):
        p.setFont(font)
        p.setPen(color)
        p.drawText(r, Qt.AlignCenter, s)

    if not stacked:
        for j, (vals, color) in enumerate(sets):
            for i, v in enumerate(vals[:n]):
                if abs(v) < 1e-9:
                    continue
                c0 = i - bw / 2 + j * bw / k
                r = box(0, v, c0, c0 + bw / k)
                s = vfmt(v)
                tw, th = fm_val.horizontalAdvance(s) + 2, fm_val.height()
                ink = c_out
                if horiz:
                    if th > cat_px / k + 2:
                        continue
                    lr = QRectF(r.right() + 4, r.center().y() - th / 2, tw, th) if v > 0 else \
                        QRectF(r.left() - 4 - tw, r.center().y() - th / 2, tw, th)
                    if lr.right() > bounds.right() or lr.left() < bounds.left():
                        if r.width() < tw + 8:
                            continue
                        lr.moveRight(r.right() - 4) if v > 0 else lr.moveLeft(r.left() + 4)
                        ink = _ink(color)
                else:
                    room = cat_px * 0.96 if k == 1 else r.width() + 3
                    if tw > room or (k > 1 and r.width() < 12):
                        continue
                    lr = QRectF(r.center().x() - tw / 2, r.top() - th - 1, tw, th) if v > 0 else \
                        QRectF(r.center().x() - tw / 2, r.bottom() + 1, tw, th)
                    if lr.top() < bounds.top() or lr.bottom() > bounds.bottom():
                        if r.height() < th + 4:
                            continue
                        lr.moveTop(r.top() + 2) if v > 0 else lr.moveBottom(r.bottom() - 2)
                        ink = _ink(color)
                draw(lr, s, f_val, ink)
        return

    for i in range(n):
        segs = [(vals[i] if i < len(vals) else 0.0, color) for vals, color in sets]
        nz = [sg for sg in segs if abs(sg[0]) > 1e-9]
        c0, c1 = i - bw / 2, i + bw / 2
        if spec["segments"] and len(nz) >= 2:
            acc_p = acc_n = 0.0
            for v, color in segs:
                if abs(v) < 1e-9:
                    continue
                if v > 0:
                    a, acc_p = acc_p, acc_p + v
                    b = acc_p
                else:
                    a, acc_n = acc_n, acc_n + v
                    b = acc_n
                r = box(a, b, c0, c1)
                s = vfmt(v)
                tw, th = fm_val.horizontalAdvance(s), fm_val.height()
                if r.width() >= tw + 6 and r.height() >= th:
                    draw(r, s, f_val, _ink(color))
        pos_end = sum(v for v, _ in segs if v > 0)
        neg_end = sum(v for v, _ in segs if v < 0)
        label = (ends[i] if i < len(ends) else "") if ends is not None else (tfmt(pos_end + neg_end) if nz else "")
        if not label:
            continue
        # full text first, then just the value part ("440.1 Mn · 25 VOs" -> "440.1 Mn") when space is short
        cands = [label] + ([label.split(" · ")[0]] if " · " in label else [])
        neg_only = pos_end <= 0 < -neg_end
        e, z = pt(neg_end if neg_only else pos_end, i), pt(0, i)
        th = fm_tot.height()
        placed = None
        if horiz:
            if th > cat_px + 2:
                continue
            top = next((c for v, c in reversed(segs) if (v < 0 if neg_only else v > 0)), None)
            for s in cands:
                tw = fm_tot.horizontalAdvance(s) + 2
                if neg_only:
                    lr = QRectF(e.x() - 5 - tw, e.y() - th / 2, tw, th)
                    if lr.left() >= pa.left():
                        placed = (lr, s, c_tot)
                        break
                    lr = QRectF(z.x() + 5, e.y() - th / 2, tw, th)     # right of the zero line is empty
                    if lr.right() <= bounds.right():
                        placed = (lr, s, c_tot)
                        break
                else:
                    lr = QRectF(e.x() + 5, e.y() - th / 2, tw, th)
                    if lr.right() <= bounds.right():
                        placed = (lr, s, c_tot)
                        break
                    if top is not None and e.x() - z.x() >= tw + 10:  # inside the end of the bar
                        lr.moveRight(e.x() - 5)
                        placed = (lr, s, _ink(top))
                        break
            if placed is None:
                s = cands[-1]
                tw = fm_tot.horizontalAdvance(s) + 2
                placed = (QRectF(bounds.right() - tw, e.y() - th / 2, tw, th), s, c_tot)
        else:
            s = next((c for c in cands if fm_tot.horizontalAdvance(c) + 2 <= cat_px * 0.98), None)
            if s is None:
                continue
            tw = fm_tot.horizontalAdvance(s) + 2
            if neg_only:
                lr = QRectF(e.x() - tw / 2, e.y() + 2, tw, th)
                if lr.bottom() > bounds.bottom():
                    lr.moveBottom(bounds.bottom())
            else:
                lr = QRectF(e.x() - tw / 2, e.y() - th - 2, tw, th)
                if lr.top() < bounds.top():
                    lr.moveTop(bounds.top())
            placed = (lr, s, c_tot)
        draw(placed[0], placed[1], f_tot, placed[2])


def _paint_line_labels(p, chart, spec):
    """A coloured value 'pill' at the last point of every line (collisions pushed apart)."""
    lines = getattr(chart, "_lines", None) or []
    f = ufont(8, QFont.Bold)
    fm = QFontMetricsF(f)
    pa = chart.plotArea()
    items = []
    for ls in lines:
        vals = getattr(ls, "_vals", None)
        if not vals:
            continue
        i = len(vals) - 1
        e = chart.mapToPosition(QPointF(i, vals[i]), ls)
        s = spec["fmt"](vals[i])
        w, h = fm.horizontalAdvance(s) + 14, fm.height() + 4
        r = QRectF(e.x() - w + 4, e.y() - h - 7, w, h)
        if r.top() < pa.top():
            r.moveTop(e.y() + 7)
        if r.left() < pa.left():
            r.moveLeft(pa.left())
        items.append([r, e, s, ls.pen().color()])
    items.sort(key=lambda it: it[0].top())
    for a, b in zip(items, items[1:]):
        if b[0].top() < a[0].bottom() + 2 and b[0].left() < a[0].right() and a[0].left() < b[0].right():
            b[0].moveTop(a[0].bottom() + 2)
    p.setFont(f)
    for r, e, s, color in items:
        p.setPen(QPen(QColor(theme.CARD), 1.6))
        p.setBrush(color)
        p.drawEllipse(e, 4, 4)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(_ink(color))
        p.drawText(r, Qt.AlignCenter, s)


def _paint_pie_labels(p, chart, spec):
    """Value inside each doughnut slice that is big enough to hold it."""
    s = spec["series"]
    pa = chart.plotArea()
    rad = min(pa.width(), pa.height()) / 2
    ro, ri = rad * s.pieSize(), rad * s.holeSize()
    cx = pa.left() + pa.width() * s.horizontalPosition()
    cy = pa.top() + pa.height() * s.verticalPosition()
    rm, thick = (ro + ri) / 2, ro - ri
    f = ufont(8.5, QFont.Bold)
    fm = QFontMetricsF(f)
    p.setFont(f)
    for sl in s.slices():
        span = sl.angleSpan()
        if span <= 0:
            continue
        txt = spec["fmt"](sl)
        tw, th = fm.horizontalAdvance(txt) + 4, fm.height()
        a = math.radians(sl.startAngle() + span / 2)
        sa, ca = abs(math.sin(a)), abs(math.cos(a))
        chord = 2 * rm * math.sin(math.radians(min(span, 180)) / 2)
        if tw * sa + th * ca > thick or tw * ca + th * sa > chord:
            continue                                           # slice too small for its label
        off = ro * sl.explodeDistanceFactor() if sl.isExploded() else 0
        x, y = cx + (rm + off) * math.sin(a), cy - (rm + off) * math.cos(a)
        p.setPen(_ink(sl.brush().color()))
        p.drawText(QRectF(x - tw / 2, y - th / 2, tw, th), Qt.AlignCenter, txt)


def chart_view(chart: QChart, min_h=280) -> QChartView:
    return ChartView(chart, min_h)


def base_chart(legend=True) -> QChart:
    c = QChart()
    c.setBackgroundVisible(False)
    c.setPlotAreaBackgroundVisible(False)
    c.setMargins(QMargins(4, 4, 4, 4))
    c.setAnimationOptions(QChart.SeriesAnimations)
    c.setAnimationDuration(650)
    c.setAnimationEasingCurve(QEasingCurve.OutCubic)
    c.legend().setVisible(legend)
    c.legend().setAlignment(Qt.AlignBottom)
    c.legend().setFont(ufont(9))
    c.legend().setLabelColor(QColor(theme.TEXT_2))
    try:
        c.legend().setMarkerShape(QLegend.MarkerShape.MarkerShapeCircle)
    except Exception:
        pass
    return c


def style_axis(ax, grid=True):
    ax.setLabelsFont(ufont(8))
    ax.setLabelsColor(QColor(theme.MUTED))
    ax.setLinePen(QPen(QColor(theme.AXIS)))
    ax.setGridLineVisible(grid)
    ax.setGridLinePen(QPen(QColor(theme.GRID), 1))
    try:
        ax.setTitleFont(ufont(8))
        ax.setTitleBrush(QBrush(QColor(theme.MUTED)))
    except Exception:
        pass


def clear_chart(chart: QChart):
    chart.removeAllSeries()
    for ax in list(chart.axes()):
        chart.removeAxis(ax)
    chart._kind = None


def _unique(labels):
    """Category axes merge equal labels – make every label unique (invisible suffix)."""
    seen, out = set(), []
    for l in labels:
        while l in seen:
            l += "​"
        seen.add(l)
        out.append(l)
    return out


def _num_fmt(v):
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    return f"{v:,.1f}"


def _bar_hover(series, status, index, barset):
    if status and 0 <= index < len(series._cats):
        v = barset.at(index)
        tip = (f"<b>{series._tip[index]}</b><br>{barset.label()}: <b>{series._vfmt(v)}</b>"
               + ("<br><i style='color:#7DD3FC'>Click to see these VOs</i>" if series._on_click else ""))
        QToolTip.showText(QCursor.pos(), tip)
    else:
        QToolTip.hideText()


def _bar_click(series, index, barset):
    if series._on_click and 0 <= index < len(series._cats):
        series._on_click(index, barset.label())


def bar_chart(chart: QChart, categories, sets: list[tuple[str, list, str]], stacked=False,
              horizontal=False, value_title=None, labels="auto", label_fmt=None, total_fmt=None,
              end_labels=None, legend_totals=False, legend=None, headroom=1.15,
              on_click=None, value_fmt=None, tip_categories=None):
    """Creates or updates (in place, so changes animate smoothly) a bar chart.

    labels: "auto" – value on every bar (stacked: inside each segment when there are several, plus the
            bar total at its end); "total" – stacked bars show only the total; "none" – no labels.
            Labels that would not fit are left out. end_labels replaces the total text per category.
    legend_totals: append each series' total to its legend entry, e.g. "Received (142)".
    """
    categories = _unique([str(c) for c in categories])
    names = [s[0] for s in sets]
    kind = ("h" if horizontal else "v") + ("s" if stacked else "g") + "|" + "|".join(names)
    maxv, minv = 0.0, 0.0
    if stacked:
        pos = [0.0] * len(categories)
        neg = [0.0] * len(categories)
        for _, values, _ in sets:
            for i, v in enumerate(values):
                if v >= 0:
                    pos[i] += v
                else:
                    neg[i] += v
        maxv, minv = max(pos or [0]), min(neg or [0])
    else:
        for _, values, _ in sets:
            for v in values:
                maxv, minv = max(maxv, v), min(minv, v)
    top = maxv * headroom if maxv > 0 else 1
    bottom = minv * headroom if minv < 0 else 0

    series = getattr(chart, "_series", None)
    same = getattr(chart, "_kind", None) == kind and getattr(chart, "_ncat", -1) == len(categories) and series is not None
    if same:
        for bs, (_, values, color) in zip(series.barSets(), sets):
            for i, v in enumerate(values):
                bs.replace(i, float(v))
        chart._cat.setCategories(categories)
        chart._val.setRange(bottom, top)
        chart._val.applyNiceNumbers()
    else:
        clear_chart(chart)
        if horizontal:
            series = QHorizontalStackedBarSeries() if stacked else QHorizontalBarSeries()
        else:
            series = QStackedBarSeries() if stacked else QBarSeries()
        for name, values, color in sets:
            bs = QBarSet(name)
            bs.append([float(v) for v in values])
            bs.setColor(QColor(color))
            bs.setBorderColor(QColor(color))
            series.append(bs)
        series.setBarWidth(0.62 if len(sets) > 1 and not stacked else 0.55)
        chart.addSeries(series)
        cat = QBarCategoryAxis()
        cat.append(categories)
        val = QValueAxis()
        val.setRange(bottom, top)
        val.applyNiceNumbers()
        val.setLabelFormat("%.0f")
        if value_title:
            val.setTitleText(value_title)
        style_axis(cat, grid=False)
        style_axis(val)
        if not horizontal:
            # (blank sparse labels are runs of zero-width spaces – they do not count as long labels)
            if len(categories) > 20 and max(len(c.replace("​", "")) for c in categories) <= 3:
                cat.setLabelsFont(ufont(7))
            elif len(categories) > 20:
                cat.setLabelsFont(ufont(7))
                cat.setLabelsAngle(-90)
            elif len(categories) > 7:
                cat.setLabelsFont(ufont(7.5))
        chart.addAxis(cat, Qt.AlignLeft if horizontal else Qt.AlignBottom)
        chart.addAxis(val, Qt.AlignBottom if horizontal else Qt.AlignLeft)
        series.attachAxis(cat)
        series.attachAxis(val)
        series.hovered.connect(lambda st, i, bs, s=series: _bar_hover(s, st, i, bs))
        series.clicked.connect(lambda i, bs, s=series: _bar_click(s, i, bs))
        chart._series, chart._cat, chart._val = series, cat, val
        chart._kind, chart._ncat = kind, len(categories)
    series._cats = categories
    series._tip = tip_categories or categories
    series._on_click = on_click
    series._vfmt = value_fmt or _num_fmt
    show_legend = len(sets) > 1 if legend is None else legend
    chart.legend().setAlignment(Qt.AlignBottom)
    chart.legend().setVisible(show_legend)
    lf = label_fmt or _num_fmt
    tf = total_fmt or lf
    if show_legend:
        for mk, (name, values, _) in zip(chart.legend().markers(series), sets):
            mk.setLabel(f"{name}  ({tf(sum(values))})" if legend_totals else name)
    if labels == "none":
        chart._labels = None
    else:
        vals = [[float(v) for v in values] for _, values, _ in sets]
        spec = {"type": "bar", "horizontal": horizontal, "stacked": stacked, "ncat": len(categories),
                "sets": [(v, c) for v, (_, _, c) in zip(vals, sets)], "fmt": lf, "total_fmt": tf,
                "end_labels": list(end_labels) if end_labels is not None else None,
                "segments": labels == "auto"}
        _set_labels(chart, spec, (kind, tuple(categories), tuple(map(tuple, vals)), tuple(end_labels or ())))
    return series


def _line_hover(ls, point, state):
    if state:
        i = int(round(point.x()))
        if 0 <= i < len(ls._cats):
            QToolTip.showText(QCursor.pos(), f"<b>{ls._cats[i]}</b><br>{ls.name()}: <b>{ls._vfmt(ls._vals[i])}</b>")
    else:
        QToolTip.hideText()


def _fill_sparse_axis(cat, categories):
    """Category axis showing ~10 evenly spaced labels (long time series)."""
    for l in list(cat.categoriesLabels()):
        cat.remove(l)
    n = len(categories)
    cat.setRange(0, max(n - 1, 1))
    step = max(1, round(n / 7))
    used = set()
    for i in range(0, n, step):
        lbl = categories[i]
        while lbl in used:
            lbl += "​"
        used.add(lbl)
        cat.append(lbl, i)


def line_chart(chart: QChart, categories, lines: list[tuple[str, list, str]], value_title=None,
               value_fmt=None, area=False, end_fmt=None, end_labels=True):
    """end_labels: show the latest value of every line in a small pill at its last point."""
    from PySide6.QtCharts import QCategoryAxis
    categories = _unique([str(c) for c in categories])
    names = [l[0] for l in lines]
    sparse = len(categories) > 16
    kind = "line|" + ("s|" if sparse else "") + "|".join(names)
    maxv = max([max(v) if v else 0 for _, v, _ in lines] + [0])
    minv = min([min(v) if v else 0 for _, v, _ in lines] + [0])
    top = max(1, maxv * (1.2 if end_labels else 1.1))      # room for the value pill above the line
    bottom = minv * 1.1 if minv < 0 else 0
    if end_labels:
        _set_labels(chart, {"type": "line", "fmt": end_fmt or value_fmt or _num_fmt},
                    (kind, tuple(categories), tuple(tuple(v) for _, v, _ in lines)))
    else:
        chart._labels = None
    if getattr(chart, "_kind", None) == kind and getattr(chart, "_ncat", -1) == len(categories):
        for ls, (_, values, _) in zip(chart._lines, lines):
            ls.replace([QPointF(i, v) for i, v in enumerate(values)])
            ls._vals, ls._cats = values, categories
        if sparse:
            _fill_sparse_axis(chart._cat, categories)
        else:
            chart._cat.setCategories(categories)
        chart._val.setRange(bottom, top)
        chart._val.applyNiceNumbers()
        return
    clear_chart(chart)
    if sparse:
        cat = QCategoryAxis()
        cat.setLabelsPosition(QCategoryAxis.AxisLabelsPositionOnValue)
        _fill_sparse_axis(cat, categories)
    else:
        cat = QBarCategoryAxis()
        cat.append(categories)
    val = QValueAxis()
    chart._lines = []
    for name, values, color in lines:
        ls = QLineSeries()
        ls.setName(name)
        ls.append([QPointF(i, v) for i, v in enumerate(values)])
        pen = QPen(QColor(color), 2.6)
        pen.setCapStyle(Qt.RoundCap)
        ls.setPen(pen)
        ls.setPointsVisible(len(values) <= 16)
        try:
            ls.setMarkerSize(5)
        except Exception:
            pass
        ls._vals, ls._cats, ls._vfmt = values, categories, value_fmt or _num_fmt
        ls.hovered.connect(lambda p, st, s=ls: _line_hover(s, p, st))
        chart.addSeries(ls)
        chart._lines.append(ls)
    val.setRange(bottom, top)
    val.applyNiceNumbers()
    val.setLabelFormat("%.0f")
    if value_title:
        val.setTitleText(value_title)
    style_axis(cat, grid=False)
    style_axis(val)
    if sparse:
        cat.setGridLineVisible(True)
        cat.setGridLinePen(QPen(QColor(theme.GRID), 1))
    chart.addAxis(cat, Qt.AlignBottom)
    chart.addAxis(val, Qt.AlignLeft)
    for s in chart._lines:
        s.attachAxis(cat)
        s.attachAxis(val)
    chart._cat, chart._val, chart._kind, chart._ncat = cat, val, kind, len(categories)
    chart.legend().setVisible(True)
    chart.legend().setAlignment(Qt.AlignBottom)


class DonutPanel(QWidget):
    """Doughnut chart with a custom, never-truncated legend. Emits sliceClicked(label)."""
    sliceClicked = Signal(str)

    def __init__(self, min_h=290, center_caption="VOs", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chart = base_chart(legend=False)
        self.view = chart_view(self.chart, min_h)
        self.view.setMinimumWidth(200)
        lay.addWidget(self.view, 4)
        self.legend_host = QWidget()
        self.legend_host.setObjectName("Transparent")
        self.legend = QVBoxLayout(self.legend_host)
        self.legend.setContentsMargins(0, 8, 4, 8)
        self.legend.setSpacing(2)
        lay.addWidget(self.legend_host, 5)
        self.center = QLabel(self.view)
        self.center.setAlignment(Qt.AlignCenter)
        self.center.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.center.setStyleSheet("background: transparent;")
        self.caption = center_caption
        self.series = None
        self._labels = None

    def set_data(self, data: dict, colors: dict | None = None):
        data = {k: v for k, v in data.items() if v > 0}
        total = sum(data.values()) or 1
        labels = list(data.keys())
        if self.series is not None and labels == self._labels:
            for sl, (label, val) in zip(self.series.slices(), data.items()):
                sl.setValue(val)
                sl._val = val
                sl._total = total
        else:
            clear_chart(self.chart)
            s = QPieSeries()
            s.setHoleSize(0.58)
            s.setPieSize(0.88)
            for i, (label, val) in enumerate(data.items()):
                sl = s.append(label, val)
                col = (colors or {}).get(label, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])
                sl.setBrush(QColor(col))
                sl.setPen(QPen(QColor(theme.CARD), 2))
                sl.setLabelVisible(False)
                sl._val, sl._total = val, total
                sl.hovered.connect(lambda st, sl=sl: self._hover(sl, st))
                sl.clicked.connect(lambda sl=sl: self.sliceClicked.emit(sl.label()))
            self.chart.addSeries(s)
            self.series = s
            self._labels = labels
        while self.legend.count():
            it = self.legend.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.legend.addStretch(1)
        for i, (label, val) in enumerate(data.items()):
            col = (colors or {}).get(label, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])
            row = QPushButton()
            row.setObjectName("Ghost")
            row.setCursor(Qt.PointingHandCursor)
            row.setToolTip(f"Show the {val} VOs: {label}")
            row.setStyleSheet("QPushButton { text-align: left; padding: 3px 6px; }")
            lbl = QLabel(f"<span style='color:{col}; font-size:13pt'>●</span>&nbsp; "
                         f"<span style='color:{theme.TEXT_2}'>{label}</span>"
                         f"&nbsp;&nbsp;<b style='color:{theme.TITLE}'>{val}</b>"
                         f"<span style='color:{theme.FAINT}'>&nbsp;·&nbsp;{val / total * 100:.0f}%</span>")
            lbl.setTextFormat(Qt.RichText)
            lbl.setWordWrap(True)
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            lbl.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(4, 1, 4, 1)
            rl.addWidget(lbl)
            row.setMinimumHeight(26)
            row.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
            row.clicked.connect(lambda _=False, l=label: self.sliceClicked.emit(l))
            self.legend.addWidget(row)
        self.legend.addStretch(1)
        self.center.setText(f"<div style='font-size:20pt; font-weight:700; color:{theme.TITLE}'>"
                            f"{sum(data.values())}</div><div style='color:{theme.MUTED}; font-size:8.5pt'>"
                            f"{self.caption}</div>")
        if self.series is not None and data:
            _set_labels(self.chart, {"type": "pie", "series": self.series,
                                     "fmt": lambda sl: f"{sl._val:,.0f}"}, tuple(data.items()))
        else:
            self.chart._labels = None
        QTimer.singleShot(0, self._place_center)

    def _hover(self, sl, state):
        sl.setExploded(state)
        sl.setExplodeDistanceFactor(0.06)
        self.view.setCursor(Qt.PointingHandCursor if state else Qt.ArrowCursor)
        if state:
            QToolTip.showText(QCursor.pos(), f"<b>{sl.label()}</b><br>{sl._val} VOs · {sl._val / sl._total * 100:.0f}%"
                                             "<br><i style='color:#7DD3FC'>Click to see these VOs</i>")
        else:
            QToolTip.hideText()

    def _place_center(self):
        self.center.resize(130, 64)
        pa = self.chart.plotArea()
        cx = pa.center().x() if pa.width() > 0 else self.view.width() / 2
        cy = pa.center().y() if pa.height() > 0 else self.view.height() / 2
        self.center.move(int(cx - 65), int(cy - 32))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._place_center)


# ---------------------------------------------------------------------------
# calendar heat-map (VOC meetings)
# ---------------------------------------------------------------------------
class CalendarHeatmap(QWidget):
    dayClicked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.year = date.today().year
        self.counts = {}
        self.setMouseTracking(True)
        self.setMinimumHeight(170)
        self._cells = []
        self.unit = "VOs taken to VOC"

    def set_data(self, year, counts):
        self.year = year
        self.counts = counts
        self.update()

    def _geometry(self):
        left, top = 34, 22
        cols = 54
        cell = max(8.0, min(16.0, (self.width() - left - 12) / cols - 3))
        return left, top, cell, 3

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, top, cell, gap = self._geometry()
        start = date(self.year, 1, 1)
        origin = start - timedelta(days=start.weekday())
        mx = max(self.counts.values()) if self.counts else 0
        base = QColor(theme.TRACK)
        hi = QColor(theme.PRIMARY if theme.MODE == "light" else theme.ACCENT)
        f = ufont(7)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        for r, name in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            p.drawText(QRectF(0, top + r * (cell + gap), left - 6, cell), Qt.AlignRight | Qt.AlignVCenter, name)
        self._cells = []
        d = start
        last_month = 0
        today = date.today()
        while d.year == self.year:
            wk = (d - origin).days // 7
            x = left + wk * (cell + gap)
            y = top + d.weekday() * (cell + gap)
            if d.month != last_month:
                last_month = d.month
                p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(x, 2, 40, 16), Qt.AlignLeft | Qt.AlignVCenter, d.strftime("%b"))
            n = self.counts.get(d, 0)
            if n and mx:
                t = 0.25 + 0.75 * n / mx
                c = QColor(int(base.red() + (hi.red() - base.red()) * t), int(base.green() + (hi.green() - base.green()) * t),
                           int(base.blue() + (hi.blue() - base.blue()) * t))
            else:
                c = base
            p.setPen(QPen(QColor(theme.DANGER), 1.4) if d == today else Qt.NoPen)
            p.setBrush(c)
            r = QRectF(x, y, cell, cell)
            p.drawRoundedRect(r, 3, 3)
            self._cells.append((r, d, n))
            d += timedelta(days=1)
        # legend
        lx = self.width() - 12 - 5 * (cell + gap) - 70
        ly = top + 7 * (cell + gap) + 8
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(lx - 34, ly, 32, cell), Qt.AlignRight | Qt.AlignVCenter, "Less")
        for i in range(5):
            t = i / 4
            c = base if i == 0 else QColor(int(base.red() + (hi.red() - base.red()) * (0.25 + 0.75 * t)),
                                           int(base.green() + (hi.green() - base.green()) * (0.25 + 0.75 * t)),
                                           int(base.blue() + (hi.blue() - base.blue()) * (0.25 + 0.75 * t)))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(lx + i * (cell + gap), ly, cell, cell), 3, 3)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(lx + 5 * (cell + gap) + 4, ly, 40, cell), Qt.AlignLeft | Qt.AlignVCenter, "More")
        total = sum(self.counts.values())
        days = len(self.counts)
        p.drawText(QRectF(left, ly, 400, cell + 2), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{total} {self.unit} on {days} meeting day(s) in {self.year}")

    def sizeHint(self):
        from PySide6.QtCore import QSize
        left, top, cell, gap = self._geometry()
        return QSize(800, int(top + 8 * (cell + gap) + 24))

    def resizeEvent(self, e):
        # cells grow with the width – keep the bottom row and the legend from being cut off
        super().resizeEvent(e)
        h = max(170, self.sizeHint().height())
        if self.minimumHeight() != h:
            self.setMinimumHeight(h)

    def _hit(self, pos):
        for r, d, n in self._cells:
            if r.contains(QPointF(pos)):
                return d, n
        return None, 0

    def mouseMoveEvent(self, e):
        d, n = self._hit(e.position())
        if d:
            self.setCursor(Qt.PointingHandCursor if n else Qt.ArrowCursor)
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"<b>{d:%a %d %b %Y}</b><br>{n} {self.unit}" if n else f"{d:%a %d %b %Y}<br>No VOC meeting")
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        d, n = self._hit(e.position())
        if d and n:
            self.dayClicked.emit(d)


# ---------------------------------------------------------------------------
# workflow stepper
# ---------------------------------------------------------------------------
class Stepper(QWidget):
    def __init__(self, parent=None, on_dark=False):
        super().__init__(parent)
        self.step = 0
        self.warn = False
        self.on_dark = on_dark
        self.color = QColor(theme.PRIMARY)
        self.setMinimumHeight(64)

    def set_status(self, status):
        self.step = logic.STATUS_STEP.get(status, 0)
        self.warn = status in (logic.SIGN_RETURN, logic.PMU_RETURN)
        self.color = QColor(logic.STATUS_COLORS.get(status, theme.PRIMARY))
        if self.on_dark:
            self.color = QColor(self.color).lighter(135)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(logic.STAGES)
        w = self.width()
        margin = 46
        y = 18
        step_w = (w - 2 * margin) / (n - 1)
        track = QColor(255, 255, 255, 50) if self.on_dark else QColor(theme.BORDER)
        p.setPen(QPen(track, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(margin, y), QPointF(w - margin, y))
        p.setPen(QPen(self.color, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(margin, y), QPointF(margin + step_w * self.step, y))
        f = ufont(8)
        fill = QColor(theme.SIDEBAR) if self.on_dark else QColor(theme.CARD)
        for i, name in enumerate(logic.STAGES):
            x = margin + step_w * i
            done = i < self.step or (i == self.step and self.step == n - 1)
            cur = i == self.step
            if done:
                p.setPen(Qt.NoPen)
                p.setBrush(self.color)
                p.drawEllipse(QPointF(x, y), 10, 10)
                p.setPen(QPen(QColor("white"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(x - 4, y), QPointF(x - 1, y + 3), QPointF(x + 4.5, y - 3.5)])
            elif cur:
                p.setPen(QPen(self.color, 3))
                p.setBrush(fill)
                p.drawEllipse(QPointF(x, y), 10, 10)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(theme.DANGER) if self.warn else self.color)
                p.drawEllipse(QPointF(x, y), 4.5, 4.5)
            else:
                p.setPen(QPen(track, 2))
                p.setBrush(fill)
                p.drawEllipse(QPointF(x, y), 9, 9)
            f.setBold(cur)
            p.setFont(f)
            if self.on_dark:
                p.setPen(QColor("white") if (done or cur) else QColor(255, 255, 255, 140))
            else:
                p.setPen(QColor(theme.TITLE) if (done or cur) else QColor(theme.MUTED))
            p.drawText(QRectF(x - 60, y + 14, 120, 30), Qt.AlignHCenter | Qt.AlignTop, name)


# ---------------------------------------------------------------------------
# VO timeline (milestones with durations)
# ---------------------------------------------------------------------------
MILESTONES = [
    ("received_date", "Received at WSP", "#64748B"),
    ("cqs_copy", "Copy sent to CQS (VOC member)", "#0891B2"),
    ("agm_copy", "Copy sent to AGM (P&D)", "#0891B2"),
    ("dgm_copy", "Copy sent to DGM (F/COS)", "#0891B2"),
    ("voc_date", "VOC meeting", "#D97706"),
    ("pmu_return", "Returned to PMU for correction", "#EA580C"),
    ("pmu_back", "Corrected VO received from PMU", "#7C3AED"),
    ("sig_cqs", "Sent for signature – CQS", "#2563EB"),
    ("sig_agm", "Sent for signature – AGM", "#2563EB"),
    ("sig_dgm_f", "Sent for signature – DGM (F/COS)", "#2563EB"),
    ("sig_dgm_pd", "Sent for signature – DGM (P&D)", "#2563EB"),
    ("sig_dgm_wsp", "Sent for signature – DGM (WSP)", "#2563EB"),
    ("sign_return", "Returned to PMU while signing", "#DC2626"),
    ("sig_addl_gm", "Sent to Addl. GM (WSP)", "#0D9488"),
    ("sig_gm", "Approved – GM signature", "#16A34A"),
    ("ministry_date", "File sent to Ministry", "#4F46E5"),
    ("sent_pmu", "Approved VO sent to PMU", "#16A34A"),
]


def vo_milestones(vo):
    order = {k: i for i, (k, _, _) in enumerate(MILESTONES)}
    out = []
    for k, label, col in MILESTONES:
        d = logic.to_date(vo.get(k))
        if d:
            out.append((d, order[k], label, col, k))
    out.sort()
    return out


class VOTimeline(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ms = []
        self.open = True
        self.setMinimumHeight(140)

    def set_vo(self, vo):
        self.ms = vo_milestones(vo)
        self.open = not logic.has(vo.get("sig_gm"))
        self.setMinimumHeight(110 + 46 * max(1, len(self.ms)))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        if not self.ms:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "Enter dates to see this VO's timeline.")
            return
        start = self.ms[0][0]
        end = date.today() if self.open else self.ms[-1][0]
        end = max(end, self.ms[-1][0])
        span = max((end - start).days, 1)
        # proportional bar
        bx, by, bw, bh = 20, 26, w - 40, 18
        p.setFont(ufont(9, QFont.DemiBold))
        p.setPen(QColor(theme.TITLE))
        total_days = (end - start).days
        p.drawText(QRectF(bx, 0, bw, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{'Open' if self.open else 'Completed'} · {total_days} days from receipt"
                   + (" (still in progress)" if self.open else ""))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.TRACK))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 6, 6)
        pts = [(m[0], m[3]) for m in self.ms] + ([(end, None)] if self.open else [])
        for (d1, col), (d2, _) in zip(pts, pts[1:]):
            x1 = bx + bw * (d1 - start).days / span
            x2 = bx + bw * (d2 - start).days / span
            if x2 - x1 < 0.5:
                continue
            c = QColor(col)
            p.setBrush(c)
            p.drawRect(QRectF(x1, by, x2 - x1, bh))
        if self.open:
            lastx = bx + bw * (self.ms[-1][0] - start).days / span
            br = QBrush(QColor(theme.DANGER), Qt.BDiagPattern)
            p.setBrush(br)
            p.drawRect(QRectF(lastx, by, bx + bw - lastx, bh))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(theme.CARD), 2))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 6, 6)
        p.setFont(ufont(7.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(bx, by + bh + 2, 120, 16), Qt.AlignLeft, f"{start:%d %b %Y}")
        p.drawText(QRectF(bx + bw - 120, by + bh + 2, 120, 16), Qt.AlignRight,
                   "Today" if self.open else f"{end:%d %b %Y}")
        # vertical list
        y0 = by + bh + 36
        x = 34
        prev = None
        for i, (d, _, label, col, key) in enumerate(self.ms):
            y = y0 + i * 46
            if i < len(self.ms) - 1:
                p.setPen(QPen(QColor(theme.BORDER), 2))
                p.drawLine(QPointF(x, y + 8), QPointF(x, y + 46))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x, y), 7, 7)
            p.setBrush(QColor(theme.CARD))
            p.drawEllipse(QPointF(x, y), 2.5, 2.5)
            p.setFont(ufont(9.5, QFont.DemiBold))
            p.setPen(QColor(theme.TITLE))
            p.drawText(QRectF(x + 18, y - 11, w - x - 220, 20), Qt.AlignLeft | Qt.AlignVCenter, label)
            p.setFont(ufont(9))
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(w - 210, y - 11, 110, 20), Qt.AlignRight | Qt.AlignVCenter, f"{d:%d %b %Y}")
            if prev is not None:
                gap = (d - prev).days
                txt = "same day" if gap == 0 else f"+{gap} day{'s' if gap != 1 else ''}"
                col2 = theme.DANGER if gap > 30 else (theme.WARNING if gap > 14 else theme.SUCCESS)
                p.setPen(QColor(col2))
                p.setFont(ufont(8.5, QFont.DemiBold))
                p.drawText(QRectF(w - 96, y - 11, 80, 20), Qt.AlignRight | Qt.AlignVCenter, txt)
            prev = d
        if self.open:
            y = y0 + len(self.ms) * 46
            p.setPen(QPen(QColor(theme.DANGER), 2, Qt.DashLine))
            p.drawLine(QPointF(x, y - 38), QPointF(x, y - 8))
            p.setPen(QColor(theme.DANGER))
            p.setFont(ufont(9, QFont.DemiBold))
            gap = (date.today() - self.ms[-1][0]).days
            p.drawText(QRectF(x + 18, y - 22, w - 80, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       f"Waiting {gap} day(s) since the last action")


# ---------------------------------------------------------------------------
# date field with blank / today / n/a support
# ---------------------------------------------------------------------------
BLANK_DATE = QDate(2000, 1, 1)


class _BlankableDateEdit(QDateEdit):
    def mousePressEvent(self, e):
        if self.date() == BLANK_DATE and self.isEnabled() and not self.isReadOnly():
            self.setDate(QDate.currentDate())
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.currentSection() == QDateEdit.NoSection:
            self.setDate(BLANK_DATE)
            return
        super().keyPressEvent(e)


class DateField(QWidget):
    changed = Signal()

    def __init__(self, allow_na=False, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.de = _BlankableDateEdit()
        self.de.setCalendarPopup(True)
        self.de.setDisplayFormat("dd MMM yyyy")
        self.de.setMinimumDate(BLANK_DATE)
        self.de.setSpecialValueText(" ")
        self.de.setDate(BLANK_DATE)
        self.de.setMinimumWidth(130)
        self.de.dateChanged.connect(lambda *_: self.changed.emit())
        lay.addWidget(self.de, 1)
        self.tb = tool_button("calendar", "Set to today")
        self.tb.clicked.connect(lambda: self.de.setDate(QDate.currentDate()))
        lay.addWidget(self.tb)
        self.cl = tool_button("close", "Clear date", theme.MUTED, 14)
        self.cl.clicked.connect(self.clear)
        lay.addWidget(self.cl)
        self.na = None
        if allow_na:
            self.na = QCheckBox("N/A")
            self.na.setToolTip("Not applicable")
            self.na.toggled.connect(self._na_toggled)
            lay.addWidget(self.na)

    def set_read_only(self, ro):
        self.de.setReadOnly(ro)
        self.de.setCalendarPopup(not ro)
        self.tb.setVisible(not ro)
        self.cl.setVisible(not ro)
        if self.na:
            self.na.setEnabled(not ro)

    def _na_toggled(self, on):
        self.de.setEnabled(not on)
        if on:
            self.de.setDate(BLANK_DATE)
        self.changed.emit()

    def clear(self):
        if self.na:
            self.na.setChecked(False)
        self.de.setDate(BLANK_DATE)

    def set_value(self, v):
        if self.na:
            self.na.blockSignals(True)
            self.na.setChecked(False)
            self.na.blockSignals(False)
            self.de.setEnabled(True)
        if isinstance(v, str) and v.strip().lower() == "n/a":
            if self.na:
                self.na.setChecked(True)
            self.de.setDate(BLANK_DATE)
            return
        d = logic.to_date(v)
        self.de.setDate(QDate(d.year, d.month, d.day) if d else BLANK_DATE)

    def value(self):
        if self.na and self.na.isChecked():
            return "n/a"
        q = self.de.date()
        if q == BLANK_DATE:
            return None
        return date(q.year(), q.month(), q.day()).isoformat()


def scroll_page(margins=(24, 8, 24, 24), spacing=16):
    """Returns (outer_widget, scroll_area, body_widget, body_layout) for scrollable pages."""
    from PySide6.QtWidgets import QScrollArea
    outer = QWidget()
    ol = QVBoxLayout(outer)
    ol.setContentsMargins(0, 0, 0, 0)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    body = QWidget()
    body.setObjectName("ContentArea")
    sa.setWidget(body)
    ol.addWidget(sa)
    lay = QVBoxLayout(body)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return outer, sa, body, lay
