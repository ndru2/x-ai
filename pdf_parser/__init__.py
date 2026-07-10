"""PDF parser for alloy/metallurgy documents.

Pipeline: classify pages -> extract blocks (text/table/figure/formula)
-> reconcile multi-engine tables -> validate -> render JSON + Markdown.
"""

__version__ = "0.1.0"
