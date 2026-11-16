"""PDF text extraction with OCR fallback, using PyMuPDF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.config import settings
from services import ocr_engine
from services.errors import ProcessingError

MIN_SELECTABLE_CHARS = 30
MIN_RENDER_DPI = 72


def _ocr_render_dpi(page: pymupdf.Page) -> int:
    """Pick a render DPI without upscaling a scanned page beyond its source.

    Rendering a 144 DPI scan at 300 DPI adds no information and can make
    Tesseract misread digits (for example ``70-99`` becoming ``/0-99``), so
    cap the render resolution at the embedded image's native resolution.
    """
    target = settings.ocr_dpi
    try:
        image_widths = [
            int(info.get("width", 0))
            for info in page.get_image_info()
            if info.get("width")
        ]
    except Exception:  # noqa: BLE001 - malformed page metadata
        return target
    if not image_widths or page.rect.width <= 0:
        return target

    native_dpi = max(image_widths) / (page.rect.width / 72)
    return max(MIN_RENDER_DPI, min(target, int(native_dpi)))


@dataclass
class PageText:
    page_number: int
    text: str
    used_ocr: bool


@dataclass
class PdfExtraction:
    pages: list[PageText]
    page_count: int
    method: str  # text | ocr | mixed


def extract_pdf(path: Path) -> PdfExtraction:
    try:
        document = pymupdf.open(path)
    except Exception as exc:
        raise ProcessingError(f"Could not open the PDF: {exc}") from exc

    try:
        page_count = document.page_count
        if page_count == 0:
            raise ProcessingError("The PDF contains no pages.")
        if page_count > settings.max_pdf_pages:
            raise ProcessingError(
                f"The PDF has {page_count} pages, which exceeds the "
                f"{settings.max_pdf_pages}-page limit."
            )

        pages: list[PageText] = []
        for index, page in enumerate(document):
            text = page.get_text("text") or ""
            if len(text.strip()) >= MIN_SELECTABLE_CHARS:
                pages.append(PageText(index + 1, text, False))
                continue

            # Image-only page: render and OCR it.
            pixmap = page.get_pixmap(dpi=_ocr_render_dpi(page), alpha=False)
            text = ocr_engine.image_bytes_to_text(pixmap.tobytes("png"))
            pages.append(PageText(index + 1, text, True))

        ocr_pages = sum(1 for p in pages if p.used_ocr)
        if ocr_pages == 0:
            method = "text"
        elif ocr_pages == len(pages):
            method = "ocr"
        else:
            method = "mixed"

        return PdfExtraction(pages=pages, page_count=page_count, method=method)
    finally:
        document.close()


def extract_image(path: Path, rotation: int = 0) -> PdfExtraction:
    text = ocr_engine.image_file_to_text(path, rotation=rotation)
    return PdfExtraction(
        pages=[PageText(1, text, True)],
        page_count=1,
        method="ocr",
    )
