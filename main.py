import os
import sys
import re
import threading
import time
import warnings
import json
import random
import string
import hashlib
import smtplib
import ssl
import subprocess
from datetime import datetime
from dotenv import load_dotenv
import speech_recognition as sr
from PySide6.QtGui import QTextCursor
import config
from execution.executor_bridge import ExecutorBridge
from vision.face_auth import FaceAuthenticator
from execution.action_router import ActionRouter
from execution.system_executor import SystemExecutor
from vision.screenshot_handler import ScreenshotHandler
from vision.screen_analyzer import ScreenAnalyzer
from vision.omniparser_executor import OmniParserExecutor
from speech.wake_word_detector import WakeWordDetector
from mail import start_mail_composition
from security import PasscodeDialog, load_stored_passcode
from floating_jarvis import FloatingJarvis

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from model_constants import MODEL1_TRAINING_DATA, STEP_TEMPLATES, MODEL2_STEP_RULES
# === Qt (PySide6) ===

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QSize, QEvent
from PySide6.QtGui import QIcon, QMovie, QAction
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QLineEdit, QPlainTextEdit,
    QVBoxLayout, QHBoxLayout, QFrame, QStackedWidget, QSizePolicy,
    QDialog, QMessageBox
)

# Hide that pkg_resources deprecation notice from dependencies
warnings.filterwarnings("ignore", message="pkg_resources is deprecated as an API", category=UserWarning)

# Load environment variables from .env file
load_dotenv()


# ----------------- Utility: asset path helper -----------------
def asset_path(name: str) -> str:
    base, ext = os.path.splitext(name)
    variants = {
        name,
        name.replace("/", os.sep).replace("\\", os.sep),
        base + ext.lower(),
        (base.capitalize() + ext.lower()),
        name.lower(),
        name.upper(),
    }
    folders = [
        os.getcwd(),
        os.path.join(os.getcwd(), "graphics"),
        os.path.join(os.getcwd(), "Frontend", "Graphics"),
    ]
    for folder in folders:
        for v in variants:
            p = os.path.join(folder, v)
            if os.path.exists(p):
                return p
    return name  # let QMovie try

# ----------------- Signals container -----------------
class Bus(QObject):
    log = Signal(str)
    status = Signal(str)
    steps_ready = Signal(list)
    exec_done = Signal(dict)

# ----------------- Main App (UNCHANGED) -----------------
class EvaGui(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EVA - Integrated Logic Assistant")
        self.resize(1100, 680)
        self.setStyleSheet("background-color: #000000; color: #e6e6e6;")

        self.bus = Bus()
        self.bus.log.connect(self.append_log)
        self.bus.status.connect(self.set_status)
        self.bus.exec_done.connect(self.display_execution_result)

        self._is_muted = False
        self._is_awake = False
        self._movie = None
        
        # Backend fields
        self.vision_enabled = False
        self.current_steps = []
        self.current_model1_result = None
        self.current_extracted_keywords = None
        self.action_router = None   

        self._build_ui(
         )


        self.floating_jarvis = FloatingJarvis(
            gif_path=r"D:\EVA_CODE_CRUSADERS-main\graphics\JARVIS_cLEAN.gif"
        )

        self.floating_jarvis.mute_toggled.connect(self._set_mute)
        self.floating_jarvis.restore_requested.connect(self._restore_from_jarvis)


        self._init_backend_async()
        self._start_wake_word_thread()  
    # ---------- UI ----------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        # Top bar with Home/Chats
        top = QHBoxLayout()
        top.setSpacing(8)

        self.btn_home = QPushButton("  Home")
        self.btn_home.setIcon(QIcon(asset_path(r"graphics\home.png")))
        self.btn_home.clicked.connect(lambda: self._switch_tab(0))
        self._style_tab_button(self.btn_home, active=True)

        self.btn_chats = QPushButton("  Chats")
        self.btn_chats.setIcon(QIcon(asset_path(r"graphics\Chats.png")))
        self.btn_chats.clicked.connect(lambda: self._switch_tab(1))
        self._style_tab_button(self.btn_chats, active=False)

        spacer = QFrame()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        top.addWidget(self.btn_home)
        top.addWidget(self.btn_chats)
        top.addWidget(spacer)
        root.addLayout(top)

        # Stacked pages
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # --- Home page ---
        page_home = QWidget()
        ph_layout = QVBoxLayout(page_home)
        ph_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        ph_layout.setSpacing(16)

        self.gif_label = QLabel()
        self.gif_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gif_label.setStyleSheet("background: transparent;")
        ph_layout.addWidget(self.gif_label, 0, Qt.AlignmentFlag.AlignHCenter)

        self.status_label = QLabel("Available...")
        self.status_label.setStyleSheet("color: #ffffff; font-size: 14px;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ph_layout.addWidget(self.status_label, 0, Qt.AlignmentFlag.AlignHCenter)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)
        mic_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_mic = QPushButton()
        self.btn_mic.setIcon(QIcon(asset_path(r"graphics\mic_on.png")))
        self.btn_mic.setIconSize(QSize(48, 48))
        self.btn_mic.setFixedSize(56, 56)
        self.btn_mic.setStyleSheet("border: none;")
        self.btn_mic.clicked.connect(self._toggle_mic)
        mic_row.addWidget(self.btn_mic)

        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Type a command and press Enter…")
        self.entry.setStyleSheet("background:#111; color:#fff; padding:10px; border:1px solid #222;")
        self.entry.returnPressed.connect(self._on_submit)
        mic_row.addWidget(self.entry)
        
        self.btn_submit = QPushButton("Submit")
        self.btn_submit.setStyleSheet("background:#1e90ff; border:none; padding:8px 14px; color:#fff;")
        self.btn_submit.clicked.connect(self._on_submit)
        mic_row.addWidget(self.btn_submit)

        ph_layout.addLayout(mic_row)

        # start GIF via QMovie
        self._start_movie(asset_path(r"graphics\jarvis.gif"))

        # --- Chats page ---
        page_chats = QWidget()
        pc_layout = QVBoxLayout(page_chats)
        pc_layout.setContentsMargins(0, 0, 0, 0)
        pc_layout.setSpacing(8)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet("background:#0b0b0b; color:#e6e6e6; border:1px solid #222;")
        pc_layout.addWidget(self.log_view, 1)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.entry2 = QLineEdit()
        self.entry2.setPlaceholderText("Type a command and press Enter…")
        self.entry2.setStyleSheet("background:#111; color:#fff; padding:10px; border:1px solid #222;")
        self.entry2.returnPressed.connect(self._on_submit_from_chats)
        input_row.addWidget(self.entry2, 1)

        self.btn_submit2 = QPushButton("Submit")
        self.btn_submit2.setStyleSheet("background:#1e90ff; border:none; padding:8px 14px; color:#fff;")
        self.btn_submit2.clicked.connect(self._on_submit_from_chats)
        input_row.addWidget(self.btn_submit2)
        pc_layout.addLayout(input_row)

        self.stack.addWidget(page_home)   # index 0
        self.stack.addWidget(page_chats)  # index 1

    def _style_tab_button(self, btn: QPushButton, active: bool):
        if active:
            btn.setStyleSheet("""
                QPushButton {
                    background:#ffffff; color:#000; border:none; padding:8px 12px; border-radius:8px; font-weight:600;
                }
            """)
        else:
            btn.setStyleSheet("""
                QPushButton {
                    background:#222; color:#e6e6e6; border:none; padding:8px 12px; border-radius:8px;
                }
                QPushButton:hover { background:#333; }
            """)

    def _switch_tab(self, idx: int):
        self.stack.setCurrentIndex(idx)
        self._style_tab_button(self.btn_home, active=(idx == 0))
        self._style_tab_button(self.btn_chats, active=(idx == 1))

    def _start_movie(self, path: str):
        self._movie = QMovie(path)
        # Fastest Qt can do is the GIF's own frame delay
        self._movie.setCacheMode(QMovie.CacheAll)
        self.gif_label.setMovie(self._movie)
        self._movie.start()

    # ---------- UI events ----------
    def _toggle_mic(self):
        self._is_muted = not self._is_muted
        self.btn_mic.setIcon(QIcon(asset_path(r"graphics\mic_off.png" if self._is_muted else r"graphics\mic_on.png")))
        self.bus.status.emit("Muted." if self._is_muted else "Listening for command...")

    def _on_submit(self):
        text = self.entry.text().strip()
        if text:
            self.entry.clear()
            self.bus.status.emit(f"Recognized: {text}")
            threading.Thread(target=self._run_eva_pipeline, args=(text,), daemon=True).start()
            # jump to Chats so user sees logs
            self._switch_tab(1)

    def _on_submit_from_chats(self):
        text = self.entry2.text().strip()
        if text:
            self.entry2.clear()
            self.bus.status.emit(f"Recognized: {text}")
            threading.Thread(target=self._run_eva_pipeline, args=(text,), daemon=True).start()

    def _set_mute(self, muted):
        self._is_muted = muted
        self.btn_mic.setIcon(
            QIcon(asset_path(
                r"graphics\mic_off.png" if muted else r"graphics\mic_on.png"
            ))
        )
        self.bus.status.emit("Muted." if muted else "Listening...")

    def _restore_from_jarvis(self):
        self.floating_jarvis.hide()
        self.showNormal()
        self.activateWindow()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                QTimer.singleShot(150, self._show_floating_jarvis)
        super().changeEvent(event)

    def _show_floating_jarvis(self):
        self.floating_jarvis.show()

    def showEvent(self, event):
        self.floating_jarvis.hide()
        super().showEvent(event)

    # ---------- Logging / status ----------
    def append_log(self, text: str):
        self.log_view.moveCursor(QTextCursor.End)
        self.log_view.insertPlainText(text)
        self.log_view.moveCursor(QTextCursor.End)
        self.log_view.ensureCursorVisible()
    def set_status(self, text: str):
        self.status_label.setText(text)

    # ---------- Backend init ----------
    def _init_backend_async(self):
        def work():
            try:
                self.bus.log.emit("Initializing backend components...\n")
                self.executor_bridge = ExecutorBridge()
                self.system_executor = SystemExecutor(self.executor_bridge)
                self.screenshot_handler = ScreenshotHandler()
                self.bus.log.emit("✓ Execution engine loaded.\n")

                self.screen_analyzer = ScreenAnalyzer(config.GEMINI_API_KEY)
                self.omniparser = OmniParserExecutor()
                self.action_router = ActionRouter(
                    self.system_executor, self.screenshot_handler, self.screen_analyzer, self.omniparser
                )
                self.vision_enabled = True
                self.bus.log.emit("✓ Vision system loaded successfully.\n")

                self.wake_word_detector = WakeWordDetector()
                self.bus.log.emit("✓ Wake word detector loaded successfully.\n")

                # Face authentication (non-blocking load)
                try:
                    self.face_auth = FaceAuthenticator(
                        known_faces_dir=os.path.join(os.getcwd(), "known_faces"),
                    )
                    self.bus.log.emit("✓ FaceAuthenticator loaded.\n")
                except Exception as e:
                    self.face_auth = None
                    self.bus.log.emit(f"⚠️ FaceAuthenticator not available: {e}\n")


                # Train classifier (Old)
                # self.vectorizer = TfidfVectorizer()
                # self.classifier = LogisticRegression()
                # X, y = zip(*MODEL1_TRAINING_DATA)
                # X_vectorized = self.vectorizer.fit_transform(X)
                # self.classifier.fit(X_vectorized, y)
                # self.bus.log.emit("✓ Command classifier trained.\n")

                # New Command Processor
                from models.command_processor import CommandProcessor
                self.command_processor = CommandProcessor(config.GEMINI_API_KEY)
                self.bus.log.emit("✓ Command processor loaded.\n")

                self.bus.log.emit("Ready to receive commands.\n")
            except Exception as e:
                msg = (
                    "❌ CRITICAL ERROR: Could not initialize backend.\n"
                    f"{e}\nVision features will be disabled.\n"
                    "Check your .env for GEMINI_API_KEY and ensure all model weights are downloaded.\n"
                )
                self.bus.log.emit(msg)
        threading.Thread(target=work, daemon=True).start()

    def _start_wake_word_thread(self):
        def work():
            # ensure backend wake_word_detector exists
            while not hasattr(self, "wake_word_detector"):
                time.sleep(0.2)
            self.wake_word_detector.start()
            while True:
                if not self._is_awake:
                    self.bus.status.emit("Listening for 'Jarvis'...")
                    if self.wake_word_detector.listen():
                        self._is_awake = True
                        self.bus.status.emit("Wake word detected! Listening for command...")
                else:
                    if self._is_muted:
                        self.bus.status.emit("Muted. Say 'unmute' to resume.")
                        recognizer = sr.Recognizer()
                        with sr.Microphone() as source:
                            try:
                                audio = recognizer.listen(source, timeout=5, phrase_time_limit=2)
                                command = recognizer.recognize_google(audio).lower()
                                if "unmute" in command:
                                    self._is_muted = False
                                    self.bus.status.emit("Unmuted. Listening for command...")
                                    # update mic icon
                                    self.btn_mic.setIcon(QIcon(asset_path(r"graphics\mic_on.png")))
                            except (sr.UnknownValueError, sr.RequestError):
                                pass
                        time.sleep(1)
                        continue

                    self.bus.status.emit("Listening for command...")
                    recognizer = sr.Recognizer()
                    with sr.Microphone() as source:
                        try:
                            audio = recognizer.listen(source, timeout=5, phrase_time_limit=10)
                            prompt = recognizer.recognize_google(audio)
                            self.bus.status.emit(f"Recognized: {prompt}")

                            if "go to sleep" in prompt.lower():
                                self._is_awake = False
                                self.bus.status.emit("Going to sleep. Listening for 'Jarvis'...")
                                continue

                            if "mute" in prompt.lower():
                                self._is_muted = True
                                self.bus.status.emit("Muted.")
                                self.btn_mic.setIcon(QIcon(asset_path(r"graphics\mic_off.png")))
                                continue

                            threading.Thread(target=self._run_eva_pipeline, args=(prompt,), daemon=True).start()
                            # switch to chats to show logs
                            self._switch_tab(1)
                        except sr.UnknownValueError:
                            self.bus.status.emit("Could not understand audio. Listening for command...")
                        except sr.RequestError as e:
                            self.bus.status.emit(f"Could not request results; {e}. Listening for command...")
                        except Exception as e:
                            self.bus.status.emit(f"An error occurred: {e}. Listening for command...")
        threading.Thread(target=work, daemon=True).start()

    # ---------- EVA pipeline (same logic, threaded) ----------
    def _run_eva_pipeline(self, prompt: str):
        self._clear_log()
        self.bus.log.emit(f"Processing command: \"{prompt}\"\n\n")

        try:
            self.current_model1_result = self.command_processor.process(prompt)
            if not self.current_model1_result:
                self.bus.log.emit("⚠️ Error analyzing command!")
                return
        except Exception as e:
            self.bus.log.emit(f"❌ CRITICAL: Command processing failed: {e}\n")
            return

        command_type = self.current_model1_result.get('category')
        entities = self.current_model1_result.get('entities', {})

        self.bus.log.emit("STEP 1: Command Classification\n" + "-"*40 + "\n")
        self.bus.log.emit(f"Input: \"{prompt}\"\n")
        self.bus.log.emit(f"Type: {command_type}\n\n")

        self.bus.log.emit("STEP 2: Extracted Entities\n" + "-"*40 + "\n")
        for key, value in entities.items():
            if value:
                self.bus.log.emit(f" • {key.replace('_', ' ').title()}: {value}\n")
        self.bus.log.emit("\n")

        self.current_extracted_keywords = entities # For compatibility with other methods
        
        if command_type == "SENDMAIL":
            # ... (rest of the SENDMAIL logic remains the same)
            return

        if command_type == "SEND_MESSAGE":
            self._handle_interactive_messaging(prompt)
        else:
            self.current_steps = self._generate_steps_model2(
                command_type,
                entities,
                prompt
            )

            self._display_step_results()
            self._execute_steps(prompt)


    def _handle_interactive_messaging(self, prompt: str):
        if self.current_extracted_keywords.get('message_content'):
            self.bus.log.emit("STEP 3: Generated Steps\n" + "-"*40 + "\n")
            steps = self._generate_steps_model2("SEND_MESSAGE", self.current_extracted_keywords)
            steps.extend(self._generate_steps_model2("SEND_MESSAGE_PHASE_2", self.current_extracted_keywords))
            self._display_steps(steps)
            self.current_steps = steps
            self._execute_steps(prompt)
        else:
            self.bus.log.emit("STEP 3: Generated Steps (Phase 1: Open Chat)\n" + "-"*40 + "\n")
            steps_phase1 = self._generate_steps_model2("SEND_MESSAGE", self.current_extracted_keywords)
            self._display_steps(steps_phase1)

                    self.current_steps = steps_phase1
                    self._execute_steps(prompt)
            self.bus.status.emit("What message do you want to send?")
            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                try:
                    audio = recognizer.listen(source, timeout=7, phrase_time_limit=15)
                    message = recognizer.recognize_google(audio)
                    self.bus.status.emit(f"Message: {message}")
                    self.current_extracted_keywords['message_content'] = message

                    self.bus.log.emit("\nSTEP 4: Generated Steps (Phase 2: Send Message)\n" + "-"*40 + "\n")
                    steps_phase2 = self._generate_steps_model2("SEND_MESSAGE_PHASE_2", self.current_extracted_keywords)
                    self._display_steps(steps_phase2, start_index=len(self.current_steps) + 1)

                                    self.current_steps = steps_phase2
                                    recipient = self.current_extracted_keywords.get('recipient', '')
                                    new_prompt = f"send {message} to {recipient}"
                                    self._execute_steps(new_prompt)
                except sr.UnknownValueError:
                    self.bus.status.emit("Could not understand message. Cancelling.")
                except sr.RequestError as e:
                    self.bus.status.emit(f"Could not request results; {e}. Cancelling.")

    def _execute_steps(self, prompt: str):
        if not self.current_steps or not self.action_router:
            return
        self.bus.log.emit("\nEXECUTING STEPS...\n" + "-"*40 + "\n")
        def work():
            result = self.action_router.execute(
                self.current_model1_result.get('category'),
                self.current_steps,
                self.current_extracted_keywords,
                prompt,
                self.current_model1_result
            )
            self.bus.exec_done.emit(result)
        threading.Thread(target=work, daemon=True).start()

    def display_execution_result(self, result: dict):
        if result.get('success'):
            self.bus.log.emit("✅ Command executed successfully!\n")
        else:
            self.bus.log.emit(f"❌ ERROR: {result.get('error', 'Unknown error')}\n")

    # ---------- Log helpers ----------
    def _clear_log(self):
        self.log_view.setPlainText("")

    def _display_classification_results(self):
        self.bus.log.emit("STEP 1: Command Classification\n" + "-"*40 + "\n")
        self.bus.log.emit(f"Input: \"{self.current_model1_result['input']}\"\n")
        self.bus.log.emit(f"Type: {self.current_model1_result['command_type']}\n\n")

    def _display_keyword_results(self):
        self.bus.log.emit("STEP 2: Keyword Extraction\n" + "-"*40 + "\n")
        for key, value in self.current_extracted_keywords.items():
            if value:
                self.bus.log.emit(f" • {key.replace('_', ' ').title()}: {value}\n")
        self.bus.log.emit("\n")

    def _display_step_results(self):
        self.bus.log.emit("STEP 3: Generated Steps\n" + "-"*40 + "\n")
        self._display_steps(self.current_steps)

    def _display_steps(self, steps, start_index=1):
        step_count = start_index - 1
        for step in steps:
            if step.get('action_type') == "CONDITIONAL":
                continue
            step_count += 1
            self.bus.log.emit(f"{step_count}. {step['description']}\n")
            self.bus.log.emit(f"   Action: {step['action_type']}\n")
            if step['parameters']:
                for k, v in step['parameters'].items():
                    if v:
                        self.bus.log.emit(f"   {k}: {v}\n")
            self.bus.log.emit("\n")

    # ---------- Model & NLP ----------
    def _analyze_query_with_model(self, query):
        try:
            query_vectorized = self.vectorizer.transform([query.lower()])
            prediction = self.classifier.predict(query_vectorized)
            confidence = self.classifier.predict_proba(query_vectorized).max()
            return {
                "input": query,
                "command_type": prediction[0],
                "confidence": confidence,
                "training_pattern": "Local Model Analysis",
            }
        except Exception as e:
            print(f"Error analyzing query with model: {e}")
            return None
    def _extract_keywords_by_command_type(self, raw_command, command_type):
        import re
        raw_command_lower = raw_command.lower().strip()
        words = raw_command_lower.split()
        extracted = {
            'app_name': None, 'search_query': None, 'text_content': None, 'action_target': None, 'keyboard_shortcut': None,
            'system_action': None, 'window_action': None, 'profile_name': None, 'website': None, 'media_query': None,
            'recipient': None, 'message_content': None, 'action_content': None, 'is_file_operation': False, 'file_path': None,
            'target_type': None, 'is_known_folder': False, 'needs_search': False, 'search_target': None, 'has_message_content': False,
        }
        if command_type == "OPEN_APP":
            trigger = ['open', 'launch', 'start', 'run']
            extracted['app_name'] = self._extract_app_name(words, trigger)
        elif command_type == "CLOSE_APP":
            trigger = ['close', 'exit', 'quit']
            extracted['app_name'] = self._extract_app_name(words, trigger) or 'current'
        elif command_type == "OPEN_FOLDER":
            is_file_op, target_name, target_type, is_known = self._extract_file_or_folder_path(words, raw_command_lower)
            if is_known:
                extracted['file_path'] = target_name
            else:
                extracted['search_target'] = target_name
        elif command_type == "SEARCH_FILE":
            is_file_op, target_name, target_type, is_known = self._extract_file_or_folder_path(words, raw_command_lower)
            extracted['search_target'] = target_name
        elif command_type == "WEB_SEARCH":
            extracted['profile_name'] = self._extract_profile_name(raw_command_lower)
            website, query = self._extract_website_and_action(raw_command_lower)
            extracted['website'] = website
            extracted['search_query'] = query
        elif command_type == "TYPE_TEXT":
            extracted['text_content'] = self._extract_text_after_keywords(raw_command.split(), ['type', 'write', 'enter'], {'text', 'message'})
        elif command_type in ["MOUSE_CLICK", "MOUSE_RIGHTCLICK", "MOUSE_DOUBLECLICK"]:
            skip = {'click', 'on', 'here', 'it', 'this', 'right', 'double'}
            extracted['action_target'] = ' '.join([w for w in raw_command.split() if w.lower() not in skip]) or 'current'
        elif command_type == "WINDOW_ACTION":
            extracted['window_action'] = 'maximize' if any(w in raw_command.lower().split() for w in ['maximize', 'fullscreen']) else 'minimize'
        elif command_type == "KEYBOARD":
            shortcuts = {'copy': 'ctrl+c', 'paste': 'ctrl+v', 'save': 'ctrl+s', 'undo': 'ctrl+z'}
            for word, shortcut in shortcuts.items():
                if word in raw_command_lower:
                    extracted['keyboard_shortcut'] = shortcut
                    break
        elif command_type == "SYSTEM":
            # Extract control_type and percentage
            extracted['control_type'] = None
            extracted['percentage'] = None
            extracted['system_action'] = raw_command.lower()
            
            # WiFi
            if 'wifi' in words or 'wi-fi' in words or 'wi fi' in words:
                extracted['control_type'] = 'WIFI'
                extracted['system_action'] = 'WIFI'
            
            # Bluetooth
            elif 'bluetooth' in words:
                extracted['control_type'] = 'BLUETOOTH'
                extracted['system_action'] = 'BLUETOOTH'
            
            # Flight Mode
            elif 'flight' in words or 'airplane' in words:
                extracted['control_type'] = 'FLIGHTMODE'
                extracted['system_action'] = 'FLIGHTMODE'
            
            # Night Light
            elif 'night' in words and 'light' in words:
                extracted['control_type'] = 'NIGHTLIGHT'
                extracted['system_action'] = 'NIGHTLIGHT'
            
            # Energy Saver
            elif 'energy' in words or 'saver' in words or 'battery' in words:
                extracted['control_type'] = 'ENERGYSAVER'
                extracted['system_action'] = 'ENERGYSAVER'
            
            # Mobile Hotspot
            elif 'hotspot' in words or 'mobile' in words:
                extracted['control_type'] = 'MOBILEHOTSPOT'
                extracted['system_action'] = 'MOBILEHOTSPOT'
            
            # Volume
            elif 'volume' in words:
                extracted['control_type'] = 'VOLUME'
                extracted['system_action'] = 'VOLUME'
                # Extract percentage
                import re
                match = re.search(r'\d+', raw_command)
                if match:
                    extracted['percentage'] = int(match.group())
            
            # Brightness
            elif 'brightness' in words:
                extracted['control_type'] = 'BRIGHTNESS'
                extracted['system_action'] = 'BRIGHTNESS'
                # Extract percentage
                import re
                match = re.search(r'\d+', raw_command)
                if match:
                    extracted['percentage'] = int(match.group())

        elif command_type == "APP_WITH_ACTION":
            if 'and' in raw_command_lower:
                and_idx = raw_command_lower.split().index('and')
                extracted['app_name'] = self._extract_app_name(raw_command.split()[:and_idx], ['open', 'launch', 'start'])
                extracted['action_content'] = ' '.join([w for w in raw_command.split()[and_idx+1:] if w.lower() not in ['search', 'type', 'play']])
        elif command_type == "MEDIA_CONTROL":
            apps = ['spotify', 'netflix', 'youtube', 'vlc']
            app_name = next((app for app in apps if app in raw_command_lower), 'spotify')
            extracted['app_name'] = app_name
            play_idx = -1
            if 'play' in raw_command_lower:
                play_idx = raw_command_lower.split().index('play')
            elif 'stream' in raw_command_lower:
                play_idx = raw_command_lower.split().index('stream')
            if play_idx != -1:
                extracted['media_query'] = ' '.join(raw_command.split()[play_idx+1:])
        elif command_type == "SEND_MESSAGE":
            apps_map = {
                'whatsapp': 'whatsapp', 'email': 'outlook', 'social': 'facebook', 'twitter': 'twitter',
                'instagram': 'instagram', 'telegram': 'telegram',
            }
            extracted['app_name'] = next((v for k, v in apps_map.items() if k in raw_command_lower), 'whatsapp')

            match = re.search(r'send\s+(.*?)\s+to\s+(.*)', raw_command, re.IGNORECASE)
            if match:
                extracted['message_content'] = match.group(1)
                extracted['recipient'] = match.group(2)
                return extracted

            match = re.search(r'to\s+(.*?)\s+(?:message|saying|that)\s+(.*)', raw_command, re.IGNORECASE)
            if match:
                extracted['recipient'] = match.group(1)
                extracted['message_content'] = match.group(2)
                return extracted

            match = re.search(r'to\s+(\w+)\s+(.*)', raw_command, re.IGNORECASE)
            if match:
                extracted['recipient'] = match.group(1)
                extracted['message_content'] = match.group(2)
                return extracted

            if 'to' in raw_command_lower:
                to_idx = raw_command_lower.split().index('to')
                extracted['recipient'] = ' '.join(raw_command.split()[to_idx + 1:])
        elif command_type == "CALCULATOR":
            import re
            # Extract numbers and operation
            numbers = re.findall(r'\d+', raw_command)
            extracted['number1'] = numbers[0] if len(numbers) > 0 else ''
            extracted['number2'] = numbers[1] if len(numbers) > 1 else ''
    
            # Extract operation type
            if any(word in raw_command_lower for word in ['plus', 'add', '+']):
                extracted['operation'] = 'plus'
            elif any(word in raw_command_lower for word in ['minus', 'subtract', '-']):
                extracted['operation'] = 'minus'
            elif any(word in raw_command_lower for word in ['multiply', 'times', '*', 'by']):
                extracted['operation'] = 'multiply'
            elif any(word in raw_command_lower for word in ['divide', '/']):
                extracted['operation'] = 'divide'
            elif 'square root' in raw_command_lower or 'sqrt' in raw_command_lower:
                extracted['operation'] = 'square root'
            elif 'clear' in raw_command_lower:
                extracted['operation'] = 'clear'
            elif 'scientific' in raw_command_lower:
                extracted['operation'] = 'scientific'
            elif 'standard' in raw_command_lower:
                extracted['operation'] = 'standard'
        elif command_type == "CAMERA":
            extracted['action_content'] = 'take_photo'
            if "open" in raw_command_lower:
                extracted['action_content'] = 'open_camera'
        elif command_type == "CLOCK_ALARM":
            import re
            # Extract time from command
            # Patterns: "7 am", "8:30", "9 30 pm", etc.
    
            # Try matching HH:MM format
            match = re.search(r'(\d{1,2}):(\d{2})', raw_command)
            if match:
                extracted['hour'] = match.group(1)
                extracted['minute'] = match.group(2)
            else:
                # Try matching separate hour and minute
                numbers = re.findall(r'\d{1,2}', raw_command)
                if len(numbers) >= 1:
                    extracted['hour'] = numbers[0]
                    extracted['minute'] = numbers[1] if len(numbers) > 1 else '00'
    
            # Check for AM/PM
            if 'pm' in raw_command_lower and extracted.get('hour'):
                hour = int(extracted['hour'])
                if hour < 12:
                    extracted['hour'] = str(hour + 12)
            elif 'am' in raw_command_lower and extracted.get('hour'):
                hour = int(extracted['hour'])
                if hour == 12:
                    extracted['hour'] = '0'

        return extracted

    def _generate_steps_model2(self, command_type, extracted_keywords, raw_command=None):
    # Special handling for SYSTEM commands (nested dict)
        if command_type == "SYSTEM":
            control_type = extracted_keywords.get('control_type', '').upper()
            system_action = extracted_keywords.get('system_action', '').upper()
            percentage = extracted_keywords.get('percentage')
        
            rule = MODEL2_STEP_RULES.get(command_type, {})
        
            if not isinstance(rule, dict):
                return [{"action_type": "SYSTEM_ACTION", "parameters": {"action": system_action}, "description": f"Execute {system_action}"}]
        
            # Try to find specific steps
            steps = None
            if control_type in rule:
                steps = rule[control_type]
            elif system_action in rule:
                steps = rule[system_action]
            elif 'DEFAULT' in rule:
                steps = rule['DEFAULT']
        
            if not steps:
                return [{"action_type": "SYSTEM_ACTION", "parameters": {"action": system_action}, "description": f"Execute {system_action}"}]
        
            # Replace <percentage> placeholder
            generated_steps = []
            for step in steps:
                step_copy = {
                "action_type": step.get("action_type", ""),
                "parameters": dict(step.get("parameters", {})),
                "description": step.get("description", "")
                }
            
                # Replace percentage placeholder
                if percentage:
                    for key, value in step_copy['parameters'].items():
                        if isinstance(value, str) and '<percentage>' in value:
                            step_copy['parameters'][key] = percentage
                
                    if '<percentage>' in step_copy['description']:
                        step_copy['description'] = step_copy['description'].replace('<percentage>', str(percentage))
            
                generated_steps.append(step_copy)
        
            return generated_steps
        elif command_type == "CLOCK_ALARM":
            steps = []
    
            hour = extracted_keywords.get('hour', '7')
            minute = extracted_keywords.get('minute', '00')
    
            # Get the template and replace placeholders
            for step in STEP_TEMPLATES["set_alarm"]:
                step_copy = {
            "action_type": step["action_type"],
            "parameters": dict(step["parameters"]),
            "description": step["description"]
                }
        
                # Replace hour and minute placeholders
                if "text" in step_copy["parameters"]:
                    step_copy["parameters"]["text"] = step_copy["parameters"]["text"].replace("{hour}", hour)
                    step_copy["parameters"]["text"] = step_copy["parameters"]["text"].replace("{minute}", minute)
        
                step_copy["description"] = step_copy["description"].replace("{hour}", hour)
                step_copy["description"] = step_copy["description"].replace("{minute}", minute)
        
                steps.append(step_copy)
    
            return steps



        elif command_type == "SPOTIFY_CONTROL":
            steps = []
            raw_lower = raw_command.lower() if raw_command else ""

            # Open Spotify first (reuse open_app_windows template by modifying text param)
            steps.extend([
                {"action_type": "PRESS_KEY", "parameters": {"key": "win"}, "description": "Open Start Menu"},
                {"action_type": "WAIT", "parameters": {"duration": 1.5}, "description": "Wait for Start menu"},
                {"action_type": "TYPE_TEXT", "parameters": {"text": "spotify"}, "description": "Type spotify"},
                {"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Launch Spotify"},
                {"action_type": "WAIT", "parameters": {"duration": 5}, "description": "Wait for Spotify to open"},
            ])

            if "play pause" in raw_lower or raw_lower.strip().endswith("pause") or raw_lower.strip().endswith("play"):
                steps.extend(STEP_TEMPLATES["spotify_playpause"])
            elif "next" in raw_lower:
                steps.extend(STEP_TEMPLATES["spotify_next"])
            elif "previous" in raw_lower or "go back" in raw_lower:
                steps.extend(STEP_TEMPLATES["spotify_previous"])

            return steps


        elif command_type == "CAMERA":
            steps = []

            if raw_command is not None:
                raw_lower = raw_command.lower()
            else:
                raw_lower = ""

            # Always open camera first
            steps.extend(STEP_TEMPLATES["open_camera"])
            steps.append({"action_type": "WAIT", "parameters": {"duration": 5}, "description": "Wait to open camera"})

            # Check if trigger words to take photo
            if any(word in raw_lower for word in ["photo", "take", "capture", "selfie"]):
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "space"}, "description": "Take photo"})

        elif command_type == "WEB_SEARCH":
            steps_template = MODEL2_STEP_RULES[command_type]
            generated_steps = self._replace_placeholders(steps_template, extracted_keywords)
            return generated_steps

        elif command_type == "CALCULATOR":
            steps = []
        
            # Extract operation details from command
            operation = extracted_keywords.get('operation', '').lower()
            num1 = extracted_keywords.get('number1', '')
            num2 = extracted_keywords.get('number2', '')
        
            # Open calculator first
            steps.extend(STEP_TEMPLATES["open_calculator"])
        
            # Handle different calculator operations
            if 'plus' in operation or 'add' in operation:
                for digit in str(num1):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "shift+="}, "description": "Press plus"})
                for digit in str(num2):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Calculate result"})
        
            elif 'minus' in operation or 'subtract' in operation:
                for digit in str(num1):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "-"}, "description": "Press minus"})
                for digit in str(num2):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Calculate result"})
        
            elif 'multiply' in operation or 'times' in operation:
                for digit in str(num1):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "shift+8"}, "description": "Press multiply"})
                for digit in str(num2):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Calculate result"})
        
            elif 'divide' in operation:
                for digit in str(num1):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "/"}, "description": "Press divide"})
                for digit in str(num2):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Calculate result"})
        
            elif 'square' in operation and 'root' in operation:
                for digit in str(num1):
                    steps.append({"action_type": "PRESS_KEY", "parameters": {"key": digit}, "description": f"Press {digit}"})
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "shift+2"}, "description": "Press square root"})
        
            elif 'clear' in operation:
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "escape"}, "description": "Clear calculator"})
        
            elif 'scientific' in operation:
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "alt+2"}, "description": "Switch to scientific mode"})
        
            elif 'standard' in operation:
                steps.append({"action_type": "PRESS_KEY", "parameters": {"key": "alt+1"}, "description": "Switch to standard mode"})
        
            return steps
    
        # For all other command types, use existing logic
        if command_type not in MODEL2_STEP_RULES:
            return [{"action_type": "EXECUTE", "parameters": {}, "description": f"Execute: {command_type}"}]
    
        steps_template = MODEL2_STEP_RULES[command_type]
        generated_steps = []
    
        for step in steps_template:
            if step.get("action_type") == "CONDITIONAL":
                condition = step["parameters"].get("condition")
                if condition == "search_query_exists":
                    search_query = extracted_keywords.get('search_query')
                    if not search_query:
                        break
                    else:
                        continue
                if condition == "has_search_query":
                    if not extracted_keywords.get('action_content'):
                        break
                    else:
                        continue
                if condition == "has_message_content":
                    if not extracted_keywords.get('message_content'):
                        break
                    else:
                        continue
                continue
        
            step_copy = {
            "action_type": step["action_type"], 
            "parameters": dict(step["parameters"]), 
            "description": step["description"]
            }
        
            replacements = {
            "{app_name}": extracted_keywords.get('app_name', 'app'), 
            "{website}": extracted_keywords.get('website', ''),
            "{profile_name}": extracted_keywords.get('profile_name', 'Default'), 
            "{search_query}": extracted_keywords.get('search_query', ''),
            "{text_content}": extracted_keywords.get('text_content', ''), 
            "{action_target}": extracted_keywords.get('action_target', 'target'),
            "{keyboard_shortcut}": extracted_keywords.get('keyboard_shortcut', ''), 
            "{system_action}": extracted_keywords.get('system_action', ''),
            "{window_action}": extracted_keywords.get('window_action', ''), 
            "{media_query}": extracted_keywords.get('media_query', ''),
            "{recipient}": extracted_keywords.get('recipient', ''), 
            "{message_content}": extracted_keywords.get('message_content', ''),
            "{action_content}": extracted_keywords.get('action_content', ''), 
            "{file_path}": extracted_keywords.get('file_path', ''),
            }
        
            for key, value in step_copy["parameters"].items():
                if isinstance(value, str):
                    for placeholder, replacement in replacements.items():
                        value = value.replace(placeholder, str(replacement or ''))
                    step_copy["parameters"][key] = value
        
            for placeholder, replacement in replacements.items():
                step_copy["description"] = step_copy["description"].replace(placeholder, str(replacement or ''))
        
            generated_steps.append(step_copy)
    
        return generated_steps


    def _replace_placeholders(self, steps_template, entities):
        """Recursively replace placeholders in a nested structure."""
        if isinstance(steps_template, dict):
            return {k: self._replace_placeholders(v, entities) for k, v in steps_template.items()}
        elif isinstance(steps_template, list):
            return [self._replace_placeholders(i, entities) for i in steps_template]
        elif isinstance(steps_template, str):
            for key, value in entities.items():
                placeholder = "{" + key + "}"
                if placeholder in steps_template:
                    steps_template = steps_template.replace(placeholder, str(value))
            return steps_template
        else:
            return steps_template

    # ---------- small helpers ----------
    def _extract_profile_name(self, text):
        patterns = [
            r'with chrome profile ([\w\s]+?)(?:\s+(?:search|open|go|and))', r'chrome profile ([\w\s]+?)(?:\s+(?:search|open|go|and))',
            r'with profile ([\w\s]+?)(?:\s+(?:search|open|go|and))', r'use profile ([\w\s]+?)(?:\s+(?:search|open|go|and))',
            r'profile ([\w\s]+?)(?:\s+(?:search|open|go|and))',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return "Default"

    def _extract_website_and_action(self, text):
        websites = {
            'youtube': 'youtube.com', 'google': 'google.com', 'gmail': 'mail.google.com', 'facebook': 'facebook.com',
            'twitter': 'twitter.com', 'instagram': 'instagram.com', 'linkedin': 'linkedin.com', 'github': 'github.com',
            'reddit': 'reddit.com', 'amazon': 'amazon.com', 'netflix': 'netflix.com', 'spotify': 'open.spotify.com',
        }
        text_l = text.lower()
        website = None
        for keyword, url in websites.items():
            if keyword in text_l:
                website = url
                break
        
        # ✅ FIXED: More intelligent search query extraction
        query = None
        
        # Step 1: Look for explicit "search <query>" pattern
        # Match: "search <query>" or "search for <query>" (stop at website keywords)
        website_keywords = '|'.join(list(websites.keys()))
        search_pattern = rf'(?:search|query)\s+(?:for\s+)?(.+?)(?:\s+(?:on|at|in)\s+(?:{website_keywords}))?$'
        search_match = re.search(search_pattern, text_l)
        
        if search_match:
            query = search_match.group(1).strip()
            # Remove "on" / "at" / "in" if they appear at the end
            query = re.sub(r'\s+(?:on|at|in)$', '', query)
        
        # Step 2: If no search keyword found, try to extract remaining words
        if not query:
            query_text = text_l
            
            # Remove profile patterns
            profile_patterns = [
                r'with\s+chrome\s+profile\s+\w+',
                r'chrome\s+profile\s+\w+',
                r'with\s+profile\s+\w+',
                r'use\s+profile\s+\w+',
                r'profile\s+\w+',
            ]
            
            for pattern in profile_patterns:
                query_text = re.sub(pattern, '', query_text)
            
            # Remove structural and website keywords
            skip_words = {'with', 'chrome', 'for', 'open', 'go', 'to', 'on', 'in', 'and', 'profile', 'use', 'the', 'a', 'an', 'at', 'search', 'query'}
            skip_words.update(list(websites.keys()))
            
            query_words = [w for w in query_text.split() if w not in skip_words and w.strip()]
            query = ' '.join(query_words) if query_words else None
        
        return website, query

    def _extract_app_name(self, words, trigger_words):
        for trigger in trigger_words:
            if trigger in words:
                idx = words.index(trigger)
                app_words = [w for w in words[idx+1:] if w not in ['app', 'application', 'program']]
                if app_words:
                    return ' '.join(app_words)
        return None

    def _extract_text_after_keywords(self, words, keywords, skip_words):
        for keyword in keywords:
            if keyword in words:
                idx = words.index(keyword)
                text_words = [w for w in words[idx+1:] if w not in skip_words]
                if text_words:
                    return ' '.join(text_words)
        return None

    def _extract_file_or_folder_path(self, words, raw_command):
        common_folders = {
            'documents': r'%USERPROFILE%\Documents', 'downloads': r'%USERPROFILE%\Downloads', 'desktop': r'%USERPROFILE%\Desktop',
            'pictures': r'%USERPROFILE%\Pictures', 'videos': r'%USERPROFILE%\Videos', 'music': r'%USERPROFILE%\Music',
        }
        for folder_keyword, folder_path in common_folders.items():
            if folder_keyword in words:
                return True, folder_path, 'folder', True
        skip_words = {'open', 'file', 'folder', 'document', 'my', 'the', 'launch', 'show', 'browse', 'to', 'for', 'find'}
        target_words = [w for w in words if w not in skip_words]
        if target_words:
            target_name = ' '.join(target_words)
            target_type = 'folder' if 'folder' in words or 'directory' in words else 'file'
            return True, target_name, target_type, False
        return False, None, None, False




def main():
    app = QApplication(sys.argv)

    load_stored_passcode()

    unlocked_by_face = False
    try:
        fa = FaceAuthenticator(known_faces_dir=os.path.join(os.getcwd(), "known_faces"))
        res = fa.authenticate(camera_index=0, timeout=6.0, required_matches=2)
        if res:
            name, dist = res
            print(f"Face unlock success: {name} (dist={dist:.3f})")
            unlocked_by_face = True
    except Exception as e:
        print(f"Face auth attempt failed: {e}")

    if not unlocked_by_face:
        passcode_dialog = PasscodeDialog()
        if passcode_dialog.exec() != QDialog.Accepted:
            sys.exit(0)

    ui = EvaGui()
    ui.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
