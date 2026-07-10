"""Figure extraction: save image crops, attach nearby captions."""

from __future__ import annotations

import re
from pathlib import Path

import fitz

from ..models import BBox, Block, BlockType

_CAPTION_RE = re.compile(
    r"^\s*(Fig(?:ure)?\.?|Рис(?:унок)?\.?)\s*\d+", re.IGNORECASE
)

MIN_FIGURE_AREA_PT = 4000  # skip tiny decorative images (~logos, rules)


def _find_caption(page: fitz.Page, img_rect: fitz.Rect) -> str | None:
    """Look for a caption-like text block right below (or above) the image."""
    best, best_dist = None, 60.0  # max distance in points
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        if not _CAPTION_RE.match(text.strip()):
            continue
        if len(text.strip()) > 250:  # a paragraph, not a caption
            continue
        dist = min(abs(y0 - img_rect.y1), abs(img_rect.y0 - y1))
        if dist < best_dist:
            best, best_dist = " ".join(text.split()), dist
    return best


def extract_figures(
    page: fitz.Page, page_num: int, artifacts_dir: Path
) -> list[Block]:
    blocks: list[Block] = []
    seen: list[fitz.Rect] = []

    for i, info in enumerate(page.get_image_info()):
        rect = fitz.Rect(info["bbox"])
        if rect.get_area() < MIN_FIGURE_AREA_PT:
            continue
        # merge duplicates/overlaps (e.g. chart drawn as several images)
        if any(_iou(rect, s) > 0.6 for s in seen):
            continue
        seen.append(rect)

        img_path = artifacts_dir / f"p{page_num}_fig{i}.png"
        try:
            pix = page.get_pixmap(clip=rect, dpi=150)
            pix.save(img_path)
        except Exception:
            img_path = None  # crop failed; keep block with bbox only

        blocks.append(Block(
            block_id=f"p{page_num}_fig{i}",
            type=BlockType.FIGURE,
            page=page_num,
            bbox=BBox.from_tuple(tuple(rect)),
            engine="pymupdf",
            caption=_find_caption(page, rect),
            image_path=str(img_path) if img_path else None,
        ))
    return blocks


def _iou(r1: fitz.Rect, r2: fitz.Rect) -> float:
    inter = (r1 & r2).get_area()
    union = r1.get_area() + r2.get_area() - inter
    return inter / union if union else 0.0
