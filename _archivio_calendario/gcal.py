"""Google Calendar access (no Qt). Credentials live in %APPDATA%\\NotesHub, outside the project."""
import datetime as dt
import json
import os
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/calendar"]
FOLDER = Path(os.environ.get("APPDATA", Path.home())) / "NotesHub"
CLIENT = FOLDER / "google_client.json"
TOKEN = FOLDER / "google_token.json"


class NotConnected(Exception):
    pass


def connected() -> bool:
    return TOKEN.exists()


def set_client(source: Path) -> None:
    """Keep a copy of the OAuth client file downloaded from Google Cloud (desktop app type)."""
    text = Path(source).read_text(encoding="utf-8-sig")
    if "installed" not in json.loads(text):
        raise ValueError("Non è un file OAuth di tipo 'App desktop'.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    CLIENT.write_text(text, encoding="utf-8")


def login() -> None:
    """Open the browser for consent and store the token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    creds = flow.run_local_server(port=0, timeout_seconds=300,
                                  success_message="Calendario collegato. Puoi chiudere questa finestra.")
    TOKEN.write_text(creds.to_json(), encoding="utf-8")


def service():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not TOKEN.exists():
        raise NotConnected
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except RefreshError:
            TOKEN.unlink(missing_ok=True)
            raise NotConnected
        TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def midnight(day: dt.date) -> str:
    return dt.datetime.combine(day, dt.time()).astimezone().isoformat()


def fetch(first: dt.date, days: int) -> list:
    """Events of every calendar ticked in Google Calendar, tagged with where they live."""
    api = service()
    events = []
    for cal in api.calendarList().list().execute().get("items", []):
        if not cal.get("selected"):
            continue
        page = None
        while True:
            reply = api.events().list(
                calendarId=cal["id"], timeMin=midnight(first), timeMax=midnight(first + dt.timedelta(days=days)),
                singleEvents=True, orderBy="startTime", maxResults=250, pageToken=page).execute()
            for event in reply.get("items", []):
                event["calendarId"] = cal["id"]
                event["calendarName"] = cal.get("summaryOverride") or cal.get("summary", "")
                event["editable"] = cal.get("accessRole") in ("owner", "writer")
                events.append(event)
            page = reply.get("nextPageToken")
            if not page:
                break
    return events


def save_event(calendar_id: str, event_id: str | None, body: dict) -> None:
    api = service().events()
    if event_id:
        api.patch(calendarId=calendar_id, eventId=event_id, body=body).execute()
    else:
        api.insert(calendarId=calendar_id, body=body).execute()


def delete_event(calendar_id: str, event_id: str) -> None:
    service().events().delete(calendarId=calendar_id, eventId=event_id).execute()


def span(event: dict) -> tuple[dt.datetime, dt.datetime, bool]:
    """(start, end, all_day) in local time. For all-day events the end is the last day, inclusive."""
    start, end = event["start"], event["end"]
    if "date" in start:
        first = dt.datetime.fromisoformat(start["date"])
        last = dt.datetime.fromisoformat(end["date"]) - dt.timedelta(days=1)
        return first, max(first, last), True

    def local(value):
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)

    return local(start["dateTime"]), local(end["dateTime"]), False


def times(start: dt.datetime, end: dt.datetime, all_day: bool) -> dict:
    """The start/end part of an event body; nulls clear the other form when patching."""
    if all_day:
        return {"start": {"date": start.date().isoformat(), "dateTime": None},
                "end": {"date": (end.date() + dt.timedelta(days=1)).isoformat(), "dateTime": None}}
    return {"start": {"dateTime": start.astimezone().isoformat(), "date": None},
            "end": {"dateTime": end.astimezone().isoformat(), "date": None}}


def on_day(events: list, day: dt.date) -> list:
    """Events touching a day, all-day ones first, then by start time."""
    found = []
    for event in events:
        start, end, all_day = span(event)
        # a timed event ending exactly at midnight does not belong to the next day
        last = end if all_day else max(start, end - dt.timedelta(seconds=1))
        if start.date() <= day <= last.date():
            found.append((not all_day, start, event))
    return [event for *_, event in sorted(found, key=lambda f: f[:2])]


def when(event: dict) -> str:
    start, end, all_day = span(event)
    return "tutto il giorno" if all_day else f"{start:%H:%M}–{end:%H:%M}"
