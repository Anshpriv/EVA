import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', 'your-gemini-api-key-here')
PICOVOICE_ACCESS_KEY = os.getenv('PICOVOICE_ACCESS_KEY', '')

# Wake Word
WAKE_WORD = "jarvis"
GOODBYE_PHRASE = "goodbye jarvis"

# Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_WEIGHTS_DIR = os.path.join(BASE_DIR, 'models', 'model_weights')
C_EXECUTOR_DIR = os.path.join(BASE_DIR, 'execution', 'c_executors')
SCREENSHOT_TEMP_DIR = os.path.join(BASE_DIR, 'temp_screenshots')
LOG_DIR = os.path.join(BASE_DIR, 'logs')

# Whisper Model Settings
WHISPER_MODEL_SIZE = "base"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8"

# Gemini Settings
GEMINI_MODEL = "models/gemini-2.5-flash"
GEMINI_FALLBACK_MODELS = [
    "models/gemini-2.5-flash",
    "models/gemini-2.0-flash",
    "models/gemini-flash-latest",
]
GEMINI_TEMPERATURE = 0.3
GEMINI_MAX_RETRIES = 3

# Classification Settings
CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.6  # Minimum confidence for ML classification

# Execution Settings
MAX_RETRIES = 0  # NO RETRIES - fail fast
STEP_DELAY = 0.3  # seconds between steps
REQUIRE_C_EXECUTORS = True  # NO fallback to PyAutoGUI

# ... existing code ...

# Session Settings
SESSION_TIMEOUT = 300

# Audio Settings
SAMPLE_RATE = 16000
CHUNK_SIZE = 1024
AUDIO_FORMAT = 'int16'
# Logging
LOG_LEVEL = "INFO"

# Create directories
os.makedirs(MODEL_WEIGHTS_DIR, exist_ok=True)
os.makedirs(SCREENSHOT_TEMP_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

