"""Tesseract OCR wrapper with availability detection and basic pre-processing."""

from __future__ import annotations

import logging
import shutil
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from app.config import settings
from services.errors import OcrUnavailableError

logger = logging.getLogger(__name__)

try:  # pragma: no cover - import guard only
    import pytesseract
except Exception:  # pragma: no cover
    pytesseract = None  # type: ignore[assignment]

_WINDOWS_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)

# Below this mean word confidence, the image is probably rotated or unclear;
# try the other right-angle orientations before accepting the text.
MIN_ORIENTATION_CONFIDENCE = 70.0


@lru_cache
def _resolve_tesseract() -> str | None:
    if settings.tesseract_cmd:
        candidate = Path(settings.tesseract_cmd)
        if candidate.exists():
            return str(candidate)
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _WINDOWS_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def is_available() -> bool:
    if pytesseract is None:
        return False
    path = _resolve_tesseract()
    if not path:
        return False
    pytesseract.pytesseract.tesseract_cmd = path
    return True


def _prepare(image: Image.Image) -> Image.Image:
    # Phone cameras often store pixels rotated and rely on the EXIF orientation
    # tag. Tesseract ignores EXIF, so apply the rotation before OCR.
    image = ImageOps.exif_transpose(image)

    # Screenshots and exported PNGs can have a transparent background. Flatten
    # onto white first; otherwise transparency turns into black and hides text.
    if image.mode in {"RGBA", "LA"} or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(background, rgba)

    image = image.convert("L")
    image = ImageOps.autocontrast(image)
    # Upscale small images; Tesseract does poorly on tiny text.
    width, height = image.size
    if width < 1200:
        scale = 1200 / max(width, 1)
        image = image.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
    return image


def _ocr_text_and_confidence(
    image: Image.Image, rotation: int = 0
) -> tuple[str, float]:
    prepared = _prepare(image)
    if rotation % 360:
        # Rotation is clockwise; PIL rotates counter-clockwise.
        prepared = prepared.rotate(-rotation, expand=True, fillcolor=255)

    data = pytesseract.image_to_data(
        prepared, lang="eng", output_type=pytesseract.Output.DICT
    )

    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for index, raw_word in enumerate(data.get("text", [])):
        word = (raw_word or "").strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (KeyError, IndexError, TypeError, ValueError):
            confidence = -1.0
        if confidence >= 0:
            confidences.append(confidence)
        key = (
            data["block_num"][index],
            data["par_num"][index],
            data["line_num"][index],
        )
        lines.setdefault(key, []).append(word)

    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    mean_confidence = (
        sum(confidences) / len(confidences) if confidences else 0.0
    )
    return text, mean_confidence


def image_to_text(image: Image.Image, rotation: int = 0) -> str:
    if not is_available():
        raise OcrUnavailableError(
            "This report appears to be scanned, and Tesseract OCR is not available. "
            "Install Tesseract and set TESSERACT_CMD, or upload a PDF with selectable text."
        )
    prepared = _prepare(image)
    if rotation % 360:
        # Rotation is clockwise; PIL rotates counter-clockwise.
        prepared = prepared.rotate(-rotation, expand=True, fillcolor=255)
    try:
        return pytesseract.image_to_string(prepared, lang="eng")
    except Exception as exc:  # pragma: no cover - depends on local install
        raise OcrUnavailableError(f"OCR failed: {exc}") from exc


def image_bytes_to_text(data: bytes, rotation: int = 0) -> str:
    with Image.open(BytesIO(data)) as image:
        return image_to_text(image, rotation=rotation)


def image_bytes_to_text_and_confidence(
    data: bytes, rotation: int = 0
) -> tuple[str, float]:
    """OCR bytes and also return the mean word confidence (0-100)."""
    if not is_available():
        raise OcrUnavailableError(
            "Tesseract OCR is not available. Install Tesseract and set TESSERACT_CMD, "
            "or type the medicine name instead."
        )
    try:
        with Image.open(BytesIO(data)) as image:
            return _ocr_text_and_confidence(image, rotation=rotation)
    except Exception as exc:  # pragma: no cover - depends on local install
        raise OcrUnavailableError(f"OCR failed: {exc}") from exc


def image_file_to_text(path: Path, rotation: int = 0) -> str:
    if not is_available():
        raise OcrUnavailableError(
            "This report appears to be scanned, and Tesseract OCR is not available. "
            "Install Tesseract and set TESSERACT_CMD, or upload a PDF with selectable text."
        )

    with Image.open(path) as image:
        if rotation % 360:
            text, _ = _ocr_text_and_confidence(image, rotation=rotation)
            return text

        text, confidence = _ocr_text_and_confidence(image, rotation=0)
        logger.info("OCR orientation=0 confidence=%.1f", confidence)
        if confidence >= MIN_ORIENTATION_CONFIDENCE:
            return text

        # Phones usually add an EXIF tag (handled in _prepare), but edited or
        # messaging-app images can be sideways without one. Pick the rotation
        # that Tesseract is most confident about.
        best_text, best_confidence = text, confidence
        best_rotation = 0
        for angle in (90, 180, 270):
            candidate_text, candidate_confidence = _ocr_text_and_confidence(
                image, rotation=angle
            )
            logger.info("OCR orientation=%d confidence=%.1f", angle, candidate_confidence)
            if candidate_confidence > best_confidence:
                best_text = candidate_text
                best_confidence = candidate_confidence
                best_rotation = angle
        if best_rotation:
            logger.info(
                "OCR selected rotation=%d confidence=%.1f", best_rotation, best_confidence
            )
        return best_text
