# 短视频流水线工作区

这个工作区只做一件事：按固定流程做竖屏短视频（统一只制作 `1080×1920` 竖版视频，不制作横版），并交付抖音、小红书、视频号手动发布。本说明面向任何 agent。

> **当前默认标准：`v2_human_first`（单一真源配置见 `.agents/skills/short-video-pipeline/config/{accounts,platforms,compliance-lexicon}.json`，精简执行总纲见 `references/v2-human-first.md`）**：
> - **第 `0.00s` 真人优先 + 5 套底层渲染机制互异的轻量引擎**（`assets/engines/`：`doc-lens`、`ink-stroke`、`split-ledger`、`freeze-clash`、`film-halation`；彻底废除无人无声 PPT 前置片头、旧全屏暖纸 `02-v2`、184px 小圆头像、低模 3D 摆件、撕纸挡脸与僵硬 `540px` 居中窄笼）；
> - **横屏素材零裁剪、仅等比缩放防大脸铁律**（输入为横屏 `aspect > 1.25` 如 `16:9` 时，主口播一律满宽等比 `1080×608 @ top 540`、`object-fit: contain` + 同源虚化衬底，画中画改为 `356×200` 无裁剪圆角框，三平台封面自动按原画无裁落位，**严禁 `object-fit: cover` 裁切或推镜放大成大头近景**；`qc_v2.py` 硬锁人脸宽度 `14%–30%`；原生竖屏源片继续满屏全出血）；
> - **四张平台差异化人像抠图封面 + 极致情绪标题党**（每支视频出 **4 张封面**：**抖音竖版 `3:4` `1080×1440` + 抖音横版 `4:3` `1440×1080`**、**小红书 `3:4` `1242×1660`**、**视频号 `3:4` `1080×1440`**；**禁用从口播视频抽帧粗抠**，统一由用户在对话中直接附带清晰人像照片［带背景原图 JPG/PNG/WebP、已有透明底 PNG 或 `.zip` 均可］，流水线通过 `scripts/portrait_pool.py ingest` 调用本地 CUDA **`BiRefNet-portrait`（`1024×1024` FP16 ONNX + 宽图二阶段 ROI + 多尺度前景去溢色）**自动高精度抠图并输出 `cutout-preview.jpg` 目检［透明底 PNG 原样保留；结果自动缓存至 `assets/portraits/` 供同批复用；对话未附带且缓存为空时暂停请用户在对话中发图］，按三平台轮换合成到深色高反差影棚底图上，抖音/小红书/视频号三平台**封面标题党文案、人像姿势、构图排版必须互异**，去公司 IP 红头，自动避让 Face No-Fly Zone，脸宽 `≤ 30%`，局部对比度 `≥ 4.5:1`）；
> - **标题党短标题 + 极简纯文本可直贴文案**（三平台表单标题与视频号 `6–16` 字短标题同步具备极致震惊/情绪拉满标题党特征，同时守住 Tier 1 封号红线；正文与首评**仅保留中文常用标点 `，。？！、：` 与换行**，严禁 `「」『』【】《》—— · ｜ /` 及 emoji；交付文件保留 `文案与标签.md` 文件名但内部由 `batch_allocator.py render-copy` 生成**零 `>`、零 `**`、零 `` ` ``、零 `- ` 的顶格纯文本**，拖选即可粘贴）；
> - **批次错峰分配 + 按发布日期聚合交付**（`scripts/batch_allocator.py` 生成 `runs/batches/<batch_id>/batch-manifest.json` 与不可变扁平目录 `delivery-vN/YYYY-MM-DD/00-跨境AI十亿增长局..04-老郑AI经营论/`，同日零同源音频撞车；复用须满足冷却期 + 换引擎 + 改形式 + 补真实素材）；
> - **默认关闭 Google Flow AI 视觉生成**（仅作按需 Opt-In，免背三平台「AI 生成」声明损 B2B 信任）、**保留 `#CAIO` 固定标签**、**取消强塞企业口号**，并在 `qc_video.py` / `qc_v2.py` 保留 `--qc-profile {v1_legacy, v2_human_first}` 双轨回滚能力。

所有路径都是相对路径，相对本文件所在的目录。

## 必须先读

用户说「跑一条」「做一条视频」「按热点做」「主题：xxx」「复刻这条」「二创」「做同款」「发一条」「直接发 xxx.mp4」「写三平台文案」「做封面」「做母片和4条子片」「一条变四条」「做母片和3条子片」「一条变三条」「一鱼多吃」「母片裂变」，或给出参考视频/原片素材/待发成片时：

**先读 `.agents/skills/short-video-pipeline/SKILL.md`，严格按它执行。** 不要让用户重复说明流程，也不要自己另起一套做法。

它指向各配套仓库自带的 skill，进入每一步之前先把对应的 skill 读完。

**前置独立寻源技能（找热点 / 选题 / 选素材）与后段制作流程的割裂边界**：本工作区另在 `.agents/skills/@user_2a9d366c/` 安装并通过 `.agents/skills.json` 挂载了三个三平台公开数据查询技能——`@user_2a9d366c/douyin`（`douyin-pro`）、`@user_2a9d366c/maxhub-xhs`（`xiaohongshu-pro`）、`@user_2a9d366c/wechat`（`wechat-pro`）。**这三个技能仅在前置「找热点、挖选题、选素材（含对标筛选与评论痛点挖掘）」时按需独立使用，与后续的视频分镜编排、OpenFilm 剪辑渲染、三平台封面制作、文案撰写、`qc_video.py` 质检门禁及手动交付完全割裂，不是捆绑连跑的一整套流程**（单独查热点/选题/素材时查完即交付，不自动往下触发做片；进入做片后完全按 `short-video-pipeline` 规范执行，详见 `references/sourcing.md`）。

## 一切留在本工作区内

两条硬规定，任何步骤都适用：

1. **安装只装在本工作区里。** 配套仓库、它们的依赖、模型、浏览器内核、设置和缓存，全部放在本工作区的目录下。不全局安装（不用 `npm -g`、`sudo`、`pip install --user`、系统 Python、系统包管理器），不改 PATH 和 shell 配置文件，不往用户主目录里放东西。
2. **处理和生成的东西只放在本工作区里，并按规范归档。** 每次运行一个目录 `runs/<日期时间>-<话题短名>/`，选题、参考视频、脚本、素材、成片、发布记录都在里面，结构见 `SKILL.md` 的「归档规范」。不往桌面、下载目录、`~/Movies`、用户主目录、系统临时目录里放任何文件（唯一例外：用户明确要求的桌面快捷方式「CreatorHub 启动」「CreatorHub 停止」，只是快捷方式，脚本本体在工作区内）。

做法：安装、更新、运行配套仓库的任何命令之前，先在同一个 shell 里执行

```bash
. .agents/skills/short-video-pipeline/scripts/env.sh
```

它把各仓库的设置、缓存、模型、浏览器内核的位置都指到本工作区里。每个新开的 shell 都要重新执行一次。

## 新环境

本仓库只存规则，不含配套仓库。`node_modules/`、`rea-video/` 任何一个不存在时，先按 `.agents/skills/short-video-pipeline/references/setup.md` 安装（`creatorhub/` 已安装，服务由用户管理、可常驻运行；自动发布暂停接入，发布全部由用户手动完成，日常做片不依赖它）。

配套仓库一律用最新版本，不固定版本。用户说「更新配套仓库」时，按同一个文件的「更新已有环境」做。

## 目录

| 位置 | 是否在本仓库里 | 内容 |
|---|---|---|
| `AGENTS.md`、`CLAUDE.md` | 是 | 入口说明 |
| `.ignore`、`.geminiignore`、`.cursorignore`、`.cursorindexingignore`、`.claude/settings.json` | 是 | 面向各 Agent（Antigravity / Codex / Claude Code / Cursor）的工作区忽略与索引提速配置，仅作用于本工作区 |
| `.agents/skills/short-video-pipeline/` | 是 | 流程（`SKILL.md`）、单一真源配置（`config/{accounts,platforms,compliance-lexicon}.json`）、精简总纲与参考规范（`references/v2-human-first.md` 及各专项规范）、5 套离线 3D LUT（`assets/luts/*.cube`）、**5 套 `v2_human_first` 轻量全出血真人引擎**（`assets/engines/{doc-lens,ink-stroke,split-ledger,freeze-clash,film-halation}` + `engine-core.js` + `subtitles-v2.html`）、脱敏实证库脚手架（`assets/proof-vault/`）、退役旧模板与 97 条本地拟音索引（`assets/motion-kit/`，供 `v1_legacy` 回滚）、以及调度与双轨质检脚本（`scripts/env.sh`、`scripts/batch_allocator.py`、`scripts/svp_concurrency.py`、`scripts/qc_v2.py`、`scripts/qc_video.py`、`scripts/fetch_trends.py`、`scripts/fetch_asset.py`） |
| `.agents/skills.json`、`.agents/skills/@user_2a9d366c/` | 是 | 工作区技能挂载清单与 SkillHub 前置三平台寻源技能（`douyin`、`maxhub-xhs`、`wechat`；仅限前置找热点/选题/选素材独立使用，与后段做片发布硬隔离） |
| `assets/brand/` | 是 | 品牌通用静态素材（透明底品牌 Logo `logo.png`） |
| `package.json` | 是 | 声明 OpenFilm 与 `three`（Three.js 3D 空间流 WebGL2 引擎）本地隔离依赖，版本均为 `latest` |
| `node_modules/openfilm/` | 否 | [openfilm/openfilm](https://github.com/openfilm/openfilm)：素材库、剪辑、渲染 |
| `rea-video/` | 否 | [JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video)：拆解参考视频，用于复刻和二创 |
| `creatorhub/` | 否 | [3441293738/creatorhub](https://github.com/3441293738/creatorhub)（已安装，服务由用户管理、可常驻；用户用桌面快捷方式「CreatorHub 启动 / 停止」（指向 `.agents/skills/short-video-pipeline/scripts/creatorhub/*.cmd`）自行启停；**自动发布暂停接入**：做片流程完成后不发布，发布全部由用户手动完成，agent 不调用任何发布类接口，也不启停服务；仅在用户显式要求时调用采集、分享下载、文案提取等非发布能力，本机接口 `http://127.0.0.1:8000`） |
| `browsers/` | 否 | 浏览器内核：`ms-playwright/`（OpenFilm 渲染与新闻抓图/封面截图共用；CreatorHub 的 patchright 另用自己版本的内核，同放此处），以及可选的指纹浏览器 |
| `.local/` | 否 | 配套仓库的设置、模型、缓存与局部工具：`openfilm/`、`openfilm-user/`（其中 `saved/` 下按 `broll/`、`music/`、`sfx/`、`series/` 存放跨期复用的公共素材，可被 `openfilm media get my-media` 检索）、`rea-video/`、`skillhub/`（工作区隔离版 SkillHub CLI 与配置）、`maxhub/`（前置寻源三技能读取的 `api_key`）、`npm-cache/`、`pip-cache/` |
| `素材投递区/` | 否 | 后续各期视频与配套素材投递区（不进 git，同盘零重复拷贝）：`已粗剪/`（已处理可直接当母素材）、`未处理原片/`（需先粗剪与预处理）、`参考爆款/`（入口 C 复刻参考）、`待直发成片/`（入口 D 已有成片补齐文案/封面与审核交付） |
| `runs/` | 否 | 归档：每次运行一个目录，外加总索引 `topics-log.jsonl` |

参考文件：

- **`references/v2-human-first.md`**（**首选必读**）：`v2_human_first` 单一操作总纲（5 套轻量全出血引擎、全出血口语化封面、批次错峰分配与按日聚合交付、默认关 Flow、保留 `#CAIO`、无客户案例下的合规转化承接、双轨 `--qc-profile v2_human_first` 客观安全气囊与 `audit-batch`）
- `references/repos.md`：配套仓库及其自带文档/Skill 的相对路径索引（不再手抄上游用法与版本号）
- `references/sourcing.md`：国内外热点矩阵、三平台数据技能（`douyin` / `maxhub-xhs` / `wechat`）受控双向衔接（独立调研不自动做片；已有原素材 E0 轻量反查 2–4 次匹配强相关热点词；先定热点自动出《热点人工录制与素材对齐简报》）、对标爆款「找—筛—拆」4 维筛选（近 7–30 天、`≥5×` 低粉爆款比/干货赞藏比 `≥0.8`、评论区未解盲区超越）、5 类镜头素材寻源（**配乐优先 Google Flow Music `Lyria 3.5` `https://www.flowmusic.app/`，B-roll 视频［`Veo 3.1 Quality 4K`，常规长片 `2–4` 段、`≤ 60s` 短素材弹性 `1–3` 段］与原生真 Alpha 透明分层商业道具/角色图［`Nano Banana 3` 导出 2K 透明 PNG］优先 Google Flow `https://flow.google.com/`，物理拟音按 `sfx-style-index.json` 101 条互斥抽取并可由 Flow/Flow Music 补齐缺口，超时/受限无缝降级 Pixabay/OpenFilm，真实新闻与代码数据图解保持实抓/原生动效**）、**「1 支成片 = 1 个独立平台工作空间（`flow-init` / `flow-ingest` + 侧边栏浏览器串行队列）」防串台铁律**、跨平台商用曲库版权红线（禁扒站内流行歌跨发）、本地 4 线程并发拉取与 `asset-claims.json`（覆盖 `image`/`video`/`bgm`/`sfx` + SHA-256）/`flow-workspaces.json` 跨槽原子防撞、素材「候选暂存 → 六维制作要求核验 → 实名签收」强制门禁
- `references/setup.md`：新环境的安装步骤、已有环境的更新步骤
- `references/copywriting.md`：2026 三平台差异化发布文案规范（`G0–G4` 五号组人设绑定、`content_archetype` 诚实钩子契约、**三平台唯一固定标签 `#CAIO` 占 1 席 + 动态匹配强相关实时热点词与高搜垂类词［取消旧固定标签］**、三平台前置黄金搜索位 `title`、抖音 `30–65` 字「2 行留白钩子法」+ `3–5` 话题［不塞口号］、小红书 `400–800` 字五段式 CQS 搜索友好结构 + `5–8`［上限 `10`］话题、视频号 `6–16` 字无空格短标题 + `3` 精炼话题、`native_declaration` 原生自主声明勾选、`pinned_comment` 首评置顶与 `chapters` `≥60s` 章节看点）
- `references/cover-design.md`：三平台竖版商业画报封面设计规范（统一竖版精确尺寸：抖音 `1080×1920`、小红书 `1242×1660`、视频号 `1080×1440`；封面标题组统一在全图上部「画布顶边～人物头顶/画框顶」留白区内上下垂直居中+光学水平居中［抖音全图居中优先不留 250px 顶黑边，句末禁裸标点左挤，人像眉心对齐 `50%` 中轴］；两行标题 `6–12` 字凝练上限与「封面 OCR + 标题前部 + 前 3 秒口播」全模态三同频；`qc_video.py select-cover-frames` 离线 478 点 3D FaceMesh **正对镜头 + 自然舒展五官**定量选帧与全局统筹、5 套异构杂志拓扑 `C1–C5`、精确账号 IP 名刊头防串台与巨字视觉锤）
- `references/editing-styles.md`：十大短视频剪辑风格总谱（`S01–S10`，含 `S04` 竖屏变形银幕散文电影五维构图演进标准）、单片路由与入口 E 五号组（`G0–G4`）人设风格对位、首帧 `0.00s` 零黑屏淡入与单题 `≤3` 步聚焦、百分比数据带样本条件引证红线、8 大类 34 项剪辑蒙太奇刀法（`H1–H6` 黄金 3 秒冷开与四类首句公式、`D1–D5` 精剪去口癖、`JL1–JL5` 声画错位与 B-roll 遮切、`C1–C8` 收紧缩放上限 `≤1.06` 光学运镜、`L1–L7` 双侧等距对称安全区水平+垂直居中版式拓扑［上半屏 `left=right≥84px`、下半屏双侧内缩 `left=right≥135px`、`|cx-540|≤6px`］、全屏/`L1-Comfort` 稳态人脸 `492..588px`［成片 `.mp4` 眉心 `50.0%±4.8%`］与 `3:4–4:5` 居中舒适中景防出框、`speaker-pip` `540±8px` 居中原子同帧同步协议、`B1–B8` B-roll 稳像防抖/运镜解耦/六维签收铁律、`≥90s` 每 `15–20s` 视觉变奏与 `O1–O4` 二选一提问尾韵）
- `references/editing-vfx.md`：OpenFilm 特效与动态视觉规范（具象业务 UI 载体设计 vs 抽象废线清零、全元素 `540px` 双侧等距对称水平居中［`|cx-540|≤6px`、零角落徽标/水印、顶部居中刊头微标、容器内部标题与 `<canvas>`/`#cam` 原点严格锚定 `540px`］ + 可视安全区垂直居中平衡、纯 `frame(t)` 确定性铁律、10 轨标准栈与居中 `speaker-pip` `[host_start, host_end - 0.001)` 零独立 `fade` 边框内聚铁律、`S04` 黑曜石纯 `<canvas>` 空间光影隐喻场与 `68–104px` Halation 巨字、7 大类 42 项特效原语 `KT1–KT8`/`DV1–DV8`/`PF1–PF7`/`TR1–TR10`/`AT1–AT5`、`SUB1–SUB6` 全系水平居中［`.wrap ≤4px`、零胶囊框、零 `.bar` 左竖条、零句末裸标点］五槽等距字幕矩阵、`--of-lut` 调色与 `≥1.5fps` 密集采样逐镜头人脸摆动包络居中对焦、平台敏感词 `1000Hz`「哔」声屏蔽 +「某X」字幕脱敏、两段式广播级混音管线）
- `references/multi-variant.md`：入口 E 与多原片批量规范（原片+素材分流、`scan-compliance` + `prepare-voice --bleeps` + `probe-speaker-focus` `≥1.5fps` 密集标定 + `select-cover-frames` 全母片正脸帧池统筹［`≤60s` 自动紧凑选帧］、**四档切分含 `≤ 60s` 短素材保长换头模式（`short_clip_hook_swap`：完整保留原片正文不裁短、全程保持 5 套 `G0–G4` 正交风格、5 槽混合换头拉开前 3–4 秒差异）**、三态视觉资产接入［交互 `.html` 确定性重构 / 时间戳 `.png` 拆解重绘 / 专职可视化子代理］、**5 槽独立 Google Flow / Flow Music 平台工作空间（`<run_id>-00-master`..`-04-v4`）与主 Agent 浏览器串行生成防撞协议**、零等待 5 槽异构扇出与跨片前 5 秒及正文重写差异度 `≥60%` 防查重、`svp_concurrency.py` 全域三池信号量排队渲染、多输入批量 `≤6` 子代理水位与单期故障隔离、精确账号 IP 封面防串台与含 `native_declaration`/`pinned_comment`/`chapters`/PC 高清上传备忘的 `delivery/` 统一交付包）
- `references/creatorhub-api.md`：CreatorHub 文档索引、调用约定（账号角色隔离、脱敏诊断、`v0.6.1+` 自定义封面与草稿箱能力备忘）与安全红线（**自动发布暂停接入：发布全部手动；发布流程仅作日后恢复时的预留参考**）
- `references/publish-audit.md`：发布前审核门禁（全竖版 `1080×1920`、`8–10 Mbps` 推荐码率 + `AAC 48kHz ≥128kbps` 音轨 + 首帧非黑非白硬门禁、双侧等距对称安全区［上半屏 `≥84px` / 下半屏双侧 `≥135px`、`|cx-540|≤6px`、零角落角标/水印］、`preflight-film` 渲染前全轨媒体框、`--of-cutout: 1` 防背景双头重影底板与内部标题/`<canvas>` `540px` 中轴 3 秒预检、双通道 `DOM+Canvas` 业务实体词锚定、成片 `.mp4` 口播/PiP 3D FaceMesh `50%` 眉心中轴硬门禁与 `safezone-speaker-faces.png`、真人出镜素材全屏插画/2.5D剧场必带实时口播人物头像门禁、全槽位 `1 fps` 流式像素扫描拦截单窄条死黑霸屏/半屏空洞及横向 X 轴像素不对称［`|RightMargin-LeftMargin|≤42px`、`|x_centroid-540|≤36px`］、`speaker-pip` 首尾 `50ms` 像素存活与零空壳框、封面人像 3D FaceMesh 正脸神态硬门禁与 `safezone-cover-faces.png` / `matrix-cover-faces.png`、2026 全模态违禁词/变体绕审/利诱互动/逼单促销拦截与 `1000Hz`「哔」声 +「某X」脱敏、三平台差异化表单/话题上限［抖音 `≤5`、小红书 `≤10`、三平台唯一固定 `#CAIO`］、`G0–G4` 账号 IP 名防混乱、Flow/Flow Music 独立工作空间与 `native_declaration` AI 声明联动硬校验、素材六维签收、入口 E 跨 5 片反克隆、**`≤ 60s` 短素材保长换头硬门禁（禁裁短正文 + 口播覆盖率 `≥85%` + 开场方式多样性）**与**非输入源全资产［图+B-roll+BGM+SFX］SHA-256 零复用及工作空间防串台门禁**）

## 检索范围与提速约定（面向所有 Agent）

本工作区包含大量本地依赖、浏览器内核、模型缓存与视频文件（约 4 GB+）。无论使用 **Antigravity、Codex、Claude Code 还是 Cursor**：

- 不要对整个工作区或 `browsers/`、`.local/`、`**/.venv/`、`creatorhub/data/`、`creatorhub/node_modules/`、`creatorhub/desktop/`、`creatorhub/frontend/`、`node_modules/openfilm/library/` 做全量递归扫描。
- 查询任何配套工具的用法、能力或接口时，直接按 `references/repos.md` 中的相对路径读取该工具自带文档（`node_modules/openfilm/`、`rea-video/`、`creatorhub/`）或运行中的 `http://127.0.0.1:8000/openapi.json`，不要全量扫描其源码目录。
- 仅按明确路径访问所需文件：`素材投递区/<分类>/<期次>/`、`runs/<目录>/`、`.agents/skills/@user_2a9d366c/{douyin,maxhub-xhs,wechat}/`（按各自 `SKILL.md` 决策树按需读单文件，`endpoints_whitelist.yaml` 仅按 `endpoint_id` 做 `grep` 严禁整篇通读）、`rea-video/`（`AGENTS.md`、`README.md`、`skills/`、`docs/`）、`node_modules/openfilm/`（`SYSTEM_PROMPT.md`、`README.md`、`plugins/film/SPEC.md`、`plugins/*/skills/*/SKILL.md`，即 `film` / `media` / `canvas` 三个内置 skill）、`creatorhub/`（`README.md`、`guide/`、`app/api/`、`app/transport_matrix.py`、`app/platforms/`）。

## 不要做的事

- 不改 `rea-video/`、`creatorhub/`、`node_modules/` 及 `.agents/skills/@user_2a9d366c/` 里的上游源码与技能包原文。
- 不外传、不打印 `creatorhub/data/`、`creatorhub/config.yaml`、`.local/openfilm/`、`.local/maxhub/`、浏览器 Profile、Cookie、API Key 的内容。
- 不把本仓库 `.gitignore` 白名单之外的东西加进 git。
- 不在本工作区之外安装、生成或存放任何东西。
