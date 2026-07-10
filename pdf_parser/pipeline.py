"""Pipeline orchestration: PDF -> DocumentResult -> artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import fitz
import pdfplumber

from . import __version__
from .classify import classify_page
from .extractors.figures import extract_figures
from .extractors.tables import extract_tables
from .extractors.text import extract_text_blocks
from .models import DocumentResult, PageResult, PageType, Severity
from .render import to_markdown
from .validate import validate_document


def parse_pdf(pdf_path: str | Path, out_dir: str | Path) -> DocumentResult:
    pdf_path = Path(pdf_path)
    out_dir = Path(out_dir)
    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()

    doc = fitz.open(pdf_path)
    pl_doc = pdfplumber.open(pdf_path)

    result = DocumentResult(
        source_path=str(pdf_path),
        sha256=sha,
        pipeline_version=__version__,
        n_pages=len(doc),
    )

    for i, page in enumerate(doc):
        page_num = i + 1
        page_type, features = classify_page(page)
        page_result = PageResult(
            page_num=page_num, page_type=page_type,
            classifier_features=features,
        )

        if page_type == PageType.SCAN:
            # OCR path not wired yet (PaddleOCR/Marker): flag for review
            from .models import Block, BBox, BlockType, ValidationIssue
            page_result.blocks.append(Block(
                block_id=f"p{page_num}_scan", type=BlockType.TEXT,
                page=page_num,
                bbox=BBox.from_tuple(tuple(page.rect)),
                engine="none", confidence=0.0, text="",
                issues=[ValidationIssue(
                    rule="page.scan_needs_ocr", severity=Severity.ERROR,
                    message="scan page: OCR engine not configured")],
            ))
        else:
            table_blocks, table_rects = extract_tables(
                page, pl_doc.pages[i], page_num)
            text_blocks = extract_text_blocks(page, page_num, table_rects)
            figure_blocks = extract_figures(page, page_num, figures_dir)
            page_result.blocks = table_blocks + text_blocks + figure_blocks

        result.pages.append(page_result)

    pl_doc.close()
    doc.close()

    validate_document(result)

    stem = pdf_path.stem[:80]
    (out_dir / f"{stem}.json").write_text(
        result.model_dump_json(indent=2), encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(to_markdown(result), encoding="utf-8")
    _write_report(result, out_dir / f"{stem}.report.txt")
    return result


def _write_report(doc: DocumentResult, path: Path) -> None:
    lines = [f"source: {doc.source_path}",
             f"pages: {doc.n_pages}", ""]
    by_type: dict[str, int] = {}
    for p in doc.pages:
        by_type[p.page_type.value] = by_type.get(p.page_type.value, 0) + 1
    lines.append("page types: " + ", ".join(
        f"{k}={v}" for k, v in sorted(by_type.items())))

    n_blocks: dict[str, int] = {}
    for b in doc.all_blocks():
        n_blocks[b.type.value] = n_blocks.get(b.type.value, 0) + 1
    lines.append("blocks: " + ", ".join(
        f"{k}={v}" for k, v in sorted(n_blocks.items())))

    review = doc.review_queue()
    lines.append(f"\nreview queue: {len(review)} block(s)")
    for b in review:
        reasons = "; ".join(i.message for i in b.issues) or "low confidence"
        lines.append(f"  - {b.block_id} ({b.type.value}, "
                     f"conf={b.confidence:.2f}): {reasons}")

    if doc.doc_issues:
        lines.append("\ndocument issues:")
        for i in doc.doc_issues:
            lines.append(f"  - [{i.severity.value}] {i.rule}: {i.message}")

    path.write_text("\n".join(lines), encoding="utf-8")
