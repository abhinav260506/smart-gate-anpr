import logging
import re
import numpy as np
from typing import Tuple, Optional, List, Dict, Any

logger = logging.getLogger(__name__)

class OCREngine:
    """
    Unified OCR Engine supporting EasyOCR with GPU/CPU acceleration,
    character allowlist, and fallback mechanisms.
    """
    def __init__(self):
        self._easyocr_reader = None
        self._tried_loading = False

    def _get_easyocr_reader(self):
        if not self._tried_loading:
            self._tried_loading = True
            try:
                import torch
                import easyocr
                use_gpu = torch.cuda.is_available()
                logger.info(f"Initializing EasyOCR reader (GPU={use_gpu})...")
                self._easyocr_reader = easyocr.Reader(['en'], gpu=use_gpu, verbose=False)
                logger.info("EasyOCR initialized successfully.")
            except Exception as e:
                logger.warning(f"EasyOCR not available or failed to load: {e}")
                self._easyocr_reader = None
        return self._easyocr_reader

    _ALLOWLIST = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def _read_words(self, reader, img: np.ndarray, row: Optional[str] = None) -> Tuple[List[str], List[float], List[Dict]]:
        results = reader.readtext(img, allowlist=self._ALLOWLIST, paragraph=False, decoder="greedy")
        words, confs, details = [], [], []
        for bbox, text, conf in sorted(results, key=lambda r: r[0][0][0]):
            clean = re.sub(r"[^A-Za-z0-9]", "", text).upper()
            if not clean:
                continue
            words.append(clean)
            confs.append(float(conf))
            d = {"text": clean, "confidence": float(conf), "bbox": [[int(p[0]), int(p[1])] for p in bbox]}
            if row:
                d["row"] = row
            details.append(d)
        return words, confs, details

    @staticmethod
    def _combine(words: List[str], confs: List[float]) -> Tuple[str, float]:
        if not words:
            return "", 0.0
        total = sum(len(w) for w in words)
        return "".join(words), float(sum(len(w) * c for w, c in zip(words, confs)) / total)

    def recognize_single_image(self, img_variant: np.ndarray) -> Tuple[str, float, List[Dict]]:
        """
        Runs EasyOCR on a single 2D or 3D image array.
        Handles both single-line and two-row stacked plates: squarish crops are read both
        as one line and as two stacked rows, and the reading that forms a valid Indian
        plate (or, failing that, has higher confidence) wins. Loose crops of single-row
        plates are squarish too, so the split is no longer assumed.
        """
        if img_variant is None or img_variant.size == 0:
            return "", 0.0, []

        reader = self._get_easyocr_reader()
        if reader is None:
            return "", 0.0, []

        try:
            from app.core.normalizer import validate_and_normalize_plate

            h, w = img_variant.shape[:2]
            aspect_ratio = w / float(h) if h > 0 else 1.0

            words, confs, details = self._read_words(reader, img_variant)
            single_text, single_conf = self._combine(words, confs)
            options = [(single_text, single_conf, details)]

            if aspect_ratio < 2.2 and h >= 40:
                split_y = int(h * 0.45)
                tw, tc, td = self._read_words(reader, img_variant[0:split_y, :], row="top")
                bw, bc, bd = self._read_words(reader, img_variant[split_y:, :], row="bottom")
                two_text, two_conf = self._combine(tw + bw, tc + bc)
                if two_text:
                    options.append((two_text, two_conf, td + bd))

            def rank(opt):
                text, conf, _ = opt
                valid = bool(text) and validate_and_normalize_plate(text).get("is_valid", False)
                return (valid, conf)

            best_text, best_conf, best_details = max(options, key=rank)
            return best_text, float(best_conf), best_details

        except Exception as e:
            logger.error(f"Error during OCR recognition: {e}")
            return "", 0.0, []

    # Order matters: cheap, usually-good variants first so we can stop early.
    # rect_* variants exist only when the plate rectangle could be found and straightened.
    VARIANT_ORDER = (
        "rect_gray_96", "clahe_grayscale", "gray_96", "rect_clahe_pad_96", "clahe_pad_96",
        "rect_gray_128", "gray_128", "otsu_adaptive", "glare_attenuated", "morph_denoised",
        "clahe_pad_128", "rect_clahe_pad_128",
    )
    EARLY_STOP_CONFIDENCE = 0.80

    def recognize_plate_multi_variant(self, bgr_crop: np.ndarray) -> Dict[str, Any]:
        """
        Multi-variant OCR with agreement voting.

        Each preprocessing variant (several contrast treatments and upscaled sizes) is read
        separately and normalized to the Indian plate format. Readings that normalize to the
        same *valid* plate are grouped; the group with the most total confidence wins.
        The reported confidence is the best single reading in that group, so agreement
        never inflates confidence beyond what one reading achieved. Invalid-format readings
        are only used when no variant produced a valid plate.

        Stops early once two variants agree on a valid plate (or one is near-certain),
        to keep CPU cost down. The raw OCR text of the winning reading is preserved.
        """
        from app.core.preprocessor import generate_preprocessing_variants, generate_upscaled_variants, rectify_plate
        from app.core.normalizer import validate_and_normalize_plate

        empty = {"raw_ocr": "", "confidence": 0.0, "preprocessing_method": "none",
                 "details": [], "all_variants": {}, "normalized": "", "agreement": 0}
        if bgr_crop is None or bgr_crop.size == 0:
            return empty

        # If already single-channel grayscale, read it directly
        if len(bgr_crop.shape) == 2 or bgr_crop.shape[2] == 1:
            raw_text, conf, details = self.recognize_single_image(bgr_crop)
            return {
                "raw_ocr": raw_text,
                "confidence": conf,
                "preprocessing_method": "grayscale_direct",
                "details": details,
                "all_variants": {"grayscale_direct": {"raw_ocr": raw_text, "confidence": conf}},
                "normalized": validate_and_normalize_plate(raw_text)["normalized"] if raw_text else "",
                "agreement": 1 if raw_text else 0,
            }

        variants = dict(generate_preprocessing_variants(bgr_crop))
        variants.update(generate_upscaled_variants(bgr_crop))
        rectified = rectify_plate(bgr_crop)
        if rectified is not None:
            variants.update(generate_upscaled_variants(rectified, prefix="rect_"))

        candidates: Dict[str, Dict[str, Any]] = {}
        groups: Dict[str, List[Dict[str, Any]]] = {}

        for method_name in self.VARIANT_ORDER:
            img = variants.get(method_name)
            if img is None:
                continue
            raw_t, conf_v, det_v = self.recognize_single_image(img)
            reading = {"method": method_name, "raw_ocr": raw_t, "confidence": float(conf_v), "details": det_v}
            norm = validate_and_normalize_plate(raw_t) if raw_t else None
            reading["normalized"] = norm["normalized"] if norm else ""
            reading["is_valid"] = bool(norm and norm.get("is_valid"))
            candidates[method_name] = {"raw_ocr": raw_t, "confidence": float(conf_v),
                                       "normalized": reading["normalized"], "is_valid": reading["is_valid"]}
            if reading["is_valid"]:
                groups.setdefault(reading["normalized"], []).append(reading)
                g = groups[reading["normalized"]]
                if (len(g) >= 2 and max(r["confidence"] for r in g) >= self.EARLY_STOP_CONFIDENCE) or conf_v >= 0.92:
                    break

        if groups:
            plate, readings = max(groups.items(), key=lambda kv: sum(r["confidence"] for r in kv[1]))
            best = max(readings, key=lambda r: r["confidence"])
            agreement = len(readings)
        else:
            # No valid-format reading: fall back to best length-weighted raw reading
            pool = [dict(r, method=m) for m, r in candidates.items() if r["raw_ocr"]]
            if not pool:
                return dict(empty, all_variants=candidates)
            best = max(pool, key=lambda r: r["confidence"] * 0.7 + (0.3 if 8 <= len(r["raw_ocr"]) <= 11 else 0.12))
            best.setdefault("details", [])
            plate = best["normalized"]
            agreement = 1

        return {
            "raw_ocr": best["raw_ocr"],
            "confidence": max(0.0, float(best["confidence"])),
            "preprocessing_method": best["method"],
            "details": best.get("details", []),
            "all_variants": candidates,
            "normalized": plate,
            "agreement": agreement,
        }


    def recognize_plate(self, plate_crop: np.ndarray) -> Tuple[str, float, List[Dict]]:
        """
        Backward-compatible interface for pipeline integration.
        Calls the multi-variant engine and returns (raw_ocr, confidence, details).
        """
        res = self.recognize_plate_multi_variant(plate_crop)
        return res["raw_ocr"], res["confidence"], res["details"]

# Global singleton instance
ocr_engine = OCREngine()

