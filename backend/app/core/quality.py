import cv2
import numpy as np
from typing import Tuple, Dict, Any, Optional
from app.config import (
    PLATE_MIN_WIDTH,
    PLATE_MIN_HEIGHT,
    SHARPNESS_THRESHOLD,
    CONTRAST_THRESHOLD_MIN_STD,
    PLATE_ASPECT_RATIO_MIN,
    PLATE_ASPECT_RATIO_MAX,
)

def evaluate_plate_quality(
    image: np.ndarray,
    min_width: Optional[int] = None,
    min_height: Optional[int] = None,
    min_sharpness: Optional[float] = None,
    min_contrast: Optional[float] = None,
    min_ar: Optional[float] = None,
    max_ar: Optional[float] = None
) -> Tuple[bool, Dict[str, Any]]:
    """
    Evaluates license plate crop quality based on dimensions, aspect ratio,
    sharpness (Laplacian variance), and contrast.
    """
    if image is None or image.size == 0:
        return False, {"error": "Empty image", "sharpness": 0.0, "is_blurry": True}

    w_limit = min_width if min_width is not None else PLATE_MIN_WIDTH
    h_limit = min_height if min_height is not None else PLATE_MIN_HEIGHT
    sharpness_limit = min_sharpness if min_sharpness is not None else SHARPNESS_THRESHOLD
    contrast_limit = min_contrast if min_contrast is not None else CONTRAST_THRESHOLD_MIN_STD
    ar_min = min_ar if min_ar is not None else PLATE_ASPECT_RATIO_MIN
    ar_max = max_ar if max_ar is not None else PLATE_ASPECT_RATIO_MAX

    h, w = image.shape[:2]

    # 1. Size / Resolution check
    if w < w_limit or h < h_limit:
        return False, {
            "passed": False,
            "reason": f"Too small ({w}x{h}, min {w_limit}x{h_limit})",
            "dimensions": (w, h),
            "sharpness": 0.0
        }

    # 2. Aspect Ratio check (Indian plates are roughly 2.0 to 5.5)
    aspect_ratio = w / float(h)
    if aspect_ratio < ar_min or aspect_ratio > ar_max:
        return False, {
            "passed": False,
            "reason": f"Invalid aspect ratio ({aspect_ratio:.2f})",
            "aspect_ratio": aspect_ratio,
            "sharpness": 0.0
        }

    # 3. Grayscale conversion for variance calculation
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image

    # 4. Sharpness using Laplacian variance
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    is_blurry = laplacian_var < sharpness_limit

    # 5. Contrast check
    contrast = float(np.std(gray))
    is_low_contrast = contrast < contrast_limit

    passed = (not is_blurry) and (not is_low_contrast)

    return passed, {
        "passed": passed,
        "sharpness": round(laplacian_var, 2),
        "is_blurry": is_blurry,
        "contrast": round(contrast, 2),
        "is_low_contrast": is_low_contrast,
        "aspect_ratio": round(aspect_ratio, 2),
        "dimensions": (w, h)
    }
