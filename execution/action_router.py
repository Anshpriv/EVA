import logging
import time
import pyautogui
import ctypes
import pygetwindow as gw
from pynput.keyboard import Controller as PyKeyboardController

logger = logging.getLogger("ActionRouter")

# ===============================
# 🔥 DPI AWARE (CRITICAL)
# ===============================
user32 = ctypes.windll.user32
try:
    user32.SetProcessDPIAware()
except Exception:
    pass


class ActionRouter:
    """
    Action Router (STRICT MODE)

    Rules:
    - SCREEN_ANALYSIS = vision ONLY
    - No legacy mouse paths
    - No guessing
    """

    def __init__(self, system_executor, screenshot_handler, screen_analyzer, omniparser):
        self.system_executor = system_executor
        self.screenshot_handler = screenshot_handler
        self.screen_analyzer = screen_analyzer
        self.omniparser = omniparser
        self.py_keyboard = PyKeyboardController()
        logger.info("✓ ActionRouter initialized")

    def execute(self, category, steps, entities, raw_command, classification):
        logger.info(f"Executing {len(steps)} steps for: '{raw_command}'")

        if not steps:
            return {"success": False, "error": "No steps provided"}

        try:
            for i, step in enumerate(steps):
                action_type = step.get("action_type", "").strip().upper()
                params = step.get("parameters", {})
                description = step.get("description", "")

                logger.info(
                    f"→ Step {i + 1}/{len(steps)} | {action_type} | {description}"
                )

                # ===== WAIT =====
                if action_type == "WAIT":
                    time.sleep(float(params.get("duration", 0.5)))
                    continue

                # ===== PRESS_KEY =====
                elif action_type == "PRESS_KEY":
                    key = params.get("key")
                    if not key:
                        continue
                    key = key.lower()
                    if "+" in key:
                        pyautogui.hotkey(*key.split("+"))
                    else:
                        pyautogui.press(key)
                    time.sleep(0.1)
                    continue

                # ===== TYPE_TEXT =====
                elif action_type == "TYPE_TEXT":
                    text = params.get("text")
                    if text:
                        pyautogui.write(str(text), interval=0.05)
                    continue

                # ===== OPEN_APP =====
                elif action_type == "OPEN_APP":
                    app = params.get("app_name")
                    if app:
                        self.system_executor.executor.launch_application(app_name=app)
                        time.sleep(2)
                    continue

                # ===== OPEN_URL =====
                elif action_type == "OPEN_URL":
                    url = params.get("url")
                    if url:
                        self.system_executor.executor.launch_application(url=url)
                        time.sleep(1)
                    continue

                # ===== SYSTEM_ACTION =====
                elif action_type == "SYSTEM_ACTION":
                    action = params.get("action", raw_command)
                    result = self.system_executor.execute_system_command(action)
                    if not result.get("success"):
                        return result
                    continue

                # ===== SET_VOLUME =====
                elif action_type == "SET_VOLUME":
                    self.system_executor.set_volume(int(params.get("level", 50)))
                    continue

                # ===== SET_BRIGHTNESS =====
                elif action_type == "SET_BRIGHTNESS":
                    self.system_executor.set_brightness(int(params.get("level", 50)))
                    continue

                # ===== FOCUS_WINDOW =====
                elif action_type == "FOCUS_WINDOW":
                    title = params.get("title")
                    if title:
                        self.system_executor.executor.focus_window_by_title(title)
                        time.sleep(0.3)
                    continue

                # =====================================================
                # ===== SCREEN_ANALYSIS (FIXED & CORRECT) =====
                # =====================================================
                elif action_type == "SCREEN_ANALYSIS":
                    target = params.get("target") or description
                    logger.info(f"👁️ Vision: searching for '{target}'")

                    screenshot_path = self.screenshot_handler.capture()
                    if not screenshot_path:
                        return {"success": False, "error": "Screenshot failed"}

                    parse_result = self.omniparser.parse_screen(
                        screenshot_path, raw_command
                    )
                    elements = parse_result.get("elements", [])

                    if not elements:
                        return {"success": False, "error": "No elements detected"}

                    profile_name = params.get("profile_name") or (
                        entities or {}
                    ).get("profile_name")

                    coordinate = self.screen_analyzer.select_coordinate(
                        elements,
                        target,
                        step,
                        profile_name=profile_name,
                    )

                    if not coordinate:
                        return {
                            "success": False,
                            "error": f"Vision failed to find '{target}'",
                        }

                    # ===============================
                    # 🔥 GET CHROME WINDOW RECT (BEFORE SCALING)
                    # ===============================
                    chrome_windows = gw.getWindowsWithTitle("Chrome")
                    if not chrome_windows:
                        logger.warning(
                            "Chrome window not found, using full screen fallback"
                        )
                        win_x = 0
                        win_y = 0
                        win_w, win_h = pyautogui.size()
                    else:
                        chrome = chrome_windows[0]
                        win_x, win_y = chrome.left, chrome.top
                        win_w, win_h = chrome.width, chrome.height

                    logger.info(
                        f"WINDOW RECT: x={win_x}, y={win_y}, w={win_w}, h={win_h}"
                    )

                    # ===============================
                    # 🔥 IMAGE → WINDOW → SCREEN
                    # ===============================
                    resolution = parse_result.get("resolution")
                    img_w, img_h = map(int, resolution.split("x"))

                    x_img, y_img = coordinate

                    x_window = int(x_img * (win_w / img_w))
                    y_window = int(y_img * (win_h / img_h))

                    x_screen = win_x + x_window
                    y_screen = win_y + y_window

                    logger.info(
                        f"COORD MAP: img({x_img},{y_img}) "
                        f"→ window({x_window},{y_window}) "
                        f"→ screen({x_screen},{y_screen})"
                    )

                    self.system_executor.executor.execute_action(
                        "MOUSE_CLICK",
                        {"x": x_screen, "y": y_screen},
                        {"button": "left"}
                    )

                    logger.info(f"✅ Vision clicked at ({x_screen}, {y_screen})")
                    time.sleep(0.2)
                    continue

                else:
                    logger.warning(f"Unknown action_type: {action_type}")

            return {"success": True}

        except Exception as e:
            logger.error(f"❌ ActionRouter failed: {e}", exc_info=True)
            return {"success": False, "error": str(e)}
