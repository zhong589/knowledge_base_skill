from __future__ import annotations

import re

import fitz


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u3000", " ")

    # Merge headings split across lines, such as "4.\n1 试验环境条件" -> "4.1 试验环境条件"
    text = re.sub(r"(\d+)\.\s*\n\s*(\d+\s)", r"\1.\2", text)

    # Remove most page-number-only lines and excessive blank lines.
    text = re.sub(r"(?m)^\s*[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*$", "", text)
    text = re.sub(r"(?m)^\s*\d+\s*$", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def parse_pdf_light(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    pages = []

    for page in doc:
        pages.append(page.get_text("text", sort=True))

    return _normalize_text("\n\n".join(pages))
