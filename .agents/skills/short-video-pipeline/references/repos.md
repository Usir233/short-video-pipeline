# 配套仓库与文档路径索引

所有路径均相对工作区根目录。安装和更新步骤见 [setup.md](setup.md)。

三个配套仓库全部装在本工作区内，不全局安装；设置、模型、缓存、浏览器内核均由 `.agents/skills/short-video-pipeline/scripts/env.sh` 重定向到工作区内。运行任何命令前先 `source` 该环境脚本。

**设计原则：配套仓库一律使用最新版本，不固定版本，也不在本仓库中手工抄写各工具的用法明细、接口字段或版本号记录。** 无论上游如何升级、重构或新增能力，Agent 均直接读取各配套仓库自带的相对文档 / Skill 路径与实时接口。

## 三个配套仓库

### 1. openfilm/openfilm（素材库、剪辑、渲染）

- 仓库：https://github.com/openfilm/openfilm（根目录 `package.json` 声明 `openfilm: latest`）
- 安装位置：`node_modules/openfilm/`
- 命令入口：`node_modules/.bin/openfilm`（执行 `env.sh` 后当前 shell 直接 `openfilm` 也优先命中它）
- **项目自身文档与 Skill 路径（直接使用，随更新自动生效）**：
  - `node_modules/openfilm/SYSTEM_PROMPT.md`（总入口，或无参运行 `openfilm`，末尾列出内置 skill 及先后依赖）
  - 内置 skill（用 `openfilm skill <名称>` 打印全文；0.5.0 起位于各插件目录下，旧的 `manual/` 目录已移除）：
    - `film`：`node_modules/openfilm/plugins/film/skills/film/SKILL.md`（做片、写 `film.html` 与页面、`film look` / `film render`）
    - `media`：`node_modules/openfilm/plugins/media/skills/media/SKILL.md`（`openfilm media get` 取音乐/音效/贴纸/配音/图片/视频/转写/网页搜索）
    - `cut`：`node_modules/openfilm/plugins/cut/skills/cut/SKILL.md`（`openfilm cut add` 粗剪入轨）
    - `canvas`（在 `media` 之后读）：`node_modules/openfilm/plugins/canvas/skills/canvas/SKILL.md`（Studio 画板：故事板、角色、镜头构思）
    - 旧版的 `edit`、`color` skill 已移除；调色走 `film.html` 的 `--of-lut`（见下方 SPEC）。`openfilm skills` 只列用户自己装进 `.local/openfilm-user/skills` 的 skill，列不出内置的属正常。
  - `node_modules/openfilm/plugins/film/SPEC.md`（`film.html` 与页面协议规范；0.5.0 起从根目录 `SPEC.md` 移到这里）
  - `node_modules/openfilm/plugins/README.md`（插件与动作体系、可接的服务）、`node_modules/openfilm/openfilm.schema.json`（插件 / skill 的 `openfilm.json` 清单 schema，仅自写 OpenFilm skill 时需要）
  - `node_modules/openfilm/README.md`
  - 命令速查：`openfilm --help`（总览）、`openfilm actions`（全部动作，如 `openfilm film look`、`openfilm film render`、`openfilm cut add`、`openfilm media get`）、`openfilm <plugin> <action> --help`（单个动作的参数；0.5.4 起移除旧顶级简写 `look`/`render`/`get`）
- **本工作区补充约束**：
  - 设置与服务连接在 `.local/openfilm/`（`OPENFILM_HOME`），公共复用素材区在 `.local/openfilm-user/saved/`（`OPENFILM_SAVED`），项目与导出落在 `runs/`，浏览器内核在 `browsers/ms-playwright/`；均由 `env.sh` 控制，不外泄 `.local/openfilm/`。
  - 当前可用免费库与已连接服务实时运行 `openfilm media get` 查看。
  - 浏览器内核版本跟随 `node_modules/playwright-core` 走：升级 OpenFilm 后 `openfilm doctor` 若报 `Browser not downloaded yet`，按 [setup.md](setup.md)「更新已有环境」补装，不要用会拉起 Studio 的 `openfilm open` 代替。
  - 页面渲染默认用 Playwright 的 headless shell；OpenFilm 原生的浏览器内存看门狗只在 macOS / Linux 生效，Windows 不受其保护，所以本工作区的渲染、预览和截图统一走 `scripts/svp_concurrency.py`。

### 2. JuneYaooo/rea-video（参考视频拆解与复刻分析）

- 仓库：https://github.com/JuneYaooo/rea-video（默认分支最新提交）
- 安装位置：`rea-video/`，虚拟环境 `rea-video/.venv`（内置 `yt-dlp` 供素材脚本独立复用）
- 命令入口：执行 `env.sh` 后用 `"$SVP_REA_VIDEO"`（Unix 为 `rea-video/.venv/bin/rea-video`，Windows 为 `.agents/skills/short-video-pipeline/scripts/rea-video-cli`［PowerShell/CMD 用同目录 `rea-video-cli.cmd` 或 `rea-video/.venv/Scripts/python.exe -m rea_video`］，运行 `--help` 查看最新子命令）
- **项目自身文档与 Skill 路径（直接使用，随更新自动生效）**：
  - `rea-video/skills/rea-video/SKILL.md`（主流程与规范）
  - `rea-video/skills/rea-video/references/`（全部细则参考，按 `SKILL.md` 指引按需读取）
  - `rea-video/AGENTS.md`、`rea-video/README.md`、`rea-video/docs/`（架构、CLI 与环境文档）
- **本工作区补充约束**：
  - 依赖与 Python 版本要求以 `rea-video/skills/rea-video/references/setup.md` 为准，必须装在 `rea-video/.venv` 中；**不运行**会往系统目录写入的 `scripts/install_skill.sh`。
  - 模型与记忆目录由 `env.sh` 重定向到 `.local/rea-video/`。
  - 文档中提到的第三方付费/外部复刻执行工具（如 capsule-cinema、ChatCut 及 `code-render` 外部渲染器）本工作区不安装、不使用，成片统一用 OpenFilm 制作。
  - 看图复核（`review` → `apply-review`）不论是否配了 VLM 都要做；`rea-video compare` 只比较代码图形层，已无 `--breakdown` 逐镜评测，也不再产出 `remake/qa.json`。

### 3. 3441293738/creatorhub（已安装 · 自动发布暂停接入）

- 仓库：https://github.com/3441293738/creatorhub（默认分支最新提交）
- 安装位置：`creatorhub/`（**已安装，服务由用户管理、可常驻运行；发布全部由用户手动完成，agent 不调用发布类接口、不启停服务，仅在用户显式要求时使用采集 / 分享下载 / 文案提取等非发布能力**）
- 命令入口：在 `creatorhub/` 下执行 `python3 creatorhub.py`（`--help` 查看最新子命令）；本机服务地址 `http://127.0.0.1:8000`
- **项目自身文档与接口路径（直接使用，随更新自动生效）**：
  - `creatorhub/README.md`（项目总览与平台能力）
  - `creatorhub/guide/platforms.json`、`creatorhub/guide/index.html`、`creatorhub/guide/README.md`（各平台功能手册与使用限制）
  - 实时全量接口：`http://127.0.0.1:8000/openapi.json`（可视化文档 `http://127.0.0.1:8000/docs`）
  - 按需单文件源码入口：`creatorhub/app/api/__init__.py`、`creatorhub/app/api/`、`creatorhub/app/transport_matrix.py`、`creatorhub/app/platforms/`
- **本工作区补充约束**：
  - 调用顺序、异常排障与安全红线见 [creatorhub-api.md](creatorhub-api.md)。
  - 账号登录态、数据库、浏览器 Profile 在 `creatorhub/data/`，配置在 `creatorhub/config.yaml`，严禁外传、读取或打印；小红书固定依赖本机 Google Chrome。

## 公开热榜与素材寻源脚本（本工作区自带）

不额外安装第三方仓库，统一封装在 `.agents/skills/short-video-pipeline/scripts/`（`fetch_trends.py`、`fetch_asset.py`），源矩阵、降级链路与用法见 [sourcing.md](sourcing.md)。

## 侧边栏浏览器 AI 创作平台（Google Flow / Google Flow Music · 优先素材通道）

不安装本地重型推理仓库，直接复用内置侧边栏浏览器登录态，通过主 Agent 串行队列（`svp_concurrency.py` `flow_browser` 1 槽锁）+ `fetch_asset.py flow-init / flow-ingest / register` 接入：

- **Google Flow（`https://flow.google.com/`）**：首选定制 `9:16` 竖屏 B-roll 视频（单片 `2–4` 段）与定制插图/隐喻背景。
- **Google Flow Music（`https://www.flowmusic.app/`）**：首选按剪辑风格（`S01–S10` / `G0–G4`）定制无版权争议纯器乐 BGM（短音效仍走 OpenFilm `sfx-search`）。
- **核心防串台铁律**：严格执行**「1 支成片 = 1 个独立平台工作空间（单片 `<run_id>`；入口 E 拆建 `<run_id>-00-master` ～ `<run_id>-04-v4` 共 5 个独立项目）」**，下载后立即 `flow-ingest` 迁入对应视频 `materials/{flow,flow-music}/` 保证工作区外零残留，详情见 [sourcing.md](sourcing.md)。

## 前置三平台独立数据寻源技能（SkillHub 工作区安装 · 与后段制作发布硬隔离）

仅用于前置**找热点、选题调研、选素材**阶段，**与后续分镜脚本、OpenFilm 剪辑渲染、封面、文案、质检及手动发布完全割裂（非捆绑连跑流程）**；由工作区 `.agents/skills.json` 自动挂载发现，技能升级管理通过工作区局部 `.local/skillhub/bin/skillhub` 执行：

1. **抖音数据助手（`@user_2a9d366c/douyin`，技能名 `douyin-pro`）**
   - 安装位置：`.agents/skills/@user_2a9d366c/douyin/`
   - 直接读取路径：`.agents/skills/@user_2a9d366c/douyin/SKILL.md`（按其 `§4 Agent Decision Tree` 按需加载 `references/recipes/_index.md` 与单域 `references/*.md`，严禁全文通读 `endpoints_whitelist.yaml`）
   - 适用阶段：抖音热搜/分类上升榜/低粉爆款榜、抖音指数关键词趋势与创作灵感、对标视频详情与无水印研究源、评论区痛点盲区挖掘。
2. **小红书数据助手（`@user_2a9d366c/maxhub-xhs`，技能名 `xiaohongshu-pro`）**
   - 安装位置：`.agents/skills/@user_2a9d366c/maxhub-xhs/`
   - 直接读取路径：`.agents/skills/@user_2a9d366c/maxhub-xhs/SKILL.md`（按需加载 `references/recipes/_index.md`、`note.md`、`search.md`；`pgy` 蒲公英 POST 高风险端点默认不用，确需时须用户显式确认）
   - 适用阶段：小红书实时热榜/趋势词/创作者灵感选题 Feed、种草与干货爆款笔记拆解、笔记公开图文/视频媒体素材核查、评论区楼中楼高频追问提取。
3. **微信数据助手（`@user_2a9d366c/wechat`，技能名 `wechat-pro`）**
   - 安装位置：`.agents/skills/@user_2a9d366c/wechat/`
   - 直接读取路径：`.agents/skills/@user_2a9d366c/wechat/SKILL.md`（按需加载 `references/recipes/_index.md`、`mp.md`、`channels.md`、`search.md`）
   - 适用阶段：微信搜一搜（公众号文章 + 视频号视频）检索、公众号深度文章正文/配图与精选留言核查、视频号对标视频与评论调研。
- **本工作区补充约束**：
  - **Skill 调用铁律（零臆造红线）**：必须严格依照对应 Skill 文档（`SKILL.md`、`references/*.md`、`references/endpoints_whitelist.yaml` 及 `references/param-mappings.md`）中标注的接口地址、HTTP 方法与传参规则执行调用动作，**严禁自主发挥、猜测或臆想任何路径段、参数名、枚举值或传参位置（query vs body）**；所有调用行为以 Skill 官方声明内容为唯一标准，任何偏离既定规则的操作均视为违规。
  - 鉴权环境变量 `MAXHUB_API_KEY` 统一存放在工作区内 `.local/maxhub/api_key`（由 `env.sh` 自动注入 `MAXHUB_API_KEY` 与 `maxhub_auth_header`），**不写 `~/.openclaw/openclaw.json`**，严禁打印或外传密钥。
  - 这三个技能均为纯只读公开数据查询接口（请求发往 `https://www.aconfig.cn`），无登录/发布能力；前置调研产出的选题事实或候选原件一旦交接进入后段做片，100% 服从 `short-video-pipeline` 既有规范与 `qc_video.py` 门禁。

## 可选：指纹浏览器内核

- 仓库：https://github.com/adryfish/fingerprint-chromium/releases
- 用途：供 CreatorHub 抖音、视频号账号按种子生成固定浏览器指纹（不装也可正常使用自带浏览器发布）。
- 安装位置：`browsers/fingerprint-chromium-<主版本号>/`（按当前系统取最新有对应安装包的发行版，见 [setup.md](setup.md)）。
