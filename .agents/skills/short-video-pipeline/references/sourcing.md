# 热点与素材寻源指南（最优方案）

本文件记录本工作区经过实测对比后选定的**国内外热点寻源**与**分场景素材寻源**方案。所有能力均基于**零新增重型仓库、零常驻额外服务**的原则设计，全部通过两个零外部依赖脚本（复用工作区现有 `playwright-core`、`browsers/ms-playwright/`、`rea-video/.venv` 内的 `yt-dlp`、`ffmpeg`，不依赖 CreatorHub 运行）直接调用：

- 热点拉取：`.agents/skills/short-video-pipeline/scripts/fetch_trends.py`
- 素材搜抓：`.agents/skills/short-video-pipeline/scripts/fetch_asset.py`
- **三平台深度热点 / 选题 / 素材独立查询技能（前置专用 · 与后段制作发布硬隔离）**：
  - 抖音（`@user_2a9d366c/douyin`，技能名 `douyin-pro`）：[SKILL.md](../../@user_2a9d366c/douyin/SKILL.md)
  - 小红书（`@user_2a9d366c/maxhub-xhs`，技能名 `xiaohongshu-pro`）：[SKILL.md](../../@user_2a9d366c/maxhub-xhs/SKILL.md)
  - 微信公众号 / 视频号 / 搜一搜（`@user_2a9d366c/wechat`，技能名 `wechat-pro`）：[SKILL.md](../../@user_2a9d366c/wechat/SKILL.md)

执行前照例在当前 shell 先 source 环境脚本：`. .agents/skills/short-video-pipeline/scripts/env.sh`（若 `.local/maxhub/api_key` 已配置密钥，会自动导出 `MAXHUB_API_KEY` 与 `maxhub_auth_header`）。

> **【架构红线】三平台数据技能「仅限前置（找热点 / 选题 / 选素材）· 与后段制作发布完全割裂」及「零臆造调用」边界**：
> 1. **Skill 官方声明唯一标准（严禁猜测接口或参数）**：调用 `douyin`、`maxhub-xhs`、`wechat` 任一技能时，必须严格依照该 Skill 文档（`SKILL.md`、`references/*.md`、`references/endpoints_whitelist.yaml`、`references/param-mappings.md`）标注的接口地址、请求方法（`GET` vs `POST`）与传参规则执行动作，**严禁自主发挥、猜测或臆想参数与接口信息**；调用前必按白名单 `grep '<endpoint_id>' references/endpoints_whitelist.yaml` 逐字符核验，任何偏离既定规则的操作均视为违规。
> 2. **职责仅限前置寻源层**：`douyin`、`maxhub-xhs`、`wechat` 三个技能**只在「找热点、挖选题、选素材（含查对标爆款详情与评论盲区）」时使用**，与后续的分镜脚本编排（步骤 3）、OpenFilm `1080×1920` 双侧对称剪辑渲染（步骤 5）、`C1–C5` 三平台封面设计（步骤 6.2）、2026 三平台差异化文案（步骤 6.1）、`qc_video.py` 质检门禁（步骤 6.3）及手动交付（步骤 6.4）**完全割裂、互不耦合，绝不是捆绑连跑的一整套黑盒流程**。
> 3. **支持独立单跑与无 Key 零阻塞跳过**：用户单独说「找抖音/小红书/公众号热点」「挖一批选题」「抓某条笔记/文章的公开素材或评论痛点」时，直接独立使用这三个技能完成调研交付，**不自动往下触发做片流水线**；反之在跑做片流水线时，若未配置 `MAXHUB_API_KEY` 或无需深挖站内数据，直接走 `fetch_trends.py` + `fetch_asset.py` + `openfilm get`，绝不阻塞。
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
| **OpenFilm（自带库 + 本地已接免费 Pixabay/Pexels + 代码画面） + 工作区已有 `playwright-core` 抓新闻页/截图 + 工作区已有 `yt-dlp` 切官方 Demo + 零 Key 公开库（Wikimedia/NASA/Archive/Openverse）** | 零新增重型依赖；同时解决**科技巨头新闻官方图/网页截图/发布会短切片**与**通用高清竖屏稳像 B-roll**；下载即归档至 `materials/`、`film/assets/`、`.local/openfilm-user/saved/` 并自动记 `credits.json` | 本机 `.local/openfilm/providers.json` 已接入免费 Pixabay（OpenFilm 与 `fetch_asset.py stock` 自动优先命中竖屏无延时高清实拍；无 Key 新环境自动降级公开库） | **选定主力** |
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

---

## 三、素材寻源决策树（按 5 类镜头分流）

做分镜（`storyboard.json`）时，先判断每一镜属于下面哪一类，再走对应最优通道，**不要把新闻实事镜头硬塞去图库搜，也不要把参数对比强行用 AI 生图**：

| 镜头类型 | 最优通道（按顺序） | 执行命令 / 工具 |
|---|---|---|
| **A. 音乐、音效、已有自存素材** | 1. OpenFilm 本地复用库 `my-media`<br>2. OpenFilm 免费曲库/音效库（0.5.0 起含自带包与社区包，多数 CC0；要求署名的条目 `--take` 时写入 `film/CREDITS.md`，须保留并同步登记进 `credits.json`；**跨平台商用音乐版权铁律：各社媒 App 内置普通热门歌曲仅限其站内个人非商用，商业/企业经营内容严禁扒取任一平台站内流行音乐跨平台混发，且变速/变调无法规避指纹检测，全程仅用 CC0 或具备全平台商用授权的自有曲库**；严肃商业/电影风 `S01/S03/S04/S05/S06/S07` 禁用彩色扁平卡通贴纸与 `ui-pop/bell` 轻浮音，入库后必跑 `qc_video.py normalize-sfx` 清洗 `<-50 LUFS` 坏件并归一化至 `-3 dBTP`）<br>3. Openverse Audio（免 Key 备用） | `openfilm get my-media --prompt "..."`<br>`openfilm get music-search` / `sfx-search --prompt "..." --take <id>`<br>`"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" normalize-sfx film/assets` |
| **B. 数据对比、成本挤压、周期曲线、金句标题、因果推演** | 直接采用 [editing-vfx.md](editing-vfx.md) 的 **无外框高级视觉模组（`KT1–KT8` 动态排印 + `DV1–DV8` 物理挤压/地平线趋势面/手绘划除）**——**严禁画大圆角框套小框、无数值伪进度条或山寨 App UI 多边形** | 在 `film/scenes/` 按 `storyboard.json` 指定的 `KT/DV` 代号编写 `1080×1920` 无容器化页面 |
| **C. 科技巨头发布新闻 / 产品报道 / 政策原文 / 真实界面 / 公众号与笔记一手事实线索** | 1. 找一手官方新闻稿/博客链接（`fetch_trends.py --mode search` 或 RSS 原文链接；若线索来自微信公众号官方长文、小红书品牌官号笔记或抖音/视频号官方发布且已配 `MAXHUB_API_KEY`，可在前置选素材阶段用 `wechat` / `maxhub-xhs` / `douyin` 技能提取官方正文事实与公开无水印原图线索存进 `materials/`，**严禁搬运他人二创图文或带平台水印图**）<br>2. **抽官方高清无水印配图 + 截取干净官网/文件首屏**，入片挂 `PF6` 3D 透视聚光放大（严禁用代码手画假网页框代替真截图！）<br>3. **搜并截取官方发布会/Demo 3–6 秒单一连续短片段** | 抽图与截图：`"$SVP_PYTHON" .agents/.../fetch_asset.py news-page --url "<官方URL>" --out materials --screenshot`<br>搜官方视频：`fetch_asset.py video-search --query "Apple keynote official"`<br>精准切片：`fetch_asset.py video-clip --url "<URL>" --start 00:10 --end 00:16 --mute --out materials/demo.mp4`<br>（三平台官方原文/研究源按需读 `.agents/skills/@user_2a9d366c/{douyin,maxhub-xhs,wechat}/SKILL.md`） |
| **D. 通用实拍动态 B-roll / 行业作业实景 / 情绪空镜** | 1. 查 `openfilm get my-media`（但**严禁跨片改文件名重复使用同一视频，严禁拿欧美地标冒充本土城市**）<br>2. **候选暂存多选一（严禁盲拿 API 第 1 条直塞 `film/assets/`！）**：走本地已接入的 Pixabay 搜 **具象动作词**（如 `"automated warehouse forklift"` 而非宽泛 `"business"`），用 `fetch_asset.py stock --kind video --download 3 --out materials` 先下载 `2–4` 条候选并自动生成 `candidate-sheet-*.jpg`（若用 `openfilm get video-search --orientation portrait --take` 拉取候选，须紧接跑 `fetch_asset.py inspect-candidates` 看图验片，不符立即从 `film/assets/` 删除重挑）<br>3. **亲自看图过「六维制作要求核验」+ 按需 `stabilize-broll` → `register` 实名签收**：逐项核验**台词语义咬合、地域零穿帮/零硬字幕、竖屏构图避让字幕、影调契合剪辑风格、技术清晰稳像（`YAVG≥18`、`scdet<16`、`hf_jerk≤2.40px` 且往复反向率 `≤2.50/s`）**，仅对达标素材跑 `fetch_asset.py register --shot <镜号> --fit-reason "<具体实看说明>"` 签收入 `film/assets/credits.json` | 1. 候选暂存与自动拼图：<br>`"$SVP_PYTHON" .agents/.../fetch_asset.py stock --query "warehouse forklift sorting" --kind video --download 3 --out materials`<br>2. （若用 `openfilm get --take`）补做检视拼图：<br>`"$SVP_PYTHON" .agents/.../fetch_asset.py inspect-candidates --dir film/assets --out materials/candidate-sheet.jpg`<br>3. 轻微晃动稳像：<br>`"$SVP_PYTHON" .agents/.../qc_video.py stabilize-broll --in materials/raw.mp4 --out materials/broll-stab.mp4` |
| **E. 抽象概念 / 搜不到的专属场景** | 1. Agent 自带生图能力（9:16 竖屏）或 OpenFilm 已接生图服务——入片采用 `PF7` 2.5D 景深视差合成，且**严禁将 9:16 竖图塞进 `>2.2×` 扁框造成截肢盲裁**<br>2. 生成视频（全片 ≤2 镜、每镜 ≤6 秒；付费须先获同意）<br>3. 失败或不可用则退回 **B 类 `KT/DV` 无框视觉模组** | Agent 生图 / `openfilm get image` / `openfilm get video` |

> **单次使用、并发 4 线程预取与原子防撞账本（`asset-claims.json` + `64-bit dHash`）铁律（硬拦截）**：`fetch_asset.py` 已内置本地 `4` 线程并发下载/探针加速，并联动 `.local/locks/asset-claims.json` 跨进程防撞账本——多子代理并发跑入口 E 五槽或整夹多期批次时，`stock` 搜索自动跳过同批次已被认领的图库条目，`register` 签收时自动执行原子级 ID/URL 与中心区域 **`64-bit dHash`（汉明距离 `≤ 10` 即撞车，返回退出码 `3`）** 判重拦截，从源头杜绝多槽位下载或混用同源 B-roll！

### API 与外部素材「先候选暂存 → 六维制作要求核验 → 实名签收入库」强制门禁（硬拦截）

**铁律：API 关键词搜到 ≠ 符合本镜制作要求！严禁不看画面/不测音频就随便拿第 1 条搜索结果充数！**
`fetch_asset.py` 已在代码层**物理封禁** `stock`、`news-page`、`video-clip` 的 `--assets` 直塞参数，且 `qc_video.py audit-render` 会对 `film/assets/credits.json` 执行**准入签收硬校验**（缺 `fit_verified: true`、`shot_id` 或具体 `fit_reason ≥ 12字` 直接 Exit `2` 阻断）。所有 API 搜索素材必须走完以下三步闭环：

1. **第一步：具象检索 + 候选池多选一暂存（Stage 2–4 Candidates）**
   - 检索词必须写成**具象物理画面/动作**（如 `"cargo ship container crane port"`、`"warehouse worker scanning barcode"`），严禁搜 `"ecommerce"`、`"success"`、`"strategy"` 等宽泛抽象词（必出假笑摆拍或廉价 CG 图）。
   - 先列 `5+` 条元数据初筛，挑 `2–4` 条候选下载进 `runs/<目录>/materials/`（`fetch_asset.py stock --download 3 --out materials` 自动输出 4 帧检视拼图 `materials/candidate-sheet-<slug>.jpg`；若用 `openfilm get --take <id>` 下载到 `film/assets/`，必须立即跑 `fetch_asset.py inspect-candidates --files film/assets/<文件> --out materials/candidate-sheet.jpg` 补出检视拼图）。
2. **第二步：Agent 亲自看图 / 探针核对「六维制作要求」（不达标立即淘汰重搜，绝不凑合！）**
   - **① 台词语义精确咬合**：画面核心主体/动作必须直接印证该镜 `cue_sync_map` 正在讲的那一句事实（讲仓储履约不能拿高速路卡车糊弄；讲利润挤压不能随便塞张敲笔记本电脑水片）。
   - **② 语境、地域与零脏字穿帮**：本土/深圳出海题严禁出现欧美街道地标、外币现金、欧美白人团队冒充国内公司；严禁含原视频硬字幕、电视台角标、竞品巨幅广告牌、图库水印或路人看镜头笑场。
   - **③ 竖屏构图、主体落位与安全区适配**：放入本镜实际版式（`L1` 全屏 / `L3` 上半屏 / `L6` 宽银幕）后，核心主体处于安全可视中心，不被 `y > 1320px` 底部字幕/前景大字遮挡，也不被 `object-fit: cover` 裁成无意义背景墙。
   - **④ 影调、色温与剪辑风格一致**：光影质感契合本片选定的 `editing_style`（`S01–S10`）与 `.cube` LUT（如 `S04` 沉思电影流严禁混入高饱和糖水亮片或 3D 动画渲染；`S01` 商业旗舰纪实严禁混入过曝生活随手拍）。
   - **⑤ 技术规格与稳像达标**：短边 `≥ 720p`（优先 `1080p+`）、选用区间 `YAVG ≥ 18` 无黑头、`scdet < 16` 无镜头内二次硬切、舞台高频急动度 `hf_jerk ≤ 2.40px` 且往复率 `≤ 2.50/s`（无快放延时震荡与果冻畸变）。
   - **⑥ 音频情绪、配器与瞬态匹配（BGM / SFX）**：严禁只看英文文件名盲选！必须跑 `qc_video.py probe-audio` 核实前 6 秒非死寂、`LRA`、真峰值 `> -30 dBTP`、`peak_offset_ms`，确保曲风配器与音效物理质感契合槽位风格（严肃商业禁尤克里里/欢快口哨/卡通气泡音）。
   - **淘汰清退动作**：凡任一维度不达标（尤其是 `openfilm get --take` 已拉进 `film/assets/` 的候选），**必须立即从 `film/assets/` 删除**，换同批其它候选或换具象词重搜，严禁“来都来了凑合用”！
3. **第三步：绑定分镜号实名签收入库（`register --shot --fit-reason`）**
   筛选确认唯一达标素材后，必须运行 `register` 一步落盘至 `film/assets/`（通用优质空镜/音效可加 `--save-reusable` 同步沉淀至 `.local/openfilm-user/saved/`），并在 `film/assets/credits.json` 写入可审计的核验结论（`--fit-reason` 须 `≥ 12` 字写明实看内容与达标依据，严禁填“符合要求/OK”等敷衍词）：

```bash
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
   - **商业内容配乐版权死线**：抖音、小红书、视频号 App 内置的普通热门流行曲库授权范围仅限各自站内个人非商业分享；**企业/商业经营内容严禁扒取任一平台站内流行音乐跨平台混发**（极易触发侵权强制静音、下架或版权索赔，且变速/变调/升降 Key 早已无法规避音频指纹检测），本工作区全程严格仅用 `CC0` 免版权曲库或已取得全平台商用授权的正版音乐。
   - 严禁把别人的二次创作短视频成片、搬运片段、带平台/图库水印的图或视频当素材（CreatorHub 下载的参考视频只进 `ref/`）。
   - 严禁伪造新闻画面、伪造聊天/新闻截图、生成真实人物肖像或伪造品牌 Logo。
   - 所有素材原件、截图、切片均留在 `runs/<目录>/materials/` 与 OpenFilm 区，不向工作区外写任何文件。
