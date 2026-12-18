# 热点与素材寻源指南（最优方案）

> **⚠️ `v2_human_first` 默认素材策略变更（详见 [v2-human-first.md](v2-human-first.md) 与 [config/platforms.json](../config/platforms.json)）**：
> - **默认关闭 Google Flow AI 视觉生成（`ai_visual_default_enabled: false`）**：为免除每批数百步串行浏览器瓶颈并避免给真人商业老板号贴上平台「AI 生成」声明标签，真人出镜商业口播**默认不走 Google Flow 生图/生视频**（降级为仅当用户显式开启或做纯概念无出镜片时的 Opt-In 通道）；
> - **默认纯真实资产栈**：主画面为全出血实拍真人 + 按需 Pixabay 竖屏实拍空镜（`fetch_asset.py stock`）/ 官方新闻与真实工具界面实抓（`fetch_asset.py news-page`）+ 本地 CC0 商用配乐与 97 条滚动拟音池（`svp_concurrency.py` 已改同批近 5 槽滚动防撞，不再耗尽拟音库）；
> - **脱敏真实实证库（`assets/proof-vault/proof-manifest.json`）**：预留给未来脱敏客户案例入库，当前为空时严格零伪造降级，严禁 AI 合成假客户后台。

本文件记录本工作区经过实测对比后选定的**国内外热点寻源**与**分场景素材寻源**方案。所有能力均基于**零新增重型仓库、零常驻额外服务**的原则设计，全部通过两个零外部依赖脚本（复用工作区现有 `playwright-core`、`browsers/ms-playwright/`、`rea-video/.venv` 内的 `yt-dlp`、`ffmpeg`，不依赖 CreatorHub 运行）直接调用：

- 热点拉取：`.agents/skills/short-video-pipeline/scripts/fetch_trends.py`
- 素材搜抓：`.agents/skills/short-video-pipeline/scripts/fetch_asset.py`
- **三平台深度热点 / 选题 / 素材独立查询技能（前置专用 · 与后段制作发布硬隔离）**：
  - 抖音（`@user_2a9d366c/douyin`，技能名 `douyin-pro`）：[SKILL.md](../../@user_2a9d366c/douyin/SKILL.md)
  - 小红书（`@user_2a9d366c/maxhub-xhs`，技能名 `xiaohongshu-pro`）：[SKILL.md](../../@user_2a9d366c/maxhub-xhs/SKILL.md)
  - 微信公众号 / 视频号 / 搜一搜（`@user_2a9d366c/wechat`，技能名 `wechat-pro`）：[SKILL.md](../../@user_2a9d366c/wechat/SKILL.md)

执行前照例在当前 shell 先 source 环境脚本：`. .agents/skills/short-video-pipeline/scripts/env.sh`（若 `.local/maxhub/api_key` 已配置密钥，会自动导出 `MAXHUB_API_KEY` 与 `maxhub_auth_header`）。

> **【架构红线】三平台数据技能「受控双向衔接（独立调研不绑做片 · 做片按需轻量反查热点标签）」及「零臆造调用」边界**：
> 1. **Skill 官方声明唯一标准（严禁猜测接口或参数）**：调用 `douyin`、`maxhub-xhs`、`wechat` 任一技能时，必须严格依照该 Skill 文档（`SKILL.md`、`references/*.md`、`references/endpoints_whitelist.yaml`、`references/param-mappings.md`）标注的接口地址、请求方法（`GET` vs `POST`）与传参规则执行动作，**严禁自主发挥、猜测或臆想参数与接口信息**；调用前必按白名单 `grep '<endpoint_id>' references/endpoints_whitelist.yaml` 逐字符核验，任何偏离既定规则的操作均视为违规。
> 2. **独立调研边界与受控轻量衔接**：
>    - **独立查热点/选题时**：用户单独说「找抖音/小红书/公众号热点」「挖一批选题」「抓某条笔记/文章的公开素材或评论痛点」时，直接独立使用这三个技能完成调研交付，**绝不自动往下启动做片流程**；
>    - **做片流程双向衔接（仅限前置选题与 E0 热点标签匹配）**：进入入口 A/B/E 做片时，允许在 **E0 / 步骤 2** 按需配合 `fetch_trends.py` 执行 **2–4 次轻量只读查询**（匹配与当期主题强对应的实时热点/飙升词以填补 `#CAIO` 之外的热点标签席位，或为先定热点的拍摄产出《热点人工录制与素材对齐简报》）；后段 OpenFilm 剪辑渲染、封面、质检门禁及手动交付仍 100% 由 `short-video-pipeline` 独立执行，互不混入外部技能模板。
> 3. **无 Key 零阻塞跳过**：若未配置 `MAXHUB_API_KEY`，直接走免费 `fetch_trends.py` + `fetch_asset.py` + `openfilm media get`，绝不阻塞。
> 4. **单向交接与门禁不变**：若把这三个技能前置查出的选题或公开素材移交后段做视频，选题数据只存 `runs/<目录>/topic/hotlist-maxhub-*.json` 与 `topic.json`，对标参考视频只进 `ref/`（严禁剪入成片），公开无水印原图/事实线索只进 `materials/`；**任何拟进入 `film/assets/` 的视觉素材仍必须 100% 通过下方「六维制作要求核验 + `fetch_asset.py register` 实名签收」与版权底线，严禁跳过后段质检或混入外挂技能的输出模板**。

---

## 一、方案对比与选型结论

### 1. 热点寻源对比

| 候选方案 | 优点 | 缺点 / 淘汰原因 | 结论 |
|---|---|---|---|
| **60s Top-3 公共实例 + NewsNow + 官方直连 RSS + Google/Bing News RSS + 已有 CreatorHub** | 覆盖国内大众 + 国内外科技/AI + 科技大厂一手发布 + 平台内爆款验证；**零常驻服务、零新增仓库**；2026-11-20 实测全部 1.6s–5.9s 连通 | 公共节点偶发抖动（通过多节点自动降级与直连官方源兜底解决） | **选定主力** |
| `imsyy/DailyHotApi` | 国内热榜全 | 需本地另起 Node 服务；海外与科技大厂一手源偏少 | 不引入 |
| `sansan0/TrendRadar` | 热榜 + RSS + 推送机器人 | 本质是包装 NewsNow + RSS + 聊天推送，本流水线由 agent 直接消费 JSON，不需要推送服务 | 吸收其“热榜 + 官方 RSS”架构，不克隆整仓 |
| `DIYgod/RSSHub` | 全网覆盖最广 | 重型服务、反爬维护成本高；科技大厂官网已自带免反爬原生 RSS | 不引入 |
| `MediaCrawler` / `BettaFish` | 社媒深爬与评论区舆情 | 与工作区已有 `CreatorHub` 采集重叠，且维护与风控成本高 | 不引入 |

> 2026-11-20 实测剔除的不可用源：`Reddit JSON`（403）、`blogs.microsoft.com/feed`（403）、`36kr.com/feed`（XML 解析异常）、`60s` 小红书 `/v2/rednote`（全节点 500）、`60s.viki.moe` 主域名（高频并发易 429）。

### 2. 素材寻源对比

| 候选方案 | 优点 | 缺点 / 淘汰原因 | 结论 |
|---|---|---|---|
| **Google Flow（`flow.google.com` 视频/图片）+ Google Flow Music（`flowmusic.app` 原创配乐）为主力定制通道，搭配 OpenFilm + Pixabay 降级图库 + 工作区 `playwright-core` 抓新闻官图 + `yt-dlp` 切官方 Demo** | 效益与画面契合度最大化：原创配乐零版权侵权风险且 100% 契合 `S01–S10` 情绪；定制 `9:16` 竖屏 B-roll 与插图彻底解决图库欧美地标穿帮、画面雷同与手持抖动；超时/配额受限无缝降级 Pixabay/OpenFilm；全程按「1 视频 = 1 独立平台工作空间」+ `flow-ingest`/`register` 归档进 `materials/` 与 `credits.json` | 依赖侧边栏浏览器登录态且须单队列串行操作（通过 `svp_concurrency.py` `flow_browser` 锁与 `flow-workspaces.json` 原子防撞彻底防多槽串台；含 AI 画面须同步联动三平台原生 AI 声明） | **选定主力** |
| `unclecode/crawl4ai` | 动态网页抽取强 | 依赖极重（数十个 Python 包且与工作区 Playwright 重复） | 用工作区已有 `playwright-core` 轻量实现替代 |
| `searxng/searxng` | 多引擎聚合 | 需常驻后端服务（常需 Docker） | 不引入 |
| 通用图库 MCP（`stocky` 等） | 方便单家客户端调用 | 绑定特定 MCP 客户端配置；OpenFilm 本身已内置 Pexels 与 Pixabay 能力 | 优先直接用 OpenFilm 内置能力，保持 agent 无关 |

---

## 二、国内外热点寻源（4 层矩阵）

| 层级 | 覆盖内容 | 实测数据源 | 降级兜底 |
|---|---|---|---|
| **L1 国内大众热榜** | 抖音、微博、B站、知乎、头条、百度 | 60s Top-3 实例按序降级：`api.cczo.cc/60s` → `60s.mizhoubaobei.top` → `60s.okbaike.com` | NewsNow 国内源（`douyin`/`weibo`/`zhihu`/`bilibili-hot-search`/`thepaper`）→ `hot-search-crawler` |
| **L2 国内外科技 / 开发者 / 财经** | IT之家（快讯+热榜）、AI 资讯快报、Hacker News、GitHub Trending、Product Hunt、华尔街见闻、财联社、少数派、Solidot、联合早报 | NewsNow API（9 源全通，~2.4s）+ 60s（`/v2/it-news`、`/v2/it-news/rank`、`/v2/ai-news` 超时 ≥15s） | HN Algolia 官方 JSON（`hn.algolia.com`）+ IT之家/少数派原生 RSS |
| **L3 科技巨头一手官方发布 & 权威外媒** | OpenAI、Google Blog、Google DeepMind、Apple Newsroom、NVIDIA Blog、GitHub Blog、Hugging Face、TechCrunch、The Verge、Ars Technica、Google News 全球科技 | 官网直连 RSS / Atom（1.9s–3.6s，零中间商） | 按主题实时查 Google News RSS（中/英）+ Bing News RSS |
| **L4 三平台站内深度热榜 / 选题 / 评论盲区检索（前置独立按需）** | 抖音（热搜/低粉爆款榜/抖音指数/评论）、小红书（实时热榜/趋势词/灵感选题/种草笔记与评论）、微信（搜一搜/公众号热文/视频号详情与留言） | **首选（无需常驻浏览器）**：已配置 `.local/maxhub/api_key`（`MAXHUB_API_KEY`）时，按需调用工作区前置三技能 `@user_2a9d366c/douyin`、`@user_2a9d366c/maxhub-xhs`、`@user_2a9d366c/wechat`（纯 `curl` 只读查询，原样落盘 `topic/hotlist-maxhub-<platform>.json`）；<br>**备选**：用户显式指定时调用 `CreatorHub` `/api/collections` | **与后段做片流程割裂：可单独用于前置找热点/挖选题；未配 `MAXHUB_API_KEY` 且未要求时日常直接跳过，基于 L1–L3 即可定题，不阻塞主流程** |

### 常用命令

```bash
. .agents/skills/short-video-pipeline/scripts/env.sh

# 1. 全量国内外热点（L1 + L2 + L3，自动标出跨平台同时上榜的高潜选题）
python3 .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode all --out runs/<目录>/topic

# 2. 只看国内外科技与 AI 热点（含科技大厂一手官方 RSS）
python3 .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode tech --out runs/<目录>/topic

# 3. 只看国内大众热榜 / 只看海外科技
python3 .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode domestic --out runs/<目录>/topic
python3 .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode global --out runs/<目录>/topic

# 4. 按指定主题或公司名实时搜国内外新闻（用于查事实 & 找官方新闻稿 URL）
python3 .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode search --query "NVIDIA" --out runs/<目录>/topic
```

脚本会把完整 JSON 存为 `runs/<目录>/topic/hotlist-<mode>.json`，并在终端打印紧凑摘要（含跨平台重合话题提示）。

### 2.1 对标爆款「找—筛—拆」4 维筛选硬标准与评论区盲区超越法

当选题结合行业对标参考或执行入口 C（复刻拆解）/ 附加「参考爆款」时，严禁盲抄百万大 V 靠粉丝基数堆出的老梗，必须按以下 **4 维硬标准**（满足 `≥ 3` 项方可立项）筛选并做增量重构：

1. **时效新鲜度（`7–30` 天内）**：优先锁定近 `7–30` 天内发布且同赛道正在起量的新近爆款，剔除半年至一年前观众已审美疲劳的陈旧套路。
2. **低粉爆款比与高留存赞藏比**：单条赞藏数据 `≥` 该账号日常均值的 **`5` 倍**（或 `500–5,000` 粉小号跑出千赞级黑马，证明选题切口与叙事结构本身强、不依赖大 V 粉丝惯性）；知识/干货向选题优先挑 **`收藏 ÷ 点赞 ≥ 0.8`** 的高复访长尾母题。
3. **评论区高商业意向度**：评论区前排高频出现“求表格 / 怎么算 / 某某类目适用吗 / 这个环节怎么落地”等真实业务追问，果断剔除纯看热闹、纯情绪宣泄的泛娱乐水贴。
4. **评论区盲区降维超越法（拆而不抄）**：拆解参考片时只保留其前 3 秒钩子机制、情绪切口与镜头变奏密度，**重点抓取原贴评论区最高赞却未被原作者讲透的追问盲区**（在已配置 `MAXHUB_API_KEY` 时，可直接在前置阶段用 `@user_2a9d366c/douyin` 的 `trending/search/video/comments` 链路、`@user_2a9d366c/maxhub-xhs` 的 `search_note_then_detail` / `note_detail_then_comments` 链路、`@user_2a9d366c/wechat` 的搜一搜与公众号/视频号详情留言链路量化核验上述 4 维指标并提取高赞追问），用我方真实业务案例、白板算账或实测数据做核心增量解答，严禁近义词改写洗稿。

### 2.2 双向热点匹配与《热点人工录制简报》衔接规范（按输入场景分流）

为确保每一期成片都能做到 **「固定 `#CAIO` 一席 + 尽量蹭强相关热点标签 + 话题与标签强对应」**，根据是否已有原片分两条分支自动执行：

1. **模式 A · 已有原素材反查热点匹配（入口 B / 入口 E，如 `素材投递区/` 现成口播）**：
   - 在 `E0` 读完原片逐字稿后，提炼 `2–4` 个核心业务实体词（如 `HR / AI体系 / 绩效考核 / 裁员提效`），自动跑 `fetch_trends.py --mode tech --out topic/`，并在 `.local/maxhub/api_key` 就绪时对 `douyin-pro` / `xiaohongshu-pro` / `wechat-pro` 执行 **2–4 次轻量只读查询**（查抖音热搜/指数关联词、小红书趋势词/热门笔记标题、微信搜一搜热度，严格控制次数省额度）；
   - 将命中结果落盘 `runs/<目录>/topic/hot-match.json`，筛选出 **`1–2` 个与原片语义真正强对应的实时热点/高热话题词**，供三平台填补 `#CAIO` 之外的热点标签席位并在开篇文案/首评自然呼应；**若当前确实没有强相关热点，宁缺毋滥自动回退内容匹配的高搜垂类词，严禁生拉硬扯蹭无关热搜！**
2. **模式 B · 先定热点再人工录制 / 制作（入口 A / 热点选题阶段）**：
   - 先运行 `fetch_trends.py` + 三平台数据技能锁定当期热点事件、飙升话题标签与评论区高赞盲区，**在进入拍摄或后期前自动输出 `runs/<目录>/topic/recording-brief.md`（《热点人工录制与素材对齐简报》）**，固定包含 4 块可执行指引：
     1. **目标热点与预设标签组**：明确锁定 `1 × #CAIO` + `1–2` 个实时热点词 + 内容匹配垂类词；
     2. **前 3 秒必说热点钩子词（ASR/OCR/标签三同频）**：给出 2 组可直接照念的开篇首句，确保口播前 3 秒自然带出热点核心实体词；
     3. **口播必提关键词与论据结构**：列出 3 个与热点强对应的关键实体词及评论区盲区回应点，避免录完与热点脱节；
     4. **建议配套素材清单**：列明需要人工同步投递的真实新闻/后台截图、课件图或数据对比表。
   - 待用户按简报录制并投递至 `素材投递区/` 后，制作阶段直接读取该 `recording-brief.md` 锁定三同频标签、动效实体词与封面标题。

---

## 三、素材寻源决策树（按 5 类镜头分流）

做分镜（`storyboard.json`）时，先判断每一镜属于下面哪一类，再走对应最优通道，**不要把新闻实事镜头硬塞去图库搜，也不要把参数对比强行用 AI 生图**：

| 镜头类型 | 最优通道（按顺序） | 执行命令 / 工具 |
|---|---|---|
| **A. 音乐（BGM）、分风格物理拟音（SFX）、已有自存素材** | 1. **主配乐（BGM）首选 Google Flow Music（`https://www.flowmusic.app/` · `Lyria 3.5`）**：在当前视频专属工作空间按本片 `S01–S10` / `G0–G4` 风格生成原创纯音乐（禁人声抢口播，下载后立刻 `flow-ingest --kind music` 迁入 `materials/flow-music/`，过 `probe-audio` + `register --type ai_bgm --flow-workspace` 入库，再经 `build-bgm-bed` 生成自动闪避 + 抽空留白床；入口 E 五槽必须各建独立工作空间生成 5 首不同原曲，SHA-256 严格零复用）<br>2. **分风格物理拟音（SFX `<10s`）双源互斥补齐**：淘汰全片通用闷响！优先按 `assets/motion-kit/sfx-style-index.json` 从工作区 `.local/openfilm/library/audio/sfx/`（101 条 SHA-256 唯一本地物理拟音）按 5 大流派池互斥抽取，**认领前必跑 `svp_concurrency.py claim-asset --asset-type sfx` 原子锁定，严禁跨 5 片复用同一条 SFX（`qc_video.py audit-matrix` 按 SHA-256 + 库名硬阻断）**；**当某支视频需要本地库未涵盖的定制物理拟音或强氛围过渡音效时，直接在该槽独立 Google Flow Music / Google Flow 工作空间补齐生成**并纳入该槽 `credits.json` 与 `asset-claims.json`；入库后必跑 `qc_video.py normalize-sfx` 归一化至 `-3 dBTP`。BGM 降级走 `openfilm media get my-media` → `music-search`（保留 `CREDITS.md` 署名）；**禁扒抖音/小红书/视频号站内流行歌跨发** | 1. 建独立空间：`fetch_asset.py flow-init --materials <materials>`<br>2. 迁入 Flow Music 原曲：`fetch_asset.py flow-ingest --flow-music-song-url "https://www.flowmusic.app/song/<uuid>" --materials <materials> --kind music --shot bgm --prompt "..." --project-url "<URL>"`<br>3. 测音/签收/建床：`qc_video.py probe-audio` → `fetch_asset.py register --type ai_bgm --source "Google Flow Music" --ai-generated` → `qc_video.py build-bgm-bed`<br>4. 互斥分派拟音：`svp_concurrency.py claim-asset --batch-id <run_id> --slot <slot> --asset-type sfx --file <sfx.mp3>` + `qc_video.py normalize-sfx film/assets` |
| **B. 数据对比、成本挤压、周期曲线、金句标题、因果推演** | 直接采用 [editing-vfx.md](editing-vfx.md) 的 **无外框高级视觉模组（`KT1–KT8` 动态排印 + `DV1–DV8` 物理挤压/地平线趋势面/手绘划除）**——**严禁画大圆角框套小框、无数值伪进度条、山寨 App UI 多边形，或用 AI 视频/生图糊弄精确商业表格数字** | 在 `film/scenes/` 按 `storyboard.json` 指定的 `KT/DV` 代号编写 `1080×1920` 无容器化页面 |
| **C. 科技巨头发布新闻 / 产品报道 / 政策原文 / 真实界面 / 公众号与笔记一手事实线索** | 1. 找一手官方新闻稿/博客链接（`fetch_trends.py --mode search` 或 RSS 原文链接；若线索来自微信公众号官方长文、小红书品牌官号笔记或抖音/视频号官方发布且已配 `MAXHUB_API_KEY`，可在前置选素材阶段用 `wechat` / `maxhub-xhs` / `douyin` 技能提取官方正文事实与公开无水印原图线索存进 `materials/`，**严禁搬运他人二创图文或带平台水印图，严禁用 AI 伪造新闻截图**）<br>2. **抽官方高清无水印配图 + 截取干净官网/文件首屏**，入片挂 `PF6` 3D 透视聚光放大（严禁用代码手画假网页框代替真截图！）<br>3. **搜并截取官方发布会/Demo 3–6 秒单一连续短片段** | 抽图与截图：`"$SVP_PYTHON" .agents/.../fetch_asset.py news-page --url "<官方URL>" --out materials --screenshot`<br>搜官方视频：`fetch_asset.py video-search --query "Apple keynote official"`<br>精准切片：`fetch_asset.py video-clip --url "<URL>" --start 00:10 --end 00:16 --mute --out materials/demo.mp4`<br>（三平台官方原文/研究源按需读 `.agents/skills/@user_2a9d366c/{douyin,maxhub-xhs,wechat}/SKILL.md`） |
| **D. 动态 B-roll / 行业作业实景 / 情绪氛围空镜** | 1. **首选 Google Flow（`https://flow.google.com/`）定制 `9:16` 竖屏视频（常规长片单支建议 `2–4` 段、**`≤ 60s` 短素材弹性配 `1–3` 段**，每段 `3–6` 秒）**：在当前视频专属 Flow 工作空间内，用英文/中英具象电影分镜词生成**无画面文字、无水印、三脚架/缓云台稳像、契合中国/跨境商业语境与当前 `.cube` LUT 影调**的原生 `9:16` 视频；下载后立即 `flow-ingest --kind video` 迁入 `materials/flow/` 自动生成 4 帧检视拼图<br>2. **无缝降级通道（Flow 未登录/配额受限/超时或需真实纪录片实拍时）**：查 `openfilm media get my-media`（禁跨片复复用）或走本地已接入的 **Pixabay** 具象动作词搜索（`fetch_asset.py stock --kind video --download 3 --out materials` 或 `openfilm media get video-search --orientation portrait --take` + `inspect-candidates`）<br>3. **统一六维核验 + 按需 `stabilize-broll` → `register` 实名签收**：逐项核验台词咬合、零 AI 手指/乱码文字/地域穿帮、竖屏构图避让字幕、影调一致与稳像技术硬检（`YAVG≥18`、`scdet<16`、`hf_jerk≤2.40px` 且往复反向率 `≤2.50/s`），仅对达标素材运行 `fetch_asset.py register --shot <镜号> --fit-reason "<具体实看说明>"` 签收入 `film/assets/credits.json` | 1. Flow 迁入与自动拼图：<br>`"$SVP_PYTHON" .agents/.../fetch_asset.py flow-ingest --file <下载mp4> --materials <materials> --kind video --shot <镜号> --prompt "..." --project-url "<Flow项目URL>"`<br>2. 降级图库候选暂存：<br>`"$SVP_PYTHON" .agents/.../fetch_asset.py stock --query "warehouse forklift sorting" --kind video --download 3 --out materials`<br>3. 轻微晃动稳像：<br>`"$SVP_PYTHON" .agents/.../qc_video.py stabilize-broll --in materials/raw.mp4 --out materials/broll-stab.mp4` |
| **E. 抽象概念 / 专属定制插图 / 原生真透明商业道具与角色分层** | 1. **首选 Google Flow（`https://flow.google.com/` · `Nano Banana 3`）生成风格统一的角色/道具图并直接导出 2K 原生真 Alpha 透明通道 `.png`（不再本地粗糙去底！）**：在当前视频专属 Flow 工作空间用 `Nano Banana 3` 生成目标道具/插画，直接在 Flow 编辑页执行 **透明背景编辑（`Select → Extract / Remove background NB3`）导出 2K 真 Alpha `.png`**，导入 OpenFilm 供 `magazine-collage-kit` 手撕白边贴纸、`editorial-theater-kit` 2.5D 视差剧场或 `hardcut-clash-kit` 零遮挡前景层使用（入口 E 五槽各自独立生成，严禁跨片复用同一张图，由 `asset-claims.json` `image` 锁与 `audit-matrix` SHA-256 硬拦截）<br>2. 氛围隐喻短片走 Flow `Veo 3.1 Quality 4K`（与 D 类合并控制常规片 `2–4` 段、**`≤ 60s` 短素材 `1–3` 段**）<br>3. 降级：Agent 自带生图 / B 类 `assets/motion-kit/` 电影级无框视觉引擎 | 1. Flow NB3 透明图迁入：`fetch_asset.py flow-ingest --file <下载2K透明png> --materials <materials> --kind image --shot <镜号>`<br>2. 实看核验（查真 Alpha 边缘干净、零畸变/零伪中文）→ `fetch_asset.py register --type ai_image --source "Google Flow (Nano Banana 3)" --flow-workspace "<workspace_id>" --ai-generated --fit-reason "<≥12字实看说明>"` |

---

### 三.1 Google Flow / Google Flow Music 生产与「1 支成片 = 1 个独立工作空间」防串台铁律（硬规范）

使用当前侧边栏浏览器已打开的 **Google Flow（`https://flow.google.com/`）** 与 **Google Flow Music（`https://www.flowmusic.app/`）** 生产视频、图片与配乐时，**必须把「平台侧工作空间隔离」与「本地目录隔离」严格对齐，彻底防止不同视频或入口 E 五个槽位之间素材串台**：

1. **平台侧工作空间 1:1 严格命名规范（严禁多个视频混在同一个 Flow / Flow Music 项目里！）**：
   - **单片流程（入口 A / B / C）**：
     - 平台工作空间 / 项目名固定为运行目录 ID：**`<YYYYMMDD-HHMM>-<话题短名>`**（如 `20261207-1400-AI经营提效`）；
     - 本地落盘在 `runs/<run_id>/materials/flow/`、`runs/<run_id>/materials/flow-music/`，账本记于 `runs/<run_id>/materials/flow-workspace.json`。
   - **入口 E 矩阵裂变（1 母片 + 4 子片，共 5 支成片）**：**强制拆建 5 个独立平台项目/工作空间**，严禁把 5 支视频的生成素材堆进同一个项目！
     - `00-master`（`G0 跨境AI十亿增长局`）：**`<run_id>-00-master`** → 本地 `master/materials/{flow,flow-music,flow-workspace.json}`
     - `01-v1`（`G1 时奕聊AI经营`）：**`<run_id>-01-v1`** → 本地 `variants/v1-*/materials/{flow,flow-music,flow-workspace.json}`
     - `02-v2`（`G2 辰奕AI经营实战`）：**`<run_id>-02-v2`** → 本地 `variants/v2-*/materials/{flow,flow-music,flow-workspace.json}`
     - `03-v3`（`G3 老郑AI经营实战`）：**`<run_id>-03-v3`** → 本地 `variants/v3-*/materials/{flow,flow-music,flow-workspace.json}`
     - `04-v4`（`G4 老郑AI经营论`）：**`<run_id>-04-v4`** → 本地 `variants/v4-*/materials/{flow,flow-music,flow-workspace.json}`
   - *(注：若 Flow Music 页面当前未提供项目文件夹，必须在每首生成曲目/会话标题严格加上对应 `[<workspace_id>]` 前缀，并记录具体会话/曲目链接到 `flow-workspace.json` 的 `flow_music_project_url`。)*

2. **侧边栏浏览器单队列串行操作协议（防多子代理抢浏览器标签页与下载目录混料）**：
   - **唯一操作权**：无论单期还是入口 E 5 槽并发，**只有主 Agent 通过 `browser` 子代理按串行队列逐一操作侧边栏浏览器**（配合 `svp_concurrency.py` `flow_browser` 1 槽锁）；并行剪辑子代理严禁直接调用浏览器操作 Flow / Flow Music。
   - **长队列短指令守则**：入口 E 串行跑满 5 槽（10 个平台项目）往往累计 `250–480` 个浏览器步骤，发往同一 `browser` 子代理的单轮 `send_message` 提示词须**精简控制在 `< 800` 字节以内**（一槽一指令、直给项目名与 1–3 条核心英文提示词，不贴大段上下文），避免长会话上下文压缩截断指令后部。
   - **单视频标准闭环（切下一个视频前必须走完第 ④ 步！）**：
     1. **初始化并原子锁位**：执行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py" flow-init --materials <对应视频materials目录> --account-ip "<账号IP>" --style "<S01..S10>"`，生成 `workspace_id` 并写入 `.local/locks/flow-workspaces.json` 原子防撞账本（跨槽同名/同链接直接退出码 `3` 拦截）；
     2. **新建/核验专属平台项目**：在侧边栏浏览器进入 `https://flow.google.com/`（或 `https://www.flowmusic.app/`），**先新建或确认当前处于该 `<workspace_id>` 专属项目内**，复制具体项目 URL 回填 `flow-init --flow-project-url "<URL>"`；
     3. **按分镜提示词生成并下载**：
        - **Google Flow 视频/图片提示词与模型档位铁律**：**默认选择平台当前最强的最高质量模型档（Quality / Pro / 最高画质，不因节省积分降级至 Fast / Medium 档）**；显式设定 **`9:16` 竖屏比例**；写清具体物理主体、动作、光影色温（贴合当前 `.cube` LUT）与**稳定缓推/固定机位**（`static tripod shot` 或 `slow steady cinematic push-in`，避开剧烈手持摇晃与快速变焦）；显式加约束 **`no text, no Chinese characters, no logos, no watermarks`**（画面纯视觉无乱码字，所有中文排版交 OpenFilm 渲染），严禁生成真实人物肖像或真实品牌商标；
        - **Google Flow Music 提示词与模型档位铁律**：**默认选择平台当前最强的最高质量音乐模型档（Pro / High Quality，不降级省点数）**；明确指定**纯器乐无演唱人声（`instrumental, no vocals`）**、BPM 区间、配器与段落呼吸感，严格区分 5 槽听感（`00-master` 宏大沉稳商务弦乐+微脉冲、`01-v1` 利落高反差电子脉冲、`02-v2` 温暖原声木吉他/轻拨弦、`03-v3` 紧凑悬念前抑后扬脉冲、`04-v4` 黑曜石深沉大提琴氛围）；
     4. **立即迁入对应视频目录（外部零残留）**：文件刚一落地到浏览器下载目录，**立即**执行：
        ```bash
        # Google Flow 视频/图片迁入（浏览器点击 Download media 下载 4K/1080p Upscaled 后立即 move 迁入）
        "$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py" flow-ingest \
          --file "<浏览器下载文件绝对路径>" \
          --materials "runs/<目录>/<对应槽>/materials" \
          --kind video \
          --shot "<镜号>" \
          --slug "<英文或短中文特征名>" \
          --prompt "<本次生成提示词>" \
          --project-url "<当前Flow项目URL>"

        # Google Flow Music 曲目迁入（实测网页单曲 Download 子菜单偶发无响应，直接传歌曲详情页 /song/<uuid> 链接由脚本直拉 .m4a 入库！）
        "$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py" flow-ingest \
          --flow-music-song-url "https://www.flowmusic.app/song/<uuid>" \
          --materials "runs/<目录>/<对应槽>/materials" \
          --kind music \
          --shot bgm \
          --slug "<曲风短名>" \
          --prompt "<本次生成提示词>" \
          --project-url "<当前FlowMusic项目URL>"
        ```
        脚本自动将外部下载文件**移动（不留副本）**进该视频的 `materials/flow/` 或 `materials/flow-music/`，更新 `flow-workspace.json`，并为视频/图片自动渲染 4 帧检视拼图 `candidate-sheet-*.jpg`；确认迁入完成后，方可切换浏览器进入下一个视频的工作空间！
        - **4K 源片超采样快解预处理（`Veo 3.1 - Quality 4K` 推荐必做）**：Flow 4K Upscaled 成片分辨率为 `2160×3840` 且常自带环境音轨；看图过检后、签收进 `film/assets/` 前，建议用 `ffmpeg -hwaccel cuda` Lanczos 超采样缩放为静音快解 `1080×1920`（`-vf "scale=1080:1920:flags=lanczos" -an -c:v h264_nvenc -preset p5 -cq 17 -g 8 -pix_fmt yuv420p -movflags +faststart`），既完整保留 4K 超采锐度与零环境杂音，又杜绝 OpenFilm 帧寻址解码卡顿。
     5. **看图/测音过六维核验 + `register` 实名签收**：视觉件亲自看 `candidate-sheet-*.jpg` 严查 AI 畸变（多指/怪脸/畸形器物/乱码伪汉字/闪屏果冻/多余水印）与台词语义咬合，音频件跑 `qc_video.py probe-audio`，达标后运行 `fetch_asset.py register --file <迁入文件> --assets <film/assets> --shot <镜号/bgm> --type ai_video|ai_image|ai_bgm --source "Google Flow"|"Google Flow Music" --flow-workspace "<workspace_id>" --flow-url "<项目URL>" --ai-generated --fit-reason "<≥12字实看/实听核验结论>"`（自动联动 `qc_video.py` 校验 `publish.json` 的三平台原生 AI 自主声明 `native_declaration`）。

3. **登录态 / 验证码 / 额度异常时的合规处理与无缝降级**：
   - 若 `flow.google.com` 或 `flowmusic.app` 处于未登录状态、弹出人机验证（CAPTCHA）或付费/额度弹窗，**严禁任何绕过动作**——立刻停下告知用户在侧边栏浏览器完成登录/确认后继续，或在用户允许/超时场景下自动平滑降级到 Pixabay / OpenFilm CC0 免费库与 B 类代码动效，保证成片交付不卡死。

> **非输入源全资产（图片 + B-roll + BGM + SFX）100% 跨 5 片零复用与原子防撞账本（`asset-claims.json` + SHA-256 + `64-bit dHash`）铁律（硬拦截）**：除 `master-assets/manifest.json` 显式登记的原始输入源外，**5 支视频的所有生成图片/透明插画、B-roll 视频、BGM、SFX 全部 1 片 1 份独立专属、严禁跨片复用**！`svp_concurrency.py` 已扩展 `asset-claims.json` 覆盖 `image`、`video`、`bgm`、`sfx` 四类资产的 **SHA-256 内容哈希 + 规范键 + 64-bit dHash** 原子跨槽防撞（撞车返回退出码 `3`），`qc_video.py audit-matrix` 同步对 5 槽全量非输入文件做 SHA-256 与库名查重硬阻断（哪怕改名照样抓出）。

### API 与外部素材「先候选暂存 → 六维制作要求核验 → 实名签收入库」强制门禁（硬拦截）

**铁律：API 关键词搜到 ≠ 符合本镜制作要求！严禁不看画面/不测音频就随便拿第 1 条搜索结果充数！**
`fetch_asset.py` 已在代码层**物理封禁** `stock`、`news-page`、`video-clip` 的 `--assets` 直塞参数，且 `qc_video.py audit-render` 会对 `film/assets/credits.json` 执行**准入签收硬校验**（缺 `fit_verified: true`、`shot_id` 或具体 `fit_reason ≥ 12字` 直接 Exit `2` 阻断）。所有 API 搜索素材必须走完以下三步闭环：

1. **第一步：具象检索 + 候选池多选一暂存（Stage 2–4 Candidates）**
   - 检索词必须写成**具象物理画面/动作**（如 `"cargo ship container crane port"`、`"warehouse worker scanning barcode"`），严禁搜 `"ecommerce"`、`"success"`、`"strategy"` 等宽泛抽象词（必出假笑摆拍或廉价 CG 图）。
   - 先列 `5+` 条元数据初筛，挑 `2–4` 条候选下载进 `runs/<目录>/materials/`（`fetch_asset.py stock --download 3 --out materials` 自动输出 4 帧检视拼图 `materials/candidate-sheet-<slug>.jpg`；若用 `openfilm media get --take <id>` 下载到 `film/assets/`，必须立即跑 `fetch_asset.py inspect-candidates --files film/assets/<文件> --out materials/candidate-sheet.jpg` 补出检视拼图）。
2. **第二步：Agent 亲自看图 / 探针核对「六维制作要求」（不达标立即淘汰重搜，绝不凑合！）**
   - **① 台词语义精确咬合**：画面核心主体/动作必须直接印证该镜 `cue_sync_map` 正在讲的那一句事实（讲仓储履约不能拿高速路卡车糊弄；讲利润挤压不能随便塞张敲笔记本电脑水片）。
   - **② 语境、地域与零脏字穿帮**：本土/深圳出海题严禁出现欧美街道地标、外币现金、欧美白人团队冒充国内公司；严禁含原视频硬字幕、电视台角标、竞品巨幅广告牌、图库水印或路人看镜头笑场。
   - **③ 竖屏构图、主体落位与安全区适配**：放入本镜实际版式（`L1` 全屏 / `L3` 上半屏 / `L6` 宽银幕）后，核心主体处于安全可视中心，不被 `y > 1320px` 底部字幕/前景大字遮挡，也不被 `object-fit: cover` 裁成无意义背景墙。
   - **④ 影调、色温与剪辑风格一致**：光影质感契合本片选定的 `editing_style`（`S01–S10`）与 `.cube` LUT（如 `S04` 沉思电影流严禁混入高饱和糖水亮片或 3D 动画渲染；`S01` 商业旗舰纪实严禁混入过曝生活随手拍）。
   - **⑤ 技术规格与稳像达标**：短边 `≥ 720p`（优先 `1080p+`）、选用区间 `YAVG ≥ 18` 无黑头、`scdet < 16` 无镜头内二次硬切、舞台高频急动度 `hf_jerk ≤ 2.40px` 且往复率 `≤ 2.50/s`（无快放延时震荡与果冻畸变）。
   - **⑥ 音频情绪、配器与瞬态匹配（BGM / SFX）**：严禁只看英文文件名盲选！必须跑 `qc_video.py probe-audio` 核实前 6 秒非死寂、`LRA`、真峰值 `> -30 dBTP`、`peak_offset_ms`，确保曲风配器与音效物理质感契合槽位风格（严肃商业禁尤克里里/欢快口哨/卡通气泡音）。
   - **淘汰清退动作**：凡任一维度不达标（尤其是 `openfilm media get --take` 已拉进 `film/assets/` 的候选），**必须立即从 `film/assets/` 删除**，换同批其它候选或换具象词重搜，严禁“来都来了凑合用”！
3. **第三步：绑定分镜号实名签收入库（`register --shot --fit-reason`）**
   筛选确认唯一达标素材后，必须运行 `register` 一步落盘至 `film/assets/`（通用优质空镜/音效可加 `--save-reusable` 同步沉淀至 `.local/openfilm-user/saved/`），并在 `film/assets/credits.json` 写入可审计的核验结论（`--fit-reason` 须 `≥ 12` 字写明实看内容与达标依据，严禁填“符合要求/OK”等敷衍词）：

```bash
# 示例 A：签收 Google Flow 定制竖屏视频（自动绑定独立工作空间并标记 ai_generated=true）
"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py" register \
  --file runs/<目录>/materials/flow/flow-master-ms-br-04-warehouse.mp4 \
  --assets runs/<目录>/film/assets \
  --name broll-s04-warehouse.mp4 \
  --shot ms-br-04 \
  --fit-reason "实看4帧确认：Flow定制9:16现代智能立体仓缓推画面，对应18s履约台词，无AI畸变无乱码文字无水印，冷青工业光影契合S01且镜头平稳" \
  --type ai_video \
  --source "Google Flow" \
  --flow-workspace "<run_id>-00-master" \
  --flow-url "https://flow.google.com/project/<id>" \
  --prompt "Vertical 9:16 slow steady dolly shot of a modern automated logistics warehouse in China, cool teal industrial lighting, no text, no watermark" \
  --ai-generated \
  --license "Google Flow Generated"

# 示例 B：降级使用 Pixabay 实拍候选时的签收命令
"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py" register \
  --file runs/<目录>/materials/pixabay-warehouse-forklift-2.mp4 \
  --assets runs/<目录>/film/assets \
  --name broll-s04-warehouse.mp4 \
  --shot ms-br-04 \
  --fit-reason "实看4帧确认：现代立体仓叉车平稳分拣货架，对应18s人工盯仓履约台词，无外文路牌与水印，冷青工业影调契合S01且云台稳像零抖动" \
  --type stock_video \
  --source "Pixabay (@user)" \
  --url "https://pixabay.com/videos/..." \
  --license "Pixabay Content License"
```

> **入口 E（[multi-variant.md](multi-variant.md)）多项目路径提醒**：在入口 E 中，母片与 4 条延伸子片（`v1–v4`）各自拥有独立目录，调用 `fetch_asset.py` 时务必将 `--out` 与 `--assets` 分别指向对应片目录（如 `runs/<目录>/master/materials` 与 `runs/<目录>/master/film/assets`，或 `runs/<目录>/variants/v1-<风格>/materials`..`variants/v4-<风格>/materials` 与对应 `film/assets`），严禁 5 片混写进同一目录。若在深层子目录执行脚本，先 source `env.sh` 后直接使用 `python3 "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/fetch_asset.py"`。

---

## 四、版权与画面合规底线

1. **科技新闻/真实事件素材（C 类）**：
   - 中文科技媒体的二次转载图常带站点水印（如右下角角标）且会被压小。**中文报道只用来发现线索，抓官图和截图必须溯源到海外/大厂官方原博或 Newsroom**（如 `techcommunity.microsoft.com`、`openai.com`、`apple.com/newsroom`）拿无水印高清原图，且下载后必须逐张看图确认无水印再入 `film/assets/`。
   - 优先使用**官方新闻室（Newsroom / Press Kit / 官方博客 / 官方频道发布会）**的原图、官网干净截图和 ≤6 秒的官方 Demo 短切片，并在画面 `540px` 中轴居中微标（`left: 0; width: 100%; justify-content: center; text-align: center`，严禁贴在画面角落）或文案说明中清晰标注出处（如“来源：Microsoft USB Blog”）。
   - 新闻中的参数对比、跑分数据优先抽取事实后用 **B 类代码画面**重绘，避免模糊截图。
2. **严禁越界与跨平台商用配乐版权死线**：
   - **商业内容配乐版权死线**：抖音、小红书、视频号 App 内置的普通热门流行曲库授权范围仅限各自站内个人非商业分享；**企业/商业经营内容严禁扒取任一平台站内流行音乐跨平台混发**（极易触发侵权强制静音、下架或版权索赔，且变速/变调/升降 Key 早已无法规避音频指纹检测），本工作区全程优先使用 **Google Flow Music（`https://www.flowmusic.app/`）按独立工作空间定制的原创无版权争议配乐**，辅以 `CC0` 免版权曲库或已取得全平台商用授权的正版音乐。
   - 严禁把别人的二次创作短视频成片、搬运片段、带平台/图库水印的图或视频当素材（CreatorHub 下载的参考视频只进 `ref/`）。
   - 严禁伪造新闻画面、伪造聊天/新闻截图、生成真实人物肖像或伪造品牌 Logo。
   - 所有素材原件、截图、切片均留在 `runs/<目录>/materials/` 与 OpenFilm 区，不向工作区外写任何文件。
