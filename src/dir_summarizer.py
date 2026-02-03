"""
从指定目录读取 PDF 论文，生成单篇摘要与总结；摘要输出到该目录下的 summaries / summaries1 / summaries2 ...
"""
import re
from pathlib import Path

try:
    import fitz  # pymupdf
except ImportError:
    fitz = None


def _extract_text_from_pdf(pdf_path: Path, max_chars: int = 5000) -> str:
    """从 PDF 提取正文，用于摘要。"""
    if fitz is None:
        raise RuntimeError("请安装 pymupdf: pip install pymupdf")
    doc = fitz.open(pdf_path)
    try:
        parts = []
        for page in doc:
            parts.append(page.get_text())
        text = "\n".join(parts).strip()
        # 去掉过多空白与乱码
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text[:max_chars] if len(text) > max_chars else text
    finally:
        doc.close()


def _title_from_filename(path: Path) -> str:
    """用文件名（去掉 .pdf 和常见后缀）作为标题。"""
    name = path.stem
    # 常见 arXiv 风格：2401.12345v1_Some Title
    if "_" in name and name.split("_")[0].replace(".", "").isdigit():
        name = "_".join(name.split("_")[1:])
    return name.replace("_", " ").strip() or path.name


def list_papers_from_dir(dir_path: str | Path) -> list[dict]:
    """
    扫描目录下所有 PDF，提取正文，返回与 run_summaries 兼容的论文列表。
    每项含：title, summary_arxiv, authors, id, local_pdf；无 date（由调用方统一设批次日期）。
    """
    dir_path = Path(dir_path)
    if not dir_path.is_dir():
        return []
    papers = []
    for f in sorted(dir_path.iterdir()):
        if f.suffix.lower() != ".pdf":
            continue
        try:
            text = _extract_text_from_pdf(f)
        except Exception:
            text = ""
        title = _title_from_filename(f)
        # 若正文前几行像标题，可优先用（可选）
        if text and len(text) > 20:
            first_line = text.split("\n")[0].strip()
            if 10 <= len(first_line) <= 200 and not first_line.startswith("http"):
                title = first_line
        papers.append({
            "id": f.stem[:50],
            "title": title,
            "summary_arxiv": text,
            "authors": [],
            "local_pdf": str(f),
            "date": None,
        })
    return papers


def choose_summaries_dir(parent_dir: Path) -> Path:
    """
    在 parent_dir 下选择 summaries 输出目录：summaries；若已存在则 summaries1、summaries2 ...
    """
    parent_dir = Path(parent_dir)
    name = "summaries"
    candidate = parent_dir / name
    n = 0
    while candidate.exists():
        n += 1
        name = f"summaries{n}"
        candidate = parent_dir / name
    return candidate
