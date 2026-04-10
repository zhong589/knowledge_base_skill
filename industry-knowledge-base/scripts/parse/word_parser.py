"""
word_parser.py
==============
解析 .docx 和 .doc 文件，返回纯文本字符串。

依赖：
  pip install python-docx   （处理 .docx）
  pip install mammoth        （处理 .doc，转为 HTML 再提取文本，可选）

用法示例：
  from word_parser import parse_word
  text = parse_word(Path("my_file.docx"))
"""

from __future__ import annotations

from pathlib import Path


def parse_docx(file_path: Path) -> str:
    """解析 .docx 文件，返回纯文本（段落用双换行拼接）。"""
    try:
        from docx import Document  # python-docx
    except ImportError:
        return "解析失败：请安装 python-docx（pip install python-docx）。"

    try:
        doc = Document(str(file_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        # 同时提取表格内容
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    paragraphs.append(" | ".join(cells))

        return "\n\n".join(paragraphs)
    except Exception as exc:
        return f"解析失败：{exc}"


def parse_doc_via_mammoth(file_path: Path) -> str:
    """用 mammoth 将旧版 .doc 转为纯文本（需安装 mammoth）。"""
    try:
        import mammoth
    except ImportError:
        return "解析失败：请安装 mammoth（pip install mammoth）来处理 .doc 文件。"

    try:
        with open(file_path, "rb") as f:
            result = mammoth.extract_raw_text(f)
        return result.value.strip()
    except Exception as exc:
        return f"解析失败：{exc}"


def parse_word(file_path: Path) -> str:
    """
    统一入口：根据后缀自动选择解析方式。
    - .docx → python-docx
    - .doc  → mammoth（转纯文本）
    """
    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        return parse_docx(file_path)
    elif suffix == ".doc":
        return parse_doc_via_mammoth(file_path)
    else:
        return f"不支持的文件类型：{suffix}"


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("用法：python word_parser.py <文件路径>")
        sys.exit(1)
    path = Path(sys.argv[1])
    print(parse_word(path)[:2000])
