"""
Dynamic Command Processor - Zero Hardcoding
Extracts entities and parameters from natural language commands
"""

import re
import json
from utils.logger import setup_logger
from models.command_classifier import CommandClassifier


class CommandProcessor:
    """Process and extract structured information from commands"""
    
    def __init__(self):
        self.logger = setup_logger('CommandProcessor')
        self.classifier = CommandClassifier()
    
    def process(self, raw_command):
        """
        Process raw command and return structured data
        Returns: {
            'classification': {...},  # From CommandClassifier
            'entities': {...},        # Extracted entities
            'action': str,            # Primary action
            'target': str,            # Target app/entity
            'parameters': {...}       # Additional parameters
        }
        """
        # Step 1: Classify command
        classification = self.classifier.classify(raw_command)
        
        # Step 2: Extract entities based on classification
        if classification['category'] == 'SYSTEM':
            entities = self._extract_system_entities(raw_command, classification['subcategory'])
        elif classification['category'] == 'APP_LAUNCH':
            entities = self._extract_app_entities(raw_command)
        elif classification['category'] == 'IN_APP_ACTION':
            entities = self._extract_in_app_entities(raw_command)
        elif classification['category'] == 'WEB_ACTION':
            entities = self._extract_web_entities(raw_command)
        else:
            raise Exception(f"Unknown classification category: {classification['category']}")
        
        result = {
            'classification': classification,
            'entities': entities,
            'raw_command': raw_command
        }
        
        self.logger.info(f"Processed command: {json.dumps(result, indent=2)}")
        return result
    
    def _extract_system_entities(self, command, subcategory):
        """Extract system command parameters"""
        command_lower = command.lower()
        
        entities = {
            'subcategory': subcategory,
            'action': None,
            'value': None
        }
        
        # Extract action (up/down/on/off/enable/disable)
        if 'up' in command_lower or 'increase' in command_lower:
            entities['action'] = 'increase'
        elif 'down' in command_lower or 'decrease' in command_lower:
            entities['action'] = 'decrease'
        elif 'on' in command_lower or 'enable' in command_lower:
            entities['action'] = 'enable'
        elif 'off' in command_lower or 'disable' in command_lower:
            entities['action'] = 'disable'
        elif 'mute' in command_lower:
            entities['action'] = 'mute'
        elif 'unmute' in command_lower:
            entities['action'] = 'unmute'
        elif 'sleep' in command_lower:
            entities['action'] = 'sleep'
        elif 'shutdown' in command_lower or 'shut down' in command_lower:
            entities['action'] = 'shutdown'
        elif 'restart' in command_lower:
            entities['action'] = 'restart'
        
        return entities
    
    def _extract_app_entities(self, command):
        """Extract app name from launch command"""
        command_lower = command.lower()
        
        # Remove trigger words
        for trigger in ['open', 'launch', 'start', 'run']:
            command_lower = command_lower.replace(trigger, '').strip()
        
        app_name = command_lower.strip()
        
        return {
            'app_name': app_name,
            'action': 'launch'
        }
    
    def _extract_in_app_entities(self, command):
        """Extract in-app action entities dynamically"""
        command_lower = command.lower()
        
        entities = {
            'action': None,
            'target': None,
            'content': None,
            'app_context': None
        }
        
        # Extract action verbs
        action_verbs = {
            'send': ['send', 'message', 'text'],
            'play': ['play', 'start'],
            'pause': ['pause', 'stop'],
            'search': ['search', 'find', 'look for'],
            'click': ['click', 'tap', 'press'],
            'type': ['type', 'write', 'enter'],
            'scroll': ['scroll'],
            'open': ['open'],
            'close': ['close'],
            'maximize': ['maximize'],
            'minimize': ['minimize'],
            'next': ['next', 'skip'],
            'previous': ['previous', 'back'],
            'like': ['like', 'favorite'],
            'share': ['share'],
            'download': ['download', 'save'],
        }
        
        for action, keywords in action_verbs.items():
            if any(kw in command_lower for kw in keywords):
                entities['action'] = action
                break
        
        # Extract target (who/what to interact with)
        # Pattern: "action X to/on/for Y"
        patterns = [
            r'(?:to|on|for)\s+(.+?)(?:\s+on\s+|\s+in\s+|$)',
            r'(?:message|text|email)\s+(.+?)(?:\s+on\s+|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, command_lower)
            if match:
                entities['target'] = match.group(1).strip()
                break
        
        # Extract content (what to send/type)
        if entities['action'] in ['send', 'type']:
            # Look for quoted content or "say X"
            quote_match = re.search(r'["\'](.+?)["\']', command)
            if quote_match:
                entities['content'] = quote_match.group(1)
        
        # Extract app context (if mentioned)
        app_indicators = ['whatsapp', 'spotify', 'youtube', 'gmail', 'instagram', 
                         'facebook', 'twitter', 'discord', 'slack', 'zoom']
        
        for app in app_indicators:
            if app in command_lower:
                entities['app_context'] = app
                break
        
        return entities
    
    def _extract_web_entities(self, command):
        """Extract web search entities"""
        command_lower = command.lower()
        
        entities = {
            'action': 'search',
            'query': None,
            'platform': None
        }
        
        # Remove search trigger words
        triggers = ['search', 'google', 'find', 'look up', 'search for', 'youtube search']
        
        query = command_lower
        for trigger in triggers:
            if trigger in query:
                # Detect platform
                if 'youtube' in trigger:
                    entities['platform'] = 'youtube'
                elif 'google' in trigger:
                    entities['platform'] = 'google'
                
                query = query.replace(trigger, '').strip()
        
        # Remove "for" prefix
        query = query.replace('for ', '', 1).strip()
        
        entities['query'] = query if query else command
        
        # If no platform specified, default to google
        if not entities['platform']:
            entities['platform'] = 'google'
        
        return entities
