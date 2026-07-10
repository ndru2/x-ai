"""Render DocumentResult to Markdown (human-readable) output."""

from __future__ import annotations

from .models import BlockType, DocumentResult


def _md_table(rows: list[list]) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    norm = [[(c or "").replace("\n", " ").replace("|", "\\|") for c in r]
            + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(norm[0]) + " |",
             "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in norm[1:]]
    return "\n".join(lines)


def to_markdown(doc: DocumentResult) -> str:
    out: list[str] = [f"<!-- source: {doc.source_path} -->",
                      f"<!-- sha256: {doc.sha256} -->", ""]
    for page in doc.pages:
        out.append(f"<!-- page {page.page_num} ({page.page_type.value}) -->")
        # reading order: top-to-bottom by bbox
        blocks = sorted(page.blocks, key=lambda b: (b.bbox.y0, b.bbox.x0))
        for b in blocks:
            if b.type == BlockType.PAGE_FURNITURE:
                continue
            flag = " ⚠ REVIEW" if b.needs_review else ""
            if b.type == BlockType.TEXT:
                out.append(b.text or "")
            elif b.type == BlockType.FORMULA:
                out.append(f"<!-- formula {b.block_id}{flag} -->")
                out.append(f"```\n{b.text}\n```")
            elif b.type == BlockType.TABLE:
                out.append(f"<!-- table {b.block_id} "
                           f"conf={b.confidence:.2f}{flag} -->")
                out.append(_md_table(b.rows or []))
            elif b.type == BlockType.FIGURE:
                cap = b.caption or b.block_id
                if b.image_path:
                    # md file sits next to figures/: keep the path relative
                    rel = "figures/" + b.image_path.rsplit("/", 1)[-1]
                    out.append(f"![{cap}]({rel})")
                else:
                    out.append(f"<!-- figure {b.block_id}: {cap} -->")
            out.append("")
    return "\n".join(out)
