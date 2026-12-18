# `v2_human_first` 短视频流水线执行总纲（当前默认标准）

本文件是本工作区 **`v2_human_first`** 改版后的精简单一操作手册，全部数值阈值、账号映射与合规词库统一从 [config/accounts.json](../config/accounts.json)、[config/platforms.json](../config/platforms.json) 与 [config/compliance-lexicon.json](../config/compliance-lexicon.json) 读取（严禁在多份文档中重复手抄数字）。旧版重包装规范与 `540px` 居中窄笼仅保留给 `--qc-profile v1_legacy` 历史回滚。

---

## 1. 视觉与 5 套轻量真人优先引擎（`assets/engines/`）

全系废弃无脸无声 PPT 前置片头、低多边形 3D 摆件、锯齿撕纸挡脸、全屏暖纸 `02-v2`（含 184px 顶部小圆头像与 6 格 HTML 表格）、百叶窗扫描线、窄黑遮幅与厚重切头封面顶栏。

- **第 `0.00s` 真人开口铁律**：全 5 个账号成片第 `0.00s` 必须直接由真实主讲人满屏开口说话（`first_voice_at <= 350ms`，首 2 秒抽检至少 2/4 帧检出主讲人脸），禁用无脸空镜或静态文字卡前导。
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
- 统一使用 `assets/engines/<engine_id>/cover.html`：**100% 全出血实拍人像铺底**，彻底去除顶部 1/3 纯色切头条与公司 IP 红头微标；按 `crownTopPx` 自动落位（头顶空区足够走上区，近景原片自动走下三分之一安全区），同时避让 **Face No-Fly Zone（眼眉至下巴外扩 15%）** 与 **抖音 3:4 主页网格裁剪线（`y=240..1560`）**，并校验局部对比度 `≥ 4.5:1`、封面文字占比 `≤ 28%`。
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
   - 生成不可变 `delivery-vN/YYYY-MM-DD/<G0-IPName>/<job_id>/`、`LATEST.txt` 与按日排列的 `PUBLISH-CHECKLIST.md`（规避 Windows 文件占用报错，发片员每天只打开当天目录上传）。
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

- 渲染前预检：`qc_video.py preflight-film --film-dir <film> --qc-profile v2_human_first`（或由 `job.json` 自动识别）
- 成片验收：`qc_video.py audit-render --video <mp4> --film-dir <film> --publish-json <publish.json> --qc-profile v2_human_first`（输出 `safezone-first2s.png`、`qc-report.json`、`production-telemetry.json`，显式暴露 `skipped_gates` 禁止静默跳过）
- 批次防撞：`qc_video.py audit-batch --batch-manifest <batch-manifest.json>`
- 历史回滚：随时传入 `--qc-profile v1_legacy` 或检出标签 `backup/pre-v2-human-first` 切回旧版门禁。
