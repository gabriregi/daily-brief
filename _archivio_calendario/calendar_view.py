"""Calendar tab, event editor and the background loading of Google events."""
import datetime as dt
import threading
from pathlib import Path

from PySide6.QtCore import QDate, QObject, Qt, QTime, Signal
from PySide6.QtWidgets import (QCheckBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QFrame, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QTimeEdit, QVBoxLayout, QWidget)

import brief_view
import gcal

WINDOW = 7

SETUP = """<b>Collega Google Calendar (una volta sola)</b><br><br>
1. Apri <a style='color:#b0713c' href='https://console.cloud.google.com/projectcreate'>console.cloud.google.com</a> e crea un progetto.<br>
2. Abilita la <a style='color:#b0713c' href='https://console.cloud.google.com/apis/library/calendar-json.googleapis.com'>Google Calendar API</a>.<br>
3. In <a style='color:#b0713c' href='https://console.cloud.google.com/auth/overview'>Google Auth Platform</a> premi Inizia: nome
"Daily Brief", tipo di utente Esterno, la tua email come contatto.<br>
4. In <b>Pubblico</b> premi <b>Pubblica app</b>, altrimenti l'accesso scade ogni 7 giorni.<br>
5. In <b>Client</b> crea un client di tipo <b>App desktop</b> e scarica il file JSON.<br>
6. Qui sotto scegli quel file, poi fai il login. Se Google avvisa che l'app non è verificata, scegli
Avanzate e continua: l'app è la tua."""


class Calendar(QObject):
    """Events of the shown window; all network calls run off the GUI thread."""
    changed = Signal()
    _done = Signal(object, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.events, self.error, self.busy = [], "", False
        self.first = dt.date.today()
        self.loaded = None  # first day of the events in memory
        self._done.connect(self._finish)

    def run(self, work, then):
        def body():
            try:
                self._done.emit(then, work(), None)
            except Exception as error:  # shown to the user, never lost
                self._done.emit(then, None, error)

        threading.Thread(target=body, daemon=True).start()

    def _finish(self, then, result, error):
        then(result, error)

    def load(self):
        if not gcal.connected():
            self.events, self.loaded = [], None
            self.changed.emit()
            return
        if self.busy:
            return
        self.busy = True
        first = self.first
        self.run(lambda: gcal.fetch(first, WINDOW), lambda events, error: self._loaded(first, events, error))

    def _loaded(self, first, events, error):
        self.busy = False
        if error is None:
            self.events, self.loaded, self.error = events, first, ""
        else:
            self.error = "" if isinstance(error, gcal.NotConnected) else str(error)
        if first != self.first:
            self.load()  # the window moved while loading
        self.changed.emit()


class EventDialog(QDialog):
    def __init__(self, parent, day: dt.date, event: dict | None):
        super().__init__(parent)
        self.event_data = event
        self.deleted = False
        self.setWindowTitle("Modifica evento" if event else "Nuovo evento")
        self.setMinimumWidth(360)
        if event:
            start, end, all_day = gcal.span(event)
        else:
            start = dt.datetime.combine(day, dt.time(9))
            end, all_day = start + dt.timedelta(hours=1), False

        form = QFormLayout(self)
        self.title_box = QLineEdit(event.get("summary", "") if event else "")
        self.all_day = QCheckBox("Tutto il giorno")
        self.all_day.setChecked(all_day)
        self.start_date, self.end_date = (QDateEdit(QDate(d.year, d.month, d.day)) for d in (start, end))
        self.start_time, self.end_time = (QTimeEdit(QTime(d.hour, d.minute)) for d in (start, end))
        for box in (self.start_date, self.end_date):
            box.setCalendarPopup(True)
            box.setDisplayFormat("dd/MM/yyyy")
        for label, date, time in (("Inizio", self.start_date, self.start_time),
                                  ("Fine", self.end_date, self.end_time)):
            time.setDisplayFormat("HH:mm")
            row = QHBoxLayout()
            row.addWidget(date, 1)
            row.addWidget(time)
            self.all_day.toggled.connect(time.setHidden)
            time.setHidden(all_day)
            if label == "Inizio":
                form.addRow("Titolo", self.title_box)
                form.addRow("", self.all_day)
            form.addRow(label, row)
        self.location = QLineEdit(event.get("location", "") if event else "")
        self.notes = QPlainTextEdit(event.get("description", "") if event else "")
        self.notes.setFixedHeight(90)
        form.addRow("Luogo", self.location)
        form.addRow("Note", self.notes)
        if event and event.get("recurringEventId"):
            form.addRow(brief_view.label("Evento ricorrente: modifichi solo questa data.", "muted"))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Salva")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annulla")
        if event:
            delete = buttons.addButton("Elimina", QDialogButtonBox.ButtonRole.DestructiveRole)
            delete.clicked.connect(self.confirm_delete)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.before = self.values()

    def confirm_delete(self):
        answer = QMessageBox.question(self, "Elimina evento",
                                      f"Eliminare '{self.title_box.text()}' da Google Calendar?")
        if answer == QMessageBox.StandardButton.Yes:
            self.deleted = True
            self.accept()

    def values(self):
        def moment(date, time):
            return dt.datetime.combine(date.date().toPython(), time.time().toPython())

        all_day = self.all_day.isChecked()
        start, end = moment(self.start_date, self.start_time), moment(self.end_date, self.end_time)
        return {"summary": self.title_box.text().strip(), "location": self.location.text(),
                "description": self.notes.toPlainText(), "when": (start, end, all_day)}

    def accept(self):
        start, end, all_day = self.values()["when"]
        if not self.deleted and (end.date() < start.date() if all_day else end <= start):
            return QMessageBox.warning(self, "Orario", "La fine deve venire dopo l'inizio.")
        super().accept()

    def body(self):
        """Only what changed, so untouched fields (time zone, rich notes) stay as they are."""
        now = self.values()
        changed = {k: v for k, v in now.items() if not self.event_data or v != self.before[k]}
        when = changed.pop("when", None)
        if when:
            changed.update(gcal.times(*when))
        return changed


def open_editor(hub, day: dt.date, event: dict | None = None):
    if event and not event.get("editable"):
        return QMessageBox.information(hub, "Calendario", "Questo calendario è in sola lettura.")
    dialog = EventDialog(hub, day, event)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    calendar_id = event["calendarId"] if event else "primary"
    event_id = event["id"] if event else None
    if dialog.deleted:
        work = lambda: gcal.delete_event(calendar_id, event_id)
    else:
        body = dialog.body()
        if not body:
            return
        work = lambda: gcal.save_event(calendar_id, event_id, body)

    def saved(_, error):
        if error:
            QMessageBox.warning(hub, "Calendario", f"Non salvato su Google Calendar:\n{error}")
        hub.calendar.load()

    hub.calendar.run(work, saved)


def event_row(hub, day: dt.date, event: dict) -> QPushButton:
    text = f"{gcal.when(event)}   {event.get('summary', '(senza titolo)')}"
    if event.get("location"):
        text += f"  ·  {event['location']}"
    row = QPushButton(text.replace("&", "&&"))
    row.setObjectName("event")
    row.setToolTip(f"{text}\n{event.get('calendarName', '')}")
    row.setMinimumWidth(1)
    row.setCursor(Qt.CursorShape.PointingHandCursor)
    row.clicked.connect(lambda _=False: open_editor(hub, day, event))
    return row


class CalendarView(QWidget):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.calendar = hub.calendar
        self.connecting = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.toolbar = QWidget()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(0, 0, 0, 0)
        for text, slot in (("‹", lambda: self.move_window(-WINDOW)), ("Questa settimana", lambda: self.move_window(0)),
                           ("›", lambda: self.move_window(WINDOW))):
            bar.addWidget(hub.button(text, "", slot))
        bar.addStretch()
        new = hub.button("+ Nuovo evento", "", lambda: open_editor(hub, max(self.calendar.first, dt.date.today())))
        new.setObjectName("primary")
        bar.addWidget(new)
        layout.addWidget(self.toolbar)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(self.scroll, 1)
        self.calendar.changed.connect(self.rebuild)

    def move_window(self, days):
        self.calendar.first = self.calendar.first + dt.timedelta(days=days) if days else dt.date.today()
        self.calendar.load()
        self.rebuild()

    def rebuild(self):
        position = self.scroll.verticalScrollBar().value()
        page = QWidget()
        page.setObjectName("page")
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(8)
        connected = gcal.connected()
        self.toolbar.setVisible(connected)
        if not connected:
            self.setup(body)
        else:
            if self.calendar.error:
                body.addWidget(brief_view.label(f"Errore: {self.calendar.error}", "warn"))
            if self.calendar.loaded != self.calendar.first:
                body.addWidget(brief_view.label("Carico il calendario…", "muted"))
            else:
                for offset in range(WINDOW):
                    self.day(body, self.calendar.first + dt.timedelta(days=offset))
        body.addStretch()
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(position)

    def day(self, body, day):
        title = brief_view.long_date(day)
        if day == dt.date.today():
            title += "  · oggi"
        card = brief_view.add_card(body, title)
        events = gcal.on_day(self.calendar.events, day)
        if not events:
            card.addWidget(brief_view.label("Libero.", "muted"))
        for event in events:
            card.addWidget(event_row(self.hub, day, event))

    def setup(self, body):
        card = brief_view.add_card(body, "Google Calendar")
        text = brief_view.label(SETUP, rich=True)
        text.setOpenExternalLinks(True)
        card.addWidget(text)
        if self.calendar.error:
            card.addWidget(brief_view.label(self.calendar.error, "warn"))
        card.addWidget(self.hub.button("1 · Scegli il file JSON…", "", self.pick_client))
        login = self.hub.button("Aspetto il login nel browser…" if self.connecting else "2 · Accedi con Google", "",
                                self.login)
        login.setEnabled(gcal.CLIENT.exists() and not self.connecting)
        login.setObjectName("primary")
        card.addWidget(login)

    def pick_client(self):
        name, _ = QFileDialog.getOpenFileName(self, "File OAuth di Google", str(Path.home() / "Downloads"),
                                              "JSON (*.json)")
        if not name:
            return
        try:
            gcal.set_client(Path(name))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Calendario", str(error))
        self.rebuild()

    def login(self):
        self.connecting = True
        self.rebuild()

        def done(_, error):
            self.connecting = False
            self.calendar.error = f"Login non riuscito: {error}" if error else ""
            self.calendar.load()

        self.calendar.run(gcal.login, done)
