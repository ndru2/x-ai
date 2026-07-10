"""CLI: python -m pdf_parser <pdf> [--out artifacts/]"""

import argparse
from pathlib import Path

from .pipeline import parse_pdf


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse alloy/metallurgy PDF")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--out", type=Path, default=Path("artifacts"))
    args = ap.parse_args()

    result = parse_pdf(args.pdf, args.out / args.pdf.stem[:80])
    review = result.review_queue()
    print(f"parsed {result.n_pages} pages, "
          f"{sum(1 for _ in result.all_blocks())} blocks, "
          f"{len(review)} in review queue")


if __name__ == "__main__":
    main()
