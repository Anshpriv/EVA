import os
from PySide6.QtCore import Qt, QPoint, Signal
from PySide6.QtGui import QMovie
from PySide6.QtWidgets import QWidget, QLabel, QPushButton

SCALE_FACTOR = 0.4   # 🔹 makes it about 1 inch smaller


class FloatingJarvis(QWidget):
    mute_toggled = Signal(bool)
    restore_requested = Signal()

    def __init__(self, gif_path: str):
        super().__init__()

        self._is_muted = False
        self._drag_offset = QPoint()

        # ---- Window setup ----
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        # ---- GIF ----
        self.gif = QLabel(self)
        self.gif.setStyleSheet("background: transparent;")

        self.movie = QMovie(gif_path)

        print("FloatingJarvis GIF:", gif_path)
        print("Exists:", os.path.exists(gif_path))
        print("Valid:", self.movie.isValid())

        self.gif.setMovie(self.movie)
        self.movie.start()

        self.movie.frameChanged.connect(self._resize_once)

        # ---- Mute button ----
        self.mute_btn = QPushButton("🔊", self)
        self.mute_btn.setFixedSize(26, 26)
        self.mute_btn.setStyleSheet("""
            QPushButton {
                background: rgba(0, 0, 0, 140);
                color: white;
                border-radius: 13px;
                border: none;
                font-size: 14px;
            }
            QPushButton:hover {
                background: rgba(0, 0, 0, 180);
            }
        """)
        self.mute_btn.clicked.connect(self.toggle_mute)

    def _resize_once(self):
        frame = self.movie.currentImage()
        if frame.isNull():
            return

        original = frame.size()
        scaled = original * SCALE_FACTOR

        self.movie.setScaledSize(scaled)
        self.gif.resize(scaled)
        self.resize(scaled)

        # 🔒 HARD-ANCHOR BUTTON NEAR ORB
        cx = scaled.width() // 2
        cy = scaled.height() // 2

        # tweak these two numbers ONLY
        OFFSET_X = 80   # distance from orb center → right
        OFFSET_Y = -80 # distance from orb center → up

        self.mute_btn.move(
            cx + OFFSET_X - self.mute_btn.width() // 2,
            cy + OFFSET_Y - self.mute_btn.height() // 2
        )

        self.movie.frameChanged.disconnect(self._resize_once)

    # ---------- Mute ----------
    def toggle_mute(self):
        self._is_muted = not self._is_muted
        self.mute_btn.setText("🔇" if self._is_muted else "🔊")
        self.mute_toggled.emit(self._is_muted)

    # ---------- Drag ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.childAt(event.position().toPoint()) == self.mute_btn:
                return
            self._drag_offset = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    # ---------- Restore ----------
    def mouseDoubleClickEvent(self, event):
        self.restore_requested.emit()
