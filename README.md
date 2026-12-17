# Daily Brief

Brief di oggi e blocco note in un'unica finestra (Python + PySide6).
`Oggi` mostra `brief.json`, scritto da `generate.py` (attività pianificata "Daily Brief", 7:00, o pulsante Aggiorna). `Ctrl+B` Oggi, `Ctrl+K` Calendario, `Ctrl+N` Note, ◐ chiaro/scuro.

Calendario: la scheda guida il collegamento la prima volta. Credenziali e token stanno in `%APPDATA%\NotesHub` (`google_client.json`, `google_token.json`), mai nella cartella del progetto.

## Install and run

```powershell
powershell -ExecutionPolicy Bypass -File C:\Users\webga\progetti\app\daily-brief\install_shortcuts.ps1            # Desktop shortcut
powershell -ExecutionPolicy Bypass -File C:\Users\webga\progetti\app\daily-brief\install_shortcuts.ps1 -Startup   # + start at login
```

Without the shortcut: `.venv\Scripts\pythonw.exe app.py`

## Use

| Action | How |
|---|---|
| Show / hide from anywhere | `Ctrl+Alt+N`, or click the tray icon |
| Hide to tray | `Esc` or ✕ (quit: tray menu or ⋯) |
| Add item | type in the bottom box, `Enter` (`# x` header, `- x` note) |
| Edit | click the text (table: double-click a cell) |
| Tick / delete | checkbox or `Space` / ✕ or `Delete` |
| Reorder | drag items; drag the ≡ handle in the exam table |
| Change type, move to another category | right-click an item |
| Rename / move / delete category | right-click its tab |
| Switch tab | `Ctrl+0` (All) … `Ctrl+9` |
| Undo | `Ctrl+Z` |
| Bigger / smaller text | `Ctrl` `+` / `Ctrl` `-` |
| Resize / move window | drag its edges / empty space |

## Data

`%APPDATA%\NotesHub\notes_data.json`, saved on every change, previous version in `notes_data.bak`.
Import / export under ⋯. Set `NOTESHUB_DATA` to use another file.

Tests: `python -m unittest discover tests`
