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

## 2. 全出血口语化三平台封面（去顶栏色块、去公司 IP 红头）

- 尺寸继续硬锁定：**抖音 `1080×1920`**、**小红书 `1242×1660`**、**视频号 `1080×1440`**。
- 统一使用 `assets/engines/<engine_id>/cover.html` + `assets/engines/engine-core.js`：彻底去除顶部 1/3 纯色切头条与公司 IP 红头微标；**当原帧为横屏（`aspect > 1.25`，如 `16:9`）时，`SVPEngine.applyFullBleedPortrait()` 自动执行零裁剪等比缩放（`object-fit: contain`，抖音 `1080×608 @ top 440`、小红书 `1242×699 @ top 235`、视频号 `1080×608 @ top 185`），叠放于 `#bg-blur` + `#scrim` 之上、标题自动落于画框下方安全区，避免人脸裁成大头特写（封面脸宽硬上限 `≤ 30.0%`）**；原生竖屏原帧保持 100% 满屏全出血。全平台统一避让 **Face No-Fly Zone（眼眉至下巴外扩 15%）** 与 **抖音 3:4 主页网格裁剪线（`y=240..1660`）**，并校验局部对比度 `≥ 4.5:1`、封面文字占比 `≤ 28%`。
- 封面标题全部用 **6–12 字大白话痛点/反差直球**，剔除书面管理公文词（见 `config/compliance-lexicon.json`）。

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
- 成片验收：`qc_video.py audit-render --video <mp4> --film-dir <film> --publish-json <publish.json> --qc-profile v2_human_first`（输出 `safezone-first2s.png`、`qc-report.json`、`production-telemetry.json`，硬校验首 2 秒脸宽 `14.0%–30.0%` 与封面脸宽 `≤ 30.0%`，显式暴露 `skipped_gates` 禁止静默跳过）
- 批次防撞：`qc_video.py audit-batch --batch-manifest <batch-manifest.json>`
- 历史回滚：随时传入 `--qc-profile v1_legacy` 或检出标签 `backup/pre-v2-human-first` 切回旧版门禁。
