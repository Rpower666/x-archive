# X Archive

X Archive 是一个命令行归档工具，用于把 X/Twitter 内容抓取为本地 Markdown，并生成可部署到 Vercel 的 MkDocs 静态站点。

当前版本定位为 MVP：支持单条链接、多链接文件、用户时间线归档入口，默认使用 Playwright 登录态访问 X；媒体会尽量下载到本地，失败时保留原始远程链接，避免归档内容中断。

## 功能

- 归档单条 X/Twitter URL。
- 从文本文件批量归档多条 URL。
- 按用户名和数量限制归档用户时间线。
- 默认 provider 为 `x_playwright`，用于真实 X 页面抓取。
- 提供 `fake` provider，用于测试、演示和本地干跑。
- 生成 MkDocs 兼容 Markdown 页面。
- 下载媒体到 `docs/assets/`，下载失败时保留远程媒体 URL。
- 生成归档报告：`reports/latest.json` 和 `reports/latest.md`。
- 默认包含 `docs/robots.txt` 禁止搜索引擎抓取。
- 默认不生成 sitemap，Vercel 公开链接可访问，但不主动帮助搜索引擎收录。

## 项目结构

```text
.
├── docs/                  # MkDocs 内容输出目录
│   ├── index.md
│   ├── robots.txt
│   └── tweets/
├── reports/               # 归档报告输出目录，默认不提交
├── tests/                 # 单元测试
├── x_archive/             # CLI 与归档逻辑
│   ├── cli.py
│   ├── markdown.py
│   ├── media.py
│   ├── site.py
│   └── providers/
├── mkdocs.yml
├── pyproject.toml
├── requirements.txt
└── vercel.json
```

## 安装

建议使用虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
pip install -r requirements.txt
```

如果要使用真实 X provider，还需要安装 Playwright：

```powershell
pip install playwright
python -m playwright install chromium
```

## 登录态

真实 X 抓取通常需要登录态。当前 CLI 尚未实现 `auth login` 命令，请先自行生成 Playwright `storage_state` JSON，然后通过参数或环境变量传入。

推荐保存到：

```text
.x_archive/auth/default.json
```

`.gitignore` 已忽略 `.x_archive/auth/`，不要提交任何登录态文件。

生成登录态示例：

```python
from pathlib import Path
from playwright.sync_api import sync_playwright

auth_path = Path(".x_archive/auth/default.json")
auth_path.parent.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://x.com/login")
    input("完成登录后按 Enter 保存登录态...")
    context.storage_state(path=str(auth_path))
    browser.close()
```

使用登录态：

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890" --auth-state ".x_archive/auth/default.json"
```

也可以使用环境变量：

```powershell
$env:X_ARCHIVE_PLAYWRIGHT_STORAGE_STATE=".x_archive/auth/default.json"
python -m x_archive archive --url "https://x.com/user/status/1234567890"
```

## 使用

统一入口：

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890" --auth-state ".x_archive/auth/default.json"
python -m x_archive archive --urls ".\links.txt" --auth-state ".x_archive/auth/default.json"
python -m x_archive archive --username "username" --limit 20 --auth-state ".x_archive/auth/default.json"
```

兼容入口：

```powershell
python -m x_archive archive-url "https://x.com/user/status/1234567890" --auth-state ".x_archive/auth/default.json"
python -m x_archive archive-urls ".\links.txt" --auth-state ".x_archive/auth/default.json"
python -m x_archive archive-user "username" --limit 20 --auth-state ".x_archive/auth/default.json"
```

常用选项：

```powershell
--provider x_playwright      # 默认真实 provider
--provider fake              # 测试 provider
--docs-dir docs              # Markdown 输出目录
--reports-dir reports        # 报告输出目录
--auth-state PATH            # Playwright 登录态文件
--no-download-media          # 不下载媒体，只保留远程链接
```

本地干跑示例：

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890" --provider fake
```

## 输出

归档成功后，常见输出包括：

```text
docs/
├── index.md
├── robots.txt
├── assets/
│   └── <tweet_id>/
└── tweets/
    ├── index.md
    └── <year>/
        └── <month>/
            └── <tweet_id>.md

reports/
├── latest.json
└── latest.md
```

媒体处理策略：

- 下载成功：Markdown 使用本地 `docs/assets/<tweet_id>/...` 路径。
- 下载失败：Markdown 保留远程媒体 URL。
- 使用 `--no-download-media`：不下载媒体，直接保留远程 URL。

## 本地预览

```powershell
mkdocs serve
```

打开 MkDocs 输出的本地地址即可预览归档站点。

## 部署到 Vercel

项目已包含 `vercel.json`：

```json
{
  "buildCommand": "mkdocs build --strict",
  "outputDirectory": "site"
}
```

可以将仓库连接到 Vercel，或使用 Vercel CLI 部署。部署后链接是公开可访问的，但由于 `docs/robots.txt` 默认禁止抓取，且项目默认不生成 sitemap，因此不会主动帮助搜索引擎收录。

## 测试

```powershell
python -m unittest
```

当前测试覆盖 URL 解析、Markdown 生成、站点生成、CLI 参数逻辑和 Playwright provider 的可测试边界。

## 已知限制

- 当前 CLI 尚未实现交互式 `auth login`。
- 真实 X 页面结构和反自动化策略可能变化，`x_playwright` provider 需要持续维护。
- 项目只做归档读取，不执行点赞、转发、评论、关注等写操作。
- 默认不生成 sitemap。
- 默认通过 `robots.txt` 禁止搜索引擎抓取生成站点。

## GitHub

远程仓库：

```text
git@github.com:Rpower666/x-archive.git
```

如果本地提交尚未推送，可以执行：

```powershell
git push -u origin main
```
