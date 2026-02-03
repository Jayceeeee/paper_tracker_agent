"""
论文追踪 Agent 入口。
- 直接运行一次：python main.py run
- 启动定时任务（23:00 抓取，09:00 通知）：python main.py schedule
"""
import argparse
import os
import sys
from pathlib import Path

# 确保项目根在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dotenv import load_dotenv

load_dotenv()

CONFIG_PATH = Path(__file__).parent / "config.yaml"
STATE_PATH = Path(__file__).parent / "state.json"


def cmd_run(config_path: Path, state_path: Path, max_papers: int | None = None) -> None:
    """立即执行一次：抓取 + 摘要（不发送通知）。"""
    from src.scheduler import load_config, run_pipeline
    if not config_path.exists():
        print("请复制 config.example.yaml 为 config.yaml 并填写配置。")
        sys.exit(1)
    config = load_config(config_path)
    run_pipeline(config, state_path, project_root=config_path.parent, max_papers=max_papers)
    print("本次运行完成。")


def cmd_schedule(config_path: Path, state_path: Path) -> None:
    """启动定时任务。"""
    from src.scheduler import main as scheduler_main
    if not config_path.exists():
        print("请复制 config.example.yaml 为 config.yaml 并填写配置。")
        sys.exit(1)
    scheduler_main(config_path, state_path)


def cmd_notify(config_path: Path, state_path: Path) -> None:
    """仅发送一次通知（使用上次 run 生成的 state）。"""
    from src.scheduler import load_config, run_notification
    if not config_path.exists():
        print("请复制 config.example.yaml 为 config.yaml 并填写配置。")
        sys.exit(1)
    config = load_config(config_path)
    run_notification(config, state_path)
    print("通知已发送（若已配置）。")


def cmd_summarize_dir(config_path: Path, dir_path: Path) -> None:
    """从指定目录读取所有 PDF，生成单篇摘要与总结，输出到该目录下的 summaries / summaries1 / summaries2 ..."""
    from src.scheduler import load_config
    from src.summarizer import run_summaries
    from src.dir_summarizer import list_papers_from_dir, choose_summaries_dir
    from datetime import datetime

    if not config_path.exists():
        print("请复制 config.example.yaml 为 config.yaml 并填写配置。")
        sys.exit(1)
    dir_path = Path(dir_path).resolve()
    if not dir_path.is_dir():
        print(f"目录不存在或不是目录: {dir_path}")
        sys.exit(1)
    papers = list_papers_from_dir(dir_path)
    if not papers:
        print(f"该目录下未找到 PDF 文件: {dir_path}")
        sys.exit(1)
    out_dir = choose_summaries_dir(dir_path)
    print(f"共 {len(papers)} 篇 PDF，摘要将写入: {out_dir}")
    config = load_config(config_path)
    summarizer_cfg = config.get("summarizer", {})
    date_str = datetime.now().strftime("%Y-%m-%d")
    run_summaries(
        papers=papers,
        summaries_dir=out_dir,
        provider=summarizer_cfg.get("provider", "openai"),
        model=summarizer_cfg.get("model", "gpt-4o-mini"),
        base_url=summarizer_cfg.get("base_url"),
        date_str=date_str,
    )
    print(f"完成。单篇摘要与总结已写入: {out_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="论文追踪 Agent：抓取 LLM/搜索推荐论文并生成每日摘要")
    parser.add_argument(
        "command",
        choices=["run", "schedule", "notify", "summarize-dir"],
        help="run=执行一次抓取与摘要; schedule=启动定时任务; notify=仅发送通知; summarize-dir=从指定目录读 PDF 生成摘要",
    )
    parser.add_argument("--config", type=Path, default=CONFIG_PATH, help="配置文件路径")
    parser.add_argument("--state", type=Path, default=STATE_PATH, help="状态文件路径")
    parser.add_argument("--max-papers", type=int, default=None, metavar="N", help="仅对前 N 篇论文生成摘要（用于测试）")
    parser.add_argument("--dir", type=Path, default=None, metavar="PATH", help="summarize-dir 时指定论文目录（PDF 所在目录）")
    args = parser.parse_args()

    if args.command == "run":
        cmd_run(args.config, args.state, max_papers=args.max_papers)
    elif args.command == "schedule":
        cmd_schedule(args.config, args.state)
    elif args.command == "notify":
        cmd_notify(args.config, args.state)
    elif args.command == "summarize-dir":
        if not args.dir:
            print("请使用 --dir 指定论文目录，例如: python main.py summarize-dir --dir D:/Papers")
            sys.exit(1)
        cmd_summarize_dir(args.config, args.dir)


if __name__ == "__main__":
    main()
