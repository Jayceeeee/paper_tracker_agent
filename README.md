# 论文追踪 Agent 个人助手

从 arXiv 等权威来源自动抓取 **LLM** 与 **搜索推荐** 领域的最新论文，下载到本地、生成单篇与当日总结，并支持每晚 23:00 定时运行、次日 09:00 通知推送。

## 功能

1. **论文抓取与下载**：按分类（如 `cs.CL`、`cs.IR`）与关键词在 arXiv 搜索最近更新论文，并下载 PDF 到本地；**按论文日期**放入 `papers/YYYY-MM-DD/`。
2. **摘要生成**：对每篇论文生成中文摘要，**按日期**放入 `summaries/YYYY-MM-DD/`；**当日总结**只汇总该日期的论文，一篇一日。
3. **定时与通知**：每晚 23:00 自动执行抓取与摘要；次日 09:00 进行通知推送（桌面 / 邮件 / Webhook）。
4. **指定目录摘要**：对任意目录下的 PDF 论文，生成单篇摘要与总结，输出到该目录下的 `summaries`（若已存在则 `summaries1`、`summaries2`…）。

## 环境要求

- Python 3.10+
- OpenAI API Key（或兼容 API，如 Ollama）用于摘要生成

## 安装

```bash
cd paper_tracker_agent
pip install -r requirements.txt
```

## 配置

1. 复制配置与环境示例并编辑：

```bash
copy config.example.yaml config.yaml
copy .env.example .env
```

2. 在 **config.yaml** 中设置：
   - **paths**：`papers_dir`（论文 PDF 目录）、`summaries_dir`（摘要输出目录）。
   - **search**：`categories`、`keywords`、`max_results_per_category`、`days_back`。
   - **summarizer**：`provider`（openai / ollama）、`model`、可选 `base_url`。
   - **schedule**：`fetch_time`（默认 23:00）、`notify_time`（默认 09:00）。
   - **notification**：桌面通知、邮件、Webhook（钉钉/飞书等）按需开启。

3. 在 **.env** 中设置：
   - `OPENAI_API_KEY`：若使用 OpenAI 或兼容 API，必填。
   - 使用 Ollama 时可不填 API Key，在 config 中设置 `provider: ollama` 与 `base_url`（或使用默认 `http://localhost:11434/v1`）。
   - 若启用邮件通知，设置 `EMAIL_PASSWORD`（或 config 中 `password_env` 指定的环境变量名）。

## 使用

- **立即执行一次**（抓取 + 摘要，不发送通知）：
  ```bash
  python main.py run
  ```

- **启动定时任务**（每晚 23:00 抓取，次日 09:00 通知）：
  ```bash
  python main.py schedule
  ```
  保持终端运行；按 Ctrl+C 退出。

- **仅发送一次通知**（使用上次 run 生成的 state 与总结文件）：
  ```bash
  python main.py notify
  ```

- **从指定目录读取 PDF 并生成摘要与总结**（不抓取，仅对本机已有 PDF）：
  ```bash
  python main.py summarize-dir --dir D:/MyPapers
  ```
  摘要会写入该目录下的 `summaries`；若已存在则依次使用 `summaries1`、`summaries2`…。

## 输出说明

- **papers/**：按**论文日期**分目录存放 PDF，如 `papers/2025-02-01/xxx.pdf`。
- **summaries/**：按**日期**分目录，每日期下：
  - `single_<id>_<标题>.md`：该日每篇论文的中文摘要（Markdown 格式）。
  - `daily_summary_YYYY-MM-DD.md`：**该日**所有论文的一篇总结（一篇一日）。
- **state.json**：最近一次 run 的日期、论文数量、当日总结路径，供 09:00 通知使用。

## 通知方式

- **桌面通知**：默认开启，依赖 `plyer`。
- **邮件**：在 config 的 `notification.email` 中启用并填写 SMTP 与收件人，密码用环境变量。
- **Webhook**：在 `notification.webhook` 中填写 URL，`type` 可选 `dingtalk`、`feishu`、`wecom`、`generic`。

## 扩展

- 可在 **config.yaml** 的 `search.categories` 与 `search.keywords` 中增加领域与关键词。
- 摘要模型可在 `summarizer` 中切换为 `gpt-4o`、`ollama/llama3` 等。

## 许可证

MIT
