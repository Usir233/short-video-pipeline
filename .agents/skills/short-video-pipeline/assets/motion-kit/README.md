# [DEPRECATED · 仅保留供 `--qc-profile v1_legacy` 历史回滚] Short-Video Pipeline Cinema Motion Kit (`assets/motion-kit/`)

> **⚠️ 已退役**：自 `v2_human_first` 改版起，本目录下 5 套重模板引擎（低模 3D、撕纸挡脸、全屏暖纸 184px 小圆头像、2.1s 无脸蓝底 PPT 片头、窄黑遮幅）**停止用于新生产**；新生产统一使用 [assets/engines/README.md](../engines/README.md) 下的 5 套轻量全出血真人优先引擎（`doc-lens`、`ink-stroke`、`split-ledger`、`freeze-clash`、`film-halation`）。本目录中的 `sfx-style-index.json`（97 条健康本地物理拟音索引）继续保留复用。

本目录彻底淘汰旧版深色圆角网页 UI 弹窗与 40px 极简 SVG 线框图标模板，升级为面向 **OpenFilm 原生 `<iframe>`（纯 `window.film.frame(t)` 确定性驱动）** 的 **5 套电影/商业编辑部级正交视觉引擎**（对位 `G0–G4` 五大账号组与 `looks/*.cube` + `1320/1366/1412/1458/1504px` 五槽字幕阶梯）+ **97 条健康可用本地物理拟音互斥分派索引**（全库 101 条唯一 SHA-256 中已实测剔除 4 条静音/超低电平坏文件）：

| 目录 / 文件 | 对位槽位与账号组 | 核心视觉工艺与硬约束 |
|---|---|---|
| `motion-core.js` | 全槽位共享数学与画布基元 | 纯确定性 `f(t)` 缓动/解析弹簧、`buildPaperSticker`（Flow NB3 真透明图转手撕白边贴纸）、`buildSilhouette`、`buildEditorialPaperTile`、`buildDarkCharcoalPaperTile`（防重影暗墨纸纹底板）、`drawMaskingTape`、`drawTornPaperBand`、`drawSparkle` |
| `3d-keynote-kit/` | `00-master` (`G0` 跨境AI十亿增长局) | **Apple Keynote 真 3D 无框空间流**：工作区 `Three.js` WebGL2 PBR + 程序化柔光箱 HDR (`PMREMGenerator`) + 3D 镜面底座 + 24 片碎片爆破汇聚重组 + 宽银幕光晕；主讲人 `--of-cutout: 1` 稳坐下部净空位（`top: 640px`），上部 3D 雕塑 **100% 零遮挡**。注意：vendoring Three.js 到 `film/vendor/` 时**必须同时拷贝 `node_modules/three/build/three.module.js` 与 `three.core.js`**！ |
| `magazine-collage-kit/` | `01-v1` (`G1` 时奕聊AI经营) | **头部杂志撕纸拼贴风（无重影版）**：Flow `Nano Banana 3` 原生真透明素材加工为手撕白边贴纸 + 牛皮胶带 + `12fps` 定格抖动 + 手撕牛皮纸转场 + RGB 冲击闪光；**贴纸道具置于前景层 100% 零遮挡**；主讲人下移留净空时，**底层强制使用 `studio-backdrop.html` 干净暗墨纸纹演播室底板（严禁叠放错位轻模糊原人像视频，彻底消灭双头鬼影！）** |
| `editorial-theater-kit/` | `02-v2` (`G2` 辰奕AI经营实战) | **小Lin说 / Monocle 2.5D 角色插画剧场（真人头像必现版）**：暖米档案纸 3 层视差虚拟摄影机横甩 + OpenFilm `--blur --samples 4~5` 真快门运动模糊 + Flow NB3 原生真透明角色与剪影聚光灯揭示 + 星芒爆发；**输入含真人口播时强制挂载 `speaker-avatar` 实时口播圆形实拍头像**（置于 `540px` 顶部中轴安全位 `y=108..288px`，与标题/插画/字幕保持 `≥24px` 净距、零遮挡、口型毫秒同步） |
| `hardcut-clash-kit/` | `03-v3` (`G3` 老郑AI经营实战) | **影视飓风硬核交锋流**：干净暗黑石墨演播室底板（防重影）+ `--of-cutout: 1` 巨字半穿插（仅装饰大字允许发顶轻叠且保留 `≥85%` 可读区）+ 核心道具/数据置顶零遮挡 + 胶片闪切/灼烧漏光 + 高密度卡点快剪 |
| `cinema-essay-kit/` | `04-v4` (`G4` 老郑AI经营论) | **A24 电影概念散文流**：`0–2.5s` 直接采用 Flow `Veo 3.1 Quality 4K` 定制隐喻短片冷开 + 纯 `<canvas>` 黑曜石暗金光影场与无框 `68–104px` Halation 衬线排字，无缝衔接入真人口播主体 |
| `sfx-style-index.json` | 跨 5 片互斥物理拟音库 | 将 `.local/openfilm/library/audio/sfx/` 全库 101 条唯一 SHA-256 中经实测可用的 **97 条健康物理拟音**（显式剔除 4 条 `normalize-sfx` 拦截静音/超低电平坏文件）严格互斥划分至 5 大流派池（零交集），配合 `svp_concurrency.py claim-asset --asset-type sfx` 原子锁与 `qc_video.py audit-matrix` 全资产 SHA-256 零复用硬门禁 |

## 工程提速与安全铁律

1. **Three.js 本地隔离引入**：`package.json` 已声明本地 `three` 依赖；在 `00-master` 使用 `3d-keynote-kit` 时，将 `node_modules/three/build/three.module.js` 与 `node_modules/three/build/three.core.js` 一并拷贝进 `film/vendor/`。
2. **`--of-cutout: 1` 重计算分片与无重影底板铁律**：
   - 仅在关键 `2–5s` 冷开或高潮拍点启用 `--of-cutout: 1` 逐帧 AI 人物抠像（其余常规口播段无需开抠像，兼顾画质与渲染速度）；
   - 只要前景主讲人因 `--of-cutout: 1` 做了位移或缩放，底层**严禁**保留错位轻模糊原人物视频，必须改用干净质感底板（如 `studio-backdrop.html` / `clash-backdrop.html`）或 Flow 生成的无人物干净空镜。
3. **非输入源全资产零复用**：除共享原始输入源（`master-clip.mp4`、`voice-treated.m4a`、原始课件图等显式登记在 `master-assets/manifest.json`）外，任何生成的图片/插画、B-roll、BGM、SFX 严禁跨 5 片复用。
