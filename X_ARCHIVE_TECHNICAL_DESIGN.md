# X 内容归档工具 MVP 技术规格

## 目标

构建一个命令行 X 内容归档工具，将用户指定的 X/Twitter 内容采集为本地 Markdown，并生成可部署到 Vercel 的 MkDocs 静态站点。

第一版用户是项目维护者本人或受信任的本地操作者。工具默认在本地运行，复用用户已经授权的 X 登录态，只做读取和归档，不执行任何发帖、点赞、评论、转发等写操作。

MVP 成功标准：

- 可以归档单条 tweet 链接。
- 可以归档包含多条 tweet 链接的文本文件。
- 可以按 `username + limit` 归档某用户最近 N 条内容。
- 真实采集默认使用 Playwright 登录态 provider。
- 每条 tweet 生成一个确定路径的 Markdown 文件。
- 媒体尽力下载到本地；下载失败时 Markdown 保留远程链接，且不让整条归档失败。
- 同一 tweet id 重复归档时覆盖旧 Markdown 和该 tweet 的本地媒体目录。
- 批量归档时单条失败继续处理，最后输出机器可读和人类可读的结果报告。
- 生成最小 MkDocs 索引：`docs/index.md` 和 `docs/tweets/index.md`。
- 生成 Vercel 可部署的静态站配置。
- 生成 `docs/robots.txt` 禁止搜索引擎抓取；默认不生成 sitemap。

## 非目标

第一版不做以下事情：

- 不做全站搜索。
- 不做大规模时间线爬取。
- 不做线程完整展开保证。
- 不做评论区采集。
- 不做发帖、点赞、评论、转发等写操作。
- 不做网页表单工具或后台管理系统。
- 不做复杂权限系统。
- 不主动帮助搜索引擎收录。
- 默认不生成 sitemap。
- 不依赖 Agent Reach 作为运行时组件。
- 不使用 Selenium。
- 不承诺公开未登录页面 provider 可用。

## 已接受架构决策

### 采集 provider

MVP 默认真实采集 provider 是 `x_playwright`，即 Playwright 登录态 provider。

原因：

- X 未登录访问经常受限，公开页面解析不稳定。
- 第一版已经确认需要登录态。
- Playwright 能复用浏览器登录态，适合先建立可用闭环。
- provider 接口可隔离页面结构变化，后续仍可添加其他 provider。

`x_public` 不是 MVP 默认 provider。可以保留接口占位或后续实现，但第一版验收不依赖公开页面 provider。

### 登录态策略

MVP 不收集 X 用户名和密码。登录态由用户在本地浏览器交互中完成，并由 Playwright 保存为 `storage_state` JSON。

默认登录态文件：

```text
.x_archive/auth/default.json
```

要求：

- `auth login` 命令以 headed 浏览器打开 X 登录页。
- 用户手动完成登录。
- 工具保存 Playwright `storage_state` 到指定路径。
- 归档命令默认读取 `.x_archive/auth/default.json`。
- 归档命令允许通过 `--auth-state PATH` 覆盖登录态路径。
- 登录态文件不得写入 `docs/`，不得进入生成站点。
- 项目应将 `.x_archive/auth/` 加入 `.gitignore`。
- 如果登录态不存在、过期或无权访问目标内容，provider 返回认证错误；CLI 对单条归档返回失败，对批量归档记录该条失败并继续。

### 媒体策略

MVP 归档图片和视频的可获得资源。

要求：

- provider 从页面提取媒体远程 URL 和类型。
- downloader 尽力下载媒体到 `docs/assets/tweets/{tweet_id}/`。
- 下载成功时 Markdown 优先引用本地相对路径。
- 下载失败时记录错误，并在 Markdown 中保留远程 URL。
- 媒体下载失败不影响该 tweet 的 Markdown 生成。
- 如果正文采集成功但部分媒体失败，该条结果状态为 `success_with_warnings`。

### 覆盖策略

tweet id 是归档主键。同一 tweet id 重复归档时覆盖。

要求：

- Markdown 输出路径由 tweet id 和发布时间决定。
- 再次归档同一 tweet id 时，删除或替换该 tweet 的旧 Markdown。
- 再次归档同一 tweet id 时，清理并重建 `docs/assets/tweets/{tweet_id}/`。
- `docs/tweets/index.md` 以最新本地归档结果重建，不保留旧重复项。
- 批量输入中出现重复 tweet id 时，按输入顺序处理，后出现的结果覆盖先出现的结果。

### 部署与收录策略

站点可部署到 Vercel，链接可打开，但默认不主动支持搜索引擎收录。

要求：

- 生成 `mkdocs.yml`。
- 生成 `vercel.json`，构建命令为 `mkdocs build`，输出目录为 `site`。
- 生成 `docs/robots.txt`，内容禁止所有搜索引擎抓取：

```text
User-agent: *
Disallow: /
```

- 默认不生成 `sitemap.xml`。
- `mkdocs.yml` 不启用 sitemap 插件。

## 总体架构

```text
CLI 输入层
  archive --url
  archive --urls
  archive --username --limit
  auth login

采集层
  XCollector 接口
  PlaywrightXProvider 默认实现

标准化层
  TweetRecord
  MediaRecord
  ArchiveResult

落盘层
  Markdown 渲染
  媒体下载
  索引重建
  报告生成

站点层
  MkDocs 配置
  robots.txt
  Vercel 配置
```

## 命令行规格

### 初始化或刷新登录态

```powershell
python -m x_archive auth login
python -m x_archive auth login --auth-state ".x_archive/auth/personal.json"
```

行为：

- 打开 headed Chromium。
- 进入 `https://x.com/login`。
- 等待用户完成登录。
- 用户确认后保存 Playwright `storage_state`。
- 如果保存失败，命令以非零退出码失败。

### 归档单条链接

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890"
python -m x_archive archive --url "https://x.com/user/status/1234567890" --auth-state ".x_archive/auth/personal.json"
```

行为：

- 从 URL 解析 tweet id。
- 使用默认 `x_playwright` provider 采集内容。
- 下载媒体。
- 写入 Markdown。
- 重建 `docs/index.md` 和 `docs/tweets/index.md`。
- 写入本次运行报告。

### 归档多条链接

```powershell
python -m x_archive archive --urls links.txt
```

`links.txt` 示例：

```text
https://x.com/user/status/123
https://x.com/user/status/456
https://x.com/user/status/789
```

行为：

- 空行忽略。
- `#` 开头的行作为注释忽略。
- 每个有效链接独立处理。
- 单条失败不终止批次。
- 最后生成汇总报告，并在存在任意失败时返回非零退出码。

### 按用户归档最近 N 条

```powershell
python -m x_archive archive --username user --limit 20
```

行为：

- 使用登录态访问用户主页。
- 按页面可见的最新内容获取最多 `limit` 条 tweet。
- 对已解析出的 tweet URL 逐条执行归档流程。
- 处理顺序按发布时间倒序。
- 单条失败继续。
- 如果用户主页无法访问或无法解析出任何 tweet，命令失败并写入报告。

### provider 选择

```powershell
python -m x_archive archive --url "https://x.com/user/status/1234567890" --provider x_playwright
```

MVP 只要求 `x_playwright` 可用。`--provider` 默认值必须是 `x_playwright`。传入未实现 provider 时返回配置错误。

## Provider 接口契约

内部采集接口先按同步或异步实现均可，但对上层暴露的语义必须稳定。

```text
XCollector
  fetch_tweet_by_url(url, auth_state) -> TweetRecord
  fetch_tweets_by_urls(urls, auth_state) -> list[FetchItemResult]
  fetch_latest_by_username(username, limit, auth_state) -> list[TweetRecord]
```

要求：

- provider 必须验证输入 URL 或 username。
- provider 必须把第三方页面内容当作不可信数据处理。
- provider 不得把 Playwright page、locator、selector 等实现细节泄漏给上层。
- provider 返回的 `TweetRecord` 必须使用项目统一字段。
- provider 失败必须返回结构化错误，不应让原始异常直接穿透到 CLI。
- provider 不负责 Markdown 写入和媒体落盘。

### PlaywrightXProvider 行为

`PlaywrightXProvider` 是 MVP 默认真实采集实现。

采集单条 tweet：

- 载入 `auth_state`。
- 以 headless 浏览器打开 tweet URL。
- 等待 tweet 主体区域加载。
- 解析 tweet id、作者、正文、发布时间和媒体 URL。
- 尽量解析引用 tweet、转推或回复关系；无法稳定获得时字段为空，不导致失败。
- 页面提示登录过期、权限不足、内容不可见时返回明确错误。

采集用户最近 N 条：

- 载入 `auth_state`。
- 打开 `https://x.com/{username}`。
- 滚动直到收集到 `limit` 条或达到合理上限。
- 提取每条 tweet 的 URL 或 tweet id。
- 对每条 tweet 复用单条采集流程，避免列表页字段不完整。

建议的错误码：

```text
INVALID_INPUT
AUTH_STATE_MISSING
AUTH_EXPIRED
NOT_FOUND
FORBIDDEN
RATE_LIMITED
PAGE_STRUCTURE_CHANGED
NETWORK_ERROR
MEDIA_DOWNLOAD_FAILED
UNKNOWN_ERROR
```

## 数据结构规格

### TweetRecord

```text
tweet_id: string
url: string
author_name: string | null
author_username: string | null
published_at: datetime | null
archived_at: datetime
text: string
media: list[MediaRecord]
quoted_tweet: TweetReference | null
retweeted_tweet: TweetReference | null
reply_to: TweetReference | null
tags: list[string]
raw: object | null
```

字段要求：

- `tweet_id` 必填，来自 URL 或页面数据。
- `url` 必填，存规范化后的 `https://x.com/{username}/status/{tweet_id}`；用户名未知时允许保留原始 URL。
- `archived_at` 必填，使用归档时刻。
- `text` 必填；如果页面可见但正文为空，写空字符串。
- `raw` 仅保存调试需要的最小结构化信息，不保存 cookie、token 或完整 HTML。

### MediaRecord

```text
media_id: string | null
type: image | video | gif | unknown
remote_url: string
local_path: string | null
download_status: downloaded | remote_only | failed
error_code: string | null
```

字段要求：

- `remote_url` 必填。
- 下载成功时 `local_path` 指向 `docs/` 内的相对路径。
- 下载失败时 `download_status` 为 `remote_only` 或 `failed`，Markdown 仍展示 `remote_url`。

### ArchiveResult

```text
input: string
tweet_id: string | null
status: success | success_with_warnings | failed
markdown_path: string | null
media_downloaded: int
media_remote_only: int
warnings: list[ArchiveIssue]
errors: list[ArchiveIssue]
```

`ArchiveIssue`：

```text
code: string
message: string
details: object | null
```

## Markdown 输出规格

单条 tweet 输出为独立 Markdown 文件。

默认路径：

```text
docs/tweets/{yyyy}/{mm}/{tweet_id}.md
```

如果 `published_at` 不可用，使用 `archived_at` 的年月。

示例：

```markdown
---
source: x
tweet_id: "1234567890"
url: "https://x.com/user/status/1234567890"
author_name: "User"
author_username: "user"
published_at: "2026-06-24T10:30:00Z"
archived_at: "2026-06-24T12:00:00Z"
archive_status: "success_with_warnings"
tags: []
---

# @user: 2026-06-24

推文正文内容。

## Media

![image](../../../assets/tweets/1234567890/image-01.jpg)

[Remote media 02](https://pbs.twimg.com/media/example.jpg)

## Source

[Original tweet](https://x.com/user/status/1234567890)
```

要求：

- front matter 字段稳定，便于后续索引和测试。
- 正文中的用户内容按 Markdown 安全转义，避免破坏页面结构。
- 媒体本地路径必须相对当前 Markdown 文件可访问。
- 远程媒体链接必须保留原 URL。

## 目录结构

建议项目结构：

```text
.
  x_archive/
    __init__.py
    __main__.py
    cli.py
    models.py
    markdown.py
    media.py
    reports.py
    site.py
    providers/
      __init__.py
      base.py
      x_playwright.py

  docs/
    index.md
    robots.txt
    tweets/
      index.md
      2026/
        06/
          1234567890.md
    assets/
      tweets/
        1234567890/
          image-01.jpg

  reports/
    latest.json
    latest.md

  tests/
    test_url_parser.py
    test_markdown.py
    test_media.py
    test_reports.py
    test_site_generation.py
    test_provider_contract.py

  .x_archive/
    auth/
      default.json

  mkdocs.yml
  vercel.json
  pyproject.toml
  README.md
```

注意：`.x_archive/auth/` 是本地敏感目录，应加入 `.gitignore`。

## 索引页规格

MVP 只要求两个索引页。

### `docs/index.md`

内容：

- 站点标题。
- 最近归档时间。
- 指向 `tweets/index.md` 的链接。

### `docs/tweets/index.md`

内容：

- 所有已归档 tweet 列表。
- 默认按 `published_at` 倒序；缺失时按 `archived_at` 倒序。
- 每项至少包含日期、作者、正文摘要和本地 Markdown 链接。
- 同一 tweet id 只出现一次。

不要求按作者、标签、月份生成额外索引。

## MkDocs 与 Vercel 规格

`mkdocs.yml` 最小配置：

```yaml
site_name: X Archive
site_description: Personal X content archive
theme:
  name: material
nav:
  - Home: index.md
  - Tweets: tweets/index.md
```

`vercel.json`：

```json
{
  "buildCommand": "mkdocs build",
  "outputDirectory": "site"
}
```

依赖文件可使用 `requirements.txt` 或 `pyproject.toml` 管理，但必须包含：

```text
mkdocs
mkdocs-material
playwright
```

## 批量结果报告

每次归档运行都应生成报告：

```text
reports/latest.json
reports/latest.md
```

`latest.json` 用于机器读取，包含：

```text
started_at
finished_at
provider
auth_state_path
input_mode
total
succeeded
warning_count
failed
results: list[ArchiveResult]
```

`latest.md` 用于人工查看，包含：

- 本次命令摘要。
- 成功数量。
- 警告数量。
- 失败数量。
- 每条输入的状态、输出路径、错误码和简短错误消息。

退出码：

- 全部成功或仅有媒体警告：`0`。
- 存在任意 tweet 采集失败：非 `0`。
- 配置错误、登录态缺失、输入文件不存在：非 `0`。

## 测试策略

优先测试纯逻辑和 provider 契约，避免普通单元测试依赖 X 实时页面状态。

必须覆盖：

- URL 解析能支持 `x.com` 和 `twitter.com` 的 status 链接。
- CLI 参数互斥校验：`--url`、`--urls`、`--username` 三种输入模式不能混用。
- `--username` 模式必须要求 `--limit` 为正整数。
- 默认 provider 是 `x_playwright`。
- 登录态路径不存在时返回 `AUTH_STATE_MISSING`。
- `TweetRecord` 渲染 Markdown front matter 字段完整。
- 媒体下载失败时 Markdown 保留远程链接，并返回 `success_with_warnings`。
- 同一 tweet id 重复归档会覆盖旧 Markdown 和旧媒体目录。
- 批量归档单条失败继续，报告中同时包含成功和失败项。
- `docs/index.md` 和 `docs/tweets/index.md` 能重建。
- `docs/robots.txt` 内容禁止所有搜索引擎抓取。
- 默认不生成 sitemap。

真实网络采集测试放到集成测试中，要求显式 opt-in，例如：

```powershell
python -m pytest tests/integration --run-x-live --auth-state ".x_archive/auth/default.json"
```

## 推荐实现顺序

1. 实现本地模型、URL 解析、Markdown 渲染、索引和报告生成。
2. 实现 CLI 参数解析和输入模式校验。
3. 实现媒体 downloader，并用假 URL 或本地 fixture 测试成功/失败路径。
4. 实现 Playwright 登录态保存命令。
5. 实现 `PlaywrightXProvider.fetch_tweet_by_url`。
6. 实现 `archive --url` 的端到端链路。
7. 实现 `archive --urls` 批量继续和报告。
8. 实现 `archive --username --limit`，先收集 URL，再复用单条归档。
9. 补齐 MkDocs、Vercel、robots.txt 生成。

## 边界规则

Always：

- 使用 provider 接口隔离采集实现。
- 将第三方页面内容视为不可信输入。
- 在报告中保留失败原因。
- 媒体失败降级为远程链接。
- 重建索引时去重。
- 避免把登录态、cookie、token 写入 `docs/` 或报告。

Ask first：

- 引入非 Playwright 的真实采集 provider。
- 改变默认公开/低调部署策略。
- 生成 sitemap 或主动搜索引擎收录配置。
- 增加数据库或服务端组件。

Never：

- 收集或保存 X 明文密码。
- 对 X 执行写操作。
- 将 `.x_archive/auth/` 发布到站点或提交到仓库。
- 因媒体下载失败放弃整条 tweet 归档。
- 因批量中的单条失败终止整个批次。

## 风险与应对

### X 页面结构变化

风险：DOM、aria 文案或页面加载方式变化导致 provider 失效。

应对：

- provider 契约隔离页面细节。
- 失败使用 `PAGE_STRUCTURE_CHANGED` 等结构化错误码。
- 真实采集测试独立为 opt-in 集成测试。

### 登录态过期或权限不足

风险：用户登录态失效、账号无权访问目标内容、X 风控限制访问。

应对：

- 明确返回 `AUTH_EXPIRED`、`FORBIDDEN` 或 `RATE_LIMITED`。
- 用户可重新运行 `auth login` 刷新登录态。
- 批量归档继续处理其他条目。

### 媒体资源失效

风险：媒体 URL 短期有效、视频资源需要额外鉴权或格式解析。

应对：

- 图片和可直接下载的视频优先本地化。
- 下载失败保留远程链接。
- 报告中记录媒体警告。

### 公开静态站的隐私风险

风险：Vercel 链接可访问，归档内容可能包含敏感信息。

应对：

- 默认生成 `robots.txt` 禁止抓取。
- 不生成 sitemap。
- 不在站点中写入登录态或原始私密数据。
- 用户发布前自行确认内容适合公开链接访问。

## 当前待确认项

本 MVP 无与已确认决策冲突的待确认项。

后续可选增强包括：

- 是否增加作者、标签、月份索引。
- 是否支持完整线程展开。
- 是否支持收藏集合或手动注释。
- 是否增加非 Playwright provider。
