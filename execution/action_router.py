"""
Intelligent Action Router - Production Ready
Routes commands to appropriate executors
NO fallback logic - explicit errors only
"""

import time
from utils.logger import setup_logger
from .omniparser_executor import parse_screen_with_omniparser


class ActionRouter:
    """Route commands to appropriate execution handlers"""
    
    def __init__(self, screen_analyzer, screenshot_handler, executor, system_executor):
        self.logger = setup_logger('ActionRouter')
        self.screen_analyzer = screen_analyzer
        self.screenshot_handler = screenshot_handler
        self.executor = executor
        self.system_executor = system_executor
    
    def route(self, processed_command):
        """
        Route command to appropriate handler
        
        Args:
            processed_command: Output from CommandProcessor.process()
        
        Returns:
            {'success': bool, 'message': str, 'error': str (if failed)}
        """
        classification = processed_command['classification']
        category = classification['category']
        entities = processed_command['entities']
        raw_command = processed_command['raw_command']
        
        self.logger.info(f"Routing {category} command")
        
        try:
            if category == 'SYSTEM':
                return self._handle_system_command(entities)
            
            elif category == 'APP_LAUNCH':
                return self._handle_app_launch(entities)
            
            elif category == 'IN_APP_ACTION':
                return self._handle_in_app_action(entities, raw_command)
            
            elif category == 'WEB_ACTION':
                return self._handle_web_action(entities)
            
            else:
                raise ValueError(f"Unknown command category: {category}")
                
        except Exception as e:
            self.logger.error(f"Routing error: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def _handle_system_command(self, entities):
        """Handle system commands - Direct C executor calls"""
        subcategory = entities.get('subcategory', '')
        action = entities.get('action', '')
        
        if not subcategory or not action:
            raise Exception("Missing system command details")
        
        self.logger.info(f"System command: {subcategory}.{action}")
        
        # Execute via system_executor
        result = self.system_executor.execute(subcategory, action)
        
        if not result['success']:
            error_msg = result.get('error', 'System command failed')
            if 'permission' in error_msg.lower() or 'admin' in error_msg.lower():
                raise Exception("Administrator permissions required. Please run EVA as administrator.")
            raise Exception(error_msg)
        
        return {
            'success': True,
            'message': f"{action} {subcategory}"
        }
    
    def _handle_app_launch(self, entities):
        """Handle app launching"""
        app_name = entities.get('app_name', '')
        
        if not app_name:
            raise Exception("No application name specified")
        
        self.logger.info(f"Launching: {app_name}")
        
        result = self.executor.launch_application(app_name)
        
        if not result['success']:
            raise Exception(result.get('error', f'Failed to launch {app_name}'))
        
        time.sleep(2)  # Wait for app to open
        
        return {
            'success': True,
            'message': f"Opened {app_name}"
        }
    
    def _handle_in_app_action(self, entities, raw_command):
        """
        Handle in-app actions - REQUIRES screen analysis
        Uses Gemini to understand current state and execute
        """
        action = entities.get('action', '')
        app_context = entities.get('app_context', '')
        target = entities.get('target', '')
        content = entities.get('content', '')
        
        self.logger.info(f"In-app action: {action} | Target: {target} | Content: {content}")
        
        # STEP 1: Capture current screen
        screenshot_path = self.screenshot_handler.capture()
        if not screenshot_path:
            raise Exception("Failed to capture screenshot")
        
        # STEP 2: Ask Gemini to analyze and generate action plan
        analysis_prompt = self._build_in_app_prompt(raw_command, action, target, content, app_context)
        
        action_plan = self.screen_analyzer.analyze_and_plan(screenshot_path, analysis_prompt)
        
        if not action_plan:
            raise Exception("Gemini failed to generate action plan")
        
        # Check confidence
        confidence = action_plan.get('confidence', 0.0)
        if confidence < 0.6:
            reasoning = action_plan.get('reasoning', 'Low confidence')
            raise Exception(f"Cannot execute: {reasoning} (confidence: {confidence:.0%})")
        
        # STEP 3: Execute each step
        steps = action_plan.get('steps', [])
        if not steps:
            raise Exception("No execution steps generated")
        
        self.logger.info(f"Executing {len(steps)} steps (confidence: {confidence:.0%})")
        
        for i, step in enumerate(steps, 1):
            desc = step.get('description', 'N/A')
            self.logger.info(f"Step {i}/{len(steps)}: {desc}")
            
            result = self._execute_step(step)
            if not result['success']:
                raise Exception(f"Step {i} failed: {result.get('error')}")
            
            time.sleep(0.5)  # Wait between steps
        
        return {
            'success': True,
            'message': f"Completed {action}"
        }
    
    def _build_in_app_prompt(self, raw_command, action, target, content, app_context):
        """Build detailed prompt for in-app actions"""
        return f"""You are controlling a computer application. Analyze the screenshot and generate precise action steps.

USER COMMAND: "{raw_command}"

EXTRACTED DETAILS:
- Action: {action}
- Target: {target}
- Content: {content}
- App Context: {app_context}

ANALYZE THE SCREENSHOT and provide a JSON action plan with these steps:

AVAILABLE ACTIONS:
1. "click" - Click at coordinates {{"x": int, "y": int}}
2. "type" - Type text {{"text": "string"}}
3. "key_press" - Press key {{"key": "enter|tab|ctrl+c|etc"}}
4. "scroll" - Scroll {{"direction": "up|down", "amount": 100}}

RETURN THIS JSON FORMAT:
{{
    "steps": [
        {{
            "action_type": "click|type|key_press|scroll",
            "coordinates": {{"x": 100, "y": 200}},  // only for click
            "text": "text to type",  // only for type
            "key": "enter",  // only for key_press
            "direction": "down",  // only for scroll
            "amount": 100,  // only for scroll
            "description": "what this step does"
        }}
    ],
    "confidence": 0.0-1.0,
    "reasoning": "why these steps will work"
}}

IMPORTANT:
- Analyze EXACTLY what's on the screen
- Provide PRECISE coordinates for clicks
- If you cannot see how to do this, set confidence to 0.0
- Be SPECIFIC about what you see and why you chose these coordinates"""
    
    def _handle_web_action(self, entities):
        """Handle web actions - Opens browser and searches"""
        query = entities.get('query', '')
        platform = entities.get('platform', 'google')
        
        if not query:
            raise Exception("No search query specified")
        
        self.logger.info(f"Web search: '{query}' on {platform}")
        
        # Open browser
        browser_result = self.executor.launch_application('chrome')
        if not browser_result['success']:
            raise Exception("Failed to open browser")
        
        time.sleep(2)
        
        # Focus address bar and search
        self.executor.execute_action('PRESS_KEY', {}, {'key': 'ctrl+l'})
        time.sleep(0.3)
        self.executor.execute_action('TYPE_TEXT', {}, {'text': query})
        time.sleep(0.3)
        self.executor.execute_action('PRESS_KEY', {}, {'key': 'enter'})
        
        return {
            'success': True,
            'message': f"Searched for {query}"
        }
    
    def _execute_step(self, step):
        """Execute a single action step"""
        action_type = step.get('action_type')
        
        try:
            if action_type == 'click':
                coords = step.get('coordinates', {})
                return self.executor.execute_action('MOUSE_CLICK', coords, {'button': 'left'})
            
            elif action_type == 'type':
                text = step.get('text', '')
                return self.executor.execute_action('TYPE_TEXT', {}, {'text': text})
            
            elif action_type == 'key_press':
                key = step.get('key', '')
                return self.executor.execute_action('PRESS_KEY', {}, {'key': key})
            
            elif action_type == 'scroll':
                direction = step.get('direction', 'down')
                amount = step.get('amount', 100)
                if direction == 'up':
                    amount = -amount
                return self.executor.execute_action('MOUSE_SCROLL', {}, {'amount': amount})
            
            else:
                return {'success': False, 'error': f"Unknown action type: {action_type}"}
                
        except Exception as e:
            return {'success': False, 'error': str(e)}
