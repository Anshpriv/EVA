"""Speech-to-text using Faster Whisper"""

from faster_whisper import WhisperModel
import pyaudio
import wave
import tempfile
import os
import config
from utils.logger import setup_logger


class SpeechToText:
    """Convert speech to text using Faster Whisper"""
    
    def __init__(self):
        self.logger = setup_logger('SpeechToText')
        
        # Initialize Faster Whisper model
        self.model = WhisperModel(
            config.WHISPER_MODEL_SIZE,
            device=config.WHISPER_DEVICE,
            compute_type=config.WHISPER_COMPUTE_TYPE
        )
        
        self.logger.info(f"Faster Whisper model loaded: {config.WHISPER_MODEL_SIZE}")
    
    def record_audio(self, duration=5):
        """Record audio from microphone"""
        CHUNK = config.CHUNK_SIZE
        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = config.SAMPLE_RATE
        
        p = pyaudio.PyAudio()
        stream = p.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK
        )
        
        self.logger.info("Recording...")
        frames = []
        
        for _ in range(0, int(RATE / CHUNK * duration)):
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
        
        stream.stop_stream()
        stream.close()
        p.terminate()
        
        # Save to temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
        wf = wave.open(temp_file.name, 'wb')
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(p.get_sample_size(FORMAT))
        wf.setframerate(RATE)
        wf.writeframes(b''.join(frames))
        wf.close()
        
        return temp_file.name
    
    def transcribe_audio(self, audio_path):
        """Transcribe audio file to text"""
        try:
            # FIXED: Use transcribe() instead of listen()
            segments, info = self.model.transcribe(
                audio_path,
                language="en",
                beam_size=5
            )
            
            text = " ".join([segment.text for segment in segments])
            self.logger.info(f"Transcription: {text}")
            return text.strip()
            
        except Exception as e:
            self.logger.error(f"Transcription error: {e}")
            return None
            
        finally:
            # Clean up temp file
            if os.path.exists(audio_path):
                os.remove(audio_path)
    
    def listen(self):
        """Record and transcribe in one call (for main.py compatibility)"""
        audio_path = self.record_audio(duration=5)
        return self.transcribe_audio(audio_path)
    def listen_and_transcribe(self):
        """Alias for wake word detector compatibility"""
        return self.listen()
