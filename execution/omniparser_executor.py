import os
from vision.screenshot_handler import ScreenshotHandler
from util.omniparser import Omniparser  
from util.utils import get_model
from utils.logger import setup_logger

# Setup logger for this new module
logger = setup_logger("OmniParserExecutor")

# --- Model Loading ---
# Load the model once when the application starts
# This avoids reloading the heavy model on every command
try:
    logger.info("Loading OmniParser model...")
    OMNIPARSER_MODEL = get_model()
    logger.info("OmniParser model loaded successfully.")
except Exception as e:
    logger.critical(f"CRITICAL: Failed to load OmniParser model. {e}")
    OMNIPARSER_MODEL = None

def parse_screen_with_omniparser():
    """
    Takes a screenshot, runs OmniParser on it, and returns the text.
    """
    if OMNIPARSER_MODEL is None:
        logger.log("Error: OmniParser model is not loaded.")
        return "Sorry, I can't analyze the screen. The parser model failed to load."

    logger.log("OmniParser Executor: Taking screenshot...")
    
    # 1. Get the current screen image using EVA's tools
    screenshot_path = "temp_parser_screenshot.png"
    handler = ScreenshotHandler()
    handler.take_screenshot(output_path=screenshot_path)
    
    logger.log(f"OmniParser Executor: Analyzing screenshot at {screenshot_path}")
    
    try:
        # 2. Run OmniParser on the image
        # The model(image_path) call is based on the demo.ipynb
        results = OMNIPARSER_MODEL(screenshot_path)
        
        # 3. Process the results into simple text
        all_text = []
        if isinstance(results, list):
            for item in results:
                if "text" in item:
                    all_text.append(item["text"])

        text_output = " ".join(all_text)

        logger.log(f"OmniParser Executor: Analysis complete. Found {len(all_text)} text blocks.")
        
        # 4. Clean up the temp screenshot
        if os.path.exists(screenshot_path):
            os.remove(screenshot_path)
            
        # 5. Return the result to be spoken
        if not text_output:
            return "I analyzed the screen, but I didn't find any readable text."
        
        return "I've analyzed the screen. Here's what I found: " + text_output

    except Exception as e:
        logger.log(f"OmniParser Executor: Error during parsing! {e}")
        # Clean up temp file even on error
        if os.path.exists(screenshot_path):
            os.remove(screenshot_path)
        return "Sorry, I ran into an error while analyzing the screen."
