# Human-First Lightweight Visual Engines (`assets/engines/`, Profile: `v2_human_first`)

本目录取代旧版重模板 `assets/motion-kit/`（旧目录仅保留给 `--qc-profile v1_legacy` 历史回滚），围绕 **「`0.00s` 满屏真人开口为主体 + 共享基础骨架 + 5 套底层渲染机制互异的轻量前景工艺 + 全出血口语化封面」** 重建 `G0–G4` 五大账号引擎：

| 引擎目录 | 绑定账号组与 IP | 底层视觉渲染机制（互异） | 调色 LUT | 面积与留存硬红线 |
|---|---|---|---|---|
| `doc-lens/` | `G0` · 跨境AI十亿增长局 | **CSS 3D 光学景深微倾浮窗**（`perspective` 光学微倾实证/数字片 + 柔和呼吸焦段） | `master-editorial.cube` | `0.00s` 全出血真人；浮窗面积 `≤20%`，零全屏卡片/零低模 3D |
| `ink-stroke/` | `G1` · 时奕聊AI经营 | **SVG 动态手绘马克笔路径渲染**（`stroke-dashoffset` 圈画/荧光下划线/口语批注，零底框） | `v1-crisp-contrast.cube` | `0.00s` 全出血真人；零撕纸挡脸/零假演播室抠像 |
| `split-ledger/` | `G2` · 辰奕AI经营实战 | **实体推演局部对照条**（仅算账/对比时短暂 `1.5–2.5s` 轻量双栏对照条，说完即回全屏真人；**彻底弃用旧全屏暖纸 `02-v2`**） | `v2-warm-paper.cube` | `0.00s` 全出血真人；零 184px 小圆头像/零全屏 6 格白板 |
| `freeze-clash/` | `G3` · 老郑AI经营实战 | **双态抽色定格 + 矢量红笔划除 + 胶片灼烧微闪切**（在真人原帧触发 `0.5–0.8s` 抽色定格交锋，彻底废除 2.1s 无人蓝底红叉 PPT 片头） | `tech-keynote.cube` | `0.00s` 全出血真人；零无人静态前导卡/零百叶窗扫描线 |
| `film-halation/` | `G4` · 老郑AI经营论 | **Canvas 2D 24fps 银盐细颗粒 + 暗房 Halation 光晕衬线字**（纯确定性胶片质感与轻柔光晕金句） | `v3-obsidian-film.cube` | `0.00s` 全出血真人；零黑遮幅窄条/零无脸空镜冷开 |

## 共用铁律
1. **单一字幕源**：5 套引擎的 `overlay.html` 严禁自绘口播字幕，所有口播字幕统一归口 `scenes/subtitles.html`（由统一单源字幕模板 `assets/engines/subtitles-v2.html` 按 `engineId` 切换 5 套皮肤驱动，默认 `topPx: 1335`）。
2. **纯 `window.film.frame(t)` 确定性**：零 `setTimeout` / `setInterval` / `requestAnimationFrame` / CSS `transition`。
3. **横屏源片零裁剪、仅等比缩放（防过裁大脸）**：当输入源片为横屏（`aspect > 1.25`，如 `16:9`）时，视频主口播严格使用 `1080×608 @ top: 540px` + `object-fit: contain`（背景层 `data-role="broll"` 铺同源虚化衬底，禁止叠加 `pushSlow`/`pushSoft` 推镜放大）；演示期画中画统一用 `356×200 @ left: 44px; top: 1090px` 无裁剪圆角框。对应五套引擎默认浮层高度已同步适配（`doc-lens` `top: 265` + 连载卡 `1172`、`ink-stroke` `295`、`split-ledger` `255`、`freeze-clash` `290`、`film-halation` `y: 350`）。原生竖屏源片维持满屏全出血。
4. **四张平台差异化人像抠图封面（`scripts/portrait_pool.py` + `cover-cutout.js`）**：每支视频产出 4 张封面（抖音 `3:4` `1080×1440` 上字下像 + 抖音 `4:3` `1440×1080` 左字右像、小红书 `1242×1660` 色块标签高亮词版式、视频号 `1080×1440` 深暗电影聚光衬线版式），**关闭口播视频抽帧粗抠**，统一由用户在对话中直接附带人像照片（带背景原图 JPG/PNG/WebP 或透明底 PNG/`.zip` 均可），经 `portrait_pool.py ingest` 调用本地 CUDA `BiRefNet-portrait`（`1024×1024` FP16 ONNX + 宽图二阶段 ROI + 多尺度前景去溢色）自动高精度抠图并导入工作区（缓存于 `assets/portraits/` 供复用，无图时暂停请用户在对话中附带），合成于深色高反差影棚底，三平台标题党文案、人像姿势与排版必须互异。
5. **单向平台 UI 避让 + 面部禁飞区**：所有浮层与封面自动避让平台 UI 禁区（顶栏 `y<150`、右栏 `x>936 & y∈[840,1540]`、底栏 `y>1560`）与 Face No-Fly Zone，绝不压人物眼眉口鼻，成片与封面人脸宽度硬控 `14.0%–30.0%`。
6. **默认零 AI 视觉素材**：主流程 `ai_visual_count = 0`（Google Flow 退为显式 Opt-In），保住真人 B2B 信任度。
