"""Model 2: Generate execution steps from processed commands"""

import json
import os
import joblib
import config
from utils.logger import setup_logger

class StepGenerator:
    """Generate step-by-step execution plan"""
    
    def __init__(self):
        self.logger = setup_logger('StepGenerator')
        self.model_path = os.path.join(config.MODEL_WEIGHTS_DIR, 'step_model.pkl')
        
        # Load or create step generation rules
        if os.path.exists(self.model_path):
            self.load_model()
        else:
            self.create_default_rules()
    
    def create_default_rules(self):
        """Create default step generation rules"""
        self.rules = {
            "OPEN_APP": [
                {"action_type": "PRESS_KEY", "parameters": {"key": "win"}, "description": "Press Windows key"},
                {"action_type": "WAIT", "parameters": {"duration": 0.5}, "description": "Wait for start menu"},
                {"action_type": "TYPE_TEXT", "parameters": {"text": "{app_name}"}, "description": "Type application name"},
                {"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Press Enter"}
            ],
            "CLOSE_APP": [
                {"action_type": "FIND_WINDOW", "parameters": {"window_name": "{app_name}"}, "description": "Find application window"},
                {"action_type": "MOUSE_CLICK", "parameters": {"target": "close_button"}, "description": "Click close button"}
            ],
            "WEB_SEARCH": [
                {"action_type": "OPEN_APP", "parameters": {"app": "chrome"}, "description": "Open browser"},
                {"action_type": "WAIT", "parameters": {"duration": 2}, "description": "Wait for browser"},
                {"action_type": "TYPE_TEXT", "parameters": {"text": "{query}"}, "description": "Type search query"},
                {"action_type": "PRESS_KEY", "parameters": {"key": "enter"}, "description": "Press Enter"}
            ],
            "TYPE_TEXT": [
                {"action_type": "TYPE_TEXT", "parameters": {"text": "{text}"}, "description": "Type the text"}
            ],
            "MOUSE_CLICK": [
                {"action_type": "MOUSE_CLICK", "parameters": {"target": "{target}"}, "description": "Click on target"}
            ],
            "WINDOW_ACTION": [
                {"action_type": "WINDOW_ACTION", "parameters": {"action": "{action}"}, "description": "Perform window action"}
            ]
        }
        self.save_model()
    
    def generate_steps(self, processed_command, screen_context):
        """Generate execution steps based on processed command and screen context"""
        try:
            # Parse processed command
            parts = processed_command.split(":", 1)
            if len(parts) != 2:
                return [{"action_type": "ERROR", "description": "Invalid command format"}]
            
            command_type, parameters = parts
            
            # Get base steps from rules
            if command_type in self.rules:
                steps = self._instantiate_steps(command_type, parameters)
            else:
                # Fallback: create generic steps
                steps = self._create_generic_steps(processed_command)
            
            # Enhance steps with screen context
            steps = self._enhance_with_context(steps, screen_context)
            
            self.logger.info(f"Generated {len(steps)} steps for '{command_type}'")
            return steps
            
        except Exception as e:
            self.logger.error(f"Step generation error: {e}")
            return [{"action_type": "ERROR", "description": str(e)}]
    
    def _instantiate_steps(self, command_type, parameters):
        """Instantiate step templates with actual parameters"""
        base_steps = self.rules[command_type].copy()
        
        for step in base_steps:
            # Replace placeholders in parameters
            for key, value in step['parameters'].items():
                if isinstance(value, str) and '{' in value:
                    step['parameters'][key] = value.format(
                        app_name=parameters,
                        query=parameters,
                        text=parameters,
                        target=parameters,
                        action=parameters
                    )
            
            # Replace placeholders in description
            step['description'] = step['description'].format(
                app_name=parameters,
                query=parameters,
                text=parameters,
                target=parameters,
                action=parameters
            )
        
        return base_steps
    
    def _create_generic_steps(self, command):
        """Create generic steps for unknown commands"""
        return [
            {
                "action_type": "GENERIC",
                "parameters": {"command": command},
                "description": f"Execute: {command}"
            }
        ]
    
    def _enhance_with_context(self, steps, screen_context):
        """Enhance steps with screen context information"""
        # Add screen context as metadata to each step
        for step in steps:
            step['screen_context'] = screen_context
        return steps
    
    def save_model(self):
        """Save step generation rules"""
        joblib.dump(self.rules, self.model_path)
        self.logger.info(f"Step rules saved to {self.model_path}")
    
    def load_model(self):
        """Load the trained model"""
        try:
            if not os.path.exists(self.model_path):
                self.logger.warning(f"Model file not found: {self.model_path}")
                self.create_default_rules()
                return
            
        # Check if file is empty
            if os.path.getsize(self.model_path) == 0:
                self.logger.warning(f"Model file is empty: {self.model_path}")
                self.create_default_rules()
                return
            
            self.rules = joblib.load(self.model_path)
            self.logger.info(f"Model loaded from {self.model_path}")
        
        except EOFError:
            self.logger.error(f"Corrupted model file detected: {self.model_path}")
            self.logger.info("Deleting corrupted file and creating new model...")
        
        # Delete the corrupted file
            try:
                os.remove(self.model_path)
            except Exception as e:
                self.logger.warning(f"Could not delete corrupted file: {e}")
        
        # Create a new model
            self.create_default_rules()
        
        except Exception as e:
            self.logger.error(f"Error loading model: {e}", exc_info=True)
            self.create_default_rules()

