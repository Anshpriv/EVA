# eva_gui.py

import sys
import time
import traceback
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout,
    QWidget, QPushButton, QTextEdit
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QPalette, QColor

# --- Colorama for terminal colors (optional, if backend uses it) ---
from colorama import init, Fore, Style
init(autoreset=True)

# --- Import your EVA backend components ---
# (Adjust imports based on your exact project structure)
try:
    from speech.wake_word_detector import WakeWordDetector # Not used in button-triggered version
    from speech.speech_to_text import SpeechToText
    from speech.text_to_speech import TextToSpeech
    from models.command_classifier import CommandClassifier
    from models.command_processor import CommandProcessor
    from vision.screen_analyzer import ScreenAnalyzer
    from vision.screenshot_handler import ScreenshotHandler
    from execution.executor_bridge import ExecutorBridge
    from execution.action_router import ActionRouter
    from execution.system_executor import SystemExecutor
    from utils.session_manager import SessionManager
    from utils.logger import setup_logger
    import config # Your configuration file
except ImportError as e:
    print(f"{Fore.RED}Fatal Error: Could not import necessary EVA components: {e}")
    print("Please ensure all modules are present and dependencies are installed.")
    sys.exit(1)

# --- Setup Logger ---
logger = setup_logger('EVA_GUI')

# === Backend Worker Threads ===

# Thread for Speech-to-Text to avoid blocking GUI during recording
class SttWorker(QThread):
    command_ready = pyqtSignal(str) # Signal emitted when transcription is complete
    error_signal = pyqtSignal(str)  # Signal emitted on error

    def __init__(self, stt_instance):
        super().__init__()
        self.stt = stt_instance

    def run(self):
        try:
            command = self.stt.listen() # This method records and transcribes
            if command and len(command.strip()) > 0:
                self.command_ready.emit(command)
            else:
                self.command_ready.emit("") # Emit empty string if nothing caught
        except Exception as e:
            logger.error(f"STT Worker error: {e}", exc_info=True)
            self.error_signal.emit(f"Speech recognition error: {e}")

# Thread for processing the command and executing actions
class EvaWorker(QThread):
    update_signal = pyqtSignal(str) # Signal to send status updates to GUI
    finished_signal = pyqtSignal() # Signal when processing is done

    def __init__(self, eva_backend_components):
        super().__init__()
        # Pass necessary backend components directly
        self.components = eva_backend_components
        self.command = None

    def set_command(self, command):
        self.command = command

    def run(self):
        if not self.command:
            self.update_signal.emit("No command to process.")
            self.finished_signal.emit()
            return

        self.update_signal.emit(f"Processing: \"{self.command}\"")
        try:
            # --- Core EVA Logic ---
            tts = self.components['tts']
            command_processor = self.components['command_processor']
            action_router = self.components['action_router']

            # 1. Process command (classify + extract entities)
            processed = command_processor.process(self.command)
            if not processed:
                self.update_signal.emit("Error: Could not process command.")
                tts.speak("I didn't understand that command.")
                self.finished_signal.emit()
                return

            classification = processed.get('classification', {})
            category = classification.get('category', 'UNKNOWN')
            self.update_signal.emit(f"Category: {category} | Confidence: {classification.get('confidence', 0):.1%}")

            # 2. Route command to action router
            result = action_router.route(processed)

            # 3. Handle result
            if result.get('success'):
                message = result.get('message', 'Action completed.')
                self.update_signal.emit(f"Success: {message}")
                tts.speak(message)
            else:
                error_msg = result.get('error', 'An unknown error occurred during execution.')
                self.update_signal.emit(f"Error: {error_msg}")
                # Be careful not to make TTS speak overly technical errors
                tts.speak(f"Sorry, I couldn't complete that. {error_msg.split(':')[0]}") # Speak only the first part

        except Exception as e:
            logger.error(f"EVA Worker error: {e}", exc_info=True)
            error_message = f"Execution error: {e}"
            self.update_signal.emit(error_message)
            if 'tts' in self.components:
                self.components['tts'].speak("Sorry, I ran into an unexpected problem.")
        finally:
            self.command = None # Reset command
            self.finished_signal.emit() # Signal that work is done


# === Main GUI Window ===
class EvaMainWindow(QMainWindow):
    def __init__(self, eva_backend_components):
        super().__init__()
        self.components = eva_backend_components
        self.setWindowTitle("EVA - Enhanced Virtual Assistant")
        self.setGeometry(100, 100, 600, 450)

        # --- Worker Threads ---
        self.stt_worker = SttWorker(self.components['stt'])
        self.stt_worker.command_ready.connect(self.handle_command)
        self.stt_worker.error_signal.connect(self.handle_stt_error)

        self.eva_worker = EvaWorker(self.components)
        self.eva_worker.update_signal.connect(self.update_status)
        self.eva_worker.finished_signal.connect(self.on_eva_finished)

        # --- UI Elements ---
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.layout = QVBoxLayout()
        self.central_widget.setLayout(self.layout)

        # Status Label (larger, more prominent)
        self.status_label = QLabel("Status: Idle. Click Listen to start.")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True) # Allow text to wrap
        font = QFont("Segoe UI", 14) # Larger font
        self.status_label.setFont(font)
        self.layout.addWidget(self.status_label)

        # Log/Output Area
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 10)) # Monospaced font for logs
        self.log_output.setFixedHeight(200) # Fixed height for the log area
        self.layout.addWidget(self.log_output)

        # Listen Button
        self.listen_button = QPushButton("🎤 Listen for Command")
        font_button = QFont("Segoe UI", 12)
        self.listen_button.setFont(font_button)
        self.listen_button.setFixedHeight(50) # Make button taller
        self.listen_button.clicked.connect(self.start_listening)
        self.layout.addWidget(self.listen_button)

        # Apply JARVIS-like styling
        self.apply_styles()
        self.update_status("Idle. Click Listen to start.") # Initial status

    def apply_styles(self):
        # Dark theme palette
        dark_palette = QPalette()
        dark_palette.setColor(QPalette.ColorRole.Window, QColor(26, 29, 46)) # Dark blue bg #1a1d2e
        dark_palette.setColor(QPalette.ColorRole.WindowText, QColor(220, 220, 220)) # Light gray text
        dark_palette.setColor(QPalette.ColorRole.Base, QColor(35, 38, 58))    # Slightly lighter bg for text edits #23263a
        dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(45, 48, 70)) # #2d3046
        dark_palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.Text, QColor(220, 220, 220)) # Text color
        dark_palette.setColor(QPalette.ColorRole.Button, QColor(13, 110, 253)) # Blue button #0d6efd
        dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white) # Button text
        dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        dark_palette.setColor(QPalette.ColorRole.Link, QColor(0, 209, 255)) # Light blue links #00d1ff
        dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 120, 215)) # Standard Windows highlight blue
        dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.white)
        QApplication.setPalette(dark_palette) # Apply palette to the whole app

        # Specific QSS for further customization
        style = """
            QMainWindow {
                border: 1px solid #00d1ff; /* Add a subtle border */
            }
            QLabel#StatusLabel { /* Use object name for specific styling */
                color: #00d1ff; /* Light blue */
                font-weight: bold;
                padding: 15px;
                border-bottom: 1px solid #005a6e; /* Separator line */
            }
            QTextEdit {
                background-color: #10121c; /* Even darker for log */
                color: #cccccc; /* Lighter gray for log text */
                border: 1px solid #005a6e;
                border-radius: 4px;
            }
            QPushButton {
                background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                                stop: 0 #0d6efd, stop: 1 #0a58ca); /* Gradient blue */
                color: white;
                border: 1px solid #00d1ff;
                padding: 10px 20px;
                font-size: 14px;
                border-radius: 8px; /* More rounded */
                margin: 10px;
                font-weight: bold;
                min-height: 40px; /* Ensure height */
            }
            QPushButton:hover {
                background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                                stop: 0 #0a58ca, stop: 1 #084298); /* Darker gradient */
                border: 1px solid #33e1ff;
            }
            QPushButton:pressed {
                background-color: #084298; /* Even darker */
                border: 1px solid #00d1ff;
            }
            QPushButton:disabled { /* Style for when button is inactive */
                background-color: #555555;
                border: 1px solid #777777;
                color: #aaaaaa;
            }
        """
        self.setStyleSheet(style)
        self.status_label.setObjectName("StatusLabel") # Set object name for QSS

    def start_listening(self):
        if not self.stt_worker.isRunning() and not self.eva_worker.isRunning():
            self.update_status("Listening...")
            self.listen_button.setEnabled(False) # Disable button while listening
            self.listen_button.setText("🎤 Listening...")
            QApplication.processEvents() # Update UI
            self.stt_worker.start()
        else:
            self.update_status("Busy processing previous command...")

    def handle_command(self, command):
        self.listen_button.setEnabled(False) # Keep disabled during processing
        self.listen_button.setText("Processing...")
        if command:
            self.update_status(f"Heard: \"{command}\"")
            self.eva_worker.set_command(command)
            self.eva_worker.start() # Start backend processing
        else:
            self.update_status("Didn't catch that. Click Listen again.")
            self.components['tts'].speak("I didn't catch that.")
            self.listen_button.setEnabled(True) # Re-enable if nothing heard
            self.listen_button.setText("🎤 Listen for Command")


    def handle_stt_error(self, error_message):
        self.update_status(f"STT Error: {error_message}")
        self.components['tts'].speak("Sorry, there was a problem with speech recognition.")
        self.listen_button.setEnabled(True) # Re-enable button on error
        self.listen_button.setText("🎤 Listen for Command")

    def update_status(self, message):
        # Update both the label and the log area
        self.status_label.setText(f"Status: {message.splitlines()[0]}") # Show only first line in label
        timestamp = time.strftime("%H:%M:%S")
        self.log_output.append(f"[{timestamp}] {message}")
        self.log_output.verticalScrollBar().setValue(self.log_output.verticalScrollBar().maximum()) # Auto-scroll
        logger.info(f"GUI Status Update: {message}") # Also log it

    def on_eva_finished(self):
        # Re-enable the listen button when EVA worker is done
        if not self.stt_worker.isRunning(): # Ensure STT isn't also running
            self.listen_button.setEnabled(True)
            self.listen_button.setText("🎤 Listen for Command")
            # Optionally update status back to Idle after a short delay
            # self.update_status("Idle. Click Listen again.")

    def closeEvent(self, event):
        logger.info("Closing GUI...")
        # Clean up threads
        if self.stt_worker.isRunning():
            self.stt_worker.quit()
            self.stt_worker.wait()
        if self.eva_worker.isRunning():
            self.eva_worker.quit()
            self.eva_worker.wait()
        super().closeEvent(event)

# === Application Entry Point ===
def run_gui():
    logger.info("--- Starting EVA GUI ---")
    eva_backend_components = {}
    try:
        logger.info("Initializing Backend Components...")
        # Initialize necessary backend components and pass them to workers/GUI
        eva_backend_components['tts'] = TextToSpeech()
        eva_backend_components['stt'] = SpeechToText()
        eva_backend_components['command_processor'] = CommandProcessor()
        eva_backend_components['screen_analyzer'] = ScreenAnalyzer()
        eva_backend_components['screenshot_handler'] = ScreenshotHandler()
        eva_backend_components['executor'] = ExecutorBridge()
        eva_backend_components['system_executor'] = SystemExecutor(eva_backend_components['executor'].c_lib)
        eva_backend_components['action_router'] = ActionRouter(
            eva_backend_components['screen_analyzer'],
            eva_backend_components['screenshot_handler'],
            eva_backend_components['executor'],
            eva_backend_components['system_executor']
        )
        # SessionManager might be handled within run_session or globally if needed
        # eva_backend_components['session_manager'] = SessionManager()

        logger.info("Backend Components Initialized.")

        # --- Start Qt Application ---
        app = QApplication(sys.argv)
        main_window = EvaMainWindow(eva_backend_components)
        main_window.show()
        logger.info("GUI Window Shown.")
        sys.exit(app.exec())

    except FileNotFoundError as e:
         logger.critical(f"Fatal Error: Missing required file/directory: {e}. Ensure C executors are compiled and paths are correct.")
         print(f"{Fore.RED}Fatal Error: Missing required file/directory: {e}")
         print("Please ensure C executors are compiled ('make' in c_executors dir) and all paths in config.py are correct.{Style.RESET_ALL}")
    except ImportError as e:
         logger.critical(f"Fatal Error: Missing Python dependency: {e}. Please run 'pip install -r requirements.txt'")
         print(f"{Fore.RED}Fatal Error: Missing Python dependency: {e}\nPlease run 'pip install -r requirements.txt'{Style.RESET_ALL}")
    except Exception as e:
        logger.critical(f"Fatal GUI error during initialization: {e}", exc_info=True)
        print(f"{Fore.RED}Fatal GUI error: {e}{Style.RESET_ALL}")
        traceback.print_exc()
    finally:
        logger.info("--- EVA GUI Stopped ---")

if __name__ == "__main__":
    run_gui()
