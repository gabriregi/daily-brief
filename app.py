"""Daily Brief: today's brief and a notepad in one compact window."""
import copy
import ctypes
import re
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QProcess, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QCursor, QFont, QFontDatabase, QFontMetrics, QIcon, QKeySequence,
                           QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPushButton, QStackedWidget, QStyle, QStyledItemDelegate,
                               QSystemTrayIcon, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import brief_view
import store

# Reading-journal palettes: parchment by day, espresso by night.
PALETTES = {
    False: {"DESK": "#dcc7a6", "PAPER": "#efe3cd", "PANEL": "#f8efde", "INK": "#3b2619", "MUTED": "#8a6e57",
            "ACCENT": "#9c5b2c", "LINE_COLOUR": "#d9c4a3", "HOVER": "#ead9bc", "ON": "#4a2f20", "ON_TEXT": "#f8efde"},
    True: {"DESK": "#1c120c", "PAPER": "#271a12", "PANEL": "#33231a", "INK": "#f1e3cd", "MUTED": "#b39a80",
           "ACCENT": "#d59a63", "LINE_COLOUR": "#503828", "HOVER": "#45301f", "ON": "#e9d3ae", "ON_TEXT": "#2a1a10"},
}
DESK = PAPER = PANEL = INK = MUTED = ACCENT = LINE_COLOUR = HOVER = ON = ON_TEXT = ""


def set_theme(dark: bool) -> None:
    globals().update(PALETTES[bool(dark)])


set_theme(False)


def tint(colour: str, alpha: int) -> QColor:
    out = QColor(colour)
    out.setAlpha(alpha)
    return out


ALL = "all"
ROLE = Qt.ItemDataRole.UserRole
EDGE = 6
LINE = 30      # ruled line spacing at the default text size
FONT_SIZE, FONT_MIN, FONT_MAX = 12, 8, 24
MARGIN = 36    # red margin, from the left of the list
BINDING = 8    # top frame
INSTANCE = "DailyBriefInstance"

def style(size: int) -> str:
    """The whole look, with every point size scaled to the chosen text size."""
    sheet = f"""
* {{ color: {INK}; font-family: 'Times New Roman'; font-size: 12pt; }}
QDialog, QMessageBox, QInputDialog {{ background: {PAPER}; }}
#title {{ font-size: 22pt; }}
#subtitle {{ color: {MUTED}; font-size: 10pt; font-style: italic; }}
QPushButton {{ background: {PANEL}; border: 1px solid {LINE_COLOUR}; border-radius: 3px; padding: 3px 10px; }}
QPushButton:hover {{ background: {HOVER}; }}
QPushButton:checked, QPushButton#primary {{ background: {ON}; color: {ON_TEXT}; border-color: {ON}; }}
QPushButton:disabled, QPushButton#primary:disabled {{ background: {PANEL}; color: {MUTED}; border-color: {LINE_COLOUR}; }}
QScrollArea, QWidget#page {{ background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QFrame#tile, QFrame#hero {{ background: {PANEL}; border: 1px solid {LINE_COLOUR}; border-radius: 3px; }}
QFrame#hero {{ border-left: 4px solid {ACCENT}; }}
QFrame#rule {{ background: {LINE_COLOUR}; }}
QLabel#heading {{ color: {MUTED}; font-size: 10pt; font-weight: 700; }}
QLabel#caption {{ color: {MUTED}; font-size: 8pt; }}
QLabel#number {{ font-size: 24pt; }}
QLabel#when {{ color: {ACCENT}; }}
QLabel#muted {{ color: {MUTED}; font-style: italic; }}
QLabel#warn {{ color: {ACCENT}; font-weight: 700; }}
QLabel#exam {{ background: {PAPER}; border: 1px solid {LINE_COLOUR}; border-radius: 3px; padding: 5px 8px;
    font-size: 10pt; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 13px; height: 13px; background: {PAPER}; border: 1px solid {INK}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}
QLineEdit, QPlainTextEdit, QDateEdit, QTimeEdit {{ background: {PANEL}; border: 1px solid {LINE_COLOUR};
    border-radius: 3px; padding: 4px 6px; selection-background-color: {ACCENT}; selection-color: {PAPER}; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QCalendarWidget QWidget {{ background: {PANEL}; }}
QListWidget, QTableWidget {{ background: transparent; border: none; outline: none; }}
QTableWidget {{ gridline-color: {LINE_COLOUR}; selection-background-color: {HOVER}; selection-color: {INK}; }}
QHeaderView, QHeaderView::section, QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ color: {MUTED}; padding: 4px; font-weight: 700; border-bottom: 2px solid {ACCENT}; }}
QTableWidget QLineEdit, QListWidget QLineEdit {{ background: {PANEL}; padding: 0 4px; }}
QMenu {{ background: {PANEL}; border: 1px solid {LINE_COLOUR}; padding: 5px; }}
QMenu::item {{ padding: 3px 20px; }}
QMenu::item:selected {{ background: {HOVER}; }}
QToolTip {{ background: {PANEL}; color: {INK}; border: 1px solid {LINE_COLOUR}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {LINE_COLOUR}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
"""
    return re.sub(r"(\d+)pt", lambda m: f"{round(int(m[1]) * size / FONT_SIZE)}pt", sheet)


def load_font() -> None:
    QFontDatabase.addApplicationFont(str(Path(__file__).with_name("fonts") / "Urbanist.ttf"))


def make_icon() -> QIcon:
    pix = QPixmap(256, 256)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#4a2f20"))
    p.drawRoundedRect(QRectF(16, 16, 224, 224), 40, 40)
    p.setBrush(QColor("#f8efde"))
    p.drawRoundedRect(QRectF(52, 52, 152, 152), 10, 10)
    p.setPen(QPen(QColor("#9c5b2c"), 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for y in (96, 128, 160):
        p.drawLine(82, y, 174, y)
    p.end()
    return QIcon(pix)


class TickBar(QWidget):
    """Pen tally marks; the inked share shows completed tasks."""

    def __init__(self):
        super().__init__()
        self.share = 0.0
        self.setFixedHeight(8)

    def paintEvent(self, _):
        p = QPainter(self)
        for x in range(0, self.width(), 6):
            done = x < self.width() * self.share
            p.fillRect(x, 0, 2, 8, QColor(ACCENT) if done else QColor(LINE_COLOUR))


class FlowLayout(QLayout):
    """Left-to-right layout that wraps, for the category pills."""

    def __init__(self):
        super().__init__()
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(5)

    def addItem(self, layout_item):
        self._items.append(layout_item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _arrange(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if apply:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.spacing()
            line = max(line, hint.height())
        return y + line - rect.y()


def check_rect(r: QRect) -> QRect:
    return QRect(r.left() + 9, r.center().y() - 8, 16, 16)


def delete_rect(r: QRect) -> QRect:
    return QRect(r.right() - 28, r.top(), 28, r.height())


class ItemDelegate(QStyledItemDelegate):
    """Paints task / note / header / category rows."""

    def _text_rect(self, r, kind):
        left = MARGIN + 10
        return r.adjusted(left, 0, -30, 0)

    def _font(self, base, entry):
        font = QFont(base)
        if entry["kind"] in ("header", "cat"):
            font.setBold(True)
        font.setStrikeOut(entry["kind"] == "task" and entry["done"])
        return font

    def sizeHint(self, option, index):
        entry = index.data(ROLE)
        width = max(option.widget.viewport().width() - 8, 120)
        font = self._font(option.font, entry)
        bounds = QFontMetrics(font).boundingRect(
            self._text_rect(QRect(0, 0, width, 10000), entry["kind"]), Qt.TextFlag.TextWordWrap, entry["text"])
        return QSize(width, max(1, -(-(bounds.height() + 2) // option.widget.line)) * option.widget.line)

    def paint(self, p, option, index):
        entry = index.data(ROLE)
        kind, done = entry["kind"], entry["done"]
        r = option.rect
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        font = self._font(option.font, entry)
        text, area = entry["text"], self._text_rect(r, kind)
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font)
        if selected or hover:
            p.fillRect(r, tint(ACCENT, 50 if selected else 25))
        if kind == "task":
            box = check_rect(r)
            p.setPen(QPen(QColor(INK), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(box)
            if done:
                p.setPen(QPen(QColor(INK), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPolyline([box.topLeft() + QPoint(3, 8), box.topLeft() + QPoint(7, 12),
                                box.topLeft() + QPoint(13, 4)])
        elif kind == "note":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(INK))
            p.drawEllipse(check_rect(r).center(), 3, 3)
        p.setPen(QColor(MUTED if done else INK))
        p.drawText(area, flags, text)
        if hover and kind != "cat" and not entry.get("locked"):
            p.setPen(QColor(ACCENT))
            p.drawText(delete_rect(r), Qt.AlignmentFlag.AlignCenter, "✕")
        p.restore()

    def setEditorData(self, editor, index):
        editor.setText(index.data(ROLE)["text"])

    def setModelData(self, editor, model, index):
        self.parent().commit_text(index.row(), editor.text())

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(self._text_rect(option.rect, index.data(ROLE)["kind"]).adjusted(-6, 2, 0, -2))


class ItemList(QListWidget):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.delegate = ItemDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setMouseTracking(True)
        self.setSpacing(0)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self._press = None
        self.line = LINE

    def paintEvent(self, event):
        """Ruled paper with a red margin, scrolling with the rows."""
        p = QPainter(self.viewport())
        width, height = self.viewport().width(), self.viewport().height()
        p.setPen(QPen(QColor(LINE_COLOUR), 1))
        bottom = 0
        for n in range(self.count()):
            if not self.item(n).isHidden():
                rect = self.visualItemRect(self.item(n))
                bottom = rect.y() + rect.height()
                p.drawLine(0, bottom - 1, width, bottom - 1)
        for y in range(bottom + self.line, height + self.line, self.line):
            p.drawLine(0, y - 1, width, y - 1)
        p.setPen(QPen(tint(ACCENT, 140), 1.4))
        p.drawLine(MARGIN, 0, MARGIN, height)
        p.end()
        super().paintEvent(event)

    def add_entry(self, entry, owner):
        row = QListWidgetItem()
        row.setData(ROLE, entry)
        row.setData(ROLE + 1, owner)
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if not entry.get("locked") and entry["kind"] != "cat":
            flags |= Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsDragEnabled
        row.setFlags(flags)
        self.addItem(row)
        return row

    def target(self, index):
        """The stored (not copied) item behind a row, plus its category."""
        row = self.item(index)
        cat = self.hub.find_category(row.data(ROLE + 1))
        entry = row.data(ROLE)
        return cat, next((i for i in cat["items"] if i["id"] == entry.get("id")), None)

    def commit_text(self, index, text):
        _, entry = self.target(index)
        text = text.strip()
        if entry and text and text != entry["text"]:
            self.hub.checkpoint()
            entry["text"] = text
            self.hub.changed()

    def toggle(self, index):
        _, entry = self.target(index)
        if entry and entry["kind"] == "task":
            entry["done"] = not entry["done"]
            self.hub.changed()

    def delete(self, index):
        cat, entry = self.target(index)
        if entry:
            self.hub.checkpoint()
            cat["items"].remove(entry)
            self.hub.changed()

    def mousePressEvent(self, event):
        self._press = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        pos = event.position().toPoint()
        row = self.itemAt(pos)
        if (event.button() != Qt.MouseButton.LeftButton or not row or self._press is None
                or (pos - self._press).manhattanLength() > 6):
            return
        index, entry = self.row(row), row.data(ROLE)
        rect = self.visualItemRect(row)
        if entry["kind"] == "cat" or entry.get("locked"):
            self.hub.select(row.data(ROLE + 1))
        elif delete_rect(rect).contains(pos):
            self.delete(index)
        elif entry["kind"] == "task" and check_rect(rect).adjusted(-8, -8, 8, 8).contains(pos):
            self.toggle(index)
        else:
            self.editItem(row)

    def keyPressEvent(self, event):
        row = self.currentItem()
        if row and row.flags() & Qt.ItemFlag.ItemIsEditable:
            if event.key() == Qt.Key.Key_Delete:
                return self.delete(self.row(row))
            if event.key() == Qt.Key.Key_Space:
                return self.toggle(self.row(row))
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
                return self.editItem(row)
        super().keyPressEvent(event)

    def dropEvent(self, event):
        super().dropEvent(event)
        QTimer.singleShot(0, self.sync_order)

    def sync_order(self):
        cat = self.hub.current_category()
        if not cat:
            return
        by_id = {i["id"]: i for i in cat["items"]}
        ordered = [by_id[self.item(n).data(ROLE)["id"]] for n in range(self.count())]
        if len(ordered) == len(by_id) and ordered != cat["items"]:
            self.hub.checkpoint()
            cat["items"] = ordered
            self.hub.changed()

    def menu(self, pos):
        row = self.itemAt(pos)
        if not row or not row.flags() & Qt.ItemFlag.ItemIsEditable:
            return
        cat, entry = self.target(self.row(row))
        menu = QMenu(self)

        def change(fn):
            self.hub.checkpoint()
            fn()
            self.hub.changed()

        for kind, label in (("task", "Checkbox task"), ("note", "Plain note"), ("header", "Section header")):
            action = menu.addAction(label, lambda k=kind: change(lambda: entry.update(kind=k, done=False)))
            action.setCheckable(True)
            action.setChecked(entry["kind"] == kind)
        move = menu.addMenu("Move to")
        for other in self.hub.data["categories"]:
            if other is not cat and other["type"] == "list":
                move.addAction(other["name"].replace("&", "&&"), lambda o=other: change(
                    lambda: (cat["items"].remove(entry), o["items"].append(entry))))
        menu.addSeparator()
        menu.addAction("Delete", lambda: change(lambda: cat["items"].remove(entry)))
        menu.exec(self.viewport().mapToGlobal(pos))


class ExamTable(QTableWidget):
    HEADERS = ("#", "Exam", "Code", "Date", "Period")
    COLUMNS = ("exam", "code", "date", "period")  # stored fields shown, in header order

    def __init__(self, hub):
        super().__init__(0, len(self.HEADERS))
        self.hub = hub
        self.loading = False
        self.setHorizontalHeaderLabels(self.HEADERS)
        head = self.horizontalHeader()
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        head.setMinimumSectionSize(24)
        side = self.verticalHeader()  # drag handle for reordering rows
        side.setSectionsMovable(True)
        side.setFixedWidth(22)
        side.sectionMoved.connect(lambda *_: None if self.loading else QTimer.singleShot(0, self.sync_order))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.itemChanged.connect(self.edited)

    def load(self, cat):
        self.loading = True
        side = self.verticalHeader()
        self.setRowCount(0)
        self.setRowCount(len(cat["rows"]))
        for r, data in enumerate(cat["rows"]):
            side.moveSection(side.visualIndex(r), r)
            number = QTableWidgetItem(str(r + 1))
            number.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.setItem(r, 0, number)
            for c, field in enumerate(self.COLUMNS, 1):
                cell = QTableWidgetItem(data[field])
                cell.setToolTip(data[field])
                self.setItem(r, c, cell)
        self.setVerticalHeaderLabels(["≡"] * len(cat["rows"]))
        self.fit_columns()
        self.resizeRowsToContents()
        self.loading = False

    def fit_columns(self):
        """Size every column to its content; 'Exam' takes whatever is left."""
        for c in (0, 2, 3, 4):
            self.setColumnWidth(c, max(self.sizeHintForColumn(c) + 12, self.horizontalHeader().sectionSizeHint(c)))

    def edited(self, cell):
        cat = self.hub.current_category()
        if self.loading or not cat or cell.column() == 0:
            return
        self.hub.checkpoint()
        cat["rows"][cell.row()][self.COLUMNS[cell.column() - 1]] = cell.text().strip()
        self.fit_columns()
        self.hub.changed(refresh=False)

    def sync_order(self):
        cat, side = self.hub.current_category(), self.verticalHeader()
        ordered = [cat["rows"][side.logicalIndex(v)] for v in range(self.rowCount())]
        if ordered != cat["rows"]:
            self.hub.checkpoint()
            cat["rows"] = ordered
            self.hub.changed()

    def delete_row(self, index):
        cat = self.hub.current_category()
        if 0 <= index < len(cat["rows"]):
            self.hub.checkpoint()
            del cat["rows"][index]
            self.hub.changed()

    def menu(self, pos):
        index = self.rowAt(pos.y())
        if index >= 0:
            menu = QMenu(self)
            menu.addAction("Delete row", lambda: self.delete_row(index))
            menu.exec(self.viewport().mapToGlobal(pos))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete and self.currentItem():
            if self.currentColumn() == 0:
                return
            return self.currentItem().setText("")
        super().keyPressEvent(event)


class Hub(QWidget):
    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.data, self.warning = store.load(path)
        self.settings = self.data["settings"]
        self.history = []
        self.setWindowTitle("Daily Brief")
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        if self.settings.get("pinned"):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setMouseTracking(True)
        self.setMinimumSize(340, 360)
        self.font_size = max(FONT_MIN, min(FONT_MAX, int(self.settings.get("font_size", FONT_SIZE))))
        set_theme(self.settings.get("dark"))
        self.setStyleSheet(style(self.font_size))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(EDGE + 10, BINDING + 4, EDGE + 10, EDGE + 10)
        layout.setSpacing(6)

        bar = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("title")
        heading = QVBoxLayout()
        heading.setSpacing(0)
        heading.addWidget(self.title)
        self.stamp = QLabel()
        self.stamp.setObjectName("subtitle")
        heading.addWidget(self.stamp)
        bar.addLayout(heading)
        bar.addStretch()
        self.hide_done = self.button("Hide done", "Hide completed tasks", self.set_hide_done, True)
        self.hide_done.setChecked(bool(self.settings.get("hide_done")))
        self.pin = self.button("📌", "Always on top", self.set_pinned, True)
        self.pin.setChecked(bool(self.settings.get("pinned")))
        self.update_button = self.button("Aggiorna", "Rileggi calendario e posta", self.update_brief)
        more = self.button("⋯", "Import, export, categories", self.more_menu)
        close = self.button("✕", "Hide to tray (Esc)", self.hide_to_tray)
        theme = self.button("◐", "Chiaro / scuro", self.toggle_theme)
        for b in (self.hide_done, self.update_button, theme, self.pin, more, close):
            bar.addWidget(b)
        layout.addLayout(bar)

        switch = QHBoxLayout()
        self.today_tab = self.button("Oggi", "Brief di oggi (Ctrl+B)", lambda: self.show_page(0), True)
        self.notes_tab = self.button("Note", "Blocco note", lambda: self.show_page(1), True)
        for b in (self.today_tab, self.notes_tab):
            switch.addWidget(b, 1)
        layout.addLayout(switch)

        self.brief = brief_view.BriefView(self)
        self.notes = QWidget()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.brief)
        self.pages.addWidget(self.notes)
        layout.addWidget(self.pages, 1)
        layout = QVBoxLayout(self.notes)
        layout.setContentsMargins(0, 0, 0, 0)

        self.subtitle = QLabel()
        self.subtitle.setObjectName("subtitle")
        self.ticks = TickBar()
        layout.addWidget(self.subtitle)
        layout.addWidget(self.ticks)

        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(0, 0, 0, 0)

        self.items = ItemList(self)
        self.table = ExamTable(self)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.items)
        self.stack.addWidget(self.table)
        inside.addWidget(self.stack)
        layout.addWidget(card, 1)

        self.footer = QLineEdit()
        self.footer.setPlaceholderText("Footer note…")
        self.footer.editingFinished.connect(self.set_footer)
        inside.addWidget(self.footer)

        self.entry = QLineEdit()
        self.entry.returnPressed.connect(self.add)
        self.add_button = self.button("Add", "Add (Enter)", self.add)
        self.add_button.setObjectName("primary")
        add_row = QHBoxLayout()
        add_row.addWidget(self.entry, 1)
        add_row.addWidget(self.add_button)
        layout.addLayout(add_row)

        nav = QFrame()
        nav.setObjectName("nav")
        self.pill_layout = FlowLayout()
        QVBoxLayout(nav).addLayout(self.pill_layout)
        nav.layout().setContentsMargins(7, 7, 7, 7)
        layout.addWidget(nav)

        QShortcut(QKeySequence("Esc"), self, self.hide_to_tray)
        QShortcut(QKeySequence("Ctrl+Z"), self, self.undo)
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: (self.show_page(1), self.entry.setFocus()))
        QShortcut(QKeySequence("Ctrl+B"), self, lambda: self.show_page(0))
        for keys, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1)):
            QShortcut(QKeySequence(keys), self, lambda s=step: self.zoom(s))
        for n in range(10):
            QShortcut(QKeySequence(f"Ctrl+{n}"), self, lambda n=n: self.select_index(n))

        geometry = self.settings.get("geometry")
        if isinstance(geometry, list) and len(geometry) == 4 and self.settings.get("layout") == 2:
            self.setGeometry(*geometry)
        else:  # first run of the dashboard layout: give it room
            self.settings["layout"] = 2
            screen = QApplication.primaryScreen().availableGeometry()
            self.resize(min(980, screen.width() - 40), min(820, screen.height() - 40))
            self.move(screen.center() - self.rect().center())
        if not any(s.availableGeometry().intersects(self.geometry()) for s in QApplication.screens()):
            self.move(80, 80)

        self.active = self.settings.get("active", ALL)
        self.items.line = round(LINE * self.font_size / FONT_SIZE)
        self.job = QProcess(self)
        self.job.finished.connect(self.brief_done)
        self.refresh()
        self.show_page(0)

    def show_page(self, page):
        """0 Oggi, 1 Note."""
        for n, tab in enumerate((self.today_tab, self.notes_tab)):
            tab.setChecked(n == page)
        self.pages.setCurrentIndex(page)
        self.hide_done.setVisible(page == 1)
        self.update_button.setVisible(page == 0)
        self.refresh_title()

    def refresh_title(self):
        page, cat = self.pages.currentIndex(), self.current_category()
        today = brief_view.dt.date.today()
        if page == 0:
            self.title.setText(brief_view.long_date(today))
            brief = brief_view.load_brief()
            fresh = brief.get("date") == today.isoformat()
            self.stamp.setText(f"la tua giornata, brief delle {brief.get('stamp', '')}" if fresh
                               else "brief da aggiornare")
        else:
            self.title.setText(cat["name"] if cat else "Tutte le note")
            self.stamp.setText("il blocco note")

    def toggle_theme(self):
        self.settings["dark"] = not self.settings.get("dark")
        set_theme(self.settings["dark"])
        self.setStyleSheet(style(self.font_size))
        self.save()
        self.refresh()
        self.update()

    def tick(self, cat_id, item_id, done):
        cat = self.find_category(cat_id)
        entry = next((i for i in cat["items"] if i["id"] == item_id), None) if cat else None
        if entry:
            self.checkpoint()
            entry["done"] = done
            self.changed()

    def update_brief(self):
        if self.job.state() == QProcess.ProcessState.NotRunning:
            self.update_button.setEnabled(False)
            self.update_button.setText("Aggiorno…")
            python = Path(sys.executable).with_name("pythonw.exe")
            self.job.start(str(python), [str(Path(__file__).with_name("generate.py"))])

    def brief_done(self, *_):
        self.update_button.setEnabled(True)
        self.update_button.setText("Aggiorna")
        self.brief.rebuild()

    # ----- helpers
    def button(self, text, tip, slot, checkable=False):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _=False: slot())
        return b

    def find_category(self, cat_id):
        return next((c for c in self.data["categories"] if c["id"] == cat_id), None)

    def current_category(self):
        return self.find_category(self.active)

    def save(self):
        try:
            store.save(self.data, self.path)
        except OSError as error:
            QMessageBox.warning(self, "Notes Hub", f"Could not save your notes:\n{error}")

    def changed(self, refresh=True):
        self.save()
        if refresh:
            QTimer.singleShot(0, self.refresh)

    def checkpoint(self):
        self.history.append(copy.deepcopy(self.data["categories"]))
        del self.history[:-50]

    def undo(self):
        if self.history:
            self.data["categories"] = self.history.pop()
            self.changed()

    def zoom(self, step):
        size = max(FONT_MIN, min(FONT_MAX, self.font_size + step))
        if size == self.font_size:
            return
        self.font_size = self.settings["font_size"] = size
        self.items.line = round(LINE * size / FONT_SIZE)
        self.setStyleSheet(style(size))
        self.save()
        self.refresh()

    # ----- rendering
    def refresh(self):
        if not self.current_category():
            self.active = ALL
        self.settings["active"] = self.active
        while self.pill_layout.count():
            widget = self.pill_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        tabs = [(ALL, "All")] + [(c["id"], c["name"]) for c in self.data["categories"]]
        for cat_id, name in tabs:
            pill = self.button(name.replace("&", "&&"), "", lambda c=cat_id: self.select(c), True)
            pill.setChecked(cat_id == self.active)
            if cat_id != ALL:
                pill.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                pill.customContextMenuRequested.connect(lambda _, c=cat_id: self.category_menu(c))
            self.pill_layout.addWidget(pill)
            pill.show()
        add = self.button("+", "New category", self.new_category)
        self.pill_layout.addWidget(add)
        add.show()
        self.pill_layout.invalidate()

        cat = self.current_category()
        is_table = bool(cat) and cat["type"] == "table"
        self.footer.setVisible(bool(cat))
        self.footer.setText(cat["footer"] if cat else "")
        self.entry.setVisible(bool(cat))
        self.add_button.setVisible(bool(cat))
        self.refresh_title()
        self.brief.rebuild()
        self.update_progress()
        self.entry.setPlaceholderText("Add exam name, press Enter" if is_table
                                      else "Add task…  (# header, - note)")
        if is_table:
            self.table.load(cat)
            self.stack.setCurrentWidget(self.table)
        else:
            self.fill_list(cat)
            self.stack.setCurrentWidget(self.items)

    def update_progress(self):
        cat = self.current_category()
        cats = [cat] if cat else self.data["categories"]
        tasks = [i for c in cats if c["type"] == "list" for i in c["items"] if i["kind"] == "task"]
        done = sum(i["done"] for i in tasks)
        self.ticks.setVisible(bool(tasks))
        self.ticks.share = done / len(tasks) if tasks else 0.0
        self.ticks.update()
        if cat and cat["type"] == "table":
            self.subtitle.setText(f"{len(cat['rows'])} exams")
        else:
            self.subtitle.setText(f"{done} of {len(tasks)} done" if tasks else "No tasks yet")

    def paintEvent(self, _):
        """Paper inside a kraft frame."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(DESK))
        p.fillRect(self.rect().adjusted(5, 5, -5, -5), QColor(PAPER))

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32":  # rounded corners on Windows 11
            preference = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(int(self.winId())), 33, ctypes.byref(preference), ctypes.sizeof(preference))

    def fill_list(self, cat):
        view = self.items
        scroll = view.verticalScrollBar().value()
        view.clear()
        view.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove if cat
                             else QAbstractItemView.DragDropMode.NoDragDrop)
        hide = self.hide_done.isChecked()
        for c in ([cat] if cat else self.data["categories"]):
            if not cat:
                view.add_entry({"kind": "cat", "text": c["name"], "done": False}, c["id"])
            entries = c["items"]
            if c["type"] == "table":
                entries = [{"kind": "note", "done": False, "locked": True, "text": "  ·  ".join(
                    r[f] for f in ("exam", "code", "date") if r[f])} for r in c["rows"]]
            for entry in entries:
                row = view.add_entry(dict(entry), c["id"])
                row.setHidden(hide and entry["kind"] == "task" and entry["done"])
            if not cat and c["footer"]:
                view.add_entry({"kind": "note", "done": False, "locked": True, "text": c["footer"]}, c["id"])
        view.verticalScrollBar().setValue(scroll)

    # ----- actions
    def select(self, cat_id):
        self.show_page(1)
        self.active = cat_id
        self.settings["active"] = cat_id
        self.refresh()

    def select_index(self, n):
        ids = [ALL] + [c["id"] for c in self.data["categories"]]
        if n < len(ids):
            self.select(ids[n])

    def add(self):
        cat, text = self.current_category(), self.entry.text().strip()
        if not cat or not text:
            return
        self.checkpoint()
        if cat["type"] == "table":
            cat["rows"].append(store.row(exam=text))
        else:
            entry = store.parse_entry(text)
            if not entry["text"]:
                return
            cat["items"].append(entry)
        self.entry.clear()
        self.save()
        self.refresh()
        view = self.table if cat["type"] == "table" else self.items
        view.scrollToBottom()

    def set_footer(self):
        cat = self.current_category()
        if cat and self.footer.text() != cat["footer"]:
            self.checkpoint()
            cat["footer"] = self.footer.text()
            self.save()

    def set_hide_done(self):
        self.settings["hide_done"] = self.hide_done.isChecked()
        self.changed()

    def set_pinned(self):
        self.settings["pinned"] = self.pin.isChecked()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.pin.isChecked())
        self.show()
        self.save()

    def ask_name(self, title, current=""):
        name, ok = QInputDialog.getText(self, title, "Name:", text=current)
        return name.strip() if ok else ""

    def new_category(self, type_="list"):
        name = self.ask_name("New exam table" if type_ == "table" else "New category")
        if name:
            self.checkpoint()
            cat = store.category(name, type_=type_)
            self.data["categories"].append(cat)
            self.active = cat["id"]
            self.changed()

    def category_menu(self, cat_id):
        cats = self.data["categories"]
        cat = self.find_category(cat_id)
        index = cats.index(cat)
        menu = QMenu(self)

        def rename():
            name = self.ask_name("Rename category", cat["name"])
            if name:
                self.checkpoint()
                cat["name"] = name
                self.changed()

        def move(step):
            self.checkpoint()
            cats.insert(index + step, cats.pop(index))
            self.changed()

        def delete():
            answer = QMessageBox.question(self, "Delete category",
                                          f"Delete '{cat['name']}' and everything in it?")
            if answer == QMessageBox.StandardButton.Yes:
                self.checkpoint()
                cats.remove(cat)
                self.changed()

        menu.addAction("Rename", rename)
        menu.addAction("Move left", lambda: move(-1)).setEnabled(index > 0)
        menu.addAction("Move right", lambda: move(1)).setEnabled(index < len(cats) - 1)
        menu.addSeparator()
        menu.addAction("Delete…", delete)
        menu.exec(QCursor.pos())

    def more_menu(self):
        menu = QMenu(self)
        menu.addAction("New category", self.new_category)
        menu.addAction("New exam table", lambda: self.new_category("table"))
        menu.addSeparator()
        menu.addAction("Export JSON…", self.export_json)
        menu.addAction("Import JSON…", self.import_json)
        menu.addSeparator()
        menu.addAction("Undo (Ctrl+Z)", self.undo)
        menu.addAction("Quit", self.quit)
        menu.exec(QCursor.pos())

    def export_json(self):
        name, _ = QFileDialog.getSaveFileName(self, "Export notes",
                                              str(Path.home() / "notes_export.json"), "JSON (*.json)")
        if name:
            try:
                store.save(self.data, Path(name))
            except OSError as error:
                QMessageBox.warning(self, "Export failed", str(error))

    def import_json(self):
        name, _ = QFileDialog.getOpenFileName(self, "Import notes", str(Path.home()), "JSON (*.json)")
        if not name:
            return
        try:
            incoming = store.read(Path(name))
        except (OSError, ValueError) as error:
            return QMessageBox.warning(self, "Import failed", str(error))
        answer = QMessageBox.question(self, "Import notes",
                                      "Replace all current notes with this file? (Ctrl+Z undoes it)")
        if answer == QMessageBox.StandardButton.Yes:
            self.checkpoint()
            self.data["categories"] = incoming["categories"]
            self.changed()

    # ----- window behaviour
    def remember(self):
        self.settings["geometry"] = list(self.geometry().getRect())
        self.save()

    def hide_to_tray(self):
        self.set_footer()
        self.remember()
        self.hide()

    def reveal(self):
        self.brief.rebuild()  # the scheduled task may have written a new brief
        self.refresh_title()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def toggle_visible(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide_to_tray()
        else:
            self.reveal()

    def quit(self):
        self.set_footer()
        self.remember()
        QApplication.quit()

    def closeEvent(self, event):
        event.ignore()
        self.hide_to_tray()

    def edges(self, pos):
        found = Qt.Edge(0)
        if pos.x() <= EDGE:
            found |= Qt.Edge.LeftEdge
        if pos.x() >= self.width() - EDGE:
            found |= Qt.Edge.RightEdge
        if pos.y() <= EDGE:
            found |= Qt.Edge.TopEdge
        if pos.y() >= self.height() - EDGE:
            found |= Qt.Edge.BottomEdge
        return found

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        edges = self.edges(event.position().toPoint())
        if edges:
            self.windowHandle().startSystemResize(edges)
        else:
            self.windowHandle().startSystemMove()

    def mouseMoveEvent(self, event):
        e = self.edges(event.position().toPoint())
        left, right = bool(e & Qt.Edge.LeftEdge), bool(e & Qt.Edge.RightEdge)
        top, bottom = bool(e & Qt.Edge.TopEdge), bool(e & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif (right and top) or (left and bottom):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif left or right:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif top or bottom:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()


class Hotkey(QAbstractNativeEventFilter):
    """System-wide Ctrl+Alt+N."""
    WM_HOTKEY, MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0312, 0x1, 0x2, 0x4000

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.ok = sys.platform == "win32" and bool(ctypes.windll.user32.RegisterHotKey(
            None, 1, self.MOD_ALT | self.MOD_CONTROL | self.MOD_NOREPEAT, ord("N")))

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY:
                self.callback()
                return True, 0
        return False, 0


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    load_font()
    icon = make_icon()
    app.setWindowIcon(icon)

    if "--make-icon" in sys.argv:
        ok = icon.pixmap(256, 256).save(str(Path(__file__).with_name("icon.ico")), "ICO")
        return 0 if ok else 1

    socket = QLocalSocket()
    socket.connectToServer(INSTANCE)
    if socket.waitForConnected(200):  # already running: it shows itself
        return 0
    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE)
    server.listen(INSTANCE)

    hub = Hub(store.data_path())
    server.newConnection.connect(lambda: (server.nextPendingConnection().close(), hub.reveal()))
    hotkey = Hotkey(hub.toggle_visible)
    app.installNativeEventFilter(hotkey)

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("Daily Brief" + (" (Ctrl+Alt+N)" if hotkey.ok else " (hotkey unavailable)"))
    menu = QMenu()
    menu.setStyleSheet(style(hub.font_size))
    for label, slot in (("Show / hide", lambda: hub.hide_to_tray() if hub.isVisible() else hub.reveal()),
                        ("Quit", hub.quit)):
        action = QAction(label, menu)
        action.triggered.connect(slot)
        menu.addAction(action)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: reason == QSystemTrayIcon.ActivationReason.Trigger
                           and hub.toggle_visible())
    tray.show()
    app.commitDataRequest.connect(lambda _: hub.remember())

    if "--hidden" not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():
        hub.show()
    if hub.warning:
        QMessageBox.warning(hub, "Notes Hub", hub.warning)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
