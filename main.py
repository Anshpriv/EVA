"""
EVA - Enhanced Virtual Assistant
Production-Ready with Action Router Integration
"""

import time
from colorama import Fore, Style, init
from speech.wake_word_detector import WakeWordDetector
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

init(autoreset=True)


class EVA:
    def __init__(self):
        self.logger = setup_logger('EVA')
        self.logger.info("Initializing EVA Assistant...")
        
        # Initialize speech components
        self.wake_word = WakeWordDetector()
        self.stt = SpeechToText()
        self.tts = TextToSpeech()
        
        # Initialize AI/ML components
        self.command_processor = CommandProcessor()

        
        # Initialize vision components
        self.screen_analyzer = ScreenAnalyzer()
        self.screenshot_handler = ScreenshotHandler()
        
        # Initialize execution components
        self.executor = ExecutorBridge()
        self.system_executor = SystemExecutor(self.executor.c_lib)
        
        # Initialize action router (core routing logic)
        self.action_router = ActionRouter(
            self.screen_analyzer,
            self.screenshot_handler,
            self.executor,
            self.system_executor
        )
        
        # Session management
        self.session_manager = SessionManager()
        self.running = False
        
        self.logger.info("EVA initialized successfully")
    
    def start(self):
        """Start EVA main loop"""
        self.running = True
        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"  EVA - Enhanced Virtual Assistant")
        print(f"{'='*60}{Style.RESET_ALL}\n")
    
        while self.running:
            try:
             # Bypass wake word - Always listen
                print(f"{Fore.YELLOW}Press Enter to speak, or Ctrl+C to exit{Style.RESET_ALL}")
                input()  # Wait for user to press Enter
            
                print(f"{Fore.GREEN}✓ Listening...{Style.RESET_ALL}")
                self.run_session()
            
                time.sleep(0.5)

                
            except KeyboardInterrupt:
                self.logger.info("EVA shutting down...")
                self.tts.speak("Goodbye!")
                self.running = False
                break
            except Exception as e:
                self.logger.error(f"Main loop error: {e}", exc_info=True)
                time.sleep(1)
    
    def run_session(self):
        """Handle one conversation session"""
        try:
            self.session_manager.start_session()
            
            # Listen for command
            print(f"{Fore.CYAN}Listening...{Style.RESET_ALL}")
            command = self.stt.listen()
            
            if not command or len(command.strip()) == 0:
                self.tts.speak("I didn't catch that")
                return
            
            print(f"{Fore.GREEN}You: {command}{Style.RESET_ALL}")
            self.logger.info(f"Command received: '{command}'")
            
            # Check for exit commands
            if any(word in command.lower() for word in ['goodbye', 'exit', 'quit', 'stop']):
                self.tts.speak("Goodbye!")
                self.running = False
                return
            
            # Process command (classify + extract entities)
            processed = self.command_processor.process(command)
            
            if not processed:
                self.logger.warning("Command processing returned None")
                self.tts.speak("I didn't understand that command")
                return
            
            classification = processed.get('classification', {})
            entities = processed.get('entities', {})
            category = classification.get('category', 'UNKNOWN')
            
            self.logger.info(f"Category: {category} | Entities: {entities}")
            
            # Route to action router
            print(f"{Fore.CYAN}Processing...{Style.RESET_ALL}")
            result = self.action_router.route(processed)
            
            # Handle result
            if result.get('success'):
                self.logger.info(f"Command executed successfully: {result.get('message')}")
                self.tts.speak(result.get('message', 'Done'))
            else:
                error_msg = result.get('error', 'Something went wrong')
                self.logger.error(f"Command failed: {error_msg}")
                self.tts.speak(f"Sorry, {error_msg}")
            
        except Exception as e:
            self.logger.error(f"Session error: {e}", exc_info=True)
            self.tts.speak("Sorry, I encountered an error")


def main():
    try:
        eva = EVA()
        eva.start()
    except Exception as e:
        print(f"{Fore.RED}Fatal error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
