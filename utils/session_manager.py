"""Session management for EVA"""

import time
import config
from utils.logger import setup_logger

class SessionManager:
    """Manage EVA sessions"""
    
    def __init__(self):
        self.logger = setup_logger('SessionManager')
        self.session_active = False
        self.session_start_time = None
        self.last_activity_time = None
    
    def start_session(self):
        """Start a new session"""
        self.session_active = True
        self.session_start_time = time.time()
        self.last_activity_time = time.time()
        self.logger.info("Session started")
    
    def end_session(self):
        """End the current session"""
        if self.session_active:
            duration = time.time() - self.session_start_time
            self.logger.info(f"Session ended. Duration: {duration:.2f} seconds")
        self.session_active = False
        self.session_start_time = None
        self.last_activity_time = None
    
    def update_activity(self):
        """Update last activity timestamp"""
        self.last_activity_time = time.time()
    
    def is_active(self):
        """Check if session is active"""
        return self.session_active
    
    def is_timeout(self):
        """Check if session has timed out"""
        if not self.session_active:
            return False
        
        elapsed = time.time() - self.last_activity_time
        return elapsed > config.SESSION_TIMEOUT
    
    def get_session_duration(self):
        """Get current session duration"""
        if not self.session_active:
            return 0
        return time.time() - self.session_start_time
