"""Page classifier: digital / hybrid / scan.

Feature-based heuristics over the PyMuPDF page object. All features are
returned alongside the label so thresholds can be calibrated against a
labeled golden set later.
"""

from __future__ import annotations

import re

import fitz

from .models import PageType

# Thresholds (calibrate on golden set)
MIN_TEXT_CHARS = 120          # below this the text layer is considered absent
GARBAGE_RATIO_MAX = 0.35      # share of non-word chars above which layer is junk
IMAGE_COVERAGE_SCAN = 0.65    # single big image covering the page => scan
IMAGE_COVERAGE_HYBRID = 0.15  # notable image area => hybrid

_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]")


def page_features(page: fitz.Page) -> dict[str, float]:
    text = page.get_text()
    area = max(page.rect.width * page.rect.height, 1.0)

    img_area = 0.0
    for img in page.get_image_info():
        r = fitz.Rect(img["bbox"])
        img_area += abs(r.width * r.height)

    n_chars = len(text)
    garbage = 0.0
    if n_chars:
        word_chars = sum(1 for c in text if _WORD_RE.match(c) or c.isspace())
        garbage = 1.0 - word_chars / n_chars

    return {
        "n_chars": float(n_chars),
        "chars_per_area": n_chars / area * 1000,
        "image_coverage": min(img_area / area, 1.0),
        "garbage_ratio": garbage,
        "n_images": float(len(page.get_images())),
    }


def classify_page(page: fitz.Page) -> tuple[PageType, dict[str, float]]:
    f = page_features(page)

    no_text = f["n_chars"] < MIN_TEXT_CHARS
    junk_text = f["garbage_ratio"] > GARBAGE_RATIO_MAX

    if (no_text or junk_text) and f["image_coverage"] > IMAGE_COVERAGE_SCAN:
        return PageType.SCAN, f
    if no_text and f["n_images"] > 0:
        # text-less page with images but low coverage: likely scan fragments
        return PageType.SCAN, f
    if f["image_coverage"] > IMAGE_COVERAGE_HYBRID:
        return PageType.HYBRID, f
    return PageType.DIGITAL, f
