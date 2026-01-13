import logging
import json
import re
import google.generativeai as genai
from difflib import SequenceMatcher

logger = logging.getLogger("ScreenAnalyzer")


class ScreenAnalyzer:
    """Gemini-based screen understanding and coordinate selection"""

    def __init__(self, api_key):
        self.logger = logging.getLogger("ScreenAnalyzer")
        genai.configure(api_key=api_key)

        models_to_try = [
            "models/gemini-flash-latest",
            "models/gemini-pro-latest",
            "models/gemini-2.0-flash",
        ]

        self.model = None
        for model_name in models_to_try:
            try:
                self.model = genai.GenerativeModel(model_name)
                self.logger.info(f"✓ Gemini initialized: {model_name}")
                break
            except Exception:
                continue

        if not self.model:
            raise RuntimeError("❌ No usable Gemini model found")

    # --------------------------------------------------
    # BASIC TEXT SIMILARITY
    # --------------------------------------------------

    def _calculate_text_similarity(self, a, b):
        if not a or not b:
            return 0.0
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()

    # --------------------------------------------------
    # PROFILE SAFE CLICK (CRITICAL)
    # --------------------------------------------------

    def _profile_safe_click(self, elem):
        """
        Chrome profile cards are NOT clickable at center.
        The clickable region is LOWER than center.
        """
        bbox = elem.get("bbox")
        if not bbox:
            return elem["x"], elem["y"]

        x1, y1, x2, y2 = bbox
        click_x = int((x1 + x2) / 2)
        click_y = int(y1 + (y2 - y1) * 0.65)

        self.logger.info(
            f"PROFILE HIT FIX: bbox={bbox} -> click=({click_x},{click_y})"
        )

        return click_x, click_y

    # --------------------------------------------------
    # FUZZY MATCH
    # --------------------------------------------------

    def _fuzzy_match_element(self, target, elements, profile_name=None):
        best_match = None
        best_score = 0.0

        search_terms = []
        if profile_name:
            search_terms.append(profile_name.lower())
        search_terms.append(target.lower())

        for elem in elements:
            label = elem.get("label", "").lower()
            confidence = elem.get("confidence", 0)

            for term in search_terms:
                similarity = self._calculate_text_similarity(term, label)
                if term in label or label in term:
                    similarity = max(similarity, 0.9)

                spatial_bonus = 0.1 if elem.get("y", 0) < 300 else 0
                score = similarity * 0.6 + confidence * 0.3 + spatial_bonus

                if score > best_score and score > 0.5:
                    best_score = score
                    best_match = elem

        if not best_match:
            return None

        self.logger.info(
            f"✓ Fuzzy match: '{best_match['label']}' (score {best_score:.2f})"
        )

        if profile_name:
            return self._profile_safe_click(best_match)

        return best_match["x"], best_match["y"]

    # --------------------------------------------------
    # GEMINI ELEMENT SELECTION
    # --------------------------------------------------

    def _gemini_select_element(self, target_label, elements, profile_name=None):
        candidates = sorted(
            elements, key=lambda e: e.get("confidence", 0), reverse=True
        )[:20]

        simplified = [
            {"id": e["id"], "label": e["label"], "confidence": e["confidence"]}
            for e in candidates
        ]

        prompt = f"""
Select the best UI element to click.

TARGET: "{target_label}"
{f"PROFILE_NAME: {profile_name}" if profile_name else ""}

ELEMENTS:
{json.dumps(simplified, indent=2)}

Respond ONLY with JSON:
{{ "id": number }}
"""

        try:
            response = self.model.generate_content(prompt)
            match = re.search(r"\{.*\}", response.text, re.DOTALL)
            if not match:
                return None

            chosen_id = json.loads(match.group()).get("id")
            for elem in elements:
                if elem["id"] == chosen_id:
                    self.logger.info(f"🤖 Gemini selected: {elem['label']}")
                    return elem

        except Exception as e:
            self.logger.error(f"Gemini selection failed: {e}")

        return None

    # --------------------------------------------------
    # MAIN ENTRY
    # --------------------------------------------------

    def select_coordinate(self, elements, target_label, step_context, profile_name=None):
        if not elements:
            return None

        # 1️⃣ Direct profile match
        if profile_name:
            for elem in elements:
                if (
                    profile_name.lower() in elem.get("label", "").lower()
                    and elem.get("confidence", 0) > 0.5
                ):
                    self.logger.info(f"PROFILE DIRECT MATCH: {elem['label']}")
                    return self._profile_safe_click(elem)

        # 2️⃣ Gemini selection
        gemini_elem = self._gemini_select_element(
            target_label, elements, profile_name
        )
        if gemini_elem:
            return (
                self._profile_safe_click(gemini_elem)
                if profile_name
                else (gemini_elem["x"], gemini_elem["y"])
            )

        # 3️⃣ Fuzzy fallback
        fuzzy = self._fuzzy_match_element(target_label, elements, profile_name)
        if fuzzy:
            return fuzzy

        # 4️⃣ Last resort
        best = max(elements, key=lambda e: e.get("confidence", 0))
        return best["x"], best["y"]
