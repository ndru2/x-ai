"""Table extraction with two engines and reconciliation.

Both PyMuPDF's find_tables() and pdfplumber extract the same page; results
are matched by bbox overlap and compared cell-by-cell. Agreement raises
confidence; disagreement lowers it and flags the block for review.
"""

from __future__ import annotations

import fitz
import pdfplumber

from ..models import BBox, Block, BlockType, Severity, ValidationIssue


def _norm_cell(c) -> str:
    return " ".join(str(c).split()) if c else ""


def _empty_share(rows: list[list]) -> float:
    cells = [c for row in rows for c in row]
    if not cells:
        return 1.0
    return sum(1 for c in cells if not _norm_cell(c)) / len(cells)


def _cell_agreement(a: list[list], b: list[list]) -> float:
    """Share of matching cells between two row-lists (over the larger grid)."""
    if not a or not b:
        return 0.0
    flat_a = [_norm_cell(c) for row in a for c in row]
    flat_b = [_norm_cell(c) for row in b for c in row]
    n = max(len(flat_a), len(flat_b))
    matches = sum(1 for x, y in zip(flat_a, flat_b) if x == y)
    return matches / n if n else 0.0


def _overlap(b1: tuple, b2: tuple) -> float:
    r1, r2 = fitz.Rect(b1), fitz.Rect(b2)
    inter = (r1 & r2).get_area()
    union = r1.get_area() + r2.get_area() - inter
    return inter / union if union else 0.0


def extract_tables(
    page: fitz.Page, pl_page: pdfplumber.page.Page, page_num: int
) -> tuple[list[Block], list[fitz.Rect]]:
    """Returns table blocks and their rects (to exclude from text extraction)."""
    h = page.rect.height

    def _is_edge(bbox) -> bool:
        # running headers/footers laid out as tables
        return bbox[3] < h * 0.1 or bbox[1] > h * 0.9

    mupdf_tables = [
        {"bbox": t.bbox, "rows": t.extract()}
        for t in page.find_tables().tables if not _is_edge(t.bbox)
    ]
    pl_tables = [
        {"bbox": t.bbox, "rows": t.extract()}
        for t in pl_page.find_tables() if not _is_edge(t.bbox)
    ]

    blocks: list[Block] = []
    rects: list[fitz.Rect] = []
    used_pl: set[int] = set()

    for i, mt in enumerate(mupdf_tables):
        rows = mt["rows"]
        # find_tables false positives: 1-row/1-col grids and chart gridlines
        if len(rows) < 2 or max(len(r) for r in rows) < 2:
            continue
        if _empty_share(rows) > 0.9:
            continue
        confidence = 0.6  # single-engine baseline
        issues: list[ValidationIssue] = []

        # find matching pdfplumber table by bbox IoU
        best_j, best_iou = -1, 0.0
        for j, pt in enumerate(pl_tables):
            if j in used_pl:
                continue
            iou = _overlap(mt["bbox"], pt["bbox"])
            if iou > best_iou:
                best_j, best_iou = j, iou

        if best_j >= 0 and best_iou > 0.5:
            used_pl.add(best_j)
            agreement = _cell_agreement(rows, pl_tables[best_j]["rows"])
            confidence = 0.5 + 0.5 * agreement
            if agreement < 0.7:
                issues.append(ValidationIssue(
                    rule="table.engine_disagreement",
                    severity=Severity.WARNING,
                    message=f"pymupdf vs pdfplumber cell agreement {agreement:.0%}",
                ))
        else:
            issues.append(ValidationIssue(
                rule="table.single_engine",
                severity=Severity.WARNING,
                message="table found only by pymupdf",
            ))

        blocks.append(Block(
            block_id=f"p{page_num}_tab{i}",
            type=BlockType.TABLE,
            page=page_num,
            bbox=BBox.from_tuple(mt["bbox"]),
            engine="pymupdf+pdfplumber" if best_j >= 0 else "pymupdf",
            confidence=confidence,
            rows=[[_norm_cell(c) or None for c in row] for row in rows],
            issues=issues,
        ))
        rects.append(fitz.Rect(mt["bbox"]))

    # tables that only pdfplumber saw
    for j, pt in enumerate(pl_tables):
        if j in used_pl:
            continue
        rows = pt["rows"]
        if not rows or len(rows) < 2:
            continue
        if _empty_share(rows) > 0.9:
            continue
        blocks.append(Block(
            block_id=f"p{page_num}_tab_pl{j}",
            type=BlockType.TABLE,
            page=page_num,
            bbox=BBox.from_tuple(pt["bbox"]),
            engine="pdfplumber",
            confidence=0.55,
            rows=[[_norm_cell(c) or None for c in row] for row in rows],
            issues=[ValidationIssue(
                rule="table.single_engine",
                severity=Severity.WARNING,
                message="table found only by pdfplumber",
            )],
        ))
        rects.append(fitz.Rect(pt["bbox"]))

    return blocks, rects
