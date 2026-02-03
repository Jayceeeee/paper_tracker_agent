"""
使用 LLM 为每篇论文生成摘要，并生成当日总结。
"""
import os
import re
from datetime import datetime
from pathlib import Path
from openai import OpenAI


def _sanitize_filename(s: str, max_len: int = 120) -> str:
    """移除 Windows 非法字符，避免 OSError: Invalid argument。"""
    s = re.sub(r'[<>:"/\\|?*]', "_", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len] if len(s) > max_len else s


def _normalize_base_url(url: str, provider: str) -> str:
    """Ollama 等服务的 API 在 /v1 下，确保 base_url 以 /v1 结尾。"""
    url = url.rstrip("/")
    if provider == "ollama" or "11434" in url:
        if not url.endswith("/v1"):
            url = url + "/v1"
    return url


def get_client(provider: str, model: str, base_url: str | None = None) -> OpenAI:
    """创建 OpenAI 兼容的客户端。"""
    api_key = os.environ.get("OPENAI_API_KEY", "dummy")
    url = base_url or os.environ.get("OPENAI_BASE_URL")
    if url:
        url = _normalize_base_url(url, provider)
        return OpenAI(api_key=api_key, base_url=url)
    if provider == "ollama":
        return OpenAI(api_key="ollama", base_url="http://localhost:11434/v1")
    return OpenAI(api_key=api_key)


def summarize_paper(
    client: OpenAI,
    model: str,
    title: str,
    arxiv_abstract: str,
    authors: list[str],
) -> str:
    """对单篇论文生成结构化中文摘要（背景、本文工作、实验结果等）。"""
    authors_str = ", ".join(authors[:5])
    if len(authors) > 5:
        authors_str += " 等"
    prompt = f"""你是一位学术助手。请根据以下论文信息，用中文写一篇**结构化的摘要**，必须包含以下小节（使用 Markdown 的 ## 标题），每小节至少 2–4 句：

1. **## 背景**：该研究针对什么问题、属于什么领域，现有工作的不足或动机。
2. **## 本文工作**：本文提出的方法、模型或框架，核心思路与主要贡献。
3. **## 实验结果 / 主要结论**：关键实验设置、主要指标或发现，以及得出的结论或意义。

要求：
- 使用 **Markdown** 格式，小节标题用 ##，重要术语可加粗。
- 内容基于摘要原文归纳，不要编造；若摘要未明确写实验数字，可概括结论方向。
- 只输出上述三个小节及正文，不要输出「摘要：」等多余前缀。

标题：{title}
作者：{authors_str}
摘要（英文）：{arxiv_abstract[:4000]}

请直接输出 Markdown 格式的摘要正文。"""
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1200,
    )
    raw = (resp.choices[0].message.content or "").strip()
    # 去掉模型可能输出的 ```markdown ... ``` 包装，保证 .md 文件纯净
    if raw.startswith("```"):
        lines = raw.split("\n")
        if lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines)
    return raw


def _build_daily_overview(
    client: OpenAI,
    model: str,
    date_str: str,
    paper_titles: list[str],
) -> str:
    """仅用 LLM 生成当日总览（2–3 句），不列举具体篇名，保证不丢篇、不编造。"""
    n = len(paper_titles)
    titles_blob = "\n".join(f"- {t}" for t in paper_titles[:80])  # 最多 80 篇标题
    prompt = f"""你是一位学术助手。以下是 {date_str} 当日收录/更新的 **共 {n} 篇** 论文标题（领域：LLM、搜索与推荐）。请用中文写 **2–3 句** 总览，概括当天论文的整体方向与热点。不要列举具体篇名，不要输出任何标题或前缀，只输出总览正文。"""

    prompt += f"\n\n论文标题列表（共 {n} 篇）：\n{titles_blob}"
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=300,
    )
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        if lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines)
    return raw


def summarize_daily(
    client: OpenAI,
    model: str,
    date_str: str,
    paper_summaries: list[dict],
) -> str:
    """生成当日总结：总览由 LLM 生成，各篇摘要按实际列表逐条拼接，保证篇数与内容与真实论文完全一致。"""
    n = len(paper_summaries)
    overview = _build_daily_overview(
        client, model, date_str, [p.get("title", "") for p in paper_summaries]
    )
    parts = [
        f"# 当日论文总结 · {date_str}",
        "",
        f"**共 {n} 篇论文**",
        "",
        "## 总览",
        "",
        overview,
        "",
        f"## 各篇摘要（共 {n} 篇）",
        "",
    ]
    for i, p in enumerate(paper_summaries, 1):
        title = p.get("title", "")
        summary = (p.get("summary") or "").strip()
        parts.append(f"### {i}. {title}")
        parts.append("")
        parts.append(summary)
        parts.append("")
    return "\n".join(parts).strip()


def run_summaries(
    papers: list[dict],
    summaries_dir: str | Path,
    provider: str = "openai",
    model: str = "gpt-4o-mini",
    base_url: str | None = None,
    date_str: str | None = None,
) -> tuple[list[dict], str, str]:
    """
    对每篇论文生成摘要，再生成当日总结；写入 summaries_dir，并返回 (论文列表, 当日总结正文, 当日总结文件路径)。
    date_str 若指定则用于当日总结标题与文件名；否则用今天。
    """
    summaries_dir = Path(summaries_dir)
    summaries_dir.mkdir(parents=True, exist_ok=True)
    client = get_client(provider, model, base_url)
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")

    for p in papers:
        p["summary"] = summarize_paper(
            client, model,
            p.get("title", ""),
            p.get("summary_arxiv", ""),
            p.get("authors", []),
        )
        # 单篇摘要可选择性写入单独文件（标题需过滤 Windows 非法字符）
        safe_title = _sanitize_filename(p.get("title", "unknown")[:80])
        arxiv_id = (p.get("id", "") or "").split("/")[-1].replace(".", "_")[:25]
        single_path = summaries_dir / f"single_{arxiv_id}_{safe_title}.md"
        single_path.write_text(p["summary"], encoding="utf-8")

    daily_summary = summarize_daily(client, model, date_str, papers)
    daily_path = summaries_dir / f"daily_summary_{date_str}.md"
    daily_path.write_text(daily_summary, encoding="utf-8")
    return papers, daily_summary, str(daily_path)
