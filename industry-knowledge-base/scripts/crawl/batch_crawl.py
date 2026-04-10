"""
batch_crawl.py
==============
批量爬取 url_list.csv 中的网页，将结果保存为带前置信息的 Markdown 文件，
存放在 data_raw/web_pages/ 目录下，供 run_pipeline.py 后续处理。

用法：
  # 批量爬取 url_list.csv 中所有 URL
  python scripts/crawl/batch_crawl.py

  # 单独爬取一个 URL（快速测试）
  python scripts/crawl/batch_crawl.py --url "https://example.com" --platform "国家药监局" --industry cosmetics
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import re
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
URL_LIST = Path(__file__).parent / "url_list.csv"
WEB_RAW_DIR = BASE_DIR / "data_raw" / "web_pages"
ATTACHMENT_DIR = BASE_DIR / "data_raw" / "attachments"

# 识别为附件的文件后缀
ATTACHMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".rar", ".zip", ".xls", ".xlsx", ".wps"}

# 爬取间隔（秒），避免对服务器造成压力
CRAWL_DELAY = 2.0


def sanitize_filename(url: str) -> str:
    """将 URL 转换为合法的文件名。"""
    # 去掉协议和域名，保留路径部分
    path_part = re.sub(r"https?://[^/]+", "", url)
    cleaned = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", path_part, flags=re.UNICODE)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned[:100] or "page"


def extract_attachment_links(links: dict) -> list[dict]:
    """从 crawl4ai 的 links 结果中提取附件链接。"""
    attachments = []
    all_links = links.get("internal", []) + links.get("external", [])
    seen = set()
    for link in all_links:
        href = link.get("href", "")
        if not href or href in seen:
            continue
        # 检查后缀
        suffix = Path(href.split("?")[0]).suffix.lower()
        if suffix in ATTACHMENT_EXTENSIONS:
            seen.add(href)
            attachments.append({
                "text": link.get("text", "").strip() or href.split("/")[-1],
                "url": href,
            })
    return attachments


def build_yaml_attachments(attachments: list[dict]) -> str:
    """将附件列表序列化为 YAML 块（嵌入 frontmatter）。"""
    if not attachments:
        return "attachments: []"
    lines = ["attachments:"]
    for att in attachments:
        text = att["text"].replace('"', '\\"')
        url = att["url"].replace('"', '\\"')
        lines.append(f'  - text: "{text}"')
        lines.append(f'    url: "{url}"')
    return "\n".join(lines)


async def crawl_single(
    crawler,
    url: str,
    source_platform: str,
    industry: str,
    doc_type_hint: str,
) -> Path | None:
    """爬取单个 URL，保存结果文件，返回保存路径。"""
    try:
        result = await crawler.arun(url=url)
    except Exception as exc:
        print(f"  [错误] 爬取失败：{exc}")
        return None

    if not result.success:
        print(f"  [错误] 爬取返回失败状态：{result.error_message}")
        return None

    attachments = extract_attachment_links(result.links)
    att_block = build_yaml_attachments(attachments)

    # 构建前置信息（YAML frontmatter）
    frontmatter = (
        "---\n"
        f'source_url: "{url}"\n'
        f'source_platform: "{source_platform}"\n'
        f'industry: "{industry}"\n'
        f'doc_type_hint: "{doc_type_hint}"\n'
        f"{att_block}\n"
        "---\n"
    )

    content = frontmatter + "\n" + (result.markdown or "")

    filename = sanitize_filename(url) + ".md"
    output_path = WEB_RAW_DIR / filename
    output_path.write_text(content, encoding="utf-8")

    att_count = len(attachments)
    print(f"  [完成] 已保存：{filename}（发现 {att_count} 个附件链接）")
    if attachments:
        for att in attachments:
            print(f"    附件: {att['text']} -> {att['url']}")

    return output_path


async def run_batch(tasks: list[dict]) -> None:
    """批量爬取 URL 列表。"""
    # 延迟导入，避免未安装时报错影响其他模块
    try:
        from crawl4ai import AsyncWebCrawler
    except ImportError:
        print("错误：请先安装 crawl4ai：pip install crawl4ai")
        return

    WEB_RAW_DIR.mkdir(parents=True, exist_ok=True)
    ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)

    async with AsyncWebCrawler() as crawler:
        for i, task in enumerate(tasks):
            url = task.get("url", "").strip()
            if not url:
                continue
            platform = task.get("source_platform", "").strip()
            industry = task.get("industry", "general").strip()
            hint = task.get("doc_type_hint", "").strip()

            print(f"\n[{i+1}/{len(tasks)}] {url}")
            await crawl_single(crawler, url, platform, industry, hint)

            # 爬取间隔，避免频繁请求
            if i < len(tasks) - 1:
                time.sleep(CRAWL_DELAY)

    print(f"\n全部完成，结果保存在：{WEB_RAW_DIR}")


def load_url_list(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        print(f"URL 列表文件不存在：{csv_path}")
        return []
    with open(csv_path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> None:
    parser = argparse.ArgumentParser(description="批量爬取法规网页")
    parser.add_argument("--url", help="单独爬取指定 URL（跳过 url_list.csv）")
    parser.add_argument("--platform", default="", help="来源平台名称")
    parser.add_argument("--industry", default="general", help="行业标签")
    parser.add_argument("--hint", default="", help="文件类型提示")
    args = parser.parse_args()

    if args.url:
        tasks = [{"url": args.url, "source_platform": args.platform,
                  "industry": args.industry, "doc_type_hint": args.hint}]
    else:
        tasks = load_url_list(URL_LIST)
        if not tasks:
            print("url_list.csv 为空或不存在，请添加要爬取的 URL。")
            return

    asyncio.run(run_batch(tasks))


if __name__ == "__main__":
    main()
