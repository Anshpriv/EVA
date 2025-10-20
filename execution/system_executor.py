"""
System Executor - Direct C Library Integration
Handles all system-level commands via C executors
"""

import ctypes
from utils.logger import setup_logger


class SystemExecutor:
    """Execute system commands via C library"""
    
    def __init__(self, c_lib):
        self.logger = setup_logger('SystemExecutor')
        self.c_lib = c_lib
        
        # Setup system command functions
        self._setup_system_functions()
        
        self.logger.info("System executor initialized")
    
    def _setup_system_functions(self):
        """Setup C function signatures for system commands"""
        try:
            # Volume functions
            self.c_lib.system_volume_up.argtypes = []
            self.c_lib.system_volume_up.restype = ctypes.c_int
            
            self.c_lib.system_volume_down.argtypes = []
            self.c_lib.system_volume_down.restype = ctypes.c_int
            
            self.c_lib.system_volume_mute.argtypes = []
            self.c_lib.system_volume_mute.restype = ctypes.c_int
            
            # Brightness functions
            self.c_lib.system_brightness_up.argtypes = []
            self.c_lib.system_brightness_up.restype = ctypes.c_int
            
            self.c_lib.system_brightness_down.argtypes = []
            self.c_lib.system_brightness_down.restype = ctypes.c_int
            
            # Power functions
            self.c_lib.system_sleep.argtypes = []
            self.c_lib.system_sleep.restype = ctypes.c_int
            
            self.c_lib.system_shutdown.argtypes = []
            self.c_lib.system_shutdown.restype = ctypes.c_int
            
            self.c_lib.system_restart.argtypes = []
            self.c_lib.system_restart.restype = ctypes.c_int
            
        except AttributeError as e:
            self.logger.error(f"Missing system function in C library: {e}")
            raise Exception("Incomplete C library - recompile with all system functions")
    
    def execute(self, subcategory, action):
        """
        Execute system command
        
        Args:
            subcategory: 'volume', 'brightness', 'power', etc.
            action: 'up', 'down', 'mute', etc.
        
        Returns:
            {'success': bool, 'error': str (if failed)}
        """
        self.logger.info(f"Executing system command: {subcategory}.{action}")
        
        try:
            # Map to C function
            function_name = f"system_{subcategory}_{action}"
            
            if not hasattr(self.c_lib, function_name):
                return {
                    'success': False,
                    'error': f"System function '{function_name}' not found in C library"
                }
            
            # Call C function
            c_function = getattr(self.c_lib, function_name)
            result = c_function()
            
            if result != 0:
                error_msg = self._get_error_message(result)
                self.logger.error(f"System command failed: {error_msg}")
                return {
                    'success': False,
                    'error': error_msg
                }
            
            self.logger.info(f"System command successful: {subcategory}.{action}")
            return {'success': True}
            
        except Exception as e:
            self.logger.error(f"System execution error: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def _get_error_message(self, error_code):
        """Map error codes to messages"""
        error_map = {
            -1: "Administrator permissions required",
            -2: "System command not supported on this OS",
            -3: "Hardware not found or not accessible",
            -4: "Operation failed"
        }
        return error_map.get(error_code, f"Unknown error (code: {error_code})")
