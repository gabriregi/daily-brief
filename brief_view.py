"""The 'Oggi' page: a small dashboard from brief.json (see generate.py), the calendar and the notes."""
import datetime as dt
import html
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

BRIEF = Path(__file__).with_name("brief.json")
TODO_LISTS = ("To Do", "Uni Week")
GIORNI = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]
TWO_COLUMNS = 760  # window width from which the dashboard splits


def long_date(day: dt.date) -> str:
    return f"{GIORNI[day.weekday()]} {day.day} {MESI[day.month - 1]}"


def load_brief(path: Path = BRIEF) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def label(text: str, name: str = "", rich: bool = False) -> QLabel:
    out = QLabel(text)
    out.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    out.setWordWrap(True)
    out.setObjectName(name)
    return out


def add_card(layout, title: str, name: str = "tile") -> QVBoxLayout:
    """A panel with a small-caps heading over a hairline."""
    frame = QFrame()
    frame.setObjectName(name)
    inside = QVBoxLayout(frame)
    inside.setContentsMargins(14, 10, 14, 12)
    inside.setSpacing(6)
    inside.addWidget(label(f"•  {title.upper()}", "heading"))
    rule = QFrame()
    rule.setObjectName("rule")
    rule.setFixedHeight(1)
    inside.addWidget(rule)
    layout.addWidget(frame)
    return inside


def stat(value, caption: str) -> QFrame:
    frame = QFrame()
    frame.setObjectName("tile")
    inside = QVBoxLayout(frame)
    inside.setContentsMargins(12, 6, 12, 8)
    inside.setSpacing(0)
    inside.addWidget(label(caption.upper(), "caption"))
    inside.addWidget(label(str(value), "number"))
    inside.addStretch()
    return frame


class BriefView(QScrollArea):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.wide = False
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if (self.width() >= TWO_COLUMNS) != self.wide:
            self.rebuild()

    def line(self, card, when: str, text: str):
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(label(when, "when"), 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(label(text), 1)
        card.addLayout(row)

    def rebuild(self):
        today = dt.date.today()
        scroll = self.verticalScrollBar().value()
        page = QWidget()
        page.setObjectName("page")
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(10)

        brief = load_brief()
        fresh = brief.get("date") == today.isoformat()
        ok = fresh and not brief.get("error")
        if not brief:
            body.addWidget(label("Nessun brief ancora. Premi Aggiorna.", "muted"))
        elif not fresh:
            body.addWidget(label("Il brief non è di oggi. Premi Aggiorna.", "warn"))
        elif brief.get("error"):
            body.addWidget(label("Calendario e posta non letti. Dettagli in log.txt.", "warn"))

        exams = [(n, dt.date.fromisoformat(d)) for n, d in brief.get("exams", []) if d >= today.isoformat()]
        events_today = sum(x.get("date") == today.isoformat() for x in brief.get("events", [])) if ok else "–"
        open_tasks = sum(i["kind"] == "task" and not i["done"] for c in self.hub.data["categories"]
                         if c["name"] in TODO_LISTS for i in c["items"])
        stats = QHBoxLayout()
        stats.setSpacing(10)
        for value, caption in ((events_today, "impegni oggi"), (open_tasks, "da fare"),
                               ((exams[0][1] - today).days if exams else "–", "giorni all'esame"),
                               (len(brief.get("mail", [])) if ok else "–", "mail da vedere")):
            stats.addWidget(stat(value, caption), 1)
        body.addLayout(stats)

        self.wide = self.width() >= TWO_COLUMNS
        columns = QHBoxLayout()
        columns.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(10)
        right = QVBoxLayout() if self.wide else left
        right.setSpacing(10)
        columns.addLayout(left, 1)
        if self.wide:
            columns.addLayout(right, 1)
        body.addLayout(columns)

        if ok and brief.get("priorities"):
            card = add_card(left, "Prima di tutto", "hero")
            for n, p in enumerate(brief["priorities"], 1):
                self.line(card, f"{n}.", f"{p['title']}\n{p['text']}")
        self.agenda(left, today, brief if ok else None)
        self.study(right, today, brief, exams)
        self.todos(right)
        if ok:
            card = add_card(right, "Posta")
            if not brief.get("mail"):
                card.addWidget(label("Niente che richieda attenzione.", "muted"))
            for m in brief.get("mail", []):
                card.addWidget(label(f"<b>{html.escape(m['sender'])}</b> — {html.escape(m['text'])}", rich=True))

        left.addStretch()
        if self.wide:
            right.addStretch()
        body.addStretch()
        self.setWidget(page)
        self.verticalScrollBar().setValue(scroll)

    def agenda(self, column, today, brief):
        """Three days, from the brief."""
        if not brief:
            return
        card = add_card(column, "Agenda")
        for offset in range(3):
            day = today + dt.timedelta(days=offset)
            of_day = [x for x in brief.get("events", []) if x.get("date") == day.isoformat()]
            if offset and of_day:
                card.addWidget(label(GIORNI[day.weekday()], "muted"))
            elif not offset and not of_day:
                card.addWidget(label("Nessun impegno oggi.", "muted"))
            for x in of_day:
                when = x["start"] + ("–" + x["end"] if x["end"] else "") if x["start"] else "tutto il giorno"
                self.line(card, when, x["title"])

    def study(self, column, today, brief, exams):
        sessions = [s for s in brief.get("sessions", []) if s.get("date") == today.isoformat()]
        if not sessions and not exams:
            return
        card = add_card(column, "Studio")
        if not sessions:
            card.addWidget(label("Nessuna sessione in piano oggi.", "muted"))
        for s in sessions:
            self.line(card, s.get("time", ""), s.get("activity", ""))
        grid = QGridLayout()
        grid.setSpacing(6)
        for n, (name, day) in enumerate(exams):
            tile = label(f"<span style='font-size:x-large'>{(day - today).days}</span> giorni<br>"
                         f"{html.escape(name)}", "exam", rich=True)
            tile.setAlignment(Qt.AlignmentFlag.AlignTop)
            grid.addWidget(tile, n // 3, n % 3)
        for n in range(3):
            grid.setColumnStretch(n, 1)
        card.addLayout(grid)

    def todos(self, column):
        """Open tasks of the to-do lists; ticking one here ticks it in the notes."""
        for cat in self.hub.data["categories"]:
            if cat["name"] not in TODO_LISTS or cat["type"] != "list":
                continue
            card = add_card(column, cat["name"])
            open_tasks = [i for i in cat["items"] if i["kind"] == "task" and not i["done"]]
            if not open_tasks:
                card.addWidget(label("Tutto fatto.", "muted"))
            for entry in open_tasks:
                box = QCheckBox(entry["text"].replace("&", "&&"))
                box.setToolTip(entry["text"])
                box.setMinimumWidth(1)
                box.toggled.connect(lambda done, c=cat["id"], i=entry["id"]: self.hub.tick(c, i, done))
                card.addWidget(box)
