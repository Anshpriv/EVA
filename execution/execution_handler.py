from execution.executor_bridge import ExecutorBridge
from utils.logger import setup_logger
import time


class ExecutionHandler:
    """
    ExecutionHandler (DETERMINISTIC MODE)

    ⚠️ IMPORTANT:
    - This class MUST NOT do any vision
    - All screen analysis happens in ActionRouter
    - This class ONLY executes steps
    """

    def __init__(self):
        self.logger = setup_logger('ExecutionHandler')
        self.executor_bridge = ExecutorBridge()

    def execute_steps(self, steps):
        """
        Executes a list of steps deterministically.
        No vision, no AI, no guessing.
        """
        self.logger.info("▶ Starting execution of steps...")

        for i, step in enumerate(steps):
            description = step.get("description", "")
            action_type = step.get("action_type")
            parameters = step.get("parameters", {})

            self.logger.info(f"→ Step {i + 1}/{len(steps)}: {description}")

            # ===== WAIT =====
            if action_type == "WAIT":
                duration = parameters.get("duration", 1)
                time.sleep(float(duration))
                continue

            # ===== EXECUTE ACTION =====
            try:
                result = self.executor_bridge.execute_action(
                    action_type=action_type,
                    coordinates={},
                    parameters=parameters
                )

                if isinstance(result, dict) and not result.get("success", True):
                    self.logger.error(f"❌ Step failed: {result.get('error')}")
                    return result

            except Exception as e:
                self.logger.error(f"❌ Execution error at step {i + 1}: {e}")
                return {"success": False, "error": str(e)}

        self.logger.info("✅ Finished executing steps successfully.")
        return {"success": True}
