"""
定时任务：每晚 23:00 抓取+摘要，次日 09:00 发送通知。
状态保存在 state.json，供 09:00 读取并推送。
"""
import json
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from .fetcher import fetch_and_download
from .summarizer import run_summaries
from .notifier import send_daily_notification


def load_config(config_path: str | Path) -> dict:
    import yaml
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_pipeline(config: dict, state_path: Path, project_root: Path | None = None, max_papers: int | None = None) -> None:
    """执行一次完整流程：抓取 → 下载 → 单篇摘要 → 当日总结，并写入 state。max_papers 若指定则仅处理前 N 篇（用于测试）。"""
    root = project_root or Path.cwd()
    paths = config.get("paths", {})
    papers_dir = Path(paths.get("papers_dir", "./papers"))
    summaries_dir = Path(paths.get("summaries_dir", "./summaries"))
    if not papers_dir.is_absolute():
        papers_dir = (root / papers_dir).resolve()
    if not summaries_dir.is_absolute():
        summaries_dir = (root / summaries_dir).resolve()
    search = config.get("search", {})
    summarizer_cfg = config.get("summarizer", {})

    papers = fetch_and_download(
        papers_dir=papers_dir,
        categories=search.get("categories", ["cs.CL", "cs.IR"]),
        keywords=search.get("keywords", ["large language model", "recommendation"]),
        max_results_per_category=search.get("max_results_per_category", 20),
        days_back=search.get("days_back", 1),
    )
    if not papers:
        state_path.write_text(json.dumps({
            "last_run": datetime.now().isoformat(),
            "date": datetime.now().strftime("%Y-%m-%d"),
            "papers_count": 0,
            "daily_summary_path": None,
        }, ensure_ascii=False, indent=2))
        return

    if max_papers is not None and max_papers > 0:
        papers = papers[:max_papers]
        print(f"[测试模式] 仅处理前 {len(papers)} 篇论文。")

    # 按论文日期分组，每日期单独生成摘要与当日总结，放入 summaries/YYYY-MM-DD/
    from collections import defaultdict
    by_date: dict[str, list[dict]] = defaultdict(list)
    for p in papers:
        d = p.get("date") or datetime.now().strftime("%Y-%m-%d")
        by_date[d].append(p)
    daily_summary_paths: list[str] = []
    for date_str in sorted(by_date.keys()):
        group = by_date[date_str]
        date_summaries_dir = summaries_dir / date_str
        _, _, daily_path = run_summaries(
            papers=group,
            summaries_dir=date_summaries_dir,
            provider=summarizer_cfg.get("provider", "openai"),
            model=summarizer_cfg.get("model", "gpt-4o-mini"),
            base_url=summarizer_cfg.get("base_url"),
            date_str=date_str,
        )
        daily_summary_paths.append(daily_path)
        print(f"  {date_str}: {len(group)} 篇 → {daily_path}")

    # 通知用最近一天的总结路径
    latest_date = sorted(by_date.keys())[-1] if by_date else datetime.now().strftime("%Y-%m-%d")
    total_count = sum(len(g) for g in by_date.values())
    state = {
        "last_run": datetime.now().isoformat(),
        "date": latest_date,
        "papers_count": total_count,
        "daily_summary_path": daily_summary_paths[-1] if daily_summary_paths else None,
        "daily_summary_paths": daily_summary_paths,
    }
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2))


def run_notification(config: dict, state_path: Path) -> None:
    """读取 state，若有昨日总结则发送通知。"""
    if not state_path.exists():
        return
    state = json.loads(state_path.read_text(encoding="utf-8"))
    path = state.get("daily_summary_path")
    date_str = state.get("date", "")
    count = state.get("papers_count", 0)
    if not path or not Path(path).exists():
        return
    send_daily_notification(date_str, count, path, config)


def main(config_path: str | Path, state_path: str | Path) -> None:
    config_path = Path(config_path)
    state_path = Path(state_path)
    project_root = config_path.parent
    config = load_config(config_path)

    schedule = config.get("schedule", {})
    fetch_time = schedule.get("fetch_time", "23:00")
    notify_time = schedule.get("notify_time", "09:00")
    h1, m1 = map(int, fetch_time.split(":"))
    h2, m2 = map(int, notify_time.split(":"))

    scheduler = BlockingScheduler()
    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=h1, minute=m1),
        args=[config, state_path],
        kwargs={"project_root": project_root},
        id="fetch_and_summarize",
    )
    scheduler.add_job(
        run_notification,
        CronTrigger(hour=h2, minute=m2),
        args=[config, state_path],
        id="notify",
    )
    print(f"已调度：每日 {fetch_time} 抓取与摘要，每日 {notify_time} 通知。按 Ctrl+C 退出。")
    scheduler.start()
