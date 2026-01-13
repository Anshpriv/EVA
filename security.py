import os
import sys
import json
import random
import string
import hashlib
import smtplib
import ssl
import time
from datetime import datetime, timedelta
import cv2
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QHBoxLayout, QPushButton, QMessageBox, QApplication
)

import config
from vision.face_auth import FaceAuthenticator

# ----------------- Passcode storage + OTP utilities -----------------
PASSCODE_FILE = os.path.join(os.getcwd(), "passcode_store.json")
LOCKOUT_FILE = os.path.join(os.getcwd(), "lockout_store.json")
INTRUDER_IMAGE_PATH = os.path.join(os.getcwd(), "intruder_image.png")

def _hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode('utf-8')).hexdigest()

def load_stored_passcode():
    """Load hashed passcode from file. If not present, initialize with default 1304."""
    default_pin = "1304"
    if not os.path.exists(PASSCODE_FILE):
        data = {
            "hashed": _hash_pin(default_pin),
            "updated_at": datetime.utcnow().isoformat()
        }
        try:
            with open(PASSCODE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
        return data['hashed']
    try:
        with open(PASSCODE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if 'hashed' in data:
                return data['hashed']
    except Exception:
        pass
    return _hash_pin(default_pin)

def store_new_passcode(pin: str):
    hashed = _hash_pin(pin)
    data = {"hashed": hashed, "updated_at": datetime.utcnow().isoformat()}
    try:
        with open(PASSCODE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return True
    except Exception:
        return False

def generate_numeric_otp(length=6):
    return ''.join(random.choices(string.digits, k=length))

def send_email_otp(recipient_email: str, otp: str) -> (bool, str):
    """
    Attempts to send OTP via SMTP using config.* settings.
    Returns (success, message). If SMTP not configured, returns False with a message.
    """
    smtp_host = getattr(config, "SMTP_HOST", "")
    smtp_port = getattr(config, "SMTP_PORT", 587)
    smtp_user = getattr(config, "SMTP_USER", "")
    smtp_pass = getattr(config, "SMTP_PASSWORD", "")
    smtp_tls = getattr(config, "SMTP_USE_TLS", True)

    if not smtp_host or not smtp_user or not smtp_pass:
        return False, "SMTP not configured - development fallback will be used."

    try:
        port = int(smtp_port)
    except Exception:
        port = 587

    subject = "Your EVA Reset OTP"
    body = f"Your One Time Password for resetting EVA passcode is: {otp}\nThis code is valid for a short time."

    message = f"Subject: {subject}\nTo: {recipient_email}\nFrom: {smtp_user}\n\n{body}"

    try:
        if smtp_tls:
            context = ssl.create_default_context()
            with smtplib.SMTP(smtp_host, port, timeout=10) as server:
                server.starttls(context=context)
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, recipient_email, message)
        else:
            with smtplib.SMTP(smtp_host, port, timeout=10) as server:
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, recipient_email, message)
        return True, "OTP sent via SMTP"
    except Exception as e:
        return False, f"SMTP send failed: {e}"

# ----------------- NEW: Dialogs for Forgot / Reset Passcode -----------------
class EmailInputDialog:
    @staticmethod
    def get_email(parent=None, default_email="thakareansh3@gmail.com"):
        dlg = QDialog(parent)
        dlg.setWindowTitle("Reset Passcode - Enter Email")
        dlg.setWindowModality(Qt.WindowModal)
        layout = QVBoxLayout(dlg)
        label = QLabel("Enter your email to receive OTP:")
        layout.addWidget(label)
        email_input = QLineEdit()
        email_input.setPlaceholderText("you@example.com")
        email_input.setText(default_email)
        layout.addWidget(email_input)
        row = QHBoxLayout()
        ok_btn = QPushButton("Send OTP")
        cancel_btn = QPushButton("Cancel")
        row.addWidget(ok_btn)
        row.addWidget(cancel_btn)
        layout.addLayout(row)

        ok = {"val": False}

        def do_ok():
            e = email_input.text().strip()
            if not e or "@" not in e:
                QMessageBox.warning(dlg, "Invalid", "Please enter a valid email address.")
                return
            ok["val"] = True
            dlg.accept()

        ok_btn.clicked.connect(do_ok)
        cancel_btn.clicked.connect(dlg.reject)
        email_input.returnPressed.connect(do_ok)

        res = dlg.exec()
        return email_input.text().strip(), ok["val"]

class OTPVerifyDialog:
    @staticmethod
    def verify_otp(parent, expected_otp, show_otp=False):
        dlg = QDialog(parent)
        dlg.setWindowTitle("Verify OTP")
        dlg.setWindowModality(Qt.WindowModal)
        layout = QVBoxLayout(dlg)
        label = QLabel("Enter the OTP sent to your email")
        layout.addWidget(label)
        otp_input = QLineEdit()
        otp_input.setPlaceholderText("6-digit OTP")
        otp_input.setMaxLength(len(expected_otp))
        layout.addWidget(otp_input)

        if show_otp:
            note = QLabel(f"(Development) OTP: {expected_otp}")
            note.setStyleSheet("color: #ffaa00;")
            layout.addWidget(note)

        row = QHBoxLayout()
        ok_btn = QPushButton("Verify")
        cancel_btn = QPushButton("Cancel")
        row.addWidget(ok_btn)
        row.addWidget(cancel_btn)
        layout.addLayout(row)

        verified = {"val": False}

        def do_verify():
            if otp_input.text().strip() == expected_otp:
                verified["val"] = True
                dlg.accept()
            else:
                QMessageBox.warning(dlg, "Invalid", "OTP incorrect.")
        ok_btn.clicked.connect(do_verify)
        cancel_btn.clicked.connect(dlg.reject)
        otp_input.returnPressed.connect(do_verify)

        dlg.exec()
        return verified["val"]

class NewPasscodeDialog:
    @staticmethod
    def get_new_passcode(parent=None):
        dlg = QDialog(parent)
        dlg.setWindowTitle("Set New Passcode")
        dlg.setWindowModality(Qt.WindowModal)
        layout = QVBoxLayout(dlg)

        label = QLabel("Enter new 4-digit passcode")
        layout.addWidget(label)
        p1 = QLineEdit()
        p1.setEchoMode(QLineEdit.Password)
        p1.setMaxLength(4)
        p1.setPlaceholderText("New passcode")
        layout.addWidget(p1)

        label2 = QLabel("Confirm new passcode")
        layout.addWidget(label2)
        p2 = QLineEdit()
        p2.setEchoMode(QLineEdit.Password)
        p2.setMaxLength(4)
        p2.setPlaceholderText("Confirm passcode")
        layout.addWidget(p2)

        row = QHBoxLayout()
        ok_btn = QPushButton("Update")
        cancel_btn = QPushButton("Cancel")
        row.addWidget(ok_btn)
        row.addWidget(cancel_btn)
        layout.addLayout(row)

        result = {"val": None}

        def do_update():
            a = p1.text().strip()
            b = p2.text().strip()
            if not a or not b:
                QMessageBox.warning(dlg, "Invalid", "Both fields required.")
                return
            if len(a) != 4 or not a.isdigit():
                QMessageBox.warning(dlg, "Invalid", "Passcode must be 4 digits.")
                return
            if a != b:
                QMessageBox.warning(dlg, "Mismatch", "Passcodes do not match.")
                return
            result["val"] = a
            dlg.accept()

        ok_btn.clicked.connect(do_update)
        cancel_btn.clicked.connect(dlg.reject)
        p2.returnPressed.connect(do_update)
        dlg.exec()
        return result["val"]

class IntruderAlertDialog(QDialog):
    """
    A dialog to show an intruder alert with a captured image.
    """
    def __init__(self, image_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Unauthorized Access Attempt")
        self.setWindowModality(Qt.WindowModal)
        layout = QVBoxLayout(self)

        message = QLabel("An unauthorized user was trying to log in.")
        message.setStyleSheet("font-size: 16px; color: #ffcc00;")
        layout.addWidget(message)

        image_label = QLabel()
        pixmap = QPixmap(image_path)
        image_label.setPixmap(pixmap.scaled(400, 300, Qt.KeepAspectRatio))
        layout.addWidget(image_label)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

class PasscodeDialog(QDialog):
    """
    Full-screen passcode dialog with enhanced security features.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setWindowState(Qt.WindowFullScreen)
        self.setStyleSheet("background-color: black;")
        self.failed_attempts = 0
        self.lockout_duration_seconds = 30  # 30 seconds for testing

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(40, 40, 40, 40)

        self.prompt = QLabel("Enter 4-digit passcode")
        self.prompt.setStyleSheet("color: white; font-size: 28px;")
        self.prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.prompt)

        self.pin = QLineEdit()
        self.pin.setMaxLength(4)
        self.pin.setEchoMode(QLineEdit.Password)
        self.pin.setPlaceholderText("• • • •")
        self.pin.setFixedWidth(240)
        self.pin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pin.setStyleSheet("font-size: 36px; padding:10px; background:#111; color:#fff; border-radius:8px;")
        layout.addWidget(self.pin, alignment=Qt.AlignmentFlag.AlignCenter)

        btn_row = QHBoxLayout()
        self.unlock_btn = QPushButton("Unlock")
        self.unlock_btn.setFixedWidth(160)
        self.unlock_btn.setStyleSheet("background:#1e90ff; color:#fff; padding:8px; border:none; border-radius:8px;")
        btn_row.addWidget(self.unlock_btn)

        self.forgot_btn = QPushButton("Forgot / Reset")
        self.forgot_btn.setFixedWidth(180)
        self.forgot_btn.setStyleSheet("background:#444; color:#fff; padding:8px; border:none; border-radius:8px;")
        btn_row.addWidget(self.forgot_btn)

        self.face_btn = QPushButton("Face Unlock")
        self.face_btn.setFixedWidth(140)
        self.face_btn.setStyleSheet("background:#2b8f2b; color:#fff; padding:8px; border:none; border-radius:8px;")
        btn_row.addWidget(self.face_btn)

        layout.addLayout(btn_row)

        self.error = QLabel("")
        self.error.setStyleSheet("color: #ff6666; font-size: 14px;")
        self.error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.error)

        self.unlock_btn.clicked.connect(self.check)
        self.pin.returnPressed.connect(self.check)
        self.forgot_btn.clicked.connect(self._forgot_flow)
        self.face_btn.clicked.connect(self._try_face_unlock)

        QTimer.singleShot(200, self.pin.setFocus)
        self.check_lockout()

    def show_intruder_alert(self):
        if os.path.exists(INTRUDER_IMAGE_PATH):
            dlg = IntruderAlertDialog(INTRUDER_IMAGE_PATH, self)
            dlg.exec()
            os.remove(INTRUDER_IMAGE_PATH)

    def check_lockout(self):
        if os.path.exists(LOCKOUT_FILE):
            f = None
            try:
                f = open(LOCKOUT_FILE, "r")
                lockout_data = json.load(f)
                lockout_end = datetime.fromisoformat(lockout_data["lockout_end"])
                if datetime.now() < lockout_end:
                    self.lockout_active(lockout_end)
                else:
                    # Lockout expired, close the file before removing
                    f.close()
                    f = None
                    os.remove(LOCKOUT_FILE)
                    self.reset_lockout_state()
            except (json.JSONDecodeError, KeyError):
                # If the file is corrupted or doesn't have the expected key, remove it
                if f:
                    f.close()
                    f = None
                os.remove(LOCKOUT_FILE)
                self.reset_lockout_state()
            finally:
                if f:
                    f.close()
        else:
            self.reset_lockout_state()

    def lockout_active(self, lockout_end):
        self.pin.setEnabled(False)
        self.unlock_btn.setEnabled(False)
        self.face_btn.setEnabled(False)
        self.forgot_btn.setEnabled(False)
        remaining_time = lockout_end - datetime.now()
        self.error.setText(f"Too many failed attempts. Locked for {remaining_time.seconds} seconds.")
        QTimer.singleShot(1000, self.check_lockout)
    
    def reset_lockout_state(self):
        self.pin.setEnabled(True)
        self.unlock_btn.setEnabled(True)
        self.face_btn.setEnabled(True)
        self.forgot_btn.setEnabled(True)
        self.error.setText("")
        self.failed_attempts = 0
        self.pin.setFocus()

    def check(self):
        code = self.pin.text().strip()
        if not code:
            return
        stored_hash = load_stored_passcode()
        if _hash_pin(code) == stored_hash:
            self.show_intruder_alert()
            self.accept()
        else:
            self.failed_attempts += 1
            self.error.setText("Incorrect passcode")
            self.pin.clear()
            self.pin.setStyleSheet("font-size: 36px; padding:10px; background:#220000; color:#fff; border-radius:8px;")
            QTimer.singleShot(120, lambda: self.pin.setStyleSheet("font-size: 36px; padding:10px; background:#111; color:#fff; border-radius:8px;"))
            if self.failed_attempts >= 3:
                self.handle_failed_attempts()

    def handle_failed_attempts(self):
        # Capture image from webcam
        cam = cv2.VideoCapture(0)
        if cam.isOpened():
            ret, frame = cam.read()
            if ret:
                cv2.imwrite(INTRUDER_IMAGE_PATH, frame)
            cam.release()
        
        lockout_end = datetime.now() + timedelta(seconds=self.lockout_duration_seconds)
        with open(LOCKOUT_FILE, "w") as f:
            json.dump({"lockout_end": lockout_end.isoformat()}, f)
        self.check_lockout()
    
    def _forgot_flow(self):
        email, ok = EmailInputDialog.get_email(self, default_email="thakareansh3@gmail.com")
        if not ok:
            return

        otp = generate_numeric_otp(6)
        sent, msg = send_email_otp(email, otp)
        if sent:
            QMessageBox.information(self, "OTP Sent", f"An OTP was sent to {email}. Check your email.")
            show_otp = False
        else:
            QMessageBox.warning(self, "OTP Delivery (fallback)",
                                f"Could not send OTP via SMTP.\nReason: {msg}\n\nFor development, OTP is: {otp}")
            show_otp = True

        verified = OTPVerifyDialog.verify_otp(self, otp, show_otp)
        if not verified:
            QMessageBox.warning(self, "Failed", "OTP verification failed or cancelled.")
            return

        new_pin = NewPasscodeDialog.get_new_passcode(self)
        if not new_pin:
            QMessageBox.information(self, "Cancelled", "Password reset cancelled.")
            return

        success = store_new_passcode(new_pin)
        if success:
            QMessageBox.information(self, "Success", "Passcode updated successfully.")
        else:
            QMessageBox.critical(self, "Error", "Failed to save new passcode. Try again.")

    def _try_face_unlock(self):
        try:
            fa = FaceAuthenticator(known_faces_dir=os.path.join(os.getcwd(), "known_faces"))
        except Exception as e:
            QMessageBox.warning(self, "Face Unlock", f"FaceAuth not available: {e}")
            return

        QMessageBox.information(self, "Face Unlock", "Initializing camera. Please face the camera for a few seconds.")
        QApplication.processEvents()

        try:
            result = fa.authenticate(camera_index=0, timeout=8.0, required_matches=2)
            if result:
                name, dist = result
                QMessageBox.information(self, "Face Unlock", f"Welcome, {name}!")
                if os.path.exists(INTRUDER_IMAGE_PATH):
                    os.remove(INTRUDER_IMAGE_PATH)
                self.accept()
            else:
                QMessageBox.warning(self, "Face Unlock", "Could not recognize face. Try again or use passcode.")
                self.handle_failed_attempts()
        except Exception as e:
            QMessageBox.warning(self, "Face Unlock", f"Face unlock failed: {e}")