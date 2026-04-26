#!/usr/bin/env python3
"""
extract.py — Extract plain text from PDF, DOCX, or TXT files.

Pipes to stdout so you can chain into compress.py:

    python extract.py thetawaves_report.pdf | python compress.py --input - --rate 0.5

Or write to a file:

    python extract.py report.pdf > report.txt
    python compress.py --input report.txt --rate 0.5

Supported formats:
    .pdf   via pypdf
    .docx  via python-docx
    .txt   passthrough
    .md    passthrough
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.stderr.write("pypdf not installed. Run: pip install pypdf\n")
        sys.exit(3)

    reader = PdfReader(str(path))
    chunks = []
    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception as e:
            sys.stderr.write(f"warning: page {i+1} extraction failed: {e}\n")
            text = ""
        if text.strip():
            chunks.append(text.strip())
    return "\n\n".join(chunks)


def extract_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError:
        sys.stderr.write("python-docx not installed. Run: pip install python-docx\n")
        sys.exit(3)

    doc = Document(str(path))
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    # Also pull text out of tables — common in reports
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                parts.append(row_text)
    return "\n".join(parts)


def extract_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def extract(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path)
    elif suffix == ".docx":
        return extract_docx(path)
    elif suffix in (".txt", ".md", ""):
        return extract_text(path)
    else:
        sys.stderr.write(
            f"Unsupported extension: {suffix}. Supported: .pdf .docx .txt .md\n"
        )
        sys.exit(2)


def main() -> int:
    p = argparse.ArgumentParser(description="Extract text from PDF, DOCX, or TXT.")
    p.add_argument("path", help="Path to file (.pdf, .docx, .txt, .md)")
    p.add_argument("--stats", action="store_true", help="Print token estimate to stderr")
    args = p.parse_args()

    path = Path(args.path)
    if not path.exists():
        sys.stderr.write(f"File not found: {path}\n")
        return 1

    text = extract(path)
    if not text.strip():
        sys.stderr.write(f"No text extracted from {path} — file may be image-based or empty.\n")
        return 1

    if args.stats:
        chars = len(text)
        approx_tokens = max(1, chars // 4)
        sys.stderr.write(
            f"Extracted from {path.name}: {chars:,} chars, ~{approx_tokens:,} tokens\n"
        )

    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
