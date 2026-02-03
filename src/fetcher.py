"""
从 arXiv 等来源搜索并下载 LLM / 搜索推荐相关论文。
"""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import arxiv
import requests


def _sanitize_filename(s: str, max_len: int = 180) -> str:
    s = re.sub(r'[<>:"/\\|?*]', "_", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len] if len(s) > max_len else s


def search_arxiv(
    categories: list[str],
    keywords: list[str],
    max_results: int = 50,
    days_back: int = 1,
) -> list[arxiv.Result]:
    """在 arXiv 上按分类与关键词搜索最近提交的论文。"""
    since = datetime.now(timezone.utc) - timedelta(days=days_back)
    all_results: dict[str, arxiv.Result] = {}

    for cat in categories:
        query = f"cat:{cat}"
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending,
        )
        for r in search.results():
            # 按提交时间 published 过滤「新增」论文（比 updated 更符合「每日新增」）
            dt = getattr(r, "published", None) or r.updated
            if dt is None:
                continue
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc)
            else:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt < since:
                continue
            # 关键词过滤（标题或摘要）
            text = (r.title + " " + (r.summary or "")).lower()
            if not any(kw.lower() in text for kw in keywords):
                continue
            all_results[r.entry_id] = r
            if len(all_results) >= max_results:
                break
        if len(all_results) >= max_results:
            break

    return list(all_results.values())[:max_results]


def _paper_date(r: arxiv.Result) -> str:
    """从论文结果得到日期 YYYY-MM-DD（用于按日期分目录）。"""
    dt = getattr(r, "published", None) or r.updated
    if dt is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%d")


def download_pdf(result: arxiv.Result, dest_dir: Path, date_subdir: str | None = None) -> Optional[Path]:
    """下载单篇论文 PDF 到 dest_dir（可选 date_subdir 如 2025-02-01），返回本地路径或 None。"""
    dest_dir = Path(dest_dir)
    if date_subdir:
        dest_dir = dest_dir / date_subdir
    dest_dir.mkdir(parents=True, exist_ok=True)
    title = _sanitize_filename(result.title)
    safe_id = result.entry_id.split("/")[-1].replace(".", "_")
    filename = (f"{safe_id}_{title}.pdf")[:200]
    if not filename.endswith(".pdf"):
        filename += ".pdf"
    filepath = dest_dir / filename
    if filepath.exists():
        return filepath
    try:
        pdf_url = result.pdf_url
        resp = requests.get(pdf_url, timeout=60)
        resp.raise_for_status()
        filepath.write_bytes(resp.content)
        return filepath
    except Exception:
        return None


def fetch_and_download(
    papers_dir: str | Path,
    categories: list[str],
    keywords: list[str],
    max_results_per_category: int = 20,
    days_back: int = 1,
) -> list[dict]:
    """
    搜索 arXiv 并下载 PDF，返回每篇论文的信息（含本地路径）。
    """
    papers_dir = Path(papers_dir)
    papers_dir.mkdir(parents=True, exist_ok=True)
    max_total = max_results_per_category * max(len(categories), 1)
    results = search_arxiv(
        categories=categories,
        keywords=keywords,
        max_results=max_total,
        days_back=days_back,
    )
    if not results:
        # 若最近 N 天无匹配，尝试放宽到 7 天以免一次都拿不到
        if days_back < 7:
            results = search_arxiv(
                categories=categories,
                keywords=keywords,
                max_results=max_total,
                days_back=7,
            )
    papers = []
    for r in results:
        date_str = _paper_date(r)
        local_path = download_pdf(r, papers_dir, date_subdir=date_str)
        papers.append({
            "id": r.entry_id,
            "title": r.title,
            "summary_arxiv": r.summary or "",
            "authors": [a.name for a in r.authors],
            "updated": r.updated.isoformat() if r.updated else "",
            "pdf_url": r.pdf_url,
            "local_pdf": str(local_path) if local_path else None,
            "date": date_str,
        })
    return papers
