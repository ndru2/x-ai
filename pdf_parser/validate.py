"""Validation rules.

L1 structural: table shape consistency, empty cells.
L2 domain: element symbols, numeric ranges (temperature, pH, percent),
cross-references ("Table 1" mentioned => table extracted).
"""

from __future__ import annotations

import re

from .models import Block, BlockType, DocumentResult, Severity, ValidationIssue

_ELEMENTS = {
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al",
    "Si", "P", "S", "Cl", "Ar", "K", "Ca", "Ti", "V", "Cr", "Mn", "Fe",
    "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Zr", "Nb", "Mo",
    "Ag", "Cd", "Sn", "Sb", "W", "Pt", "Au", "Pb", "Bi",
}

_NUM_RE = re.compile(r"^-?\d+([.,]\d+)?$")
_TABLE_REF_RE = re.compile(r"(?:Table|Таблица)\s+(\d+)", re.IGNORECASE)

# Mixed Cyrillic/Latin lookalikes inside one token, e.g. "СuSO4" with Cyrillic С
_MIXED_ALPHABET_RE = re.compile(
    r"\b\w*(?:[А-Яа-яЁё][A-Za-z]|[A-Za-z][А-Яа-яЁё])\w*\b"
)


def _to_float(cell: str) -> float | None:
    if cell and _NUM_RE.match(cell.strip()):
        return float(cell.strip().replace(",", "."))
    return None


def validate_table(block: Block) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    rows = block.rows or []
    if len(rows) < 2:
        issues.append(ValidationIssue(
            rule="table.too_small", severity=Severity.ERROR,
            message="table has fewer than 2 rows"))
        return issues

    widths = {len(r) for r in rows}
    if len(widths) > 1:
        issues.append(ValidationIssue(
            rule="table.ragged_rows", severity=Severity.WARNING,
            message=f"inconsistent row widths: {sorted(widths)}"))

    n_cells = sum(len(r) for r in rows)
    n_empty = sum(1 for r in rows for c in r if not c)
    if n_cells and n_empty / n_cells > 0.4:
        issues.append(ValidationIssue(
            rule="table.mostly_empty", severity=Severity.WARNING,
            message=f"{n_empty}/{n_cells} cells empty"))

    header = [c or "" for c in rows[0]]
    # domain: percent columns must be 0..100
    for j, h in enumerate(header):
        if "%" not in h:
            continue
        for r in rows[1:]:
            if j < len(r):
                v = _to_float(r[j] or "")
                if v is not None and not (0 <= v <= 100):
                    issues.append(ValidationIssue(
                        rule="domain.percent_range", severity=Severity.ERROR,
                        message=f"column '{h}': value {v} outside 0-100"))
    # domain: temperature sanity
    for j, h in enumerate(header):
        if not re.search(r"temp|°c|темп", h, re.IGNORECASE):
            continue
        for r in rows[1:]:
            if j < len(r):
                v = _to_float(r[j] or "")
                if v is not None and not (-50 <= v <= 3500):
                    issues.append(ValidationIssue(
                        rule="domain.temperature_range", severity=Severity.ERROR,
                        message=f"column '{h}': implausible temperature {v}"))
    # domain: element-symbol column detection sanity (first column of Cyrillic
    # lookalikes: Cyrillic С instead of Latin C etc.)
    first_col = [r[0] for r in rows[1:] if r and r[0]]
    for cell in first_col:
        token = cell.strip()
        if len(token) <= 2 and token.title() not in _ELEMENTS and \
                re.fullmatch(r"[A-Za-zА-Яа-я]{1,2}", token):
            issues.append(ValidationIssue(
                rule="domain.unknown_element", severity=Severity.WARNING,
                message=f"'{token}' looks like an element symbol but is not one"))
    return issues


def validate_text(block: Block) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for m in set(_MIXED_ALPHABET_RE.findall(block.text or "")):
        issues.append(ValidationIssue(
            rule="text.mixed_alphabet", severity=Severity.WARNING,
            message=f"mixed Cyrillic/Latin token: '{m}'"))
    return issues


def validate_document(doc: DocumentResult) -> None:
    """Attach issues in place; also run cross-reference checks."""
    referenced: set[str] = set()
    for block in doc.all_blocks():
        if block.type == BlockType.TABLE:
            block.issues.extend(validate_table(block))
        elif block.type in (BlockType.TEXT, BlockType.FORMULA):
            block.issues.extend(validate_text(block))
            for m in _TABLE_REF_RE.findall(block.text or ""):
                referenced.add(m)

    n_tables = sum(1 for b in doc.all_blocks() if b.type == BlockType.TABLE)
    if referenced and n_tables < len(referenced):
        doc.doc_issues.append(ValidationIssue(
            rule="doc.missing_tables", severity=Severity.WARNING,
            message=(f"text references tables {sorted(referenced)} "
                     f"but only {n_tables} table(s) extracted"),
        ))
