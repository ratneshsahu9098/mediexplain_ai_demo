"""Tests for OCR render-resolution selection on scanned PDF pages."""

from __future__ import annotations

import pymupdf
from PIL import Image

from app.config import settings
from services import pdf_extractor


def _page_with_image(tmp_path, image_size=(1700, 460), page_size=(850, 230)):
    source = tmp_path / "scan.png"
    Image.new("RGB", image_size, "white").save(source)

    document = pymupdf.open()
    page = document.new_page(width=page_size[0], height=page_size[1])
    page.insert_image(page.rect, filename=str(source))
    return document, page


def test_render_dpi_caps_at_embedded_image_resolution(tmp_path):
    document, page = _page_with_image(tmp_path)
    try:
        # 1700 px across 850 pt (11.81 in) is ~144 DPI. Rendering at 300 DPI
        # would only upscale the scan and can cause digit misreads.
        assert pdf_extractor._ocr_render_dpi(page) == 144
    finally:
        document.close()


def test_render_dpi_uses_configured_value_without_images():
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    try:
        assert pdf_extractor._ocr_render_dpi(page) == settings.ocr_dpi
    finally:
        document.close()


def test_render_dpi_never_drops_below_minimum(tmp_path):
    document, page = _page_with_image(
        tmp_path, image_size=(120, 80), page_size=(1700, 2200)
    )
    try:
        assert pdf_extractor._ocr_render_dpi(page) == pdf_extractor.MIN_RENDER_DPI
    finally:
        document.close()
