# HTB Scratchpad

A frameless, always-on-top scratchpad for Linux and macOS. It provides a
small floating notebook button, a terminal-inspired editor, and automatic
local note saving.

## Requirements

- Python 3.10 or newer
- PyQt6

## Install

```bash
python3 -m pip install -r requirements.txt
```

## Run

```bash
python3 htb_scratchpad.py
```

Notes are saved automatically to `~/.htb_scratchpad_notes.txt`.

## Controls

- Click the floating notebook button to open or collapse the editor.
- Drag the button or editor title bar to move it.
- Use **Clear** to clear the editor content.
- Use **_** to collapse to the floating button.
- Use **x** to quit the application.
