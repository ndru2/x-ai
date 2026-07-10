"""Native text extraction (PyMuPDF) with formula heuristics and
page-furniture detection (running headers/footers, page numbers)."""

from __future__ import annotations

import re

import fitz

from ..models import BBox, Block, BlockType

# Chars that almost never appear in prose but are common in formulas
_MATH_CHARS = set("=∑∫√≈≤≥±×·−∂Δδαβγηθλμπσφω")
_FORMULA_NUM_RE = re.compile(r"\(\s*\d+\s*\)\s*$")  # trailing "(3)" equation number

_PAGE_NUM_RE = re.compile(r"^\s*(page\s+)?\d{1,4}\s*$", re.IGNORECASE)


def _is_formula(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    math_density = sum(1 for c in stripped if c in _MATH_CHARS) / len(stripped)
    if math_density > 0.04 and ("=" in stripped or math_density > 0.1):
        return True
    return bool(_FORMULA_NUM_RE.search(stripped)) and "=" in stripped


def _is_page_furniture(text: str, bbox: fitz.Rect, page: fitz.Page) -> bool:
    h = page.rect.height
    at_edge = bbox.y1 < h * 0.08 or bbox.y0 > h * 0.92
    if not at_edge:
        return False
    return len(text.strip()) < 120 or bool(_PAGE_NUM_RE.match(text.strip()))


def extract_text_blocks(
    page: fitz.Page, page_num: int, skip_rects: list[fitz.Rect]
) -> list[Block]:
    """Extract text blocks, skipping regions already claimed by tables."""
    blocks: list[Block] = []
    for i, raw in enumerate(page.get_text("blocks")):
        x0, y0, x1, y1, text, _, block_kind = raw
        if block_kind != 0:  # image blocks handled by figures extractor
            continue
        rect = fitz.Rect(x0, y0, x1, y1)
        if any(rect.intersects(sr) and (rect & sr).get_area() > 0.5 * rect.get_area()
               for sr in skip_rects):
            continue
        text = text.strip()
        if not text:
            continue

        if _is_page_furniture(text, rect, page):
            btype = BlockType.PAGE_FURNITURE
        elif _is_formula(text):
            btype = BlockType.FORMULA
        else:
            btype = BlockType.TEXT

        blocks.append(
            Block(
                block_id=f"p{page_num}_txt{i}",
                type=btype,
                page=page_num,
                bbox=BBox.from_tuple((x0, y0, x1, y1)),
                engine="pymupdf",
                text=text,
            )
        )
    return blocks
