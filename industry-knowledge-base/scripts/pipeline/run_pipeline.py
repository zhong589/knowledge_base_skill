from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

import pandas as pd

from classifier import classify_document
from pdf_parser import parse_pdf_light

BASE_DIR = Path(__file__).resolve().parents[2]
RAW_PDF_DIR = BASE_DIR / "data_raw" / "pdfs"
RAW_WEB_DIR = BASE_DIR / "data_raw" / "web_pages"
CLEAN_DIR = BASE_DIR / "data_clean"
DOCS_DIR = BASE_DIR / "docs"
DOCS_REG_DIR = DOCS_DIR / "regulations"
DOCS_ASSET_DIR = DOCS_DIR / "assets" / "originals"
META_DIR = BASE_DIR / "metadata"
INDEX_FILE = META_DIR / "index.csv"
SOURCE_MANIFEST_FILE = META_DIR / "source_manifest.csv"
DETAIL_MAPPING_FILE = META_DIR / "detail_mapping.csv"

STATUS_ACTIVE = "现行有效"
TEXT_EMPTY_PARSE = "解析失败：未能从文件中提取可用文本。"

INDEX_COLUMNS = [
    "id", "title", "doc_id", "doc_type", "sub_type", "industry", "topic",
    "publish_date", "effective_date", "issuing_org", "status",
    "source", "source_type", "source_url",
    "source_path", "file_path", "detail_path", "original_asset_path", "summary",
]
MANIFEST_COLUMNS = [
    "id", "title", "source_type", "source", "source_url",
    "source_path", "original_asset_path", "status",
]
MAPPING_COLUMNS = ["id", "title", "source_path", "file_path", "detail_path"]

# 已知发布机构列表（用于从正文中识别）
KNOWN_ORGS = [
    "国家药监局", "国家市场监督管理总局", "国家卫生健康委员会",
    "国家卫生健康委", "工业和信息化部", "生态环境部",
    "国家标准化管理委员会", "国务院", "全国人大常委会",
    "国家发展和改革委员会", "财政部", "交通运输部",
    "住房和城乡建设部", "农业农村部", "商务部",
]


# ──────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────

def sanitize_filename(value: str) -> str:
    sanitized = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", value, flags=re.UNICODE)
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    return sanitized or "document"


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def save_csv(path: Path, records: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(records, columns=columns)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def build_file_stem(title: str, standard_code: str, file_id: str) -> str:
    primary = standard_code or title
    return f"{sanitize_filename(primary)}__{file_id}"


# ──────────────────────────────────────────────
# 元数据提取
# ──────────────────────────────────────────────

def extract_metadata(text: str) -> dict[str, str]:
    """从文档正文中提取结构化元数据。"""
    info: dict[str, str] = {
        "standard_code": "",
        "doc_id": "",
        "publish_date": "",
        "effective_date": "",
        "issuing_org": "",
    }

    # 国家标准编号，如 GB/T 1234-2021 或 GB47372-2026
    code_match = re.search(
        r"(GB/?T?\s*\d+\s*[\-\u2014]\s*\d{4}|GB\d+[\-\u2014]\d{4})",
        text[:3000],
    )
    if code_match:
        info["standard_code"] = re.sub(r"\s+", "", code_match.group(1))

    # 文件编号，如 国药监妆〔2025〕16号
    doc_num_match = re.search(
        r"[\u4e00-\u9fff]{2,15}[〔\[][\d]{4}[〕\]][\d]+\u53f7",
        text[:3000],
    )
    if doc_num_match:
        info["doc_id"] = doc_num_match.group(0)

    # 发布日期（优先匹配"YYYY-MM-DD发布"，退而求其次匹配文档中首个"YYYY年M月D日"）
    pub_match = re.search(r"(\d{4}-\d{2}-\d{2})\u53d1\u5e03", text)
    if pub_match:
        info["publish_date"] = pub_match.group(1)
    else:
        pub_match2 = re.search(r"(\d{4})\u5e74(\d{1,2})\u6708(\d{1,2})\u65e5", text[:5000])
        if pub_match2:
            y, m, d = pub_match2.groups()
            info["publish_date"] = f"{y}-{int(m):02d}-{int(d):02d}"

    # 实施/施行日期
    eff_match = re.search(
        r"\u81ea(\d{4})\u5e74(\d{1,2})\u6708(\d{1,2})\u65e5.{0,15}(?:\u8d77|\u65bd\u884c|\u5b9e\u65bd)",
        text[:5000],
    )
    if eff_match:
        y, m, d = eff_match.groups()
        info["effective_date"] = f"{y}-{int(m):02d}-{int(d):02d}"
    else:
        eff_match2 = re.search(r"(\d{4}-\d{2}-\d{2})\u5b9e\u65bd", text)
        if eff_match2:
            info["effective_date"] = eff_match2.group(1)

    # 发布机构
    for org in KNOWN_ORGS:
        if org in text[:2000]:
            info["issuing_org"] = org
            break

    return info


def build_summary_text(metadata: dict) -> str:
    parts = []
    if metadata.get("standard_code"):
        parts.append(metadata["standard_code"])
    if metadata.get("doc_id"):
        parts.append(metadata["doc_id"])
    if metadata.get("publish_date"):
        parts.append(f"发布于 {metadata['publish_date']}")
    if metadata.get("effective_date"):
        parts.append(f"实施于 {metadata['effective_date']}")
    return "，".join(parts) + "。" if parts else "待补充摘要。"


# ──────────────────────────────────────────────
# Markdown 构建
# ──────────────────────────────────────────────

def build_info_table(
    title: str,
    doc_id: str,
    doc_type: str,
    sub_type: str,
    issuing_org: str,
    publish_date: str,
    effective_date: str,
    status: str,
    source_url: str,
) -> str:
    """生成文件头部结构化信息表格。"""
    link_cell = f"[查看原文]({source_url})" if source_url else "—"
    type_cell = (
        f"{doc_type} / {sub_type}"
        if sub_type and sub_type not in (doc_type, "未分类")
        else doc_type
    )
    return (
        "| 字段 | 内容 |\n"
        "|------|------|\n"
        f"| 文件名称 | {title} |\n"
        f"| 文件编号 | {doc_id or '—'} |\n"
        f"| 文件类型 | {type_cell} |\n"
        f"| 发布机构 | {issuing_org or '—'} |\n"
        f"| 发布时间 | {publish_date or '—'} |\n"
        f"| 实施时间 | {effective_date or '—'} |\n"
        f"| 当前状态 | {status} |\n"
        f"| 原文链接 | {link_cell} |\n"
    )


def build_attachments_section(attachments: list) -> str:
    """生成附件清单区块（附件为空时返回空字符串）。"""
    if not attachments:
        return ""
    lines = ["\n## 附件清单\n"]
    for i, att in enumerate(attachments, 1):
        if isinstance(att, dict):
            text = att.get("text") or att.get("url", f"附件{i}")
            url = att.get("url", "")
        else:
            text = str(att)
            url = ""
        lines.append(f"{i}. [{text}]({url})" if url else f"{i}. {text}")
    return "\n".join(lines) + "\n"


def build_frontmatter(
    file_id: str,
    title: str,
    doc_id: str,
    doc_type: str,
    sub_type: str,
    industry: str,
    topic: str,
    publish_date: str,
    effective_date: str,
    source: str,
    source_url: str,
    issuing_org: str,
    attachments: list,
    summary: str,
    status: str = STATUS_ACTIVE,
) -> str:
    category = (
        f"{doc_type}/{sub_type}"
        if sub_type and sub_type not in (doc_type, "未分类")
        else doc_type
    )
    att_block = "attachments: []\n"
    if attachments:
        att_lines = []
        for a in attachments:
            name = a.get("text") or a.get("url", "") if isinstance(a, dict) else str(a)
            if name:
                att_lines.append(f'  - "{name}"')
        if att_lines:
            att_block = "attachments:\n" + "\n".join(att_lines) + "\n"

    return (
        "---\n"
        f"id: {file_id}\n"
        f'title: "{title}"\n'
        f'doc_id: "{doc_id}"\n'
        f'category: "{category}"\n'
        f'industry: "{industry}"\n'
        f'topic: "{topic}"\n'
        f'publish_date: "{publish_date}"\n'
        f'effective_date: "{effective_date}"\n'
        f'status: "{status}"\n'
        f'source: "{issuing_org or source}"\n'
        f'source_url: "{source_url}"\n'
        f"{att_block}"
        f'summary: "{summary}"\n'
        "---\n"
    )


def build_docs_index(records: list[dict]) -> str:
    lines = [
        "# 行业法规知识库",
        "",
        "这个站点用于在线预览法规原文 md 和基础详情页。",
        "",
        "## 文件列表",
        "",
    ]
    for rec in records:
        link = f"[{rec['title']}](regulations/{rec.get('detail_name', '')})"
        lines.append(
            f"- {link} | {rec['doc_type']} / {rec['sub_type']}"
            f" | {rec.get('source_url', '')}"
        )
    return "\n".join(lines) + "\n"


# ──────────────────────────────────────────────
# 网页文件前置信息解析
# ──────────────────────────────────────────────

def parse_web_frontmatter(content: str) -> tuple[dict, str]:
    """解析 batch_crawl.py 保存的网页原始文件中的 YAML 前置信息。"""
    if not content.startswith("---"):
        return {}, content
    end = content.find("\n---", 3)
    if end == -1:
        return {}, content
    fm_text = content[3:end].strip()
    body = content[end + 4:].strip()
    try:
        import yaml  # PyYAML，crawl4ai 依赖链中已包含
        fm = yaml.safe_load(fm_text) or {}
    except Exception:
        fm = {}
        for line in fm_text.splitlines():
            if ": " in line and not line.startswith(" "):
                key, _, val = line.partition(": ")
                fm[key.strip()] = val.strip().strip('"')
    return fm, body


def extract_title_from_body(body: str, fallback: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def extract_title_from_web(body: str) -> str:
    """
    从网页原始 markdown 中提取真实的文档标题。
    优先级：元数据表格 > 二级标题 > 一级标题。
    """
    # 1. 从页面元数据表格中提取：| 标题 | XXX |
    table_match = re.search(r"\|\s*标题\s*\|\s*([^\|]+)\|", body)
    if table_match:
        title = table_match.group(1).strip()
        if len(title) > 4 and re.search(r"[\u4e00-\u9fff]", title):
            return title

    # 2. 从二级标题中提取（优先，政府网站正文标题通常是 ##）
    for line in body.splitlines():
        stripped = line.strip().lstrip("#").strip()
        if line.strip().startswith("## ") and len(stripped) > 4:
            if re.search(r"[\u4e00-\u9fff]", stripped):
                return stripped

    # 3. 从一级标题中提取
    for line in body.splitlines():
        stripped = line.strip().lstrip("#").strip()
        if line.strip().startswith("# ") and len(stripped) > 4:
            if re.search(r"[\u4e00-\u9fff]", stripped):
                return stripped

    return ""


def clean_web_body(markdown: str) -> str:
    """
    清洗 crawl4ai 抓取的原始 markdown，只保留文档正文，并格式化排版。

    清洗步骤：
      1. 去除导航栏、Logo 图片、社交分享按钮、版权页脚、附件图标行
      2. 找到正文起始位置
    格式化步骤：
      3. 中文编号主条款（一、二、三...）→ ### 标题
      4. 法律条款（第X条）→ **第X条** 加粗，前置空行
      5. 二级条款（（一）（二）...）→ 前置空行，保留缩进
      6. 保留原文中已有的 Markdown 标题（## ###）
      7. 合并多余空行，保持段落间距
    """
    # ── 第一步：页脚关键词（出现即停止） ──────────────────────────
    footer_keywords = [
        "版权所有：", "Copyright ©", "Copyright©",
        "备案序号", "ICP备", "公网安备", "conac.cn",
        "地址：北京市", "本站由国家药品监督管理局主办",
    ]

    # ── 第二步：整行跳过的噪声模式 ───────────────────────────────
    skip_patterns = [
        r"^\!\[.*?\]\(.*?\)$",                              # 纯图片行
        r"^\[!\[.*?\]\(.*?\)\]\(.*?\)$",                    # 纯图片链接行
        r"service\.weibo\.com|sns\.qzone\.qq\.com",          # 社交分享 URL
        r"cgi_qzshare|share_sina|share_weixin|share_qzone",
        r"^\[\s*(中|En|无障碍|关怀版)\s*\]",                 # 语言/无障碍切换
        r"dcs\.conac\.cn|bszs\.conac\.cn",                  # 可信网站图标
        r"wbppimages/(download|print)\.gif",                 # 下载/打印图标
        r"javascript:void",                                  # JS 伪链接
    ]

    lines = markdown.splitlines()
    raw_body_lines: list[str] = []
    found_body = False

    for line in lines:
        stripped = line.strip()

        if any(kw in stripped for kw in footer_keywords):
            break

        skip = any(re.search(pat, stripped) for pat in skip_patterns)
        if skip:
            continue

        if not found_body:
            if re.match(r"^发布时间[：:]", stripped):
                found_body = True
                continue  # 跳过"发布时间"行本身
            if re.search(r"^(各省|各市|为进一步|根据|依据|现将|为贯彻|为规范|为加强)", stripped):
                found_body = True

        if found_body:
            raw_body_lines.append(line)

    # 去除末尾附件图标行
    while raw_body_lines and re.search(r"icon_(doc|pdf|rar|zip|xls|wps)", raw_body_lines[-1]):
        raw_body_lines.pop()
    while raw_body_lines and not raw_body_lines[-1].strip():
        raw_body_lines.pop()

    # ── 第三步：格式化排版 ─────────────────────────────────────
    # 原则：尽量保持原文结构，不做主观转换。
    # 只做两件事：
    #   1. 保留 crawl4ai 已生成的 Markdown 标题（## ###）
    #   2. 确保每个段落之间有空行（原文每个 <p> 对应一行，加空行即成 md 段落）
    formatted: list[str] = []
    prev_was_empty = True  # 初始视为已有空行，避免开头多余空行

    for line in raw_body_lines:
        stripped = line.strip()

        if not stripped:
            if not prev_was_empty:
                formatted.append("")
            prev_was_empty = True
            continue

        # 任意两个相邻非空行之间插入空行，保证 Markdown 分段
        if not prev_was_empty:
            formatted.append("")

        # 保留 crawl4ai 已有的标题格式，其余原样输出
        formatted.append(stripped)
        prev_was_empty = False

    text = "\n".join(formatted)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ──────────────────────────────────────────────
# 单文件处理
# ──────────────────────────────────────────────

def process_pdf(pdf_path: Path) -> dict:
    """处理单个 PDF 文件，生成清洗后 md 和详情页。"""
    file_id = str(uuid.uuid4())[:8]
    title = pdf_path.stem

    parsed_content = parse_pdf_light(str(pdf_path)).strip() or TEXT_EMPTY_PARSE
    cls = classify_document(title)
    meta = extract_metadata(parsed_content)

    file_stem = build_file_stem(title, meta["standard_code"], file_id)
    clean_path = CLEAN_DIR / cls["doc_type"] / cls["sub_type"] / f"{file_stem}.md"
    detail_path = DOCS_REG_DIR / f"{file_stem}.md"
    asset_path = DOCS_ASSET_DIR / pdf_path.name
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pdf_path, asset_path)

    source_url = f"../assets/originals/{pdf_path.name}"
    summary_text = build_summary_text(meta)

    info_table = build_info_table(
        title=title, doc_id=meta["doc_id"],
        doc_type=cls["doc_type"], sub_type=cls["sub_type"],
        issuing_org=meta["issuing_org"],
        publish_date=meta["publish_date"], effective_date=meta["effective_date"],
        status=STATUS_ACTIVE, source_url=source_url,
    )
    frontmatter = build_frontmatter(
        file_id=file_id, title=title, doc_id=meta["doc_id"],
        doc_type=cls["doc_type"], sub_type=cls["sub_type"],
        industry=cls["industry"], topic=cls["topic"],
        publish_date=meta["publish_date"], effective_date=meta["effective_date"],
        source=pdf_path.name, source_url=source_url,
        issuing_org=meta["issuing_org"], attachments=[], summary=summary_text,
    )

    clean_md = f"{frontmatter}\n# {title}\n\n{info_table}\n---\n\n## 原文\n\n{parsed_content}\n"
    detail_md = f"# {title}\n\n{info_table}\n---\n\n## 原文\n\n{parsed_content}\n"

    write_text(clean_path, clean_md)
    write_text(detail_path, detail_md)

    return {
        "id": file_id, "title": title, "doc_id": meta["doc_id"],
        "doc_type": cls["doc_type"], "sub_type": cls["sub_type"],
        "industry": cls["industry"], "topic": cls["topic"],
        "publish_date": meta["publish_date"], "effective_date": meta["effective_date"],
        "issuing_org": meta["issuing_org"], "status": STATUS_ACTIVE,
        "source": pdf_path.name, "source_type": "pdf",
        "source_url": source_url,
        "source_path": str(pdf_path.relative_to(BASE_DIR)),
        "file_path": str(clean_path.relative_to(BASE_DIR)),
        "detail_path": str(detail_path.relative_to(BASE_DIR)),
        "original_asset_path": str(asset_path.relative_to(BASE_DIR)),
        "summary": summary_text,
        # 额外字段（用于 docs 索引，不进入 CSV）
        "asset_name": pdf_path.name,
        "detail_name": detail_path.name,
    }


def process_web(web_raw_path: Path) -> dict | None:
    """处理 batch_crawl.py 抓取并保存的网页原始 md 文件。"""
    content = web_raw_path.read_text(encoding="utf-8")
    fm, raw_body = parse_web_frontmatter(content)

    source_url = str(fm.get("source_url", ""))
    source_platform = str(fm.get("source_platform", ""))
    industry_hint = str(fm.get("industry", "general"))
    attachments = fm.get("attachments", [])
    if not isinstance(attachments, list):
        attachments = []

    # ① 提取真实标题（优先从页面内容中识别，而非用URL路径）
    title = extract_title_from_web(raw_body) or extract_title_from_body(raw_body, web_raw_path.stem)

    # ② 清洗正文，去除导航/图片/社交分享/页脚等噪声
    clean_body = clean_web_body(raw_body)

    cls = classify_document(title)

    # 用 frontmatter 中的提示补充分类器结果
    if cls["industry"] == "general" and industry_hint not in ("general", ""):
        cls["industry"] = industry_hint
    if cls["doc_type"] == "未分类" and fm.get("doc_type_hint"):
        hint_cls = classify_document(str(fm["doc_type_hint"]))
        if hint_cls["doc_type"] != "未分类":
            cls["doc_type"] = hint_cls["doc_type"]
            cls["sub_type"] = hint_cls["sub_type"]

    meta = extract_metadata(raw_body)
    publish_date = meta["publish_date"] or str(fm.get("publish_date", ""))
    effective_date = meta["effective_date"] or str(fm.get("effective_date", ""))
    doc_id = meta["doc_id"] or str(fm.get("doc_id", ""))
    issuing_org = meta["issuing_org"] or source_platform
    summary_text = build_summary_text({
        **meta, "doc_id": doc_id,
        "publish_date": publish_date, "effective_date": effective_date,
    })

    file_id = str(uuid.uuid4())[:8]
    # ③ 用真实标题命名文件，而非 URL 路径
    file_stem = build_file_stem(title, meta["standard_code"], file_id)
    clean_path = CLEAN_DIR / cls["doc_type"] / cls["sub_type"] / f"{file_stem}.md"
    detail_path = DOCS_REG_DIR / f"{file_stem}.md"

    info_table = build_info_table(
        title=title, doc_id=doc_id,
        doc_type=cls["doc_type"], sub_type=cls["sub_type"],
        issuing_org=issuing_org,
        publish_date=publish_date, effective_date=effective_date,
        status=STATUS_ACTIVE, source_url=source_url,
    )
    # ④ 附件清单放在正文之后
    att_section = build_attachments_section(attachments)
    frontmatter = build_frontmatter(
        file_id=file_id, title=title, doc_id=doc_id,
        doc_type=cls["doc_type"], sub_type=cls["sub_type"],
        industry=cls["industry"], topic=cls["topic"],
        publish_date=publish_date, effective_date=effective_date,
        source=source_platform, source_url=source_url,
        issuing_org=issuing_org, attachments=attachments,
        summary=summary_text,
    )

    clean_md = (
        f"{frontmatter}\n# {title}\n\n{info_table}\n"
        f"---\n\n## 原文\n\n{clean_body}\n\n"
        f"{att_section}"
    )
    detail_md = (
        f"# {title}\n\n{info_table}\n"
        f"---\n\n## 原文\n\n{clean_body}\n\n"
        f"{att_section}"
    )

    write_text(clean_path, clean_md)
    write_text(detail_path, detail_md)

    return {
        "id": file_id, "title": title, "doc_id": doc_id,
        "doc_type": cls["doc_type"], "sub_type": cls["sub_type"],
        "industry": cls["industry"], "topic": cls["topic"],
        "publish_date": publish_date, "effective_date": effective_date,
        "issuing_org": issuing_org, "status": STATUS_ACTIVE,
        "source": source_platform, "source_type": "web",
        "source_url": source_url,
        "source_path": str(web_raw_path.relative_to(BASE_DIR)),
        "file_path": str(clean_path.relative_to(BASE_DIR)),
        "detail_path": str(detail_path.relative_to(BASE_DIR)),
        "original_asset_path": "",
        "summary": summary_text,
        # 额外字段
        "asset_name": "",
        "detail_name": detail_path.name,
    }


# ──────────────────────────────────────────────
# 主入口
# ──────────────────────────────────────────────

def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    # 处理 PDF
    for pdf_path in RAW_PDF_DIR.glob("*.pdf"):
        print(f"[PDF] {pdf_path.name}")
        records.append(process_pdf(pdf_path))

    # 处理网页（batch_crawl.py 抓取结果）
    if RAW_WEB_DIR.exists():
        for web_path in RAW_WEB_DIR.glob("*.md"):
            print(f"[网页] {web_path.name}")
            record = process_web(web_path)
            if record:
                records.append(record)

    if not records:
        print("没有找到可处理的文件。请先在 data_raw/pdfs/ 放 PDF，或运行 batch_crawl.py 抓取网页。")
        return

    save_csv(INDEX_FILE, records, INDEX_COLUMNS)
    save_csv(SOURCE_MANIFEST_FILE, records, MANIFEST_COLUMNS)
    save_csv(DETAIL_MAPPING_FILE, records, MAPPING_COLUMNS)
    write_text(DOCS_DIR / "index.md", build_docs_index(records))
    print(f"\n批处理完成，共处理 {len(records)} 个文件。")
    print(f"索引文件：{INDEX_FILE}")


if __name__ == "__main__":
    main()
