import cv2
import numpy as np
from typing import Optional, Dict
from app.config import PLATE_TARGET_HEIGHT

def correct_perspective_four_point(gray_image: np.ndarray) -> np.ndarray:
    """
    Safely deskews plate crops using minimum area bounding box rotation.
    Avoids aggressive homography warping on tight plate crops.
    """
    return deskew_plate(gray_image)


def deskew_plate(gray_image: np.ndarray) -> np.ndarray:
    """
    Detects plate tilt angle using edge detection and Hough lines,
    and applies an affine rotation to straighten text horizontally.
    """
    h, w = gray_image.shape
    edges = cv2.Canny(gray_image, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=35, minLineLength=w // 3, maxLineGap=10)

    angle = 0.0
    if lines is not None and len(lines) > 0:
        angles = []
        for line in lines:
            x1, y1, x2, y2 = line.ravel()[:4]
            if x2 != x1:
                theta = np.degrees(np.arctan2(y2 - y1, x2 - x1))
                if abs(theta) < 30: # Only correct slight tilts (-30 to +30 deg)
                    angles.append(theta)
        if angles:
            angle = float(np.median(angles))

    if abs(angle) > 1.2:
        center = (w // 2, h // 2)
        rot_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        deskewed = cv2.warpAffine(gray_image, rot_matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return deskewed
    return gray_image

def generate_preprocessing_variants(bgr_image: np.ndarray, target_height: Optional[int] = None) -> Dict[str, np.ndarray]:
    """
    Generates 4 optimized deterministic preprocessing variants for OCR:
    1. 'clahe_grayscale': Standard contrast-limited adaptive equalization (clean/evening).
    2. 'otsu_adaptive': Binarized high-contrast Otsu thresholding (shadows/uneven light).
    3. 'morph_denoised': High-pass morphological gradient + bilateral filter (mud/rain/noise).
    4. 'glare_attenuated': Dynamic gamma adjustment for overexposed headlight bloom.
    """
    if bgr_image is None or bgr_image.size == 0:
        return {}

    tgt_h = max(target_height if target_height is not None else PLATE_TARGET_HEIGHT, 64)
    h, w = bgr_image.shape[:2]

    # 1. Aspect-ratio preserving upscaling using bicubic interpolation
    scaling = tgt_h / float(h) if h > 0 else 1.0
    new_w = max(int(w * scaling), 160)
    resized = cv2.resize(bgr_image, (new_w, tgt_h), interpolation=cv2.INTER_CUBIC)

    # 2. Convert to Grayscale
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

    # 3. 4-point perspective correction followed by Hough deskewing
    rectified = correct_perspective_four_point(gray)
    deskewed = deskew_plate(rectified)

    # --- Variant 1: CLAHE Grayscale ---
    clahe = cv2.createCLAHE(clipLimit=2.8, tileGridSize=(8, 8))
    v1_clahe = clahe.apply(deskewed)
    v1_clahe = cv2.bilateralFilter(v1_clahe, d=7, sigmaColor=45, sigmaSpace=45)

    # --- Variant 2: Otsu Adaptive Binarization ---
    blurred = cv2.GaussianBlur(v1_clahe, (3, 3), 0)
    _, v2_otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)

    # --- Variant 3: Morphological Gradient & Denoised ---
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    morph_grad = cv2.morphologyEx(deskewed, cv2.MORPH_GRADIENT, kernel)
    v3_morph = cv2.addWeighted(v1_clahe, 0.75, morph_grad, 0.25, 0)

    # --- Variant 4: Glare-Attenuated Gamma Mapping ---
    mean_lum = float(np.mean(deskewed))
    gamma = 1.45 if mean_lum > 150 else (0.70 if mean_lum < 75 else 1.0)
    inv_gamma = 1.0 / gamma
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype("uint8")
    v4_gamma = cv2.LUT(deskewed, table)
    v4_glare = clahe.apply(v4_gamma)

    return {
        "clahe_grayscale": v1_clahe,
        "otsu_adaptive": v2_otsu,
        "morph_denoised": v3_morph,
        "glare_attenuated": v4_glare
    }

def rectify_plate(bgr_image: np.ndarray) -> Optional[np.ndarray]:
    """
    Finds the plate's bright rectangular background inside a loose crop, then rotates
    and crops it so the characters are level and fill the image. Returns None when no
    convincing plate rectangle is found (the caller then keeps the original crop).
    """
    if bgr_image is None or bgr_image.size == 0 or len(bgr_image.shape) != 3:
        return None
    h, w = bgr_image.shape[:2]
    if h < 12 or w < 30:
        return None
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    # Close the gaps left by dark characters so the plate is one solid blob
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, w // 12) | 1, max(3, h // 6) | 1))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best, best_area = None, 0.0
    for c in contours:
        (cx, cy), (rw, rh), ang = cv2.minAreaRect(c)
        if rw < rh:
            rw, rh = rh, rw
            ang = ang + 90.0
        if rh <= 0:
            continue
        area = rw * rh
        if not (2.0 <= rw / rh <= 6.5) or area < 0.20 * w * h:
            continue
        if area > best_area:
            best, best_area = ((cx, cy), (rw, rh), ang), area
    if best is None:
        return None
    (cx, cy), (rw, rh), ang = best
    if ang > 45:
        ang -= 180
    if abs(ang) > 30:
        return None
    rot = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
    rotated = cv2.warpAffine(bgr_image, rot, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    x1, y1 = int(max(0, cx - rw / 2)), int(max(0, cy - rh / 2))
    x2, y2 = int(min(w, cx + rw / 2)), int(min(h, cy + rh / 2))
    out = rotated[y1:y2, x1:x2]
    if out.size == 0 or out.shape[0] < 10 or out.shape[1] < 25:
        return None
    return out


def generate_upscaled_variants(bgr_image: np.ndarray, heights=(96, 128), prefix: str = "") -> Dict[str, np.ndarray]:
    """
    Larger, lightly processed grayscale variants. EasyOCR reads small CCTV plate crops
    (often only 30-45 px tall) much more reliably once they are upscaled to ~100 px,
    and heavy filtering at that size tends to erase thin strokes, so these stay simple.
    """
    if bgr_image is None or bgr_image.size == 0:
        return {}
    h, w = bgr_image.shape[:2]
    if h == 0:
        return {}
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY) if len(bgr_image.shape) == 3 else bgr_image
    out: Dict[str, np.ndarray] = {}
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    for tgt_h in heights:
        s = tgt_h / float(h)
        up = cv2.resize(gray, (max(int(w * s), 1), tgt_h), interpolation=cv2.INTER_CUBIC)
        out[f"{prefix}gray_{tgt_h}"] = up
        padded = cv2.copyMakeBorder(up, 10, 10, 10, 10, cv2.BORDER_REPLICATE)
        out[f"{prefix}clahe_pad_{tgt_h}"] = clahe.apply(padded)
    return out


def preprocess_plate_image(bgr_image: np.ndarray, target_height: Optional[int] = None) -> np.ndarray:
    """
    Backward-compatible primary preprocessor returning the primary CLAHE variant.
    """
    variants = generate_preprocessing_variants(bgr_image, target_height)
    if "clahe_grayscale" in variants:
        return variants["clahe_grayscale"]
    return bgr_image

