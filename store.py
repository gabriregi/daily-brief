"""Data model and JSON persistence for Notes Hub (no Qt imports)."""
import json
import os
import shutil
import time
import uuid
from pathlib import Path

VERSION = 1
KINDS = ("task", "note", "header")
FIELDS = ("exam", "code", "date", "ect", "period")


def data_path() -> Path:
    override = os.environ.get("NOTESHUB_DATA")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA", Path.home())) / "NotesHub" / "notes_data.json"


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def item(text: str, kind: str = "task", done: bool = False) -> dict:
    return {"id": new_id(), "kind": kind, "text": text, "done": done}


def row(**values) -> dict:
    return {"id": new_id(), **{f: str(values.get(f, "")) for f in FIELDS}}


def category(name: str, items=(), type_: str = "list", rows=(), footer: str = "") -> dict:
    return {"id": new_id(), "name": name, "type": type_, "footer": footer,
            "items": list(items), "rows": list(rows)}


def parse_entry(text: str) -> dict:
    """Quick-add syntax: '# x' is a section header, '- x' a plain note, else a task."""
    text = text.strip()
    if text.startswith("#"):
        return item(text.lstrip("#").strip(), "header")
    if text.startswith("- "):
        return item(text[2:].strip(), "note")
    return item(text)


def seed() -> dict:
    def tasks(*names):
        return [item(n) for n in names]

    exams = [("Dynamics", "MEBCM3T"), ("Materials 2", "MEBPM2T2"), ("Linear Algebra", "MEBWI5T"),
             ("Materials 1", "MEBPM2T1"), ("Heat Transfer", "MEBEP22T"), ("Spatial Functions", "MEAWI4T")]
    return {"version": VERSION, "settings": {}, "categories": [
        category("Daily", tasks("Supplements", "Stretching", "Mails", "Gym", "Protein", "Read book")),
        category("To Do", tasks("Call Spain for boots", "Laundry", "Call Lidl", "Edit the insurance",
                                "Call Amazon for refund")),
        category("Projects", [item("To begin", "header"), item("Coffee tools"),
                              item("Started", "header"), item("iPhone PC dashboard")]),
        category("Exams", type_="table", rows=[row(exam=e, code=c) for e, c in exams]),
        category("Uni Week", tasks("WI5 exs", "CM study + exs", "PM 2 study + notes", "EP study + exs",
                                   "PM1 study", "PP4 Assignment", "MR review"),
                 footer="Cornell from book CM"),
        category("Spend / Buy", tasks("3D printer", "Better shampoo", "Presents", "Apple Watch bands",
                                      "Tape measure")),
        category("Misc / House", [item("Thing to ask Nour: Plan for the next weeks", "note"),
                                  item("Look for a house")]),
    ]}


def normalize(raw) -> dict:
    """Return a clean copy of loaded or imported data; raise ValueError if unusable."""
    if not isinstance(raw, dict) or not isinstance(raw.get("categories"), list):
        raise ValueError("Not a Notes Hub file: missing 'categories' list.")
    if raw.get("version", VERSION) != VERSION:
        raise ValueError(f"Unsupported file version: {raw.get('version')}")

    def dicts(value):
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            raise ValueError("Malformed file: expected a list of objects.")
        return value

    categories = []
    for c in dicts(raw["categories"]):
        items = [{"id": str(i.get("id") or new_id()),
                  "kind": i.get("kind") if i.get("kind") in KINDS else "task",
                  "text": str(i.get("text", "")), "done": bool(i.get("done"))}
                 for i in dicts(c.get("items", []))]
        rows = [{"id": str(r.get("id") or new_id()), **{f: str(r.get(f, "")) for f in FIELDS}}
                for r in dicts(c.get("rows", []))]
        categories.append({"id": str(c.get("id") or new_id()), "name": str(c.get("name") or "Untitled"),
                           "type": "table" if c.get("type") == "table" else "list",
                           "footer": str(c.get("footer", "")), "items": items, "rows": rows})
    settings = raw.get("settings")
    return {"version": VERSION, "settings": settings if isinstance(settings, dict) else {},
            "categories": categories}


def read(path: Path) -> dict:
    return normalize(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def save(data: dict, path: Path) -> None:
    """Atomic write, keeping the previous version as .bak."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    if path.exists():
        shutil.copy2(path, path.with_suffix(".bak"))
    os.replace(tmp, path)


def load(path: Path) -> tuple[dict, str]:
    """Return (data, warning). A damaged file is set aside, never overwritten."""
    path = Path(path)
    if not path.exists():
        data = seed()
        save(data, path)
        return data, ""
    try:
        return read(path), ""
    except ValueError as error:  # includes JSON and decoding errors
        aside = path.with_name(f"{path.stem}.corrupt-{int(time.time())}.json")
        os.replace(path, aside)
        try:
            data = read(path.with_suffix(".bak"))
            source = "the last backup"
        except (OSError, ValueError):
            data = seed()
            source = "the default notes"
        save(data, path)
        return data, f"Notes file was damaged ({error}). Loaded {source}; original kept as {aside.name}."
