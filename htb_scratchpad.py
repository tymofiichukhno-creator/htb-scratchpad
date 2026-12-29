#!/usr/bin/env python3
"""A tiny, always-on-top terminal-style scratchpad for Linux and macOS.

Install:  python3 -m pip install PyQt6
Run:      python3 htb_scratchpad.py

Linux (Kali): run from an X11 or Wayland desktop session. Some Wayland
compositors limit global always-on-top behavior for client windows.
macOS:      run from Terminal (or launch the script with Python).

Notes are saved in ~/.htb_scratchpad_notes.txt after 500 ms of inactivity.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)


NOTES_PATH = Path.home() / ".htb_scratchpad_notes.txt"
WINDOW_FLAGS = (
    Qt.WindowType.Tool
    | Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
)


class NotebookButton(QWidget):
    """Movable 48px notebook button with click-versus-drag handling."""

    def __init__(self, toggle_callback):
        super().__init__(None, WINDOW_FLAGS)
        self.toggle_callback = toggle_callback
        self.setFixedSize(48, 48)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Open HTB Scratchpad · drag to move")
        self._press_global = QPoint()
        self._press_frame = QPoint()
        self._dragged = False
        self._place_bottom_right()

    def _place_bottom_right(self):
        screen = QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 22, area.bottom() - self.height() - 22)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._press_frame = self.frameGeometry().topLeft()
            self._dragged = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._press_global
            if delta.manhattanLength() >= QApplication.startDragDistance():
                self._dragged = True
            if self._dragged:
                self.move(self._press_frame + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if event.button() == Qt.MouseButton.LeftButton and not self._dragged:
            self.toggle_callback()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        # Draw the notebook directly for a crisp, dependency-free icon.
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#24547a"), 1))
        p.setBrush(QColor("#0b1b2a"))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)
        p.setPen(QPen(QColor("#58b8ff"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawRoundedRect(QRect(14, 10, 21, 28), 3, 3)
        p.drawLine(19, 18, 30, 18)
        p.drawLine(19, 23, 30, 23)
        p.drawLine(19, 28, 27, 28)


class Scratchpad(QWidget):
    """Frameless editor with a minimal title bar and debounced persistence."""

    def __init__(self, button: NotebookButton):
        super().__init__(None, WINDOW_FLAGS)
        self.button = button
        self._header_drag_offset = None
        self.setWindowTitle("HTB Scratchpad")
        self.setMinimumSize(340, 220)
        self.resize(520, 360)
        self.setStyleSheet("""
            QWidget { background: #091521; color: #e2edf7; }
            QFrame#panel { border: 1px solid #24547a; border-radius: 9px; }
            QLabel#title { color: #58b8ff; font: 600 13px 'Menlo'; }
            QPushButton { background: transparent; color: #a7bbce; border: 0;
                          padding: 5px 8px; font: 12px 'Menlo'; }
            QPushButton:hover { color: #8dd0ff; background: #15334b; border-radius: 4px; }
            QPlainTextEdit { background: #091521; color: #d7e8f7; border: 0;
                             selection-background-color: #1b5278; padding: 9px;
                             font: 13px 'Menlo'; }
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = QFrame(objectName="panel")
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 8, 7, 5)
        layout.setSpacing(5)

        header = QHBoxLayout()
        header.setContentsMargins(3, 0, 0, 0)
        title = QLabel("▸ HTB Scratchpad", objectName="title")
        header.addWidget(title)
        header.addStretch(1)
        clear_button = self._button("Clear", "Clear all notes")
        clear_button.clicked.connect(self.editor_clear)
        collapse_button = self._button("_", "Collapse to floating button")
        collapse_button.clicked.connect(self.collapse)
        quit_button = self._button("×", "Quit")
        quit_button.clicked.connect(QApplication.instance().quit)
        header.addWidget(clear_button)
        header.addWidget(collapse_button)
        header.addWidget(quit_button)
        layout.addLayout(header)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("// jot something down…")
        self.editor.setTabStopDistance(4 * self.editor.fontMetrics().horizontalAdvance(" "))
        self.editor.textChanged.connect(self.schedule_save)
        layout.addWidget(self.editor, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)
        grip.setStyleSheet("background: transparent;")
        footer.addWidget(grip)
        layout.addLayout(footer)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self.save_notes)
        self.load_notes()

    @staticmethod
    def _button(text, tooltip):
        button = QPushButton(text)
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def editor_clear(self):
        # The normal editor undo stack makes an accidental clear recoverable.
        self.editor.selectAll()
        self.editor.textCursor().removeSelectedText()

    def load_notes(self):
        try:
            self.editor.setPlainText(NOTES_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except OSError as exc:
            print(f"Could not load notes from {NOTES_PATH}: {exc}", file=sys.stderr)

    def schedule_save(self):
        self.save_timer.start()

    def save_notes(self):
        """Replace the notes file atomically so an interrupted write is safe."""
        temp_name = None
        try:
            NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=NOTES_PATH.parent,
                prefix=NOTES_PATH.name + ".", delete=False,
            ) as temp_file:
                temp_name = temp_file.name
                temp_file.write(self.editor.toPlainText())
                temp_file.flush()
                os.fsync(temp_file.fileno())
            os.replace(temp_name, NOTES_PATH)
        except OSError as exc:
            print(f"Could not save notes to {NOTES_PATH}: {exc}", file=sys.stderr)
            if temp_name:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass

    def show_near_button(self):
        screen = QApplication.screenAt(self.button.geometry().center()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            button_rect = self.button.frameGeometry()
            x = button_rect.right() - self.width() + 1
            y = button_rect.top() - self.height() - 12
            if y < area.top() + 12:
                y = button_rect.bottom() + 12
            x = max(area.left() + 12, min(x, area.right() - self.width() + 1 - 12))
            y = max(area.top() + 12, min(y, area.bottom() - self.height() + 1 - 12))
            self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.editor.setFocus()

    def collapse(self):
        self.save_timer.stop()
        self.save_notes()
        self.hide()
        self.button.show()
        self.button.raise_()

    def closeEvent(self, event):
        # Closing the editor window behaves like collapse; Quit exits the app.
        self.collapse()
        event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 42:
            self._header_drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._header_drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._header_drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._header_drag_offset = None
        super().mouseReleaseEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("HTB Scratchpad")
    app.setQuitOnLastWindowClosed(False)
    # Menlo is common on macOS; Qt falls back to the platform monospace family.
    app.setFont(QFont("monospace", 10))
    scratchpad = None

    def toggle():
        if scratchpad.isVisible():
            scratchpad.collapse()
        else:
            button.hide()
            scratchpad.show_near_button()

    button = NotebookButton(toggle)
    scratchpad = Scratchpad(button)
    button.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

# Setup (Kali Linux and macOS):
#   python3 -m pip install PyQt6
#   python3 htb_scratchpad.py
