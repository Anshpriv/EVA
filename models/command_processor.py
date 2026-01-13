import logging
import json
import google.generativeai as genai
from model_constants import MODEL2_STEP_RULES

logger = logging.getLogger("CommandProcessor")

class CommandProcessor:
    """Process commands using Gemini"""
    
    def __init__(self, api_key):
        """Initialize with Gemini"""
        try:
            genai.configure(api_key=api_key)
        except Exception as e:
            logger.error(f"Failed to configure Gemini: {e}")
            raise
        
        # Use a more robust model for classification
        models_to_try = [
            'gemini-1.5-pro',
            'gemini-1.5-flash',
        ]
        
        self.model = None
        for model_name in models_to_try:
            try:
                self.model = genai.GenerativeModel(model_name)
                logger.info(f"✓ CommandProcessor initialized with: {model_name}")
                break
            except Exception as e:
                logger.debug(f"Model {model_name} unavailable: {e}")
                continue
        
        if not self.model:
            raise RuntimeError("No Gemini models available!")
            
    def process(self, text):
        """Process command using Gemini with retry on quota"""
        if not text or len(text.strip()) < 2:
            raise ValueError("Text too short")
        
        categories = " | ".join(MODEL2_STEP_RULES.keys())
        
        prompt = f"""You are an intelligent command classifier for a voice assistant. Your task is to analyze the user's command and classify it into one of the predefined categories, extracting relevant entities.

COMMAND: "{text}"

Here are the available categories:
{categories}

Return ONLY a single, raw JSON object (no markdown, no code block, no explanation) with the following structure:
{{
  "category": "ONE_OF_THE_ABOVE_CATEGORIES",
  "confidence": <integer between 0 and 100>,
  "entities": {{
    "app_name": "if applicable, e.g., 'notepad', 'chrome'",
    "file_path": "if applicable, e.g., 'documents', 'c:\\users\\...'",
    "text_content": "if the user wants to type something",
    "website": "if a website is mentioned, e.g., 'youtube.com'",
    "search_query": "the search term, if any",
    "recipient": "for messaging, e.g., 'john'",
    "message_content": "the content of a message"
  }}
}}

EXAMPLES:
- Command: "open notepad and type hello world"
  {{
    "category": "APP_WITH_ACTION",
    "confidence": 95,
    "entities": {{ "app_name": "notepad", "action_content": "hello world" }}
  }}
- Command: "search for cat videos on youtube"
  {{
    "category": "WEB_SEARCH",
    "confidence": 98,
    "entities": {{ "website": "youtube.com", "search_query": "cat videos" }}
  }}
- Command: "open chrome"
  {{
    "category": "OPEN_APP",
    "confidence": 99,
    "entities": {{ "app_name": "chrome" }}
  }}
- Command: "send a whatsapp message to Jane saying let's meet tomorrow"
    {{
    "category": "SEND_MESSAGE",
    "confidence": 97,
    "entities": {{ "app_name": "whatsapp", "recipient": "Jane", "message_content": "let's meet tomorrow" }}
    }}

YOUR TASK:
Now, classify the following command.

COMMAND: "{text}"

JSON:"""
        
        try:
            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Robust JSON extraction
            start = response_text.find('{')
            end = response_text.rfind('}') + 1
            if start == -1 or end == 0:
                raise ValueError("No JSON object found in response")
                
            json_str = response_text[start:end]
            
            result = json.loads(json_str)
            logger.info(f"✓ Classification: {result.get('category')} (conf: {result.get('confidence')}%)")
            
            return result
        
        except (Exception, ValueError) as e:
            error_str = str(e)
            
            if "429" in error_str or "quota" in error_str.lower():
                logger.warning(f"⚠️ QUOTA EXCEEDED - Using fallback classification")
                
                text_lower = text.lower()
                
                if any(word in text_lower for word in ['search', 'google', 'bing', 'find']):
                    return { "category": "WEB_SEARCH", "confidence": 50, "entities": { "raw_command": text } }
                elif any(word in text_lower for word in ['open', 'launch', 'start']):
                    app_name = text_lower.replace('open','').replace('launch','').replace('start','').strip()
                    return { "category": "OPEN_APP", "confidence": 50, "entities": {"app_name": app_name} }
                elif any(word in text_lower for word in ['send', 'message', 'whatsapp', 'email']):
                    return { "category": "SEND_MESSAGE", "confidence": 50, "entities": { "raw_command": text } }
                else:
                    return { "category": "APP_WITH_ACTION", "confidence": 30, "entities": { "raw_command": text } }
            
            logger.error(f"Classification error: {e}")
            logger.error(f"Original response from model: {response_text if 'response_text' in locals() else 'N/A'}")
            raise ValueError(f"Failed to process command due to classification error: {e}")
