# `v2_human_first` 短视频流水线执行总纲（当前默认标准）

本文件是本工作区 **`v2_human_first`** 改版后的精简单一操作手册，全部数值阈值、账号映射与合规词库统一从 [config/accounts.json](../config/accounts.json)、[config/platforms.json](../config/platforms.json) 与 [config/compliance-lexicon.json](../config/compliance-lexicon.json) 读取（严禁在多份文档中重复手抄数字）。旧版重包装规范与 `540px` 居中窄笼仅保留给 `--qc-profile v1_legacy` 历史回滚。

---

## 1. 视觉与 5 套轻量真人优先引擎（`assets/engines/`）

全系废弃无脸无声 PPT 前置片头、低多边形 3D 摆件、锯齿撕纸挡脸、全屏暖纸 `02-v2`（含 184px 顶部小圆头像与 6 格 HTML 表格）、百叶窗扫描线、窄黑遮幅与厚重切头封面顶栏。

- **第 `0.00s` 真人开口铁律**：全 5 个账号成片第 `0.00s` 必须直接由真实主讲人开口说话（`first_voice_at <= 350ms`，首 2 秒抽检至少 2/4 帧检出主讲人脸，脸宽占比稳落在 **`14.0%–30.0%`**），禁用无脸空镜或静态文字卡前导。
- **横屏素材零裁剪、仅等比缩放防大脸铁律（`landscape_speaker_zero_crop: true`）**：当输入源片为横屏（`width / height > 1.25`，如 `16:9` `2560×1440` / `3840×2160`）时，**严禁使用 `object-fit: cover` 裁切进 `1080×1380` / `1080×1920` 竖框或圆形小窗，严禁叠加 `pushSlow`/`pushSoft` 推镜放大导致人脸占满半屏**。必须执行零裁剪仅等比缩放：
  - **背景衬底（`#track-ambient`，标记 `data-role="broll"`）**：同源视频满屏 `1080×1920` 柔和虚化压暗（`blur(44px) brightness(0.34..0.38)`），消除硬黑边。
  - **主口播舞台（`#track-main`）**：满宽等比 `1080×608`（`left: 0; top: 540px`）、`object-fit: contain`、细微上下亮边与柔影，完整保留原片双肩与棚拍景深（实测脸宽占比 `16%–20%`）。
  - **演示/录屏期画中画（`#speaker-pip`）**：`356×200`（`left: 44px; top: 1090px`）完整 `16:9` 无裁剪圆角框（`object-fit: contain`），保留各账号边框色与 LUT。
  - **五套引擎浮层与字幕默认安全落位（完全零遮挡）**：`doc-lens` 上卡 `top: 265px`（演示期 `215px`）+ 连载卡 `top: 1172px`；`ink-stroke` `top: 295px`（演示期 `212px`）；`split-ledger` `top: 255px`；`freeze-clash` `top: 290px`；`film-halation` `y: 350`；五套统一单源字幕默认 `topPx: 1335`。
  - *（注：若输入源片本身为原生 `9:16` 竖屏，则继续保持满屏全出血排布，且人脸宽度同样受 `≤ 30.0%` 护栏约束。）*
- **5 套共享骨架、底层渲染机制互异的轻量引擎**（详见 [assets/engines/README.md](../assets/engines/README.md)）：
  - `G0` · `跨境AI十亿增长局` → `doc-lens`（CSS 3D 光学景深微倾浮窗 + `master-editorial.cube`）
  - `G1` · `时奕聊AI经营` → `ink-stroke`（SVG 动态手绘马克笔路径批注 + `v1-crisp-contrast.cube`）
  - `G2` · `辰奕AI经营实战` → `split-ledger`（短暂 `1.5–2.5s` 局部双栏算账对照条，说完即回全屏真人 + `v2-warm-paper.cube`）
  - `G3` · `老郑AI经营实战` → `freeze-clash`（真人原帧 `0.5–0.8s` 抽色定格 + 矢量红笔划除 + 胶片灼烧微闪切 + `tech-keynote.cube`）
  - `G4` · `老郑AI经营论` → `film-halation`（Canvas 2D 24fps 银盐细颗粒 + 暗房 Halation 光晕衬线字 + `v3-obsidian-film.cube`）
- **单一字幕源**：所有口播字幕统一归口 `assets/engines/subtitles-v2.html`（`scenes/subtitles.html`），前景动效 `overlay.html` 严禁私自内绘字幕。
- **单向 UI 避让**：仅避让平台顶栏（`y<150`）、右侧按钮区（`x>936 & y∈[840,1540]`）与底栏（`y>1560`），取消左侧无意义 `135px` 对称缩进；单屏正文浮层总面积 `≤ 22%`。
- **过零点冷开裁切**：采用中后段金句前置重排冷开时，先运行 `qc_video.py snap-cut-points --media <原片> --times "<t1,t2>"` 吸附波形静音谷值与过零点（±150ms），并加 `25ms` 音频微淡入淡出；`≤45s` 短片严禁把前置金句在正文原位重播一遍。

---

## 2. 四张平台差异化人像抠图封面 + 极致标题党（去公司 IP 红头）

- **每支视频固定交付 4 张封面**（彻底替代原抖音单张 `9:16` 截帧封面）：
  - **抖音竖版 `3:4`**：`1080×1440`（`*-douyin-3x4.png` → 交付 `*-抖音封面-3x4.png`），上巨字爆点 + 下抠像。
  - **抖音横版 `4:3`**：`1440×1080`（`*-douyin-4x3.png` → 交付 `*-抖音封面-4x3.png`），左大字右抠像黄金横构图（与抖音 `3:4` 共用一套抖音标题党文案，各自独立横/竖构图）。
  - **小红书竖版 `3:4`**：`1242×1660`（`*-xhs.png` → 交付 `*-小红书封面.png`），独立小红书爆款标题党文案 + 警示色块标签 + 高亮划词撞色巨字 + 独立表情抠像。
  - **视频号竖版 `3:4`**：`1080×1440`（`*-shipinhao.png` → 交付 `*-视频号封面.png`），独立老板警示标题党文案 + 深暗电影聚光暗房底 + 金白粗衬线震撼大字 + 第三张独立表情抠像。
- **全平台统一使用用户对话附带的人像照片 + `BiRefNet-portrait` GPU 高精度抠图合成（`scripts/portrait_pool.py` + `assets/engines/cover-cutout.js`）**：
  - **禁用从口播视频抽帧自动粗抠（`auto_video_frame_cutout_enabled: false`）**：所有封面人像统一由**用户在对话中直接附带清晰人像照片**（建议 `≥ 3` 张不同表情/手势的半身照；**带背景的普通 JPG/PNG/WebP 照片即可**，若本身已是透明底 RGBA PNG 也会原样保留，亦支持 `.zip` 批量附带），无需用户自己预先抠图或手工搬运到本地目录。
  - **两步自动抠图导入与选图协议（模型与成图一律留存工作区内）**：
    1. **当次对话附带了人像照片 / `.zip` 时**：立刻调用
       ```bash
       python3 .agents/skills/short-video-pipeline/scripts/portrait_pool.py ingest \
         --files <对话附件路径1> [<路径2> ...] \
         --job-key <job_id> --out-dir <job>/materials/covers/portraits
       ```
       脚本自动判断：若附件已含 RGBA 透明通道则零修改直通保留；若为带背景原图，则自动调用工作区隔离模型 `.local/models/birefnet-portrait-fp16.onnx`（**`BiRefNet-portrait` `1024×1024` FP16 ONNX + RTX CUDA 加速 + 宽图二阶段紧致 ROI 精抠 + 多尺度前景去溢色**，发丝与细框眼镜清晰无白边）生成透明底 RGBA PNG、同步输出暗底目检拼图 `cutout-preview.jpg`（供 Agent 看图核验）、按原图 SHA-256 缓存在 `assets/portraits/`（同图二次命中秒跳过重抠；换新批次可用 `--replace-pool`），并按抖音 / 小红书 / 视频号轮换分配不同姿势到 `<job>/materials/covers/portraits`。
    2. **当次对话未重新发图时**：调用 `python3 .agents/skills/short-video-pipeline/scripts/portrait_pool.py pick --job-key <job_id> --out-dir <job>/materials/covers/portraits` 复用工作区缓存 `assets/portraits/` 中已抠好的透明人像并按批次轮换姿势；若缓存为空（退出码 `4`），流水线**必须暂停并请用户在对话中直接附带人像照片**，绝不私自去口播视频里抽帧充数。
  - 全部采用**深色高反差影棚底图**（保住细框眼镜与发丝干净度，并隐约透出 `G0–G4` 五账号主题色），彻底去除公司 IP 红头微标；严格满足 **透明 RGBA 抠图通道校验**、**Face No-Fly Zone 零压脸**、**封面脸宽 `≤ 30.0%`**、**封面文字面积 `≤ 28%`** 与 **局部对比度 `≥ 4.5:1`**。
- **跨平台标题党差异化与合规边界**：
  - 抖音、小红书、视频号三平台的封面标题必须**各自独立、互不雷同**（`qc_v2.py` 硬拦截任意两平台 `cover_title` 相似度 `≥ 0.65` 或封面视觉 `dHash` 距离 `< 7`）；
  - 语气锚定**极致震惊 / 情绪拉满型标题党**（强悬念、强冲突、抓包翻车、老板警示，如「99%跨境老板都被周报骗惨了」「员工说做完了 一查当场露馅」「看完这份账单老板当场傻眼」），同时严格守住 `config/compliance-lexicon.json` Tier 1 封号红线（禁广告法绝对词「第一/最顶级/稳赚/100%有效」与站外导流）。

---

## 2.5 标题党短标题 + 零特殊符号纯文本直贴 `文案与标签.md`

- **短标题同步具备标题党特征**：抖音标题、小红书标题以及**视频号 `6–16` 字无空格无标点短标题**一律告别说明书平铺口吻，必须带有情绪冲击、反常识反转或悬念结果（如 `看完这版周报老板连夜换人`、`周报全勾已完成一查直接翻车`、`运营催加预算一查钱全白烧`）。
- **正文与置顶首评纯中文常用标点净化**：正文（`desc`）、标题（`title`）与置顶首评（`pinned_comment`）**仅保留中文常用标点 `，。？！、：` 与正常换行**（数字允许小数点/百分号/货币符），**硬禁用** `「」『』【】《》—— · • ｜ / \ ★ ☆` 与一切 Emoji（`qc_v2.py` 自动硬拦截）。
- **交付文件保留 `文案与标签.md` 文件名，内部彻底纯文本化**：运行
  ```bash
  python3 .agents/skills/short-video-pipeline/scripts/batch_allocator.py render-copy \
    --publish-json <job>/publish/publish.json --out <job>/publish/copy.md
  ```
  自动生成**零 `>`、零 `**`、零 `` ` ``、零 `- ` 列表符**的顶格纯文本直贴排版（每个平台的标题、正文、整行 `#话题`、置顶首评直接拖选复制即粘，且 `qc_v2.py` 自动拦截任何残留 Markdown 符号）。

---

## 3. 批次错峰分配、复用弥补与按发布日期聚合交付（`batch_allocator.py`）

1. **规划排期（同日零同源音频撞车）**：
   ```bash
   python3 .agents/skills/short-video-pipeline/scripts/batch_allocator.py plan \
     --input-dir "素材投递区/已粗剪/<期次>" --start-date YYYY-MM-DD
   ```
   - 优先将一批多条粗剪原片按内容亲和度与账号均衡分配给 `G0–G4`，生成 `runs/batches/<batch_id>/batch-manifest.json`、各任务独立 `job.json` 及持久化 `runs/allocation-ledger.jsonl`。
   - 原片库存偏少需跨号复用时，加 `--allow-reuse --target-per-account <N>`：强制满足 **冷却期（默认 14 天）+ 切换不同引擎 + 重剪开场形式 + 补充真实实拍素材（Pixabay/实景）**，严禁同日发相同音频。
2. **按发布日期聚合的不可变交付快照**：
   ```bash
   python3 .agents/skills/short-video-pipeline/scripts/batch_allocator.py deliver \
     --batch-manifest "runs/batches/<batch_id>/batch-manifest.json"
   ```
   - 生成不可变扁平目录 `delivery-vN/YYYY-MM-DD/00-跨境AI十亿增长局..04-老郑AI经营论/`、`LATEST.txt` 与按日排列的 `PUBLISH-CHECKLIST.md`（零套娃子目录，规避 Windows 文件占用报错，发片员每天只打开当天对应账号目录上传）。
3. **回填真实发布日与 24h/72h 留存转化指标**：
   ```bash
   python3 .agents/skills/short-video-pipeline/scripts/batch_allocator.py confirm-publish \
     --batch-id <batch_id> --job-id <job_id> --account-group G3 --platform douyin \
     --plays 1200 --drop-2s-pct 31.5 --complete-pct 14.2 --comments 8 --dms 2
   ```

---

## 4. 素材、标签与合规转化链路

- **默认关闭 Google Flow 视觉生成（`ai_visual_default_enabled: false`）**：真人商业口播默认使用纯真实素材（本地 CC0 配乐 + 97 条滚动拟音池 + Pixabay 无版权竖屏实拍 + 公开界面实抓），免除串行浏览器瓶颈并合法不勾平台「AI 生成」声明。
- **保留 `#CAIO` 固定标签，取消强塞企业口号**：三平台继续必带 `1 × #CAIO`，其余话题位全量押注高搜业务痛点词；取消小红书/视频号强塞「用AI重构经营，让企业持续增长」。
- **无脱敏客户案例时的零伪造转化承接**：`assets/proof-vault/proof-manifest.json` 预留给未来脱敏真实案例入库；当前库为空时严禁 AI 伪造客户后台或编造数字，统一通过「前 3 秒买家身份筛选 + 口播逻辑真实对比 + 尾帧专题连载合集桥 + 置顶诊断式三选一首评 + 主页/视频号原生组件提醒」承接涨粉、评论与私信咨询，并在 Phase 1（留存/破限流）与 Phase 2（转化钩子）两阶段隔离验证。

---

## 5. 双轨客观安全气囊质检（`--qc-profile v2_human_first`）

- 渲染前预检：`qc_video.py preflight-film --film-dir <film> --qc-profile v2_human_first`（自动识别横屏源片，硬拦截 `object-fit: cover` 裁切、非等比排布框与推镜缩放动画，同时校验 `0.00s` 真人、纯 `frame(t)` 确定性与 Playwright DOM UI 安全区）
- 成片验收：`qc_video.py audit-render --video <mp4> --film-dir <film> --publish-json <publish.json> --qc-profile v2_human_first`（输出 `safezone-first2s.png`、`qc-report.json`、`production-telemetry.json`，硬校验首 2 秒脸宽 `14.0%–30.0%`、4 张人像抠图封面［抖音 `3:4`+`4:3`、小红书、视频号］精确尺寸与脸宽 `≤ 30.0%`、跨平台封面文案与视觉 `dHash` 互异、正文与 `copy.md` 零禁用特殊符号/Emoji/Markdown 干扰符，显式暴露 `skipped_gates` 禁止静默跳过）
- 批次防撞：`qc_video.py audit-batch --batch-manifest <batch-manifest.json>`
- 历史回滚：随时传入 `--qc-profile v1_legacy` 或检出标签 `backup/pre-v2-human-first` 切回旧版门禁。
