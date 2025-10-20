"""Wake word detection using Porcupine"""

import pvporcupine
import pyaudio
import struct
import config
from utils.logger import setup_logger

class WakeWordDetector:
    """Detects wake word 'JARVIS'"""
    
    def __init__(self):
        self.logger = setup_logger('WakeWordDetector')
        self.porcupine = None
        self.audio_stream = None
        self.pa = None
        
        try:
            # Initialize Porcupine with built-in keyword
            # For custom wake word, you need to train a model on Picovoice Console
            self.porcupine = pvporcupine.create(
                keywords=['jarvis'],  # Use built-in or custom keyword
                sensitivities=[0.5]
            )
            
            self.pa = pyaudio.PyAudio()
            self.audio_stream = self.pa.open(
                rate=self.porcupine.sample_rate,
                channels=1,
                format=pyaudio.paInt16,
                input=True,
                frames_per_buffer=self.porcupine.frame_length
            )
            
            self.logger.info("Wake word detector initialized")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize wake word detector: {e}")
            # Fallback to simple speech recognition
            self.use_fallback = True
    
    def detect(self):
        """Listen for wake word"""
        try:
            if self.porcupine is None:
                # Fallback: use speech-to-text
                return self._fallback_detect()
            
            pcm = self.audio_stream.read(self.porcupine.frame_length, exception_on_overflow=False)
            pcm = struct.unpack_from("h" * self.porcupine.frame_length, pcm)
            
            keyword_index = self.porcupine.process(pcm)
            
            if keyword_index >= 0:
                self.logger.info("Wake word detected!")
                return True
                
            return False
            
        except Exception as e:
            self.logger.error(f"Error detecting wake word: {e}")
            return False
    
    def _fallback_detect(self):
        """Fallback detection using STT"""
        from speech.speech_to_text import SpeechToText
        stt = SpeechToText()
        text = stt.listen_and_transcribe()
        if text and config.WAKE_WORD.lower() in text.lower():
            return True
        return False
    
    def __del__(self):
        """Cleanup resources"""
        if self.audio_stream is not None:
            self.audio_stream.close()
        if self.pa is not None:
            self.pa.terminate()
        if self.porcupine is not None:
            self.porcupine.delete()
