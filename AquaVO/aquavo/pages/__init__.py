from PySide6.QtWidgets import QComboBox


def year_combo(include_all=True):
    cb = QComboBox()
    cb.setMinimumWidth(110)
    if include_all:
        cb.addItem("All years", None)
    return cb


def fill_years(cb, years, keep=True, default_latest=False):
    cur = cb.currentData()
    cb.blockSignals(True)
    has_all = cb.count() > 0 and cb.itemData(0) is None
    cb.clear()
    if has_all:
        cb.addItem("All years", None)
    for y in sorted(years, reverse=True):
        cb.addItem(str(y), y)
    idx = cb.findData(cur) if keep else -1
    if idx < 0 and default_latest and years:
        idx = cb.findData(max(years))
    cb.setCurrentIndex(max(idx, 0))
    cb.blockSignals(False)


def fill_combo(cb, items, all_label):
    cur = cb.currentText()
    cb.blockSignals(True)
    cb.clear()
    cb.addItem(all_label)
    cb.addItems(items)
    i = cb.findText(cur)
    cb.setCurrentIndex(max(i, 0))
    cb.blockSignals(False)
