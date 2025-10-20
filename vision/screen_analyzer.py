"""
Screen Analyzer with Gemini Vision API
Enhanced for precise in-app action planning
"""

import google.generativeai as genai
from PIL import Image
import json
import config
from utils.logger import setup_logger


class ScreenAnalyzer:
    """Analyze screenshots using Gemini Vision API"""
    
    def __init__(self):
        self.logger = setup_logger('ScreenAnalyzer')
        
        # Configure Gemini
        genai.configure(api_key=config.GEMINI_API_KEY)
        
        self.logger.info("Gemini API configured")
        
        # Initialize model
        try:
            self.model = genai.GenerativeModel(config.GEMINI_MODEL)
            self.logger.info(f"[OK] Successfully initialized Gemini model: {config.GEMINI_MODEL}")
        except Exception as e:
            self.logger.error(f"Failed to initialize Gemini: {e}")
            raise
    
    def analyze_and_plan(self, screenshot_path, prompt):
        """
        Analyze screenshot and generate action plan
        
        Args:
            screenshot_path: Path to screenshot
            prompt: Detailed prompt for Gemini
        
        Returns:
            {
                'steps': [action_steps],
                'confidence': float,
                'reasoning': str
            }
        """
        try:
            # Load image
            image = Image.open(screenshot_path)
            
            # Enhance prompt for JSON output
            enhanced_prompt = f"""{prompt}

CRITICAL INSTRUCTIONS:
1. You MUST return VALID JSON only - no markdown, no code blocks, no explanation outside JSON
2. Analyze the screenshot pixel-perfect accuracy
3. Return coordinates relative to the image dimensions: {image.size[0]}x{image.size[1]}
4. If you cannot confidently determine how to execute this, set confidence to 0.0

RESPONSE FORMAT (JSON ONLY):
{{
    "steps": [
        {{
            "action_type": "click",
            "coordinates": {{"x": 100, "y": 200}},
            "description": "Click the specific button"
        }}
    ],
    "confidence": 0.95,
    "reasoning": "I can see the target element at these coordinates"
}}"""
            
            self.logger.info("Sending to Gemini for analysis...")
            
            # Generate response
            response = self.model.generate_content([enhanced_prompt, image])
            
            if not response or not response.text:
                self.logger.error("Gemini returned empty response")
                return None
            
            response_text = response.text.strip()
            
            # Clean response (remove markdown if present)
            if response_text.startswith('```'):
                response_text = response_text.split('```json').split('```')
            elif response_text.startswith('```'):
                response_text = response_text.split('``````')[0].strip()
            
            # Parse JSON
            try:
                action_plan = json.loads(response_text)
            except json.JSONDecodeError as e:
                self.logger.error(f"JSON parse error: {e}")
                self.logger.error(f"Response text: {response_text[:500]}")
                return None
            
            # Validate structure
            if not isinstance(action_plan, dict):
                self.logger.error("Action plan is not a dictionary")
                return None
            
            if 'steps' not in action_plan:
                self.logger.error("Action plan missing 'steps' key")
                return None
            
            confidence = action_plan.get('confidence', 0.0)
            reasoning = action_plan.get('reasoning', 'No reasoning provided')
            steps = action_plan.get('steps', [])
            
            self.logger.info(f"Generated plan: {len(steps)} steps, confidence: {confidence:.0%}")
            self.logger.info(f"Reasoning: {reasoning}")
            
            return action_plan
            
        except Exception as e:
            self.logger.error(f"Screen analysis error: {e}", exc_info=True)
            return None
    
    def validate_coordinates(self, coords, image_size):
        """Validate coordinates are within image bounds"""
        x = coords.get('x', 0)
        y = coords.get('y', 0)
        
        if x < 0 or x > image_size[0]:
            self.logger.warning(f"X coordinate {x} out of bounds (0-{image_size[0]})")
            return False
        
        if y < 0 or y > image_size[1]:
            self.logger.warning(f"Y coordinate {y} out of bounds (0-{image_size[1]})")
            return False
        
        return True
