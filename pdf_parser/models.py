"""Pydantic models: canonical output schema with provenance."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PageType(str, Enum):
    DIGITAL = "digital"      # good text layer, extract natively
    HYBRID = "hybrid"        # text layer + significant image regions
    SCAN = "scan"            # no/garbage text layer, needs OCR


class BlockType(str, Enum):
    TEXT = "text"
    TABLE = "table"
    FIGURE = "figure"
    FORMULA = "formula"
    PAGE_FURNITURE = "page_furniture"  # repeated headers/footers, page numbers


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ValidationIssue(BaseModel):
    rule: str
    severity: Severity
    message: str


class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_tuple(cls, t) -> "BBox":
        return cls(x0=t[0], y0=t[1], x1=t[2], y1=t[3])


class Block(BaseModel):
    block_id: str
    type: BlockType
    page: int  # 1-based
    bbox: BBox
    # provenance
    engine: str
    confidence: float = 1.0
    # content: exactly one of these is meaningful depending on type
    text: Optional[str] = None
    rows: Optional[list[list[Optional[str]]]] = None  # table cells
    caption: Optional[str] = None                      # table/figure caption
    image_path: Optional[str] = None                   # saved figure crop
    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        return self.confidence < 0.8 or any(
            i.severity == Severity.ERROR for i in self.issues
        )


class PageResult(BaseModel):
    page_num: int  # 1-based
    page_type: PageType
    classifier_features: dict[str, float] = Field(default_factory=dict)
    blocks: list[Block] = Field(default_factory=list)


class DocumentResult(BaseModel):
    source_path: str
    sha256: str
    pipeline_version: str
    n_pages: int
    pages: list[PageResult] = Field(default_factory=list)
    doc_issues: list[ValidationIssue] = Field(default_factory=list)

    def all_blocks(self):
        for p in self.pages:
            yield from p.blocks

    def review_queue(self) -> list[Block]:
        return [b for b in self.all_blocks() if b.needs_review]
