from __future__ import annotations

import re


TOC_DOT_PATTERN = re.compile(r"[\.…]{4,}")
HEADING_PATTERN = re.compile(r"^[0-9]+(?:\.[0-9]+)*\s+\S+")
CHINESE_HEADING_PATTERN = re.compile(r"^[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]+[、.]\s*\S+")


def _clean_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _is_toc_like(line: str) -> bool:
    if TOC_DOT_PATTERN.search(line):
        return True
    return bool(re.search(r"\s+\d+$", line) and len(line) < 80 and any(char.isdigit() for char in line))


def _pick_summary(lines: list[str]) -> str:
    skip_patterns = (
        r"^GB[/T0-9—\-\s]+$",
        r"^ICS[0-9\.\sA-Z]+$",
        r"^[A-Za-z0-9\-\s/]+$",
        r"^<!--",
    )
    for line in lines:
        if line.startswith("#") or len(line) < 18:
            continue
        if _is_toc_like(line):
            continue
        if any(re.match(pattern, line) for pattern in skip_patterns):
            continue
        return line
    return "\u5f85\u8865\u5145\u6458\u8981\u3002"


def _pick_scope(lines: list[str]) -> str:
    preferred_keywords = (
        "\u672c\u6587\u4ef6\u89c4\u5b9a\u4e86",
        "\u672c\u6587\u4ef6\u786e\u7acb\u4e86",
        "\u9002\u7528\u4e8e",
        "\u672c\u6807\u51c6\u9002\u7528\u4e8e",
        "\u8303\u56f4",
    )
    for line in lines:
        if len(line) < 8 or _is_toc_like(line):
            continue
        if any(keyword in line for keyword in preferred_keywords):
            return line
    return "\u5f85\u7ed3\u5408\u6b63\u6587\u8fdb\u4e00\u6b65\u63d0\u70bc\u9002\u7528\u8303\u56f4\u3002"


def _pick_highlights(lines: list[str]) -> list[str]:
    keywords = (
        "\u5e94",
        "\u4e0d\u5f97",
        "\u4e0d\u5e94",
        "\u8981\u6c42",
        "\u5b89\u5168",
        "\u4fdd\u62a4",
        "\u63a7\u5236",
        "\u7ba1\u7406",
    )
    highlights = []
    for line in lines:
        if len(line) < 12 or len(line) > 180 or _is_toc_like(line):
            continue
        if any(keyword in line for keyword in keywords):
            highlights.append(line)
        if len(highlights) == 5:
            break
    return highlights or ["\u5f85\u7ed3\u5408\u6b63\u6587\u8fdb\u4e00\u6b65\u63d0\u70bc\u91cd\u70b9\u5185\u5bb9\u3002"]


def extract_headings(markdown: str) -> list[str]:
    headings = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if len(stripped) < 3 or _is_toc_like(stripped):
            continue
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            if title:
                headings.append(title)
            continue
        if HEADING_PATTERN.match(stripped) or CHINESE_HEADING_PATTERN.match(stripped):
            headings.append(stripped)
    return headings[:20]


def generate_summary(text: str) -> dict[str, object]:
    lines = _clean_lines(text)
    headings = extract_headings(text)

    return {
        "\u6587\u4ef6\u6458\u8981": _pick_summary(lines),
        "\u9002\u7528\u8303\u56f4": _pick_scope(lines),
        "\u91cd\u70b9\u5173\u6ce8": _pick_highlights(lines),
        "\u6b63\u6587\u76ee\u5f55": headings,
    }
