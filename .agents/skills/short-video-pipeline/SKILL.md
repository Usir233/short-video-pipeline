---
name: short-video-pipeline
description: 在本工作区按固定流程做竖屏短视频（统一只制作 1080×1920 竖版视频，不制作横版；当前默认执行 v2_human_first 标准：第 0.00s 真人开口、横屏素材零裁剪仅等比缩放防大脸、5 套底层渲染机制互异的轻量真人优先引擎 assets/engines/{doc-lens,ink-stroke,split-ledger,freeze-clash,film-halation}、四张平台差异化人像抠图标题党封面［抖音 3:4 1080×1440 + 抖音 4:3 1440×1080、小红书 1242×1660、视频号 1080×1440，深色高反差影棚底 + 用户对话中附带的人像照片经 portrait_pool.py ingest 本地 BiRefNet-portrait GPU 高精度抠图合成，禁用口播视频抽帧粗抠，三平台标题与版式互异］、标题党短标题与零特殊符号纯文本直贴文案、批次错峰分配与按发布日期扁平聚合交付 delivery-vN/YYYY-MM-DD/00-账号名/、默认关闭 Google Flow AI 视觉生成、保留 #CAIO 固定标签、取消强塞企业口号、Playwright 真实 DOM 与首 2 秒双通道客观安全气囊，并保留 --qc-profile v1_legacy 回滚）并准备三平台手动分发物料（CreatorHub 自动发布暂停接入）。用户说「跑一条」「做一条视频」「按热点做」「主题：xxx」「复刻这条」「二创」「做同款」「发一条」「写三平台文案」「做封面」「做母片和4条子片」「一条变四条」「做母片和3条子片」「一条变三条」「一鱼多吃」「母片裂变」「批次错开分配」，或给出参考视频/原片素材/待发成片时使用。
---

# 短视频流水线

> **当前默认执行标准：`v2_human_first`（必先读 [references/v2-human-first.md](references/v2-human-first.md) 与 `config/{accounts,platforms,compliance-lexicon}.json`）**。
> 所有新批次与新成片默认使用 `assets/engines/` 5 套轻量真人优先引擎、`scripts/batch_allocator.py` 批次错峰分配与按日扁平聚合交付（`delivery-vN/YYYY-MM-DD/00-账号名/`）、**横屏源片零裁剪仅等比缩放防大脸铁律**（`aspect > 1.25` 如 `16:9` 原片主口播 `1080×608 @ top 540`、画中画 `356×200` 均用 `object-fit: contain` + 同源虚化衬底，禁止 `object-fit: cover` 裁切或推镜放大，成片与封面脸宽硬锁 `14%–30%`）、**四张平台差异化人像抠图标题党封面**（抖音 `3:4` `1080×1440` + 抖音 `4:3` `1440×1080`、小红书 `1242×1660`、视频号 `1080×1440`；禁用口播视频抽帧粗抠，用户在对话中直接附带人像照片［带背景原图 JPG/PNG/WebP 或透明底 PNG/`.zip` 均可］，流水线通过 `scripts/portrait_pool.py ingest` 用本地 `BiRefNet-portrait` CUDA 高精度抠图并去溢色后导入工作区合成深色高反差影棚底［自动缓存至 `assets/portraits/` 供同批复用；无图时暂停请用户在对话中附带］，三平台标题与版式互异）、**标题党短标题 + 零特殊符号纯文本直贴 `文案与标签.md`**（正文仅保留 `，。？！、：` 与换行，由 `batch_allocator.py render-copy` 输出零 Markdown 符号纯文本）、`--qc-profile v2_human_first` 客观安全气囊。下文若涉及旧 `540px` 双侧等距对称窄笼、旧 `1080×1380` `L1-Comfort` 竖框裁切、旧抖音单张 `9:16` 截帧封面、旧 `assets/motion-kit/` 重模板、旧顶部 1/3 纯色切头封面栏、旧同日 1 变 5 相同音频群发或旧默认强制 Google Flow 生图/生视频条款，均仅适用于显式指定 `--qc-profile v1_legacy` 回滚场景。

所有路径都是相对路径，相对工作区根目录，也就是 `AGENTS.md` 所在的目录。命令默认在根目录执行，另有说明的除外。不要在任何文件里写死绝对路径；接口要求绝对路径时，运行时现算（执行环境脚本后用 `$SVP_ROOT`，见下一节）。

本文件面向任何 agent，不依赖某一家的专有工具。只假设你能执行命令、读写文件。其他能力有就用，没有就按「能力不足时的退路」处理。

用户已定：单条流程默认由 agent 从头跑到完，中途不逐步请示；素材由 agent 自行寻找或生成。**两类强制分流/暂停例外**：
1. **入口 E（母素材 + 强制固定 1 母片 + 4 子片）的人工确认闸门**：未处理原片完成粗剪（话题分段切割 + 去口气词）后**必须停下向用户汇报确认或追加预处理（如打马赛克）**，确认后才确立「母素材」；母片完整成片与 4 子片规划完成后默认**再次停下确认**（指令带「一路跑完」可跳过第二次暂停）。停在确认闸门时 `run.json` 置 `status: "waiting_approval"`，用户回复后复用原运行目录续跑。
2. **发布全部由用户手动完成（CreatorHub 自动发布暂停接入）**：用户已定，分发工具目前还不够稳定，**自动制作流程完成后一律不发布，由用户自己手动发布**，等后续稳定后再由用户决定是否开启自动发布。CreatorHub 已安装、服务可由用户常驻运行（用于账号登录维护等），但 agent 日常流程**不依赖它、不检查也不启停 `127.0.0.1:8000` 服务，更不调用任何发布类写接口**（含上传成片、建发布任务、立即执行、入队、矩阵群发，以及推送到平台创作者后台草稿箱 `publish_action=draft`）。全部入口（A–E，无论是否制作定制封面）在做到成片、三平台文案（及按需封面）全部通过 [references/publish-audit.md](references/publish-audit.md) 审核并完成路径规范归集后，统一置 `status: "made"` 停下交付用户手动发布。（CreatorHub `v0.6.1` 起已支持为抖音、小红书、视频号上传自定义封面及平台草稿箱暂存，这些能力留待用户日后决定恢复自动发布时再接入，见 [references/creatorhub-api.md](references/creatorhub-api.md)。）

## 一切留在工作区内

用户已定，任何步骤都适用：

- **安装只装在工作区里**，不全局安装，不往用户主目录里放东西。细则见 [references/setup.md](references/setup.md)。
- **处理和生成的东西只放在工作区里**，并按下面的「归档规范」归档。不往桌面、下载目录、`~/Movies`、用户主目录、系统临时目录里放任何文件。
- 安装、更新、运行配套仓库的任何命令之前，先在同一个 shell 里执行环境脚本，它把各仓库的设置、缓存、模型、浏览器内核的位置都指到工作区里，并在当前 shell 置顶 `$SVP_ROOT/node_modules/.bin` 到 `PATH`：

  ```bash
  # 推荐防错写法：每个新 shell 先在工作区根目录执行一次，再 cd 进任意深层目录
  . .agents/skills/short-video-pipeline/scripts/env.sh

  # 若已在深层目录直接 source，须按实际深度对应层级：
  . ../../../.agents/skills/short-video-pipeline/scripts/env.sh        # 单片 runs/<目录>/film/（3层）
  . ../../../../.agents/skills/short-video-pipeline/scripts/env.sh     # 入口 E runs/<目录>/master/film/（4层）
  . ../../../../../.agents/skills/short-video-pipeline/scripts/env.sh  # 入口 E runs/<目录>/variants/vN-<风格>/film/（5层）
  ```

  每个新开的 shell 都要重新执行一次。执行后 `$SVP_ROOT` 是工作区根目录的绝对路径，在任意深层目录均直接用 `openfilm`（即 `"$SVP_ROOT/node_modules/.bin/openfilm"`）、`"$SVP_REA_VIDEO"`（自动适配 Unix `rea-video/.venv/bin/rea-video` 与 Windows `rea-video/.venv/Scripts/rea-video.exe`）、`"$SVP_PYTHON"`（优先命中工作区 `rea-video/.venv` Python，避免误调系统 Python）与 `"$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/..."`，无需手数 `../` 层级。
- 你自带的工具（生成图片、生成视频、下载、截图）把文件存到了工作区之外时，立刻把文件移进本次运行的目录，外面不留。
- 你自己的草稿、脚本、中间文件放本次运行的 `tmp/`，不放系统临时目录。

## 用到的仓库

每一步用哪个仓库、读它自带的哪个文档/skill，写在下表。**进入某一步之前，直接按相对路径读取该工具最新的自带文档或实时接口**，做法随上游更新自动生效，不依赖手抄缓存。完整文档路径索引见 [references/repos.md](references/repos.md)，安装和更新见 [references/setup.md](references/setup.md)。

| 步骤 | 仓库 | 本机位置 | 直接读取的相对文档 / Skill 路径 |
|---|---|---|---|
| 选题（国内外热榜、科技大厂 RSS） | 本工作区脚本 `scripts/fetch_trends.py` | `.agents/skills/short-video-pipeline/scripts/` | [references/sourcing.md](references/sourcing.md) |
| **前置独立找热点 / 选题 / 选素材（抖音、小红书、微信生态 · 与后段制作发布硬隔离）** | SkillHub 工作区三技能：`@user_2a9d366c/douyin`（`douyin-pro`）、`@user_2a9d366c/maxhub-xhs`（`xiaohongshu-pro`）、`@user_2a9d366c/wechat`（`wechat-pro`） | `.agents/skills/@user_2a9d366c/`（由 `.agents/skills.json` 注册；密钥读 `.local/maxhub/api_key`） | `.agents/skills/@user_2a9d366c/{douyin,maxhub-xhs,wechat}/SKILL.md` + [references/sourcing.md](references/sourcing.md) |
| 选题（小红书/抖音热度）、取分享链（**可选，仅用户显式要求时调用**） | [3441293738/creatorhub](https://github.com/3441293738/creatorhub) | `creatorhub/` | `creatorhub/README.md`、`creatorhub/guide/platforms.json`、`/openapi.json` + [references/creatorhub-api.md](references/creatorhub-api.md) |
| 复刻：拆解参考视频 | [JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video) | `rea-video/` | `rea-video/skills/rea-video/SKILL.md`、`rea-video/skills/rea-video/references/`、`rea-video/docs/` |
| 素材（**`v2_human_first` 默认纯真实素材优先：本地 CC0 配乐 + 97 条滚动拟音池 + Pixabay 实拍 + 公开界面实抓；Google Flow / Flow Music 默认关闭，仅按需 Opt-In**） | [openfilm/openfilm](https://github.com/openfilm/openfilm) + `scripts/fetch_asset.py`（按需 Opt-In：Google Flow `https://flow.google.com/` + Google Flow Music `https://www.flowmusic.app/`） | `node_modules/openfilm/`、`.agents/.../scripts/`（按需侧边栏浏览器） | [references/v2-human-first.md](references/v2-human-first.md) + [references/sourcing.md](references/sourcing.md) + `node_modules/openfilm/SYSTEM_PROMPT.md`、`node_modules/openfilm/plugins/media/skills/media/SKILL.md`（`openfilm skill media`） |
| 剪辑风格、渲染与特效工艺 | openfilm/openfilm + 本工作区规范与离线 LUT | `node_modules/openfilm/`、`.agents/.../references/`、`.agents/.../assets/luts/` | `node_modules/openfilm/SYSTEM_PROMPT.md`、`node_modules/openfilm/plugins/film/skills/film/SKILL.md`（`openfilm skill film`）、`node_modules/openfilm/plugins/film/SPEC.md` + [references/editing-styles.md](references/editing-styles.md) + [references/editing-vfx.md](references/editing-vfx.md) |
| 三平台文案撰写（默认全部视频适用） | 本工作区规范 | `.agents/skills/short-video-pipeline/references/` | [references/copywriting.md](references/copywriting.md)（`content_archetype` 诚实钩子契约、三平台差异化 `title`/`desc`/`#话题` 规格、2026 抖音指数实测词库、分平台品牌主张策略与 `native_declaration`/`pinned_comment`/`chapters` 辅助字段） |
| 三平台定制封面（通用商业杂志画报） | 本工作区规范 + 品牌固定图 | `.agents/skills/short-video-pipeline/references/`、`assets/brand/` | [references/cover-design.md](references/cover-design.md)（全图上部留白区水平+垂直双居中标题、顶部居中精确账号 IP 名、`6–12` 字凝练上限与全模态 OCR 三同频、5 套商业杂志拓扑 `C1–C5` 与 3D FaceMesh 正脸选帧） |
| 母素材与 1 母片 + 4 风格子片裂变（入口 E） | 本工作区规范 | `.agents/skills/short-video-pipeline/references/` | [references/multi-variant.md](references/multi-variant.md)（粗剪/马赛克闸门、母素材确立、强制固定 1 母片 + 4 延伸子片、防传混命名与 `delivery/` 交付包） |
| 发布前审核与手动交付（发布由用户手动完成） | 本工作区规范 | `.agents/.../references/` | [references/publish-audit.md](references/publish-audit.md)（强制审核门禁）；CreatorHub 自动发布暂停接入，[references/creatorhub-api.md](references/creatorhub-api.md) 仅作日后恢复时参考 |

各配套仓库的具体命令、参数和能力边界一律以上述相对路径里的项目自身文档为准；本文件及 `references/` 只保留本工作区的目录规范、串联顺序、文案/封面/矩阵裂变规范与安全红线，不再单独手抄维护上游工具明细。

> **【前后段职责边界与受控双向热点衔接】三平台数据技能（`douyin` / `maxhub-xhs` / `wechat`）**：
> - **独立调研时**：用户仅要求找热点、挖选题或抓公开素材时，单独跑完这三个技能即收口交付，**不要自动往下启动做片流程**；
> - **做片流程双向衔接**：① **已有原素材（入口 B/E）** 在 `E0` 读完逐字稿后，自动用 `fetch_trends.py` + 2–4 次三平台技能只读反查（`.local/maxhub/api_key` 就绪时）匹配强相关实时热点词落盘 `topic/hot-match.json`，填补 `#CAIO` 之外的热点标签位（无强相关热点则自动回退内容匹配高搜词）；② **先定热点再人工录制（入口 A/选题阶段）** 查完热点自动产出 `topic/recording-brief.md`（《热点人工录制与素材对齐简报》），等用户录完投递后强关联制作；未配 `MAXHUB_API_KEY` 时直接走 `fetch_trends.py` + `fetch_asset.py` + `openfilm media get`，互不阻塞。后段剪辑、封面、质检门禁仍 100% 由 `short-video-pipeline` 独立管辖。

## 五种入口

| 用户说 | 入口 | 走哪些步骤 |
|---|---|---|
| 「跑一条」「按热点做一条」 | A 热点原创 | 0 → 1 → 3 → 4 → 5 → 6 → 7 |
| 「主题：xxx」「做一条关于 xxx 的」 | B 指定主题 | 0 → 3 → 4 → 5 → 6 → 7 |
| 「复刻这条」「二创」「做同款」，或给出参考视频要求照着做 | C 复刻 | 0 → 2 → 3 → 4 → 5 → 6 → 7。没给新主题时先走步骤 1 选题 |
| 「发这条成片」「直接发 xxx.mp4」「帮我整理这个视频的三平台文案/封面」（给出已有成片而非参考视频） | D 已有成片处理交付 | 0 → 6 → 7（跳过制作；用 `ffprobe` 核对分辨率/时长/音轨，工作区内原成片无需再复制一份到 `output/final.mp4`，直接记录其相对路径；若原成片在工作区外则**只读复制**进 `output/final.mp4`，严禁移动/删除用户源文件；按成片内容/轻量抽帧直接按步骤 6 完成三平台文案、按需封面与发布前审核，交付用户手动发布（「发这条」在当前约定下指整理好发布物料，不代为发布）） |
| 「做母片和4条子片」「一条变四条」「一鱼多吃」「母片裂变」（含旧习惯口令「做母片和3条子片」「一条变三条」，一律强制固定产出 1 母片 + 4 子片，不保留 3 子片分支），或给出「单条原片 / 整夹多条原片 + 配套素材」要求做多风格矩阵裂变 | E 母素材裂变矩阵（支持单条与整夹批量） | 按 [references/multi-variant.md](references/multi-variant.md) 执行：`E0(母素材确立 + probe-speaker-focus 人脸水平质心标定 + select-cover-frames 全母片正对镜头自然封面帧池筛查 + 三态配套视觉资产接入/专职可视化子代理) → E1(未处理先粗剪+闸门1) → 带「一路跑完」时前置锁死 master-plan.json 后 00+v1..v4 五槽零等待并发建工程与异构重绘动效（未带「一路跑完」时先出 E2 母片过闸门2再并发 E4 四子片）→ preflight-film 3秒预检 + svp_concurrency.py 全域双池锁排队渲染 → E5(单条+跨5片审核与局部<=2次自愈) → E6(delivery/ 交付包)`；整夹多原片跑批时全机活跃子代理 `≤6`（最多 2 期重叠备料），单期超限故障隔离进 `batch-summary.json` |

指令里的附加词：

- 「参考爆款」：A 或 B 里加做步骤 2，优先读取 `素材投递区/参考爆款/` 下的参考视频或用工作区 `yt-dlp` 下载公开参考视频（仅用户显式要求时才调用 CreatorHub 的关键词采集/分享下载）。
- 「只发抖音」「不发小红书」等：只产出指定平台的文案/封面与分发物料。
- **全竖版视频、双侧等距对称安全区、零角落徽标、克制景别防出框与全图上部垂直居中封面硬约定**：后续制作的视频**全部统一制作竖版 `1080×1920 (9:16)`，不制作横版视频**；视频画面内人物、配套图解卡片、有框 B-roll、画中画、顶部刊头微标与 `SUB1–SUB6` 全系字幕**一律严格按 `x = 540px` 中轴线执行双侧等距对称水平居中**（`left_margin == right_margin`，顶层容器 `|cx - 540px| ≤ 6px`、字幕 `.wrap ≤ 4px`；上半屏 `y < 850px` `left = right ≥ 84px`［净宽 `888–912px`］，下半屏 `y ≥ 850px` 避让右侧按钮栏时**左右两侧必须同步等距内缩** `left = right ≥ 135px`［净宽 `780–810px`］，**严禁单侧缩减右边导致左紧右空，严禁在左上角或任何屏幕角落 `left: 60–72px` 锚定角标/水印/冷开条**），独立图解/分屏组合在可视安全区内**上下垂直居中平衡**；全屏口播二次缩放硬上限 **`≤ 1.06`**，稳态人脸中心落在 **`x = 492..588px`（成片 `.mp4` 3D FaceMesh `brow_cx_pct = 50.0% ± 4.8%`、`face_width_pct ≤ 44%`［硬门禁 `≤ 46%`］、左右头缘距边均 `≥ 120px`）**，近景大头 `16:9` 源片自动降比采用**居中 `3:4–4:5` 舒适中景 + 上下柔和暗化/同源虚化过渡**防大脸出框；三平台定制封面统一输出对应竖版精确尺寸（**抖音 `1080×1920`、小红书 `1242×1660`、视频号 `1080×1440`**），且**封面标题组（刊头微标 + 两行主标题）统一在「画布顶边 `y = 0` ～ 人物发顶/画框顶」全图上部留白区内上下垂直居中 + 光学水平居中（抖音全图居中优先不留 250px 顶黑边，句末禁裸标点左挤，人像眉心严格对齐 `50%` 中轴）**。
- 「带封面」：启用 [references/cover-design.md](references/cover-design.md) 通用商业杂志封面规范（`C1–C5` 拓扑，**顶部刊头微标必须印对应账号精确 IP 名，封面标题组统一在全图上部留白区内水平+垂直双居中且人像眉心同轴居中，严禁串用其它号组名或自造栏目名**），过审后停在 `status: "made"` 交付用户手动连同封面发布。
- 「不做封面」「免封面」：跳过定制封面制作；过审后默认停在 `status: "made"`（`publish_mode: "manual_delivery"`）交付成片与可复制文案。
- 「启用 CreatorHub 自动发」「用 CreatorHub 发」「推到草稿箱」等发布指令：**当前暂停接入**。收到时不执行发布，先提醒用户「按你此前的决定，发布暂由你手动完成」，并照常交付手动发布物料；只有用户明确表示「正式恢复/开启自动发布接入」后，才按 [references/creatorhub-api.md](references/creatorhub-api.md) 的预留流程执行，并同步把本文件的暂停约定改回。
- 「不带品牌口号」：在 `v2_human_first` 下本就默认关闭企业口号强塞（`corporate_slogan_enabled: false`）；保留唯一固定标签 `#CAIO`（仅在用户明确要求去掉 `#CAIO` 时才移除）。
- 「先给我看」「只做不发」：做到成片（及按需封面、文案过审）停下，给出产物路径（当前所有任务本就不代为发布）。
- 入口 E 专用附加词：「已处理素材 / 直接当母素材」（跳过粗剪）、「未处理原片 / 先粗剪」（先做话题切割与去口气词并过闸门 1）、「一路跑完」（母素材确认后跳过闸门 2 直接跑完 1 母片 + 4 子片）、「拆四条」或「同内容四风格」/「保长换头」（覆盖 4 子片四档自适应切分方式——**默认当母素材 `≤ 60s` 时自动启用「短素材保长换头模式」，完整保留原片正文不裁短、全程保持 5 套 `G0–G4` 正交风格，通过混合换头拉开前 3–4 秒差异**；子片总数始终强制固定为 4 条）。

没有附加词时：三个平台都做；入口 E 默认全程开启定制封面，单片流程在用户要求做封面时按 [references/cover-design.md](references/cover-design.md) 通用商业杂志拓扑 `C1–C5` 出图（单片未要求做封面时默认不做定制封面）；**发布全部由用户手动完成（CreatorHub 自动发布暂停接入），无论是否制作定制封面，全部通过发布前审核后均停在 `status: "made"` 交付用户手动发布**。

## 归档规范

每次运行建一个目录，这次运行的所有东西都放在里面。下文把它叫「运行目录」。

**目录名**：`runs/<YYYYMMDD-HHMM>-<话题短名>/`

- 时间是开始运行时的本机时间，例如 `20261118-1805`。
- 话题短名 2–12 个字，能让人一眼看出是哪个话题，中文或英文都可以。只用汉字、字母、数字和连字符，不含空格、标点、斜杠。例如 `runs/20261118-1805-立冬养生/`。
- 同一分钟内重名时在末尾加 `-2`、`-3`。
- 入口 A 要先选题才知道话题：先把取到的热榜存到 `runs/tmp-<YYYYMMDD-HHMM>/topic/`，题目定下后把这个目录改成正式名字。

**目录结构**：

```
runs/
├── topics-log.jsonl              总索引，每次运行一行
└── <YYYYMMDD-HHMM>-<话题短名>/
    ├── run.json                  本次运行的索引
    ├── topic/                    选题
    │   ├── topic.json            题目、来源、热度、事实及出处
    │   └── hotlist-<来源>.json    取到的热榜和采集到的热度，原样存一份
    ├── ref/                      参考视频和拆解结果，只用来分析，不得进入成片
    │   ├── <参考视频文件>
    │   └── out/                  rea-video 的拆片包
    ├── script/
    │   └── storyboard.json       脚本和分镜
    ├── materials/                素材原件：Google Flow 生成视频/图片（`materials/flow/`）、Google Flow Music 原曲（`materials/flow-music/`）、单支视频平台工作空间账本（`materials/flow-workspace.json`）、搜索下载或抓图原件、裁剪转码前的文件与未采用备选；做封面时的 16–24 帧选片表 contact-sheet.jpg、原截帧与抠像过程稿放 materials/covers/
    ├── film/                     OpenFilm 项目
    │   ├── film.html、looks/*.cube 和各镜页面
    │   └── assets/               成片实际用到的素材（含 prepare-voice 人声母带、normalize-sfx 音效与 build-bgm-bed 闪避床），外加 credits.json
    ├── output/
    │   ├── final.mp4             成片
    │   └── check/                出片自检的记录：safezone-grid/tail/cuts/pip/cutouts/broll/speaker-faces/cover-faces.png、qc-report.json、ffprobe.json、check.json
    ├── covers/                   三平台定制封面（仅做封面时建）：douyin.png、shipinhao.png、xhs.png、cover-spec.json
    ├── publish/
    │   └── publish.json          各平台的四项文案、三层标签候选、发布组合、封面路径、发布前审核结论（audit）、任务 id、结果、作品链接
    └── tmp/                      草稿和中间文件，运行结束时删掉
```

用不到的目录不建（入口 A、B 不带「参考爆款」时没有 `ref/`；不做定制封面时没有 `covers/`）。不在运行目录的根上另放文件，也不自创别的子目录。

**入口 E（母素材 + 强制固定 1 母片 + 4 风格子片）扩展目录结构**（完整细则与防传混前缀命名见 [references/multi-variant.md](references/multi-variant.md)）：

```text
runs/<YYYYMMDD-HHMM>-<话题短名>/
├── run.json                总控索引（entry: "E"、闸门状态、母素材/5片/交付包路径）
├── raw/                    原始输入（原片 + 配套素材登记，原片只读）
├── rough-cut/              粗剪话题切片与用户预处理区（仅未处理输入时建）
├── master-assets/          【母素材】经确认的最终干净原片切片 + 配套素材 + manifest.json
├── master/                 【母片】script/、materials/、film/、output/00-master-*.mp4、covers/00-master-*.png、publish/publish.json
├── variants/               【4 条延伸子片】v1-<风格>/、v2-<风格>/、v3-<风格>/、v4-<风格>/（同构独立目录，防传混前缀 01-v1 / 02-v2 / 03-v3 / 04-v4）
├── delivery/               【统一交付包】INDEX.md + 00-master/ + 01-v1-*/ + 02-v2-*/ + 03-v3-*/ + 04-v4-*/（含成片、3封面、copy.md）
└── tmp/                    草稿和中间文件，运行结束时删掉
```

**`run.json`**：建目录时就写，每做完一步更新一次，中途停下也要留下当时的状态。字段：

- `id`：目录名
- `topic`：完整的话题
- `entry`：`A`、`B`、`C`、`D` 或 `E`（兼容旧记录 `publish-existing`）
- `started_at`、`finished_at`：带时区的时间
- `status`：`running`（进行中）、`waiting_approval`（暂候用户人工确认，如入口 E 输入态判定 / 闸门 1 / 闸门 2 或无看图能力等待人工目检；此态不删续跑中间态、不提前写入 `topics-log.jsonl`，用户回复后复用原运行目录恢复为 `running` 续跑）、`made`（成片及按需封面/过审文案已出、待人工或指令发布）、`published`（要发的平台都发成功）、`partial`（部分平台成功）、`failed`（失败）、`stopped`（用户取消或因问题终止停下）
- `step`：做到第几步
- `platforms`：每个平台的任务 id、状态、作品链接
- `versions`：OpenFilm 的版本号与 rea-video 的提交号（CreatorHub 记 `{"commit": "<提交号或版本>", "publish": "paused_manual"}`；本次未用到时记 `"not_used"`）
- `notes`：跳过了什么、为什么停下、需要用户处理的事

**不属于某一次运行的东西**不放进 `runs/`：配套仓库的设置、模型、缓存在 `.local/`，浏览器内核在 `browsers/`（CreatorHub 的账号数据和上传副本在 `creatorhub/data/`）。

## 步骤 0：开始前检查

1. 环境：执行 `. .agents/skills/short-video-pipeline/scripts/env.sh`。
2. 配套仓库与视觉基座：核验 `openfilm`（`node_modules/.bin/openfilm`）、`"$SVP_REA_VIDEO"`（Unix `rea-video/.venv/bin/rea-video` / Windows `rea-video/.venv/Scripts/rea-video.exe`）、`"$SVP_PYTHON"`、`ffmpeg`、`ffprobe` 就绪，确认工作区 5 套离线调色 LUT（`.agents/skills/short-video-pipeline/assets/luts/*.cube`）与中文字体（`Noto Sans SC` / `Noto Serif SC`）可用。缺 `openfilm` 或 `rea-video` 时先按 [references/setup.md](references/setup.md) 装好再继续。（入口 D 已有成片处理默认仅需 `ffprobe`，做封面时另需 `rea-video/.venv` 与 `browsers/ms-playwright/`；入口 E 核心需 `openfilm`、`ffmpeg`、`ffprobe`，未处理输入或需人声分轨/ASR 时另需 `rea-video`。）
3. **CreatorHub（已安装，服务由用户管理；自动发布暂停接入）**：日常运行**不依赖 CreatorHub，不检查 `http://127.0.0.1:8000/health`，不自动启动或停止服务**（用户可能常驻运行它维护账号登录，agent 不得关停或重启）。只有用户本次显式要求用它做**非发布类**事情（关键词采集查热度、下载需登录态的分享链接、文案提取）时，才探测 `/health`（不通时在执行过 `env.sh` 的 shell 里进 `creatorhub/` 后台启动 `.venv` 下的 `creatorhub.py start --no-open`）并按 [references/creatorhub-api.md](references/creatorhub-api.md) 调用；**任何情况下都不调用发布类写接口**，直到用户明确恢复自动发布接入。
4. 建运行目录，写 `run.json`，见「归档规范」。
5. 判断这次要不要派子代理，见「子代理」。

## 步骤 1：选题（入口 A）

完整的热点矩阵、降级顺序与脚本命令见 [references/sourcing.md](references/sourcing.md)。

1. 取国内外热榜与科技资讯（需要联网）：
   - 优先直接运行工作区脚本（先执行 `env.sh`）：
     ```bash
     "$SVP_PYTHON" .agents/skills/short-video-pipeline/scripts/fetch_trends.py --mode all --out runs/<目录>/topic
     ```
     按用户诉求可换 `--mode domestic`（国内大众）、`tech`（国内外科技/AI + 大厂一手 RSS）、`global`（海外科技）、`search --query "<关键词>"`（按主题实时搜国内外新闻）。
   - 脚本内置 4 层源并自动降级，原样存成 `topic/hotlist-<mode>.json`：
     - **L1 国内大众热榜**：60s 前三可用实例依次降级（`https://api.cczo.cc/60s` 首选 → `https://60s.mizhoubaobei.top` → `https://60s.okbaike.com`），取抖音 `/v2/douyin`、微博 `/v2/weibo`、B站 `/v2/bili`、知乎 `/v2/zhihu`、头条 `/v2/toutiao`、百度 `/v2/baidu/realtime`；全不通时自动降级到 NewsNow 国内源和 `https://solarhell.github.io/hot-search-crawler/latest.json`。
     - **L2 国内外科技 / 开发者 / 财经**：NewsNow（GitHub Trending、Product Hunt、Hacker News、华尔街见闻、财联社、IT之家、少数派、Solidot、联合早报）+ 60s（`/v2/it-news`、`/v2/it-news/rank`、`/v2/ai-news` 超时 ≥15s）+ HN Algolia 官方 API。
     - **L3 科技巨头一手官方发布 & 权威外媒**：OpenAI、Google、DeepMind、Apple Newsroom、NVIDIA、GitHub、Hugging Face、TechCrunch、The Verge、Ars Technica 官方直连 RSS，以及 Google News / Bing News RSS。
   - **L4 三平台站内深度热榜、选题与评论盲区检索（前置独立按需，与后段割裂）**：默认基于 L1–L3 跨平台重合度即可直接定题；当需要深挖抖音热搜/低粉爆款榜/抖音指数、小红书实时热榜/趋势词/灵感选题、或微信公众号热文与视频号搜一搜且 `.local/maxhub/api_key`（`MAXHUB_API_KEY`）已配置时，按需调用 `.agents/skills/@user_2a9d366c/` 下的 `douyin`、`maxhub-xhs`、`wechat` 只读查询（原样存 `topic/hotlist-maxhub-<platform>.json`；未配密钥时直接跳过，不阻塞做片；仅当用户显式指定时才调用 CreatorHub 关键词采集查互动热度，见 `references/creatorhub-api.md`）。
   - 视频号没有公开免鉴权热榜时，未启用 `wechat` 技能则沿用选出的题。
2. 筛选：
   - 跳过时政、领导人、外交、军事；灾难伤亡；未证实的传闻；针对具体个人的负面事件；医疗和投资建议。
   - 跳过 `runs/topics-log.jsonl` 里近 14 天做过的题。
   - 在剩下的里优先选**跨平台同时上榜**或**海外/科技巨头刚发布、普通人关心、15–30 秒能讲清一个核心变化**的题。
3. 筛完没有合适的：把榜单前 10 列给用户，等用户指定，不硬做。
4. 热榜与热度结果存进 `topic/hotlist-<来源>.json`，写 `topic/topic.json`（附事实出处、官方原文链接、内容原型 `"content_archetype": "diagnostic_resonance | actionable_method | news_brief | case_story"` 与按 [references/editing-styles.md](references/editing-styles.md) 选定的剪辑风格编号 `"selected_style": "S01..S10"`），把运行目录改成正式名字。

## 步骤 2：复刻拆解（入口 C，或带「参考爆款」）

**先整篇读 `rea-video/skills/rea-video/SKILL.md`，按它的流程做。** 本工作区的约定：

- 命令不在 PATH 里，用 `rea-video/.venv/bin/rea-video`（Windows 为 `rea-video/.venv/Scripts/rea-video.exe`；在已装 NVIDIA 独显的机器上，`rea-video/.venv` 已配置 `onnxruntime-gpu[cuda,cudnn]` 与工作区 `py_gpu_site` 自动钩子，UVR/BandIt 人声音效分离、RapidOCR 及 Python ONNX 抠像均默认走 `CUDAExecutionProvider` GPU 推理，无需改 `rea-video/` 源码）。
- 默认不配 VLM。你能看图时，你就是 VLM：必须做它的「看图复核并入」（`review` → 填 `review_answers.json` → `apply-review`）。**按 rea-video 最新 skill，即使配置了 VLM（`--vlm`，含只吃图片的多模态模型——它会改喂帧拼图）也要做这一步**，不能以「已开 VLM」为由跳过。`apply-review` 报告未知的包装 id 时按提示修正答案，不要当成已并入。
- 按 `references/setup.md` 安装时带了字幕识别和语音识别，`decompose` 不要加 `--no-asr`、`--no-packaging`。

做法：

1. 拿到参考视频，放进 `ref/`：
   - 用户给了本地文件（或已投递在 `素材投递区/参考爆款/`）：只读复制进来。
   - 若用户先需要在抖音/小红书/视频号按关键词筛对标爆款、核验低粉爆款比/赞藏比或抓取评论区未解盲区且已配 `MAXHUB_API_KEY`，可在前置阶段先用 `.agents/skills/@user_2a9d366c/{douyin,maxhub-xhs,wechat}` 完成只读筛选并将选定参考片放进 `ref/`（严禁剪入成片；后续拆片与制作与该查询技能完全割裂）。
   - 用户给了公开直连视频链接（如 YouTube / 公开网页视频）：用工作区 `rea-video/.venv` 内的 `yt-dlp` 下载进 `ref/`；若为需要平台登录态的私密社媒分享口令，默认请用户将下载好的视频放入 `素材投递区/参考爆款/` 后继续（仅用户显式要求时才调用 CreatorHub 的「下载分享链接」与「关键词采集」，`output_dir` 填 `$SVP_ROOT/runs/<目录>/ref`）。
2. 在运行目录里（或先在根目录 source `env.sh` 再 `cd` 进运行目录），执行环境脚本后，按 `rea-video` skill 执行 `survey`（能看图且未开 VLM 时先看后拆）和 `"$SVP_REA_VIDEO" decompose ref/<文件> -o ref/out --lang zh`，然后 `summary`、`review`、`apply-review`。所有输出都指到 `ref/out`。
3. 按 rea-video skill 说的顺序读拆片包：`ref/out/VIDEO.md` → `video/content.md`（叙事线）→ `video/timeline.md` / `video/rhythm.md` → `video/packaging.md` → `video/sound.md` → `video/remake.md`。不要读 `breakdown.json`。
4. 写出要保留的东西，并对照 [references/editing-styles.md](references/editing-styles.md) 与 [references/editing-vfx.md](references/editing-vfx.md) 映射为标准代码记进 `script/storyboard.json` 的 `reference` 字段：
   - 叙事线与剪辑风格：对应 `S01–S10` 哪一主风格、采用哪种黄金 3 秒冷开（`H1–H6`），每一段在抓注意、交代背景、给证据、转折还是给结论。
   - 节奏与运镜：总时长、每镜时长、切点是否卡节拍，采用哪些光学运镜（`C1–C8`）、声画错位遮切（`JL1–JL5`）与转场（`TR1–TR10`）。
   - 包装与去框化特效：采用哪些版式拓扑（`L1–L7`）、零胶囊字幕体制（`SUB1–SUB6`）与动态视觉模块（`KT/DV/PF/AT`）。
   - 声音结构：有无人声、配乐的速度和情绪、金句抽空留白点（`Silence Drop`）、音效落在哪些画面事件上。

与 rea-video skill 不同的地方，以这里为准：

- 它让你问用户用哪个模型、用哪个工具复刻。这里用户已定：成片一律用 OpenFilm 做（它列的「自己动手」那一路），不停下来问。
- 它的 `remake`、`code-remake`、`assemble` 产物会拿原片占位，只能用来对比和参考，**不得发布，也不得把原片的画面或声音剪进成片**。
- capsule-cinema、ChatCut 没有安装，且要付费，不使用，除非用户明确要求。
- 它的规则「用户确认之前不调用付费生成」继续有效。
- 运镜以画面为准：拆片包里实测的 `camera_traj` 只当线索，映射 `C1–C8` 前须抽帧（`tiles` 或 `shots/shot_XXX.jpg`）亲眼核对方向与幅度。
- rea-video 已不再产出 `remake/qa.json`「还原度质检」，`rea-video compare` 也已去掉 `--breakdown` 逐镜评测，只逐帧比较复刻与原片的代码图形层（位置、形状重合度、数量）。入口 C 的结构与节奏是否对得上，一律按步骤 5 自检对照 `ref/out/VIDEO.md` 与抽帧人工核验，不要等待或引用 `qa.json`。

复刻的含义是：保留参考视频的结构、节奏和包装方式，内容、文案、画面、声音全部换成自己的。

## 步骤 3：脚本和分镜

**先读 [references/editing-styles.md](references/editing-styles.md) 与 [references/editing-vfx.md](references/editing-vfx.md)**，先定剪辑风格与精剪刀法，再落分镜表。

1. 查事实、判内容原型与定单题聚焦主旨：视频里出现的数字、时间、说法都要有出处（**凡口播、图解或文案引用百分比/倍数如“提效80%”，必须同步交代具体业务样本条件与前后对比基准；无真实样本条件依据时一律改写为可验证的具体流程动作变化**），查不到的不写，出处记进 `topic/topic.json`；坚持**「1 条视频只讲透 1 个具体可验证问题（实操步骤最多 `≤ 3` 步）」**；明确判定本片 **`content_archetype`**（`diagnostic_resonance` 诊断共鸣 / `actionable_method` 方法实操 / `news_brief` 新闻快讯 / `case_story` 案例拆解），并用一句话写清核心问题与支撑观点，提前对齐后续封面与文案承诺（纯诊断共鸣片严禁后续伪造「破局清单/避坑指南」虚假承诺）。
2. 写 `script/storyboard.json`：顶层必须显式声明 `content_archetype`、`editing_style`（`S01–S10`）、`color_lut`（对应 `assets/luts/*.cube`）、`cold_open`（`H1–H6` 黄金 3 秒冷开设计：第 `0.00s` 首帧直出高信息量画面零黑屏/零慢淡入，首句套用数字损失痛点/反常识证伪/规则紧迫提醒/真实翻车复盘四类公式之一，严禁寒暄）、`time_slices`（EDL 精剪保留区间，切净采访者搭话、推眼镜冷场与「然后最近」「我觉得大家现在」「就是我们讲普遍性」等暖场废话；`≥90s` 中长干货每 `15–20s` 安排一次视觉形态切换，片尾 `10–15s` 采用「1句可执行动作总结 + 1个二选一提问」收口）与 `silence_drops`（全片 1–2 处重锤金句抽空留白秒数）；每镜声明起止秒、`layout`（`L1–L7`）、`cam`（`C1–C8`）、`vfx_modules`（`KT1–KT8` / `DV1–DV8` / `PF1–PF7` / `AT1–AT5`）、`transition_out`（`TR1–TR10`）与 `sfx`，并完成两项强制前置标定：
   - **① 口播源片逐镜头人脸摆动包络与智能防出框景别标定 `speaker_framing` / `speaker_focus`（有出镜口播必做）**：先运行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" probe-speaker-focus --video <源口播片> --update-plan script/storyboard.json`（以 `≥ 1.5 fps` 密集采样覆盖全片有效口播切片）自动测出全片与逐镜头 `[t_in, t_out]` 内主讲人面部水平摆动包络中点 `face_cx_pct`（`[face_cx_min_pct, face_cx_max_pct]`）、头顶 `head_top_v`、下巴 `chin_v`、头脸跨度 `span_v = chin_v - head_top_v` 与推荐构图 `recommended_framing`。所有口播 `<video>`（含 `#main-stage`、`#cutout-fg`、`#triptych-*`）必须按 `recommended_object_position` 将摆动包络中心严格对齐画布正中 **`x = 540px`**（全屏/`L1-Comfort` 稳态人脸中心稳落在紧密对称安全带 **`x = 492..588px`［目标 `540px`］**，成片 `.mp4` 实测 3D FaceMesh 眉心 **`brow_cx_pct` 落在 `50.0% ± 4.8%`**、设计脸宽占比 `face_width_pct ≤ 44%`［机器硬门禁 `≤ 46%`］，且左右头缘距画布边缘均 **`≥ 120px`**），**二次 CSS 缩放硬上限 `≤ 1.06`（`span_v > 0.36` 大头片锁死 `scale: 1.00`）**；若实测 `16:9` 源片机位过近（`recommended_framing == "comfort_midshot"`，即 `span_v > 0.38` 或折算脸宽 `> 440px` 或摆动贴边 `< 120px`），自动切换 **`L1-Comfort` 居中 `3:4–4:5` 舒适中景 + 上下同源高斯虚化柔和过渡**防大脸出框；若 `span_v > 0.42` 严禁做 `PF4` 人后巨字；
   - **② 逐镜零复读「真实台词时间戳 → `local_t` → 锚点短词动效」同步表 `cue_sync_map`（先锁 `subtitles.html` 再写分镜，杜绝音画两张皮与复读机回声）**：列出落在本镜 `[clip_at, clip_end]` 内的每条字幕 `cue_start`、换算后的镜内精确触发秒数 **`local_t = round(cue_start - clip_at, 2)`**、提炼自本镜口播原话的 **`≤ 5` 字核心锚点词或真实数值**（与同期底部字幕词面重合度须 `< 50%`，严禁在顶部或胸前挂横幅原样照抄底部字幕！整屏总字数 `≤ 28` 字）与对应去框化（Boxless）动效动作。**严禁跨镜借用上一镜或下一镜台词，严禁生造原话没提过的脑补长词组，严禁拍脑袋填等差延迟或留 `> 1.0s` 空黑框等字！**
   - 入口 A、B：总长 15–30 秒，5–8 镜；第一镜按 `H1–H6` 在 1.5–3 秒内砸出核心冲突或结果，最后一镜按 `O1–O4` 给一句干脆收束。
   - 入口 C：镜数、每镜时长、叙事作用按步骤 2 记下的结构来，文案按新主题重写，不照抄原文案。
3. 默认不配音，字幕加音乐。参考视频有人声而本机没有可用的配音服务时，仍按无配音做，并在最后告诉用户。

## 步骤 4：素材

**先整篇读 `openfilm skill media`**（先 source `env.sh`，再在目标 `film/` 目录里执行 `openfilm skill media`）及 [references/sourcing.md](references/sourcing.md)。

> **前置动作**：OpenFilm 执行 `openfilm media get --take` 前若要求目录已是项目（否则报 `is not in a project`），先在运行目录 `film/` 里放一个最小骨架 `film.html`（声明 `1080×1920` viewport），再调用 `openfilm media get --take`，全程带 `OPENFILM_NO_BROWSER=1`。具体命令写法以 `openfilm skill media`（即 `node_modules/openfilm/plugins/media/skills/media/SKILL.md`）与 `openfilm media get <what> --help` 为准。
>
> **OpenFilm 库与署名（0.5.0 起）**：`music-search` / `sfx-search` / `sticker` 搜的已不只是 OpenFilm 自带 CC0 库，还包括社区（Community）素材包；多数仍是 CC0，但许可要求署名的条目在 `--take` 时会写进项目的 `film/CREDITS.md`。这份文件**不得删除**，并须把同一许可与署名信息同步记进 `film/assets/credits.json`；要求署名的素材，交付时在文案/说明里保留署名，做不到就换 CC0 素材。另新增 `get sts`（保留语气的换声，需在 Studio 接入对应服务、可能计费，用前先征得用户同意）。

按每镜的内容类型分流取素材，选最匹配的通道，不要硬套单一路径。

> **【`v2_human_first` 默认关闭 AI 视觉生成（`ai_visual_default_enabled: false`）】**：当前默认优先使用纯真实素材（本地 CC0 配乐 + `sfx-style-index.json` 97 条滚动拟音池 + Pixabay 无版权竖屏实拍 + 公开界面实抓），合法不勾三平台「AI 生成」声明以保护 B2B 真人信任。**仅当用户显式开启按需 Opt-In（`ai_visual_enabled: true`）或指定 `--qc-profile v1_legacy` 时**，才启用下方 Google Flow / Flow Music 串行队列与「1 支成片 = 1 个独立平台工作空间」铁律：
> - **平台定位与分工（Opt-In）**：**配乐（BGM）可用 Google Flow Music（`https://www.flowmusic.app/`，`Lyria 3.5`）**按风格定制原创音乐；**物理拟音 SFX** 按 `assets/motion-kit/sfx-style-index.json`（本地 97 条健康拟音按 5 池 + 5 槽滚动窗口抽取）并由 `svp_concurrency.py claim-asset --asset-type sfx` 原子锁死；**实拍氛围 B-roll 视频（`Veo 3.1 Quality 4K`）与商业道具图（`Nano Banana 3`）仅在 Opt-In 时调用 Google Flow（`https://flow.google.com/`）**（若未登录、配额受限、触发验证码或超时，严禁绕过验证，自动降级回 Pixabay / OpenFilm CC0 库不阻塞生产）。
> - **1 视频 = 1 独立平台工作空间 & 非输入全资产 100% 零复用（严禁跨槽复用任何图片/B-roll/BGM/SFX！）**：单片流程（入口 A/B/C）在 Flow 与 Flow Music 各建 1 个以 `<YYYYMMDD-HHMM>-<话题短名>` 命名的独立工作空间；**入口 E 的 `00-master` 与 `01-v1`..`04-v4` 必须拆建 5 个互不混用的独立平台项目/工作空间**（`<run_id>-00-master`、`<run_id>-01-v1` ～ `<run_id>-04-v4`）。**除 `master-assets/manifest.json` 显式登记的原始输入源外，任何生成的图片/插画、B-roll 视频、BGM、SFX 严禁跨 5 片复用**（由 `asset-claims.json` 原子锁与 `qc_video.py audit-matrix` 全资产 SHA-256 硬门禁双拦截）。开工前先跑 `fetch_asset.py flow-init --materials <对应视频materials目录>` 落盘 `flow-workspace.json` 并锁位防撞。
> - **侧边栏浏览器严格串行队列 + 外部零残留迁入**：由**主 Agent 通过 `browser` 子代理按单队列串行操作**（配合 `svp_concurrency.py` `flow_browser` 1 槽锁），**严禁多个并行剪辑子代理同时操作浏览器标签页**！每生成一个文件并下载后，**必须在切换下一个视频/槽位前**立即执行 `fetch_asset.py flow-ingest --file <浏览器下载文件> --materials <对应视频materials目录> --shot <镜号/bgm> --prompt "<提示词>" --project-url "<项目URL>"` 将文件移入该视频专属的 `materials/flow/` 或 `materials/flow-music/`（自动生成检视拼图并登记 `flow-workspace.json`，外部下载目录零残留）。
> - **六维核验签收与 AI 原生声明联动**：Flow / Flow Music 产出的素材同样**不得跳过六维核验与 `fetch_asset.py register`**（额外检查无 AI 手指/人脸畸变、无乱码伪中文、无闪烁抖动与水印），签收时加 `--flow-workspace` / `--ai-generated` 写入 `film/assets/credits.json`，下游 `publish.json` 的 `native_declaration` 须如实提示勾选平台发布页原生 AI 声明开关（由 `qc_video.py` 自动联动校验，严禁在正文手打“AI生成”）。
>
> **素材「先候选暂存 → 六维制作要求核验 → 签收入库」硬铁律（严禁盲拿首条/盲用初稿充数！）**：
> 凡通过 Google Flow / Flow Music 或 API（`openfilm media get *-search` / `fetch_asset.py stock / news-page / video-clip`）获取的视觉或音频素材，**严禁未经看图/测音直接塞进成片**！必须执行三步准入：① 先落盘至 `materials/`（Flow/Flow Music 经 `flow-ingest`，API 图库按具象动作词拉取 `2–4` 个候选）并生成 `candidate-sheet-*.jpg` 4 帧检视拼图（若用 `openfilm media get --take` 拉入 `film/assets/`，必须立即跑 `fetch_asset.py inspect-candidates` 补出检视拼图；音频必跑 `qc_video.py probe-audio`）；② **亲自看图/测音逐项核对六维制作要求**（台词具体事实咬合禁万能水片、地域文化零穿帮零水印零 AI 畸变/乱码中文字、竖屏主体避开底部字幕禁盲裁、影调色温契合本片 `S01–S10` 风格与 LUT、清晰稳像零抖动、音频配器情绪匹配——**不达标立即淘汰重生成或重搜，绝不将就**）；③ 仅对核验通过的素材运行 `fetch_asset.py register --shot <镜号> --fit-reason "<≥12字具体实看核验结论>"` 签收入 `film/assets/credits.json`（未经签收或缺少 Flow 工作空间标识的素材会被 `qc_video.py preflight-film / audit-render` 直接硬阻断）。

- **A. 平台政策敏感词「哔」声消音、人声前置母带、Google Flow Music 配乐、归一化音效、已有自存素材**：
  - **口播合规敏感词扫描与「1000Hz 哔声 + 某X 字幕」前置母带（有人声必做）**：凡包含真人原片口播或分离干声，先运行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" scan-compliance --transcript <ASR.json或.srt> --out <materials/compliance-bleeps.json>` 自动检测国内短视频平台敏感词（跨平台词如 `抖音→某音`、`小红书→某红书`、`视频号→某频号`、`微信→某信`、`快手→某手`、`淘宝/拼多多→某宝/某多多`，广告法极限/暴利承诺词、私域导流词、财税电商灰产词及 `死/杀/破产/诈骗` 等高危风控词；正常保留亚马逊/独立站/领星/AI 等业务词）；再运行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" prepare-voice --in <源视频或vocals.wav> --out <film/assets/voice-treated.m4a> --bleeps <materials/compliance-bleeps.json>` 生成**等长零偏移**广播级压缩润色人声母带（对命中的敏感词精准静音并混入 `-18 dBFS` 标准 `1000Hz`「哔」声，同时下游全部字幕、花字、封面、文案同步替换为 `masked_text` 如 `某音`！若画面含违规平台 Logo/二维码同步打码或裁除）；
  - **配乐首选 Google Flow Music 与短音效归一化（严守跨平台商用音乐版权铁律）**：各平台 App 内置热门流行曲库仅限各自站内个人非商用，**商业/企业经营内容严禁扒取任一平台站内流行音乐跨平台混发**（变速/变调无法规避检测）。
    1. **主配乐（BGM）首选 Google Flow Music（`https://www.flowmusic.app/`）**：在当前视频专属工作空间内，按本片 `S01–S10` 剪辑风格与情绪定制原创纯音乐（无干扰人声演唱，与口播频段友好），下载后立刻经 `fetch_asset.py flow-ingest --kind music` 迁入 `materials/flow-music/`，过 `qc_video.py probe-audio` 并 `register --shot bgm --type ai_bgm --source "Google Flow Music" --flow-workspace "<workspace_id>" --ai-generated` 入库，再经 `qc_video.py build-bgm-bed` 生成自动侧链闪避与 `Silence Drop` 铺底床（入口 E 五槽必须在各自独立工作空间生成 5 首风格迥异的原曲，严禁跨片共用同一 BGM 文件）；
    2. **降级与短音效（SFX `<10s`）**：若 Flow Music 不可用/超时，降级查 OpenFilm 本地复用库（`openfilm media get my-media`）、免费 CC0 库（`music-search`）或 `fetch_asset.py stock --kind audio --source openverse`；全部短音效（`Whoosh / Hit / Paper / Tick` 等）仍走 OpenFilm `sfx-search` / `my-media`（离线动态贴纸 `sticker` 仅限高冲网感/轻量科普风点缀，商业纪实/电影风禁用），入 `film/assets/` 后必须运行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" normalize-sfx film/assets` 统一峰值归一化至 `-3.0 dBTP`（自动硬拒真峰值 `< -30 dBTP` 的损坏静音废件）。
- **B. 具象业务叙事动效、真实数据图解与动态排印**：写成 **OpenFilm `1080×1920` 确定性叙事动效页面**（结合 [references/editing-vfx.md](references/editing-vfx.md) `KT1–KT8`、`DV1–DV8` 与当句真实业务载体——如 AI 对话气泡流、商品/Listing 批注卡、白板因果拆解树、双域对照表；**严禁脱离口播案例手搓“一根弯线+空转正方体”抽象废线，无真实数值严禁画伪进度条，严禁使用 CSS `transition` 或 `setTimeout/setInterval` 非确定性定时器**）。若投递区自带交互 `.html`，必须先剥离闭包/`transition`/`setTimeout` 重构为纯 `window.film.frame(t)` 竖屏安全区页面；若投递区自带时间戳 `.png` 组图，母片按秒数挂 `PF6` 聚光原图，子片 `v1–v3` 读图提取数据重绘为异构原生 HTML 动效。
- **C. 科技巨头发布新闻 / 产品报道 / 真实产品界面画面 / 官方公众号与笔记一手事实**：先用 `fetch_trends.py --mode search` 或官方 RSS 定位一手官方新闻稿/博客链接（若事实线索来自微信公众号官方长文、小红书品牌官号笔记或抖音/视频号官方发布且已配 `MAXHUB_API_KEY`，可在前置选素材阶段用 `.agents/skills/@user_2a9d366c/{wechat,maxhub-xhs,douyin}` 提取正文事实与公开无水印原图线索暂存 `materials/`，取完即止，严禁搬运二创图文或绕过下方六维签收门禁），再调用 `scripts/fetch_asset.py` 抓取落盘：
  - `news-page`：用工作区 Playwright 抽取正文事实、下载官方高清配图、截 1080px 干净官网/真实软件 UI 首屏（供 `PF6` 3D 透视视窗使用，严禁用纯 CSS 假画山寨 App UI）；
  - `video-search` / `video-clip`：用工作区已有 `yt-dlp` 搜官方发布会/Demo 并按起止秒精准截取 ≤6 秒短片段。
- **D. 动态 B-roll / 行业场景实景 / 氛围空镜（首选 Google Flow，降级 Pixabay/OpenFilm）**：
  - **首选通道（Google Flow `https://flow.google.com/`）**：在当前视频专属 Flow 工作空间内，按分镜具象场景与本片 LUT 色调生成原生 `9:16` 竖屏、稳定运镜（`steady tripod / smooth slow gimbal`）、纯视觉零文字（提示词明确禁生成画面内文字与水印）的 **常规长片 `2–4` 段 / `≤ 60s` 短素材弹性 `1–3` 段**（每段 3–6 秒）B-roll 视频（`flow-ingest` 迁入 `materials/flow/` 并自动生成 4 帧检视拼图）；
  - **降级通道（超时/配额受限/需真实纪录实拍时）**：无缝降级回 `openfilm media get my-media` 或本地已接入的免费 **Pixabay**（`fetch_asset.py stock --kind video --download 3 --out materials` 或 `openfilm media get video-search --prompt "..." --orientation portrait` + `inspect-candidates`）；
  - **统一六维核验与五项技术硬检（Flow 与图库一视同仁）**：① 首/中/尾帧亮度 `YAVG ≥ 18`；② 无内部硬切 `scdet < 16`；③ 稳像达标（`hf_jerk ≤ 2.40px` 且往复率 `≤ 2.50/s`，轻微微晃跑 `qc_video.py stabilize-broll`，仍超标直接淘汰重生成/换片）；④ 主体动作精准印证当句台词、地域文化与全片影调一致且零 AI 肢体/文字畸变、零内嵌硬字幕/台标；⑤ 单片内及入口 E 跨 5 片 `64-bit dHash` 唯一且静图禁 `>2.2:1` 畸变盲裁，最后经 `fetch_asset.py register --shot <镜号> --fit-reason "<具体核验说明>"`（Flow 件附 `--type ai_video --source "Google Flow" --flow-workspace "<workspace_id>" --ai-generated`）实名签收。
- **E. 抽象概念 / 定制视觉插图 / 专属氛围背景（首选 Google Flow）**：在当前视频专属 Google Flow 工作空间内生成原生 `9:16` 竖屏定制图片（`ai_image`）或短氛围视频（`ai_video`，连同 D 类单支成片建议总计 `2–4` 段）——**静态生图入片必须做全画幅或杂志级出血构图并采用 `PF7` 2.5D 景深视差或叠加与口播绑定的无框动态排印/光效前景**，禁止塞进小方盒或仅做 5% 慢推；若 Flow 不可用则降级 Agent 生图 / OpenFilm 已接生图服务，全部不可用时退回 B 类去框化代码动效。
- **单支视频内视觉素材单次使用铁律**：同一支成片内，每一份视觉素材（B-roll `.jpg`/`.mp4`、贴纸、用户配套原图，品牌固定 Logo 与源口播视频除外）**严格仅允许使用 1 次（`count = 1`）**，严禁跨镜复用、同镜双层复用或入口 E 跨片改名复用。

素材放哪里：

- 搜索下载的原始文件、新闻网页截图原图、生成工具给出的原始文件、裁剪转码前的文件、没被采用的备选，放运行目录的 `materials/`。工具或浏览器把文件存到了工作区之外时，立刻移进来，外面不留。
- **本次成片实际用到的那一份放进 OpenFilm 项目素材区 `film/assets/`**（供 `film.html` 直接引用）。OpenFilm 的 `--take` 会自己把自带库的东西放进这里；其他素材可用 `fetch_asset.py register` 一键落盘并登记。按 OpenFilm skill 的要求，`film/assets/` 里只留成片用得上的。
- **可跨视频复用的通用素材**（如通用空镜、配乐、音效、纹理、贴纸/图标），同步复制一份放进 OpenFilm 公共素材区 **`.local/openfilm-user/saved/`**（环境变量 `$OPENFILM_SAVED`，`fetch_asset.py` 加 `--save-reusable`），方便后续视频直接通过 `openfilm media get my-media` 检索复用。

约束：

- 不生成真实人物的肖像、真实品牌的标志、伪造的新闻画面或截图。
- 新闻/科技发布类素材只取**官方新闻室、官方博客、官方频道发布/Demo（≤6 秒）或权威媒体原文的无水印真实配图与截图**，并在 **`x = 540px` 水平中轴线上**（`left: 0; width: 100%; justify-content: center; text-align: center`，如顶部居中刊头微标带 `y = 168–196px` 或图卡下方水平居中来源行）或发布说明中清晰标注来源（如“来源：Microsoft USB Blog”）；**严禁将品牌角标 `fx-brand-badge.html`、账号 IP 水印、来源标注（`来源：xxx`）或冷开标题浮层（`s00-cold-hook.html`、`ov-*.html`）锚定在左上角或任何屏幕角落（如 `left: 60–72px`）**。中文二次报道配图常带媒体水印且分辨率偏低，遇到海外科技大厂发布时须溯源到官方原博抓无水印高清图。
- 不把别人的二次创作短视频成片、搬运片段或带平台/图库水印的画面当素材。CreatorHub 采集和下载到的参考视频只进 `ref/`；通用图库素材只取无水印、允许免费使用的公开源。
- 会另外收费的生成或付费素材（OpenFilm 标了 at a cost 的、外部付费服务）先告诉用户费用并等同意。agent 自带的搜索和生成能力不在此列。
- 某一镜的搜索或生成失败、不可用时，改用代码画面，流程继续。
- 每个素材的来源（原文/搜索链接与许可说明，或生成提示词）及**绑定镜号 `shot_id`、六维核验通过标记 `fit_verified: true` 与具体核验依据 `fit_reason`（`≥12` 字）**必须通过 `fetch_asset.py register` 记进 `film/assets/credits.json`，`materials/` 里的候选原件和同步进 `.local/openfilm-user/saved/` 的复用件也记上对应关系（使用相对路径，不写死绝对路径）。

## 步骤 5：剪辑和渲染

**先读 `node_modules/openfilm/SYSTEM_PROMPT.md`（或无参运行 `openfilm`，它会列出内置 skill）、整篇读 `openfilm skill film`（即 `node_modules/openfilm/plugins/film/skills/film/SKILL.md`；OpenFilm 0.5.4 起统一用 `openfilm film look` / `openfilm film render` / `openfilm media get`，内置 skill 含 `film`、`media`、`cut`、`canvas` 等，旧的 `edit`、`color` 已移除，调色统一按 `plugins/film/SPEC.md` 的 `--of-lut`；`openfilm skills` 只列用户自装 skill，列不出内置的属正常），并完整对照 [references/editing-styles.md](references/editing-styles.md)（十大风格与 34 项剪辑刀法）与 [references/editing-vfx.md](references/editing-vfx.md)（Boxless 四定律、10 轨标准栈、42 项特效原语、零胶囊字幕与两段式混音）** 建项目、写 `film.html` 和页面、用 `openfilm film look` 看画面。

本工作区的约定：

- 每条命令都在目标 `film/` 里执行（单片为 `runs/<目录>/film/`，入口 E 为 `master/film/` 或 `variants/vN-<风格>/film/`），先在根目录或按对应层级 source `env.sh`，直接调用 `openfilm`（即 `"$SVP_ROOT/node_modules/.bin/openfilm"`，避免硬写 `../../../` 在入口 E 深层目录失效）。
- 项目就建在运行目录的 `film/`（入口 E 建在各自 `master/film/` 或 `variants/vN-<风格>/film/`），不用 OpenFilm 默认的项目位置。
- 画面统一固定为竖版 `1080×1920`（不制作横版视频）；**竖屏三平台 `540px` 双侧等距对称避让铁律、零角落徽标、内部中轴对称与可视区垂直居中平衡（硬红线）**：画布水平中轴固定为 **`x = 540px`（`50.0%`）**；顶部留 `≥ 160–180px`（避开状态栏/灵动岛/顶部导航）、底部留 `≥ 360–380px`（图文内容底界 `y ≤ 1540px`、字幕硬底界 `y ≤ 1560px`，严禁任何底卡、落款或字幕掉入 `y > 1560px` 遮挡死区）。**全片一切顶层容器、图卡、分屏框、`film.html` 有框 B-roll `<video>`/`<img>`/`<iframe>`、`speaker-pip`、顶部刊头徽标（`fx-brand-badge.html`）、冷开大字浮层（`s00-cold-hook.html`、`ov-*.html`）、动态贴纸与字幕 `.wrap` 必须严格满足 `left_margin == right_margin`**（顶层容器与媒体框 `|cx - 540px| ≤ 6px` 且 `|left - right| ≤ 6px`；字幕 `.wrap` `|cx - 540px| ≤ 4px` 且 `|left - right| ≤ 4px`、`padding-left == padding-right`；`speaker-pip` 可见窗 `|vis_cx - 540px| ≤ 8px`）：
  - **上半屏区（`y = 160..850px`，高于平台右侧互动按钮栏）**：双侧对称边距 **`left = right ≥ 84px`**（推荐 `84–96px`，净宽 `888–912px`，`cx = 540px`）；
  - **下半屏区（`y = 850..1540px`，与右侧点赞/评论互动图标栏 `x = 945..1080px` 同高段）**：**左右两侧边距必须等量同步内缩** **`left = right ≥ 135px`**（推荐 `135–150px`，净宽 `780–810px`，横跨 `x = 135..945px` 或 `150..930px`，`cx = 540px`），**严禁保持 `left = 64–84px` 而单侧缩减右边至 `right = 150–188px`（如 `left: 68px; width: 844px` 或 `left: 84px; width: 828px`）造成「左紧右空」**！
  - **零角落角标/水印与容器内部中轴对称**：严禁将 `fx-brand-badge.html`、账号 IP 水印、来源标注（`来源：xxx`）或冷开钩子锚定在任何画面角落（`left: 60–72px`），常驻 IP/Logo 微标与来源说明必须落在 **`x = 540px` 水平中轴线**（`left: 0; width: 100%; display: flex; justify-content: center; text-align: center`，如顶部刊头 `y = 168–196px` 或底部居中来源行）；居中外框内部的顶层眉标/主标题/副标（`.eyebrow`/`.kicker`/`.main-title`/`.hero`/`.sub-strip`）必须 `text-align: center; align-items: center`，分割线 `.rule` 必须 `margin: ... auto; transform-origin: center`，单列宽横幅（`width ≥ 680px`）严禁使用单侧 `border-left: 3–9px solid` 色条（仅双列/多列对称网格单元格内允许局部左对齐），且 `<canvas>` / SVG / `#cam` 缩放原点必须严格锚定 **`540`（`W * 0.5`，`transform-origin: 540px ...`）**（严禁硬编码 `450..529`）；独立图解/数据/金句页在有效可视区 `y = 180..1300px`［无字幕页 `180..1540px`］内采用 Flex/Grid 水平+垂直双居中；主视觉和标题控制在 2 行以内，单行字幕严控 `≤13` 汉字，不遮挡、不折出第 3 行。
- **人脸构图（克制缩放 `≤1.06` + `492..588px` 稳态与成片 `.mp4` `50%` 眉心中轴）、居中 PiP 分屏与防 PPT 感约定**：
  - 全屏 16:9 裁 9:16 口播严禁强叠 `scale(1.08–1.10)` 二次硬放大！常规基准固定 `scale: 1.00`、一切运镜/阶梯跳切硬上限 **`≤ 1.06`**（`span_v > 0.36` 大头片锁死 `scale: 1.00`），按 `probe-speaker-focus`（`≥ 1.5 fps` 密集采样）逐镜头摆动包络中点对准 `x = 540px`（全屏/`L1-Comfort` 稳态人脸中心稳在 **`x = 492..588px`［目标 `540px`］**，成片 `.mp4` 实测 3D FaceMesh 眉心 **`brow_cx_pct` 落在 `50.0% ± 4.8%`**、`face_width_pct ≤ 44%`［硬门禁 `≤ 46%`］，且左右头缘距边均 **`≥ 120px`**）；**若 `16:9` 源片机位过近（`span_v > 0.38` 或折算脸宽 `> 440px` 或摆动贴边 `< 120px`），自动切换 `L1-Comfort` 居中 `3:4–4:5` 舒适中景视窗 + 上下同源高斯虚化柔和过渡**，优先保住完整头肩与手势不出框；
  - **`speaker-pip` 画中画 `540 ± 8px` 水平正中对齐、五官完整保留与原子同帧同步硬规（严禁放左上角偏左、严禁扁框切嘴、严禁提前淡出留空心圈）**：画中画 `<video>` 可见窗口必须**严格水平居中落在 `540 ± 8px`（`|vis_cx - 540px| ≤ 8px`，成片框内人脸眉心落在 `540 ± 24px`）**（废除 `left: 64px/68px` 左上角偏置！与下方居中配套图文整体在 `y = 180..1300px` 内垂直居中平衡），在计入 `object-fit: cover` 与稳态 `clip-path` 后，源片纵向保留区间必须满足 **上界 `v1 ≤ 0.22` 且下界 `v2 ≥ 0.72`（严禁切在嘴唇或下巴以上！）**；**圆环/圆角边框必须 100% 直接写在 `film.html` 的 `<video>` 自身样式上（严禁在底层 `scenes/*.html` 内画 `.badge-ring / .pip-frame` 静态空壳框，且顶栏标题移出 `#cam` 水平居中），严禁给 `speaker-pip` 挂载独立 `fade`，起止必须精确锁死宿主页面 `[host_start, host_end - 0.001)` 同帧进退（连续白板页用一条连续 `<video>` 贯通，跨场叠化统一在顶层 `fx-transitions` 整幅同步控制）**；
  - **音画字逐句 `local_t` 卡点同步与零复读硬规（严禁 `t=0` 满屏摊牌、空黑框等字、复读横幅与生造词）**：编写 `scenes/*.html` 前必须先锁定 `scenes/subtitles.html` 精确时间戳，按 `local_t = cue_start - clip_at` 驱动每个无框大字、锚点短词与数据图解随口播字头（`-0.05s..+0.15s`）干脆入场；**严禁在 `t=0` 把全镜多块文字一次性静态亮出提前剧透，严禁画一个空黑框冷等 `>1.0s` 才出字，严禁在顶部或胸前挂横幅复读底部字幕（同期词面重合度须 `< 50%`），严禁编造口播未提的脑补长词组（单锚点 `≤ 5` 字、整屏 `≤ 28` 字），且固定高 `space-between` 容器严禁跨镜漏写子块导致版面塌陷**；
  - 严禁对未出场元素使用 `opacity: 0.18–0.40` 灰暗幽灵预显（未讲到前保持 `opacity: 0`，命中瞬间干脆入场）；正文最小字号 `≥28px`，禁止 `overflow: hidden` 容器内容溢底裁切；
  - **精剪蒙太奇、去框化 Boxless 特效、光学调色抠像与零胶囊字幕硬规（细则见 [references/editing-styles.md](references/editing-styles.md) 与 [references/editing-vfx.md](references/editing-vfx.md)）**：
    1. **EDL 精剪与黄金 3 秒冷开（含 `≤ 60s` 短素材保长换头分流）**：中长片（`> 60s`）即使输入来自 `已粗剪/`，也必须按 `D1–D5` 裁除开头暖场搭话、推眼镜冷场与口头禅，按 `H1–H6` 做出前 3 秒冷开；**当入口 E 母素材 `≤ 60s`（如 `28s` 短片）时自动走「短素材保长换头模式」，仅轻修首尾纯静音冷场、完整保留原片全部有效口播不裁短，5 槽全程保持各自 `G0–G4` 正交风格并通过混合换头拉开前 3–4 秒差异**；严禁在句子中途把连续口播 `<video>` 假切碎凑 ASL；凡 `time_slices` 或 `H1` 倒置冷开产生的非连续跳切点，必须用 `JL3` 全屏 B-roll 覆盖或 `TR1–TR6` 视觉转场遮切，严禁同机位硬蹦脸；
    2. **具象业务动效、纯 `frame(t)` 确定性与防半屏死黑铁律**：`master` 与 `v1–v3` 允许围绕当句真实案例构建具象业务容器（对话气泡、商品卡、白板树、对比表，由 `qc_video.py` 双通道扫描 DOM 与 `<script>` 校验业务实体词锚定；`04-v4` 电影独白槽严禁一切 UI 图表）；严禁无真实数值（`%`/倍数/金额/年份）伪造进度条；`scenes/*.html` 严禁出现 CSS `transition` 或 `setTimeout/setInterval`；`L3` 上分屏视频须避让顶部 `y < 180px` 状态栏，下半屏 `y = 720..1300px` 严禁留超半屏死黑空洞；
    3. **3D 调色 LUT 与光学同源虚化抠像**：将选定 `.agents/skills/short-video-pipeline/assets/luts/*.cube` 拷入 `film/looks/`，所有出镜人物 `<video>` 必挂 `--of-lut: url(looks/*.cube)` 与克制 `--of-beauty-*`（戴眼镜必开 `--of-beauty-protect-glasses: 1`）；凡开启 `--of-cutout: 1`（单段控 `≤4.2s`），底层 `main-stage` 必须垫同源 `<video>` 高斯虚化底（`--fx-blur: 24px` + 压暗，严禁直接垫纯 CSS 黑/深色渐变导致发丝溢绿），人物容器 `width ≥ 1080px`（严禁窄框悬空斩断双肩）并配 `--of-cutout-despill: 0.65`；`PF4` 人后巨字仅限 `span_v ≤ 0.42` 远中景且头顶下沉 `y ≥ 640px` 后的 2–4 字单行短词；商业纪实/白板/电影风严禁挂廉价 Emoji 动态贴纸；
    4. **`SUB1–SUB6` 全系水平居中 · 零胶囊框 · 零左竖条 · 零句末裸标点字幕矩阵**：全风格（含 `SUB1`）强制 `.wrap` 满足 `|left - right| ≤ 4px`、`|cx - 540px| ≤ 4px` 且 `padding-left == padding-right`（推荐 `left: 0; width: 100%; padding: 0 96px; text-align: center`），严禁在 `subtitles.html` 使用 `.pill` 半透明圆角底盒或 `.bar` / `border-left` 左侧强调竖条！字号 `≥ 40px`（高冲快剪 `52–58px`），单屏净汉字 `≤ 13` 字（严禁单屏含句中逗号拼两短句，**严禁词条末尾保留裸标点 `？ ? ！ ! 。 ， , ： : ； ;` 把文字往左挤**，须剥除或包入零宽 `.hang-punct`），标点绝不包进高亮 `<em>/<b>`，全片带高亮词字幕占比控在 `15%–38%`；
    5. **B-roll 运镜解耦、横竖视窗构图与跨轨 `1ms` 精准防叠影**：凡动态 B-roll `<video>` 自身已含运镜或微晃，**严禁再叠加 CSS `scale(...)` 缩放推镜**（防双重运镜放大背景晃动）；非锁死三脚架的 `16:9` 横屏视频优先放入 `L3` 上半屏实景窗或 `L6` 受控宽银幕窗（`S04` 全片窄遮幅封顶 `≤30%`，必配 `L1/PF3 + L4 三联画 + L5 纯 Canvas 光影场`）；跨 `<section>` 切换同主体口播时按 OpenFilm 半开区间将上轨切出点设为 `next_at - 0.001`（减 `1ms` 消除浮点尾差且零掉帧，严禁提前 `≥0.1s` 收口），连续同机位禁拆段复用同套缩放动画，大景别/亮度跳变必配 `TR1–TR10` 声画成对转场。
- 横屏官图或带文字的演示图放进竖屏卡片时，优先 `object-fit: contain` 配和谐底色，避免 `cover` 裁断左右文字；每个含图片的页面在 `window.film.ready` 里等待 `document.fonts.ready` 和全部 `<img>` 解码完成。
- 同轨首尾相接的 `<iframe>` 不要给切入镜加 `opacity: 0 → 1` 的 `fadeIn`（切点首帧会露黑底并触发 `openfilm film look --full` 黑帧告警）；让页面内部由 `frame(t)` 驱动元素入场即可，若确实需要叠化转场须分放上下两轨并重叠。
- **OpenFilm 0.5.0 起 `film.html` 新属性与页面确定性补充（以 `openfilm skill film` 与 `plugins/film/SPEC.md` 为准）**：
  - 倒放镜头直接给 `<video>` 加裸属性 `reverse`（`#t=in,out` 仍按升序写、`speed` 保持正值），**不再用 ffmpeg 另存倒放文件**；一个文件里有多条音轨（如麦克风与系统声分轨的录屏）时用 `<audio src="x.mp4#t=12,15&track=2">` 按编号取轨；只有声音没有画面的 `.mp4`（如歌曲）写成 `<audio>`，不要写成 `<video>`。
  - `disabled` 表示用户在 Studio 里关掉了这个片段（不显示、不出声、位置保留），不要擅自删改；`overrides` 现在同时装用户改动和 Motion 关键帧，没打算改的条目原样保留。用户可在 Studio「Version history」里 Save version / Restore this version，大改 `film.html` 前可提醒用户先存一个版本。
  - 页面里的 WebGL 在 `frame` resolve 前必须等 GPU 画完（`gl.readPixels` 读 1 个像素，或 `fenceSync` 轮询；WebGPU 用 `await device.queue.onSubmittedWorkDone()`），`gl.finish()` 在 Chromium 里不等；单帧耗时长的页面分段 `await` 并调用 `window.filmHost?.progress?.()`，否则约 60 秒无进度会被宿主判失败。
  - 2D `<canvas>` 需逐像素可复现或要用 `getImageData` 回读时，用 `getContext('2d', { willReadFrequently: true })` 显式声明（不需要时写 `false`，不写的话 Chromium 第二次回读会把画布切到 CPU，画面会变）；**跟随镜头推拉的文字固定一个 `font-size`，用 `transform` / `ctx.scale` 缩放**，不要逐帧改字号，确需改字号时按 `1/32px` 以上步进，否则 `KT` 巨字推拉会逐帧抖动半像素。
  - `frame(t, how)` 的第二个参数 `{ sample, samples, preview }`：`preview` 为真时（Studio、`look`）可以画粗一点，正式渲染画全；运动模糊用 `render --blur`（默认 8 采样，渲染耗时按倍数增加，仅高速甩镜/转场短片按需，经 `svp_concurrency.py render ... -- --blur` 透传）。
- **无延迟标准字幕写法**：`subtitles.html` 禁止在正序 `for` 循环中用 `t <= c[1] + 0.12/0.14` 直接 `break`（相邻紧密台词会被前句拖尾卡住 3–4 帧并吞掉入场动画）；统一按 `Math.min(c[1] + 0.12, nextStart - 0.001)` 截断尾延或逆序匹配，并确保跨镜切点字幕不串台。
- **两段式广播级混音管线（严禁干声裸进限幅器、蚊子哼 BGM 与幽灵/错配音效）**：
  1. **人声轨挂 `prepare-voice` 压缩润色母带**：`<section id="voice-track">` 统一引用等长零偏移 `voice-treated.m4a`（`volume="1.0"`），画面轨 `<video>` 统一设 `volume="0"` 防双轨相位梳状滤波；
  2. **音效先归一化、按事件簇分层铺设**：入 `film.html` 前先跑 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" probe-audio assets` 核验响度；已过 `normalize-sfx`（`-3.0 dBTP`）的音效按三档配比落轨（重音 `Sub Hit / Riser` `volume="0.32..0.45"`、转场 `Whoosh / Shutter` `0.22..0.32`、微拟音 `Paper / Tick` `0.14..0.22`，严禁混后低于 `-35 LUFS` 沦为幽灵音效），按 `0.35s` 事件簇计密度（支持 `Whoosh + Hit` 双层复合，商业严肃词严禁配微信气泡音 `pop/bubble`）；
  3. **渲染前必跑 `build-bgm-bed` 生成自动闪避 + 抽空留白铺底床**：写完 `film.html` 人声轨后，执行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" build-bgm-bed --film-dir . --bgm assets/<raw-bgm> --out assets/bgm-bed.m4a --drops "<t1:t2>"`（自动对高动态 BGM 预稳压、执行前 2.5s Cold Open 推进、口播期间侧链闪避压低 `5–6 dB`、气口自然回弹与金句前 `Silence Drop` 抽空留白），`<section id="bgm">` 直接挂单一 `assets/bgm-bed.m4a`（`volume="1.0"`，严禁另建 `bgm-tail` 裸片段或铺 `-37 LUFS` 蚊子哼配乐），确保成片 `-14 LUFS`、`True Peak ≤ -1.0 dBTP`、**零砖墙削波过载（`0..-2dB` 贴顶采样 `≤ 85/s`；`≥30s` 长片推荐 `LRA 4.0–8.5 LU`）**。
  4. **交付响度由本工作区显式指定（OpenFilm 0.5.0+ 行为变化）**：OpenFilm 0.5.0 起 Studio 预览与导出按混音原样输出、不再默认拉到 `-14 LUFS`，`openfilm film render` 也只在显式传 `--loudness` 时才做响度归一。本工作区的交付响度属于「用户指定的交付响度」，一律经 `svp_concurrency.py render` 渲染（它固定显式传 `--loudness`，默认 `-15` 预留真峰值余量），不要裸跑不带 `--loudness` 的 `openfilm film render` 当成片；渲染前可在 `film/` 里跑 `svp_concurrency.py look --film-dir . -- --loudness=-14` 查看当前混音离目标还差多少，先用各片段 `volume` 把混音本身调对，再交给渲染归一。
- **首尾气口与完整收尾硬约定（杜绝残句开篇、半句截断与无结尾感）**：独立成片与切片首句前 `0.8s` 内严禁残留无前文废语（「像我刚刚讲的」「反而是」「那这个」等）；末句必须落在**完整语义句号/明确结论点**上（严禁截断在转折词/引子/破折号半句上或切入下句起音，末句人声加 `30–50ms` 微淡出）；末段须具备清晰视觉收尾落版（最后核心信息停留可读 `≥1.5s`），并在末句落音后留约 `0.6–1.2s` 视觉余韵配合 BGM 自然淡出（片尾最后 `0.35s` 不得存在 `> -25 LUFS` 的未落音截断人声）。
- 无头或批处理跑命令时统一加环境变量 `OPENFILM_NO_BROWSER=1`，且不要调用 `openfilm open`，避免拉起多余窗口或干扰机器上其他会话正在使用的全局 OpenFilm。
- 渲染与满血硬件加速：
  - 若源口播视频高于 `1440p`（如 4K `3840×2160`）或关键帧间隔 `> 0.5s`，送入 `film/assets/`（或入口 E 的 `master-assets/clips/`）前先用显卡硬解硬编一次性转出 **快解工作母版**：`ffmpeg -hwaccel cuda -i <源片> -vf "scale=-2:1440" -c:v h264_nvenc -preset p5 -cq 18 -g 8 -c:a copy <目标母片.mp4>`（无 NVIDIA 独显时降级 `-c:v libx264 -preset superfast -crf 16 -g 8`）。`2560×1440` 对竖屏 `1080×1920`（含跳切推镜）无损，且 `-g 8`（`0.26s` 关键帧）可直接命中 OpenFilm `≤0.5s` 快解免检线，省去浏览器硬啃 4K 与各片重复生成 `.openfilm/cache/seek/` 缓存的开销（OpenFilm 0.5.0 起工具目录由 `.film/` 改名为 `.openfilm/`，属工具私有，不要手改或提交）。
  - `--of-cutout: 1`（AI 实时人物抠像）仅在需要「人后立大字 / 电影浅景深虚化」的高潮短镜头（单段控 `≤4.2s`）按需开启，普通全屏口播与顶部常规 PiP 小窗严禁全程常驻挂 `--of-cutout: 1`。
  - **Windows 全域浏览器/GPU 令牌桶与渲染前 3 秒预检（强制走 `svp_concurrency.py`）**：因 OpenFilm 原生 `browser-memory.mjs` 在 Windows 下无内存看门狗，所有渲染、抽帧预览与 Playwright 封面截图统一走工作区并发控制器，把全机 Chromium 进程硬封顶在 **`≤ 8` 个**（重渲染池 `2` 槽 × `--workers 3` + 轻量预览池 `2` 槽，内置进程创建时间核验清僵尸锁与 `< 3.5 GB` 可用内存熔断）：
    - **渲染前 3 秒预检 + 双路 GPU 信号量渲染**：`"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/svp_concurrency.py" render --film-dir . --out ../output/<成片名>.mp4`（自动先执行 `qc_video.py preflight-film` 静态与并行 B-roll 预检，未过预检立即拦截零显卡白跑；单路独占且空闲内存 `≥7.5GB` 时自动升 `--workers 4`，双路并发时自动锁 `--workers 3`）；
    - **受控关键帧预览与封面截图**：抽帧用 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/svp_concurrency.py" look --film-dir . -- <at秒数>`；Playwright 封面截图脚本用 `svp_concurrency.py exec --pool preview -- node <截图脚本>`。每次渲染都带 `--out`，不用默认导出位置。

出片前自检，全部通过才能进入发布：

- 每镜至少用 `svp_concurrency.py look` 看一帧：文字不出框、不折超 2 行、不遮挡、没有错字、无媒体水印、无音频告警。
- **自动化声画、双通道语义锚定、双侧等距安全区、`1fps` 横纵向像素扫描、成片 `.mp4` 3D FaceMesh 眉心中轴、光学抠像、B-roll 五检与 API 素材六维签收门禁（必跑）**：执行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" audit-render --video ../output/<成片>.mp4 --film-dir . --out-dir ../output/check`，确认 `qc-report.json` 零 `hard_failures`（校验 1080×1920、真峰值 `≤ -1.0 dBTP`、`prepare-voice` 前置润色与合规哔声已挂载且零砖墙削波过载、BGM 非蚊子哼且含闪避/留白床、无幽灵静音或风格违禁音效、开头 3s 零暖场口头禅、无句中假跳切或未遮切同机位蹦脸、**全屏/`L1-Comfort` 主讲人稳态人脸中心落在 `x = 492..588px`［目标 `540px`，成片 `.mp4` 实测 3D FaceMesh `brow_cx_pct` 落在 `50.0% ± 4.8%`、`face_width_pct ≤ 44%`（硬门禁 `≤ 46%`）、左右头缘距边均 `≥ 120px`、`scale ≤ 1.06`］**、**`speaker-pip` 可见窗居中落在 `540 ± 8px`（框内人脸眉心 `540 ± 24px`）且纵向 `v1 ≤ 22%` & `v2 ≥ 72%` 未切嘴与首尾 `50ms` 像素存活**、**顶层容器/`#overlays`/`fx-brand-badge.html`/`film.html` 有框媒体满足双侧等距对称安全区（`|cx - 540px| ≤ 6px`、`|left - right| ≤ 6px`，上半屏 `y < 850px` `left = right ≥ 84px`［`888–912px`］、下半屏 `y ≥ 850px` 双侧同步内缩 `left = right ≥ 135px`［`780–810px`］，零角落徽标/水印，内部标题与 `<canvas>`/`#cam` 原点严格锚定 `540px`）**、**全系字幕居中（`.wrap` `|left - right| ≤ 4px`、`|cx - 540px| ≤ 4px`、零 `.pill` 胶囊框、零 `.bar` 左竖条、零句末裸标点、字号 `≥ 40px` 单屏无句中逗号）**、**`1fps` 抽帧扫描无下半屏 `>90%` 死黑空洞与顶栏 `y < 136px` 分屏越界，且图文帧横向 X 轴像素满足 `|RightMargin - LeftMargin| ≤ 42px` & `|x_centroid - 540px| ≤ 36px`**、**双通道 `DOM+Canvas` 命中当句具体业务实体词且零 CSS `transition`/`setTimeout` 非确定性写法**、**全部补充视觉素材已在 `credits.json` 完成 `shot_id` + `fit_verified=true` + 具体 `fit_reason` 制作要求核验签收**、B-roll 4 线程并行硬检通过、出镜 `<video>` 已挂 `--of-lut`、`--of-cutout: 1` 已垫同源虚化视频底且 `width≥1080px`、末尾 `0.35s` 无截断人声、无底卡掉入 `y≥1540px`）；**并亲自打开 `output/check/safezone-grid.png`、`output/check/safezone-tail.png`（对照青色 `x = 540px` 中轴准星与下半屏双侧 `x = 0..135` / `945..1080` 对称安全线核验零偏左）、`output/check/safezone-speaker-faces.png`（核验成片口播/PiP 3D FaceMesh `50%` 眉心中轴）、`output/check/safezone-cuts.png`、`safezone-broll.png`（如有）、`safezone-pip.png`（如有）与 `safezone-cutouts.png`（如有）目检**。单槽若未过检仅局部修补该槽（上限 `2` 次）。
- 渲染完成后对成片执行 `openfilm film look --full` / `ffprobe`：1080×1920（`MP4 H.264`，推荐视频码率甜点 `8–10 Mbps` 免平台强二次压缩锯齿；音频 `AAC`、`48000 Hz`、`≥ 128 kbps`［推荐 `192 kbps`］）、第 `0.00..0.15s` 首帧直接呈现有效画面（零死黑/死白/慢淡入）、时长与分镜一致、有音轨、无黑帧/闪屏。
- 入口 C：对照 `ref/out/VIDEO.md`，结构和节奏对得上，且成片里没有原片的任何画面和声音。

自检的记录存进 `output/check/`：`openfilm film look` 存下的帧图（在 `film/.openfilm/cache/look/` 下，命令输出会给出路径）复制一份进来，`qc_video.py` 产出的 `safezone-grid.png`、`safezone-tail.png`、`safezone-speaker-faces.png`（如有）、`safezone-cover-faces.png`（如有）、`safezone-cuts.png`、`safezone-broll.png`（如有）、`safezone-pip.png`（如有）、`safezone-cutouts.png`（如有）、`qc-report.json` 与 `ffprobe` 输出 `ffprobe.json` 一并保留，每项检查的结论写进 `check.json`。

不合格就修到合格。修不好就停下报告，不发布。

## 步骤 6：文案、封面与分发

本步骤按 **6.1 文案 → 6.2 封面（按需）→ 6.3 强制审核门禁 → 6.4 交付用户手动发布** 依次执行。

### 6.1 撰写三平台差异化文案与人工发片即抄即勾辅助项（默认全部视频必做）

- **先读 [references/copywriting.md](references/copywriting.md)**，严格按本片 `content_archetype` 执行**诚实钩子契约**（`diagnostic_resonance` 诊断共鸣片严禁在标题、描述、封面伪造「如何破局/自查清单/避坑指南/解决方案」虚假承诺！），杜绝生造双关歧义缩略词（如「外遇行业内卷」）、错别字谐音拆字绕审（如 `薇/+V/效粿`）与论文目录腔短标题，按三平台独立机制撰写差异化四项文案（**视频描述 `desc` 中严禁提及任何具体秒数、时间点或片长数字**）：
  - **抖音（`douyin`）**：`title ≤ 30` 字（前 `10–15` 字直出老板真实会搜的大白话痛点词）；`desc` 严格采用 **`30–65` 字「2 行留白钩子法」**（第 1 行大白话补 1 句痛点背景 + 自然埋 1 个长尾搜索词，**绝不剧透答案**；第 2 行抛 1 个具体二选一提问触发「握手模型」促评，**不在抖音 `desc` 硬塞企业口号防糊满下半屏**）；`#话题` 严控 **`3–5` 个（硬封顶 `5` 个）**，**固定占 `1` 席 `#CAIO`（唯一固定标签），其余分配给 `1–2` 个强相关实时热点词 + `2–3` 个贴合内容的高搜垂类词**（不用无搜索量的自造口号词占槽位）。
  - **小红书（`xhs`）**：`title ≤ 20` 字（建议 `≤ 18` 字，**前 `13–16` 字**完整无拆分植入核心搜索词）；`desc` 采用 **`350–750` 字「五段式搜索友好 CQS 结构」**（每段 `≤ 3` 行、段间空行、`3–4` 个真实搜索问句小标题 + 主动坦诚 1 个适用边界/局限，**默认不塞企业口号**，连同 `#话题` 总长 `≤ 1000` 字）；`#话题` 控制 **`5–8` 个（硬封顶 `10` 个，超 10 个硬阻断防限流）**，首词锁死呼应封面的当期核心垂类词，**固定占 `1` 席 `#CAIO`（取消旧 `#辰奕` 等其它固定标签）**，其余分配给强相关实时热点词与长尾搜索词。
  - **视频号（`shipinhao`）**：`title` 强制对应 **`6–16` 字短标题**（零空格、零禁用标点）；`desc` 采用 `140–320` 字圈层信任感描述（**默认不塞企业口号**，连话题 `≤ 1000` 字）；`#话题` 精炼为 **`2–3` 个**（**固定 `1 × #CAIO` + `1` 个核心行业词 + `1` 个强相关热点或精准场景词**）。*(仅当显式回滚 `--qc-profile v1_legacy` 时才沿用旧品牌主张原句。)*
- 按 `copywriting.md` 落盘至 `publish/publish.json`（含顶层 `content_archetype` 及各平台 `cover_title`、`short_title`、`tag_candidates`、`topics_display`、`title`、`desc`、`topics`，并同步生成人工发片即抄即勾辅助字段 **`native_declaration`［三平台发布页原生 AI/观点/营销自主声明勾选提示，严禁漏标或在正文手打“AI生成”］、`pinned_comment`［小红书首评置顶复制区 + 抖音破冰提问］、`chapters`［片长 `≥ 60s` 时生成 `3–6` 条 `00:00 看点` 供抖音 PC 章节栏专用，与 `desc` 严格隔离］**）。

### 6.2 制作与自检三平台封面（按需，统一通用商业画报规范）

- **触发条件**：入口 E 默认开启封面（显式免封面时跳过），单片在用户附加「带封面」或要求做封面时启用 [references/cover-design.md](references/cover-design.md) 通用商业画报规范（`C1–C5` 五套拓扑）；未要求做封面时跳过。
- **先整篇读 [references/cover-design.md](references/cover-design.md)** 执行四步工艺：
  1. **离线 478 点 3D FaceMesh 正对镜头自然神态筛帧（强制必跑 `qc_video.py select-cover-frames`）**：严禁盲抽固定秒数或句间吞咽气口废帧！先运行 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" select-cover-frames --video <干净口播源片> --mode single|matrix --out-dir <输出目录>` 自动筛出**正对镜头（高 `cheek_sym`）、双瞳水平端正（`|roll| ≤ 8.5°`）、眼神正视镜头、口唇处于自然舒展舒适带（零吞咽内卷抿嘴/嘟嘴/露下排牙）**的高分原帧，亲自查看 `420×480` 五官放大检视表 **`face-zoom-sheet.jpg`** 与 `cover-frame-pool.json` 挑帧（入口 E 统一从全母片正脸池跨时段分配 15 张互不重复的正脸好帧，绝不硬抠子片侧脸）；
  2. **全图上部留白区上下垂直居中 + 光学水平居中、`6–12` 字凝练度、全模态 OCR 三同频与账号精确 IP 名绑定**：承接 `6.1` 两行 `cover_title`（总净字数建议 **`6–12` 字**、文字总占比 `≤ 30%`、核心视觉元素 `≤ 2` 个，且满足**「封面主标题核心词 + 发布标题前 `10–16` 字核心词 + 前 `3` 秒口播/字幕核心词」全模态 OCR 三同频**），**统一将封面标题组（居中账号 IP 微标 + 两行主标题）置于「画布顶边 `y = 0` ～ 人物发顶/画框顶」全图上部留白区内上下垂直居中 + 光学水平居中**（抖音优先整张 `9:16` 全图垂直居中不再留 `250px` 顶黑边；默认去除句末全角问号/感叹号或包入零占位悬挂标点防左挤；人像双眉中心严格对齐 `50%` 中轴线；严禁标题压额头/眉眼或沉在画面底部！）；**顶部居中刊头微标必须印对应账号精确 IP 名**（入口 E 严格绑定：`00=跨境AI十亿增长局`、`01=时奕聊AI经营`、`02=辰奕AI经营实战`、`03=老郑AI经营实战`、`04=老郑AI经营论`，严禁串台或自造栏目名！）；强制主标题字号：抖音 `≥ 104px`、小红书（`1242` 宽）`≥ 114px`、视频号 `≥ 100px`，禁用小胶囊标签堆砌，亮底 `RGB>185` 禁贴裸抠像；
  3. **严格输出三平台竖版封面精确像素尺寸**：
     - `douyin.png`：**`1080 × 1920 px`**（`9:16`）
     - `xhs.png`：**`1242 × 1660 px`**（约 `3:4` 超清竖版）
     - `shipinhao.png`：**`1080 × 1440 px`**（`3:4` 竖版）
     写入完整 `covers/cover-spec.json`（含 `topology`、`account_ip_name`、`title_placement: "overhead_centered"`、`contact_sheet`、`selected_frames`）；
  4. **Agent 必须亲自打开全部 PNG 看图逐项核对，并通过 `qc_video.py audit-render` 内置封面硬门禁**，未全部通过不得进入下一步。

### 6.3 发布前强制审核门禁

> **强制门禁**：交付用户手动发布前（以及日后恢复 CreatorHub 自动发布时建任务前），**都必须先按 [references/publish-audit.md](references/publish-audit.md) 完成逐平台发布前审核**（先以 `"$SVP_PYTHON" "$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/qc_video.py" audit-render --video <成片> --film-dir <film/> --publish-json <publish.json> --out-dir <output/check>` 过完声画、Boxless 视觉、光学调色抠像、B-roll、零胶囊字幕、封面与诚实文案全量硬校验，再核验全部安全区检视拼图与分平台表单规则），并将结论写入 `publish/publish.json` 的 `audit` 字段。可无损自动修正的格式问题须修正并复审通过；存在未通过的硬阻断项时**严禁建任务或放行交付**。

### 6.4 交付用户手动发布（唯一路径）

- **本地过审后交付用户手动发布（CreatorHub 自动发布暂停接入）**
  - 用户已定：分发工具尚不稳定，自动制作流程完成后**不发布**，发布全部由用户手动完成。所有任务在通过 `6.3` 审核门禁后即停下收口：`run.json` 记 `status: "made"`，`publish/publish.json` 记 `publish_mode: "manual_with_covers"`（有定制封面时）或 `"manual_delivery"`（免封面时），将成片、目标平台封面图（如有）与可直接复制的四项文案完整交付用户手动发布。
  - 即使 CreatorHub 服务正在运行，也**不得**调用 `POST /api/publish/upload`、`POST /api/publish`、`/api/publish/{id}/run-now`、`/api/publish/{id}/enqueue`、`POST /api/matrix/publish-batch`，也不得推送平台草稿箱（`publish_action=draft`）或建 CreatorHub 本地草稿。
- **预留：自动发布接入（当前暂停，仅供用户日后明确恢复时使用）**
  - 恢复条件：用户明确表示「正式恢复/开启自动发布接入」。恢复时先同步改回本文件「两类强制分流/暂停例外」第 2 条与本节，再按 [references/creatorhub-api.md](references/creatorhub-api.md) 的预留流程执行（本机 REST API 优先、逐平台串行、`uncertain` 不重试、不越过安全红线）；具体字段和各平台能力以运行中的 `http://127.0.0.1:8000/openapi.json`、`creatorhub/guide/platforms.json` 为准。
  - 若排查发现新的平台表单校验规则，须同步沉淀到 [references/publish-audit.md](references/publish-audit.md) 的「实测踩坑补充」。

## 步骤 7：记录和汇报

1. 把运行目录的 `run.json` 更新到最终状态，删掉 `tmp/`。（注意：处于 `waiting_approval` 暂候用户确认阶段时，不删续跑所需中间态，也不提前执行第 2 步写 `topics-log.jsonl`，待整单到达终态 `made`/`published`/`partial`/`failed`/`stopped` 时再统一收口。）
2. 往 `runs/topics-log.jsonl` 追加一行：日期、入口、题目、来源、运行目录、各平台任务 id、状态、作品链接（入口 E 同行附 `publish_mode`、`delivery_dir`、`target_platforms` 与成片数）。整单终止停下、待手动发布或失败的运行也要记一行。
3. 检查归档与路径规范：运行目录的结构符合「归档规范」，文件名无空格/非法符号，JSON/MD 全部使用相对路径无绝对路径硬编码，这次产生的文件没有留在工作区之外，也没有散在工作区的其他位置（入口 E 另须核对 `delivery/INDEX.md` 及 5 个 `delivery/0N-*/` 子目录内成片、目标平台封面与 `copy.md` 全部齐全非空且与源产物同步一致）。
4. 汇报内容：
   - 做了什么题和原因、运行目录和成片路径（入口 E 给出母素材摘要、`delivery/` 总交付路径与 `delivery/INDEX.md` 索引）；
   - 目标平台定制封面路径（如有；入口 E 按目标平台列出 5 片防传混命名封面路径，默认三平台共 15 张，指定部分平台时为 `5 × M` 张；免封面时省略）；
   - 按目标平台整理好的可直接复制四项文案（封面标题、表单标题/视频号短标题、视频描述、三层标签候选与空格分隔「本条发布组合」；入口 E 同步指向各交付子目录的 `copy.md`）；
   - 明确提示「已按规范产出并过审，发布暂由你手动完成，请连同封面在各平台后台发布」；以及需要用户处理的其他事项。

## 子代理与多原片批量并发水位（硬规范）

由主 agent 判断要不要派，以及派几个。你没有派子代理的能力时，按步骤顺序自己做完。

**本机并发硬水位（均衡双路档，严禁无上限裂变撑爆内存/显存）**：
1. **全机同时活跃子代理总数硬上限 `≤ 6` 个**：单条入口 E 最多同时跑 `5` 个槽位制作子代理；当用户一次性输入包含多支原片的文件夹（如 `素材投递区/已粗剪/027/`、`028/` 整夹 7 条视频）时，采用**「顶层批次调度器 → 单期组长子代理（最多 2 期重叠备料）」**两级隔离架构，确保任意时刻全机活跃子代理总数绝不超过 `6` 个，且跨期共享 `.local/locks/` 下的双路渲染锁、双路预览锁与 `asset-claims.json` 防撞账本；
2. **单槽局部重试与批量故障隔离**：每个槽位抢 GPU 锁前必过 `preflight-film` 3 秒预检；渲染后若仍未过 `audit-render`，仅单槽局部修补重渲（上限 `2` 次），严禁拖累其它已过检槽位；整夹多原片跑批时，若某单期耗尽 2 次重试仍未过硬门禁，在 `runs/batch-<时间>-summary.json` 记为 `status: "needs_attention"`，立即释放锁槽并继续完成其余健康期次。

适合并行派出去的：

- 步骤 2 的拆解和看图复核，与步骤 3 的查事实同时进行。
- 有多条参考视频时，每条一个子代理做拆解（同时活跃数受 `≤ 6` 约束）。
- 步骤 1 取各平台热榜和查资讯。
- **`E0` 专职可视化子代理（Visual Explainer Subagent）**：当投递区带交互 `.html` 时负责确定性纯函数 `frame(t)` 重构与竖屏安全区重排；带时间戳 `.png` 组图时负责读图结构化拆解；无配套图时负责锚定口播真实业务案例精写母版 `1080×1920` 叙事动效 HTML 并经 `svp_concurrency.py look` 四帧自检入库（彻底取代剪辑子代理仓促手搓废 SVG）。
- **入口 E 零等待并发扇出**：
  - 当指令带「一路跑完」（跳过闸门 2）时，`E0` 母素材、人脸焦点 `face_cx_pct`、母版解说动效基准与 `master/script/master-plan.json` 一锁定，**立即零等待并发派发 `00-master` 与 `v1..v4`（最多 5 个槽位并行写工程与异构重绘动效，消除子片傻等母片 48 分钟的串行空窗）**，各槽写完各自调 `svp_concurrency.py render` 自动排队双路显卡渲染；
  - 当默认开启闸门 2 时，先完成 `00-master` 与 `master-plan.json` 交用户确认，通过后立即并发派 **4 个子代理**分别负责 `variants/v1-*/`..`variants/v4-*/` 四个物理隔离目录。

必须由主 agent 自己串行做的：

- **Google Flow / Flow Music 侧边栏浏览器串行独占（核心防串台红线）**：`https://flow.google.com/` 与 `https://www.flowmusic.app/` 的所有建项目、提交生成、下载迁入操作**必须由主 Agent 通过 `browser` 子代理按单队列严格串行执行（配合 `svp_concurrency.py` `flow_browser` 1 槽锁）**——先切换/新建当前视频专属工作空间 → 完成生成并下载 → 立即 `flow-ingest` 迁入该视频 `materials/flow/` 或 `materials/flow-music/`，再切下一个视频/槽位；**严禁让并行的 `E4` 剪辑子代理各自直接操作侧边栏浏览器**，彻底杜绝多槽抢标签页与下载目录混料。
- 单片流程（入口 A/B/C）写 `film.html`（子代理只写各自页面文件与素材）、单片渲染和出片自检。
- 入口 E 的粗剪汇报与母素材确立（闸门 1）、母片定调与 4 子片规划（闸门 2）、全部 5 条成片与全部定制封面的最终看图复核、跨 5 片矩阵审核（`E5`）与 `delivery/` 统一交付包组装（`E6`）。
- 步骤 6 的全部发布操作。
- 同一个账号上的 CreatorHub 操作，不要同时发起两个。

派出时的要求：

- 子代理看不到你的上下文。交代清楚：运行目录、要先读的仓库 skill 的路径、输入文件、要产出的文件路径（按「归档规范」指定到运行目录里的具体位置）、执行命令前先在根目录或按正确层级执行环境脚本 `env.sh`、以及明确权限边界：
  - **公共红线（所有入口子代理严禁）**：不发布、不擅自并行抢占侧边栏浏览器操作 Google Flow / Flow Music（统一由主 Agent 串行队列交付到各槽 `materials/flow/` 与 `materials/flow-music/`）、不调用未获同意的额外付费生成、不在运行目录之外存放文件、不删改用户的外部源文件；
  - **单片流程子代理额外禁止**：不改主项目的 `film.html`、不做整片渲染与最终文案；
  - **入口 E（`E4`）子代理隔离授权**：允许在自身专属目录 `variants/vN-<风格>/` 内写该子片的 `film/film.html`、渲染 `output/0N-vN-*.mp4` 并产出本子片封面/文案初稿，但**严禁修改 `raw/`、`master-assets/`、`master/` 及另外三条子片目录**。
- 子代理交回的东西，主 agent 要自己打开文件或看图核对后再用，不只看它的汇报。
- 不值得派的：单片流程中几分钟内能做完的事、单条视频的各平台文案（入口 E 4 子片因各有独立成片，其初稿随各自子代理在隔离目录产出，回收后由主 agent 在 `E5` 亲自核查与跨片去重）。

## 能力不足时的退路

| 你做不到 | 怎么办 |
|---|---|
| 联网搜索 | 只要本机有外网，仍可用 `scripts/fetch_trends.py --mode search` 和 `scripts/fetch_asset.py` 查新闻与抓素材；完全离线时只做不依赖具体数据的题或请用户提供资料 |
| 看图 | rea-video 按它 `references/review.md` 的「看不了图时的规则」做；OpenFilm 画面、入口 E 马赛克核验帧或定制封面无法目检时，在 `check.json` / `cover-spec.json` 记为 `pending_human_visual_review`（严禁伪造通过），将 `run.json` 置 `waiting_approval` 停下交用户人工目检（入口 E 可整理预览并列出全部待目检路径，但不自动发布也不标记 `cross_audit_passed: true`） |
| 生成图片或视频 | 按 [references/sourcing.md](references/sourcing.md) 走 `scripts/fetch_asset.py`（官方新闻配图/截图/短切片、免版权公开图库）和 OpenFilm 内置 Pexels/Pixabay；仍无素材再退回自带库和代码画面 |
| 派子代理 | 自己按顺序做 |

## 不要做的事

- 不外传、不打印 `creatorhub/data/`、`creatorhub/config.yaml`、`.local/openfilm/`、浏览器 Profile、Cookie 的内容。
- 不在工作区之外安装、生成或存放任何东西；不跳过环境脚本。
- 不通过 CreatorHub 发私信、评论、转发别人的作品、删作品、改代理或指纹，除非用户另外明确要求。
- 不为了凑一条视频放宽选题筛选、事实要求或出片自检。
