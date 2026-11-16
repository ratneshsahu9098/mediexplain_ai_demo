"""Tests for image pre-processing before OCR."""

from __future__ import annotations

from io import BytesIO

from PIL import Image

from services import ocr_engine


def _roundtrip(image: Image.Image, image_format: str, **save_kwargs) -> Image.Image:
    buffer = BytesIO()
    image.save(buffer, format=image_format, **save_kwargs)
    buffer.seek(0)
    return Image.open(buffer)


def test_prepare_applies_exif_orientation():
    image = Image.new("RGB", (3000, 1500), "white")
    exif = Image.Exif()
    exif[274] = 6  # Rotate 90° clockwise when displayed.
    loaded = _roundtrip(image, "JPEG", exif=exif)

    prepared = ocr_engine._prepare(loaded)

    assert prepared.size == (1500, 3000)


def test_prepare_flattens_transparent_png_onto_white():
    image = Image.new("RGBA", (1400, 700), (0, 0, 0, 0))
    loaded = _roundtrip(image, "PNG")

    prepared = ocr_engine._prepare(loaded)

    # A fully transparent image must become white, not black.
    assert prepared.getextrema() == (255, 255)


def test_ocr_text_and_confidence_rebuilds_lines(monkeypatch):
    fake_data = {
        "text": ["Hemoglobin", "11.2", "", "WBC"],
        "conf": ["95", "90", "-1", "80"],
        "block_num": [1, 1, 1, 1],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 1, 1, 2],
    }
    monkeypatch.setattr(
        ocr_engine.pytesseract, "image_to_data", lambda *args, **kwargs: fake_data
    )

    text, confidence = ocr_engine._ocr_text_and_confidence(
        Image.new("L", (100, 50), "white")
    )

    assert text == "Hemoglobin 11.2\nWBC"
    assert confidence == (95 + 90 + 80) / 3


def test_image_file_to_text_uses_best_orientation(monkeypatch, tmp_path):
    path = tmp_path / "sideways.png"
    Image.new("RGB", (400, 200), "white").save(path)

    monkeypatch.setattr(ocr_engine, "is_available", lambda: True)
    calls: list[int] = []

    def fake_ocr(image, rotation=0):
        calls.append(rotation)
        return {
            0: ("sideways garbage", 44.0),
            90: ("upright report text", 94.0),
            180: ("upside down", 20.0),
            270: ("other sideways", 30.0),
        }[rotation]

    monkeypatch.setattr(ocr_engine, "_ocr_text_and_confidence", fake_ocr)

    assert ocr_engine.image_file_to_text(path) == "upright report text"
    assert calls == [0, 90, 180, 270]


def test_image_file_to_text_skips_rotation_when_confident(monkeypatch, tmp_path):
    path = tmp_path / "upright.png"
    Image.new("RGB", (400, 200), "white").save(path)

    monkeypatch.setattr(ocr_engine, "is_available", lambda: True)
    calls: list[int] = []

    def fake_ocr(image, rotation=0):
        calls.append(rotation)
        return "upright report text", 95.0

    monkeypatch.setattr(ocr_engine, "_ocr_text_and_confidence", fake_ocr)

    assert ocr_engine.image_file_to_text(path) == "upright report text"
    assert calls == [0]
