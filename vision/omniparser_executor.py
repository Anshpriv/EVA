"""
OmniParser Executor - STRICT MODE (imports from util/utils.py)
"""
import logging
import sys
from pathlib import Path

logger = logging.getLogger("OmniParserExecutor")


# ===========================
# ✅ ADDITION: ROLE INFERENCE
# ===========================
def infer_role_from_bbox(x1, y1, x2, y2, confidence):
    width = x2 - x1
    height = y2 - y1

    # Heuristic UI role inference
    if width > 250 and height < 80:
        return "input"
    if width < 120 and height < 120:
        return "icon"
    if confidence > 0.45:
        return "button"
    return "clickable"


class OmniParserExecutor:
    """OmniParser executor - MUST work or crash"""
    
    def __init__(self):
        """Initialize OmniParser - MUST succeed"""
        try:
            logger.info("Loading OmniParser (STRICT MODE)...")
            
            eva_root = Path(__file__).parent.parent
            util_folder = eva_root / "util"

            if not util_folder.exists():
                raise FileNotFoundError(f"CRITICAL: util/ folder not found at {util_folder}")

            if str(util_folder) not in sys.path:
                sys.path.insert(0, str(util_folder))

            logger.info(f"Added to sys.path: {util_folder}")

            import importlib.util
            utils_file = util_folder / "utils.py"

            if not utils_file.exists():
                raise FileNotFoundError(f"CRITICAL: utils.py not found at {utils_file}")

            spec = importlib.util.spec_from_file_location("omni_utils", utils_file)
            omni_utils = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(omni_utils)

            get_yolo_model = omni_utils.get_yolo_model
            check_ocr_box = omni_utils.check_ocr_box

            import torch
            from PIL import Image
            from paddleocr import PaddleOCR

            weights_path = eva_root / "weights"
            if not weights_path.exists():
                raise FileNotFoundError("CRITICAL: weights folder missing")

            device = 'cuda' if torch.cuda.is_available() else 'cpu'
            icon_model_path = weights_path / "icon_detect" / "best.pt"

            if not icon_model_path.exists():
                icon_model_path = weights_path / "icon_detect" / "model.pt"

            if not icon_model_path.exists():
                raise FileNotFoundError("CRITICAL: YOLO model missing")

            self.som_model = get_yolo_model(model_path=str(icon_model_path))
            self.ocr_model = PaddleOCR(use_angle_cls=False, lang='en')
            self.device = device

            logger.info("✅ OmniParser fully initialized")

        except Exception as e:
            logger.critical(f"❌ OmniParser initialization FAILED: {e}")
            raise RuntimeError(e)

    def parse_screen(self, screenshot_path, user_command):
        """Parse screenshot with robust error handling - MUST work"""
        try:
            from PIL import Image
            import numpy as np

            logger.info(f"📸 Parsing: {screenshot_path}")

            image = Image.open(screenshot_path)
            width, height = image.size

            elements = []
            element_id = 1

            # ===========================
            # YOLO DETECTION
            # ===========================
            results = self.som_model.predict(
                image,
                conf=0.15,
                device=self.device,
                verbose=False
            )

            for box in results[0].boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                center_x = int((x1 + x2) / 2)
                center_y = int(y1 + (y2 - y1) * 0.65)
                conf = float(box.conf[0])

                role = infer_role_from_bbox(x1, y1, x2, y2, conf)

                elements.append({
                    "id": element_id,
                    "label": f"UI Element {element_id}",
                    "x": center_x,
                    "y": center_y,
                    "confidence": conf,
                    "type": "clickable",
                    "role": role,
                    "semantic": role,
                    "bbox": [int(x1), int(y1), int(x2), int(y2)]
                })
                element_id += 1

            # ===========================
            # OCR DETECTION + MERGE
            # ===========================
            img_array = np.array(image)

            try:
                ocr_result = self.ocr_model.ocr(img_array)
            except Exception:
                ocr_result = None

            if ocr_result and ocr_result[0]:
                for line in ocr_result[0]:
                    try:
                        bbox = line[0]
                        text_data = line[1]

                        if isinstance(text_data, (list, tuple)):
                            text = str(text_data[0])
                            conf = float(text_data[1])
                        else:
                            continue

                        if not text.strip():
                            continue

                        x_coords = [p[0] for p in bbox]
                        y_coords = [p[1] for p in bbox]

                        cx = int(sum(x_coords) / len(x_coords))
                        cy = int(sum(y_coords) / len(y_coords))

                        # Attach OCR text to nearest clickable element
                        attached = False

                        for elem in elements:
                            ex1, ey1, ex2, ey2 = elem["bbox"]
                            if ex1 <= cx <= ex2 and ey1 <= cy <= ey2:
                                elem["label"] = text[:50]
                                elem["semantic"] = "text_button"
                                elem["confidence"] = max(elem["confidence"], conf)
                                attached = True
                                break

                        if not attached:
                            elements.append({
                                "id": element_id,
                                "label": f"Text: {text[:50]}",
                                "x": cx,
                                "y": cy,
                                "confidence": conf,
                                "type": "text",
                                "role": "text",
                                "semantic": "text",
                                "bbox": [...]
                            })
                            element_id += 1


                    except Exception:
                        continue

            # ===========================
            # FINAL NORMALIZATION
            # ===========================
            for elem in elements:
                elem.setdefault("role", elem.get("type", "unknown"))
                elem.setdefault("semantic", elem.get("label", "unknown"))

            logger.info(f"✅ TOTAL ELEMENTS: {len(elements)}")

            return {
                "elements": elements,
                "total": len(elements),
                "resolution": f"{width}x{height}"
            }

        except Exception as e:
            logger.critical(f"❌ OmniParser parse failed: {e}", exc_info=True)
            raise RuntimeError(e)
