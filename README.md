# X Archive

把 X/Twitter 内容抓取成本地 Markdown，并用 MkDocs 生成可预览、可部署的静态归档站点。

## 技术栈

- Python 3.10+
- `argparse` 命令行入口：`python -m x_archive ...`
- Playwright Python：读取 X 页面和登录态
- 系统 Google Chrome：用于登录并复用 Cookie，不使用 Playwright 自带 Chromium
- MkDocs + Material：生成静态站点
- Vercel：按 `vercel.json` 构建部署
- `unittest`：单元测试

## 工作流程

```text
安装项目
  -> 首次登录并保存 Cookie
  -> 执行归档命令
  -> 写入 docs/ Markdown 和媒体
  -> 写入 reports/ 运行报告
  -> mkdocs serve 本地预览
  -> Vercel 部署静态站点
```

默认登录态文件：

```text
.x_archive/auth/default.json
```

该文件包含 Cookie，已被 `.gitignore` 排除，不要提交或分享。

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
pip install playwright
```

Conda 环境示例：

```powershell
D:\anaconda3\envs\AgentBase\python.exe -m pip install -e .
D:\anaconda3\envs\AgentBase\python.exe -m pip install playwright
```

本项目使用系统 Chrome，不需要执行 `playwright install chromium`。

## 获取登录态

首次使用真实抓取前运行一次：

```powershell
python -m x_archive auth login
```

命令会打开系统 Chrome。完成 X 登录后，回到终端按一次 Enter，Cookie 会保存到 `.x_archive/auth/default.json`。

如果 Chrome 不在默认位置：

```powershell
python -m x_archive auth login --chrome "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

## 使用

归档单条：

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890"
```

批量归档：

```powershell
python -m x_archive archive --urls ".\links.txt"
```

归档用户最新内容：

```powershell
python -m x_archive archive --username "username" --limit 20
```

测试/干跑，不访问 X：

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890" --provider fake
```

常用选项：

```text
--provider x_playwright      默认真实抓取
--provider fake              测试 provider
--docs-dir docs              Markdown 输出目录
--reports-dir reports        报告输出目录
--auth-state PATH            指定 Cookie 文件
--no-download-media          不下载媒体，只保留远程链接
```

## 预览、部署、测试

本地预览：

```powershell
mkdocs serve
```

Vercel 构建配置：

```json
{
  "buildCommand": "mkdocs build --strict",
  "outputDirectory": "site"
}
```

运行测试：

```powershell
python -m unittest
```

## 输出

```text
docs/
├── index.md
├── robots.txt
├── assets/
└── tweets/

reports/
├── latest.json
└── latest.md
```

说明：

- `docs/` 是 MkDocs 内容目录。
- `reports/` 保存最近一次归档报告。
- 媒体下载失败时，Markdown 会保留原始远程链接。
- Cookie 失效时，重新运行 `python -m x_archive auth login`。
- 项目只读取公开/已登录可见内容，不执行点赞、转发、评论、关注等写操作。
