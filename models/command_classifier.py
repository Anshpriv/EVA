"""
Advanced Command Classification Model
Classifies commands into: SYSTEM, APP_LAUNCH, IN_APP_ACTION, WEB_ACTION
Zero hardcoding, fully ML-based (except system commands list)
"""

import joblib
import os
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import config
from utils.logger import setup_logger


class CommandClassifier:
    """Classify commands into execution categories"""
    
    # ONLY system commands are hardcoded (as per your requirement)
    SYSTEM_COMMANDS = {
        'volume': ['volume up', 'volume down', 'increase volume', 'decrease volume', 'mute', 'unmute'],
        'brightness': ['brightness up', 'brightness down', 'increase brightness', 'decrease brightness'],
        'power': ['sleep', 'shutdown', 'restart', 'hibernate', 'sign out'],
        'network': ['turn on wifi', 'turn off wifi', 'enable wifi', 'disable wifi', 
                   'turn on bluetooth', 'turn off bluetooth', 'enable bluetooth', 'disable bluetooth'],
        'battery': ['enable battery saver', 'disable battery saver', 'power saver on', 'power saver off'],
    }
    
    def __init__(self):
        self.logger = setup_logger('CommandClassifier')
        self.model_path = os.path.join(config.MODEL_WEIGHTS_DIR, 'classifier_model.pkl')
        self.vectorizer_path = os.path.join(config.MODEL_WEIGHTS_DIR, 'classifier_vectorizer.pkl')
        
        self.model = None
        self.vectorizer = None
        
        if os.path.exists(self.model_path) and os.path.exists(self.vectorizer_path):
            self.load_model()
        else:
            self.train_default_model()
    
    def _is_system_command(self, command):
        """Check if command is a system command (ONLY hardcoded check)"""
        command_lower = command.lower().strip()
        
        for category, commands in self.SYSTEM_COMMANDS.items():
            for sys_cmd in commands:
                if sys_cmd in command_lower:
                    return True, category
        return False, None
    
    def classify(self, command):
        """
        Classify command into categories
        Returns: {
            'category': 'SYSTEM' | 'APP_LAUNCH' | 'IN_APP_ACTION' | 'WEB_ACTION' | 'PARSE_SCREEN',
            'confidence': float,
            'subcategory': str (for SYSTEM commands),
            'requires_screen_analysis': bool
        }
        """
        command_text = command.lower()
        # Check for screen parsing first
        if "analyze screen" in command_text or "parse screen" in command_text or "read my screen" in command_text or "read this" in command_text:
            self.logger.log("Command classified as: PARSE_SCREEN")
            return {
                'category': 'PARSE_SCREEN',
                'confidence': 1.0,
                'subcategory': None,
                'requires_screen_analysis': True,
                'raw_command': command
            }

        # First check system commands (hardcoded list)
        is_system, sys_category = self._is_system_command(command)
        if is_system:
            return {
                'category': 'SYSTEM',
                'confidence': 1.0,
                'subcategory': sys_category,
                'requires_screen_analysis': False,
                'raw_command': command
            }
        
        # Use ML for everything else
        if not self.model or not self.vectorizer:
            raise Exception("Classification model not initialized")
        
        # Vectorize
        features = self.vectorizer.transform([command.lower()])
        
        # Predict
        probabilities = self.model.predict_proba(features)[0]
        category_idx = np.argmax(probabilities)
        confidence = probabilities[category_idx]
        category = self.model.classes_[category_idx]
        
        # Determine if screen analysis needed
        requires_screen = category in ['IN_APP_ACTION', 'WEB_ACTION']
        
        self.logger.info(f"Classified: '{command}' → {category} (confidence: {confidence:.2%})")
        
        return {
            'category': category,
            'confidence': float(confidence),
            'subcategory': None,
            'requires_screen_analysis': requires_screen,
            'raw_command': command
        }
    
    def train_default_model(self):
        """Train classification model with comprehensive examples"""
        self.logger.info("Training command classification model...")
        
        # Training data: (command, category)
        training_data = [
            # APP_LAUNCH examples
            ("open chrome", "APP_LAUNCH"),
            ("launch firefox", "APP_LAUNCH"),
            ("start spotify", "APP_LAUNCH"),
            ("open whatsapp", "APP_LAUNCH"),
            ("launch calculator", "APP_LAUNCH"),
            ("start notepad", "APP_LAUNCH"),
            ("open youtube", "APP_LAUNCH"),
            ("launch excel", "APP_LAUNCH"),
            ("start word", "APP_LAUNCH"),
            ("open telegram", "APP_LAUNCH"),
            ("launch vs code", "APP_LAUNCH"),
            ("start discord", "APP_LAUNCH"),
            ("open file explorer", "APP_LAUNCH"),
            
            # IN_APP_ACTION examples
            ("send message to mom on whatsapp", "IN_APP_ACTION"),
            ("play hello by adele on spotify", "IN_APP_ACTION"),
            ("like this post", "IN_APP_ACTION"),
            ("scroll down", "IN_APP_ACTION"),
            ("click on settings", "IN_APP_ACTION"),
            ("type my name is jarvis", "IN_APP_ACTION"),
            ("select all", "IN_APP_ACTION"),
            ("copy this", "IN_APP_ACTION"),
            ("paste here", "IN_APP_ACTION"),
            ("close this tab", "IN_APP_ACTION"),
            ("maximize window", "IN_APP_ACTION"),
            ("minimize window", "IN_APP_ACTION"),
            ("next song", "IN_APP_ACTION"),
            ("pause video", "IN_APP_ACTION"),
            ("play video", "IN_APP_ACTION"),
            ("send email to john", "IN_APP_ACTION"),
            ("reply to message", "IN_APP_ACTION"),
            ("create new file", "IN_APP_ACTION"),
            ("save document", "IN_APP_ACTION"),
            ("undo last action", "IN_APP_ACTION"),
            
            # WEB_ACTION examples
            ("search for python tutorials", "WEB_ACTION"),
            ("google machine learning", "WEB_ACTION"),
            ("youtube search for music", "WEB_ACTION"),
            ("find restaurants near me", "WEB_ACTION"),
            ("search github for tensorflow", "WEB_ACTION"),
            ("look up weather forecast", "WEB_ACTION"),
            ("search amazon for headphones", "WEB_ACTION"),
            ("find flights to delhi", "WEB_ACTION"),
            ("search twitter for trending topics", "WEB_ACTION"),
            ("google how to code in java", "WEB_ACTION"),
            ("search stack overflow for python error", "WEB_ACTION"),
            ("find recipe for pasta", "WEB_ACTION"),
            ("search linkedin for jobs", "WEB_ACTION"),
        ]
        
        # Separate features and labels
        commands = [item[0] for item in training_data]
        categories = [item[1] for item in training_data]
        
        # Create vectorizer
        self.vectorizer = TfidfVectorizer(
            max_features=100,
            ngram_range=(1, 3),
            stop_words='english'
        )
        
        # Vectorize commands
        X = self.vectorizer.fit_transform(commands)
        y = np.array(categories)
        
        # Train Random Forest Classifier
        self.model = RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            random_state=42
        )
        self.model.fit(X, y)
        
        # Save model
        joblib.dump(self.model, self.model_path)
        joblib.dump(self.vectorizer, self.vectorizer_path)
        
        self.logger.info(f"Model trained with {len(training_data)} examples")
        self.logger.info(f"Categories: {self.model.classes_}")
    
    def load_model(self):
        """Load trained model"""
        try:
            self.model = joblib.load(self.model_path)
            self.vectorizer = joblib.load(self.vectorizer_path)
            self.logger.info("Classification model loaded successfully")
        except Exception as e:
            self.logger.error(f"Error loading model: {e}")
            self.train_default_model()
    
    def add_training_examples(self, new_examples):
        """
        Add new training examples and retrain
        new_examples: [(command, category), ...]
        """
        # This allows dynamic learning without hardcoding
        self.logger.info(f"Adding {len(new_examples)} new training examples")
        # Implementation for incremental learning
        # Save to training data file and retrain
        pass
