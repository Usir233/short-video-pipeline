# 新环境初始化和更新

本仓库只存规则（`AGENTS.md`、`.agents/`、`package.json`）。三个配套仓库、账号登录态、运行产物都不在里面，换环境后按本文件装回来。

**配套仓库一律装最新版本，不固定版本。**

所有命令在工作区根目录（`AGENTS.md` 所在目录）执行。

## 一律装在工作区里

用户已定：配套仓库和它们带来的一切，都装在本工作区的目录下。

- 不全局安装：不用 `npm install -g`、`sudo`、`pip install --user`，不往系统 Python 里装包，不用系统包管理器装东西。
- 不改全局 shell 配置文件、不建全局命令。命令优先用工作区里的路径调用（`node_modules/.bin/openfilm`、`rea-video/.venv/bin/rea-video`）；执行 `env.sh` 时仅在当前 shell 会话中把 `$SVP_ROOT/node_modules/.bin` 置顶到 `PATH`，避免直接敲 `openfilm` 误命中工作区外的全局版本。
- 不运行各仓库里往工作区之外安装的脚本（例如 rea-video 的 `scripts/install_skill.sh`）。
- **每个 shell 里先执行环境脚本，再执行下面任何命令：**

  ```bash
  . .agents/skills/short-video-pipeline/scripts/env.sh
  ```

  它设置的变量和对应的位置：

  | 变量 | 位置 | 内容 | 不设时会落到 |
  |---|---|---|---|
  | `OPENFILM_HOME` | `.local/openfilm/` | OpenFilm 的设置、服务连接、日志、库缓存 | `~/.openfilm` |
  | `OPENFILM_LIBRARY`、`OPENFILM_EXPORTS` | `runs/` | 没指定位置时的项目目录和导出目录 | 项目：Windows/Linux `~/Videos/OpenFilm/Projects`、macOS `~/Movies/OpenFilm/Projects`；导出：桌面 |
  | `OPENFILM_SAVED`、`OPENFILM_SKILLS` | `.local/openfilm-user/` | OpenFilm 公共素材区（`saved/`，可跨视频通过 `openfilm media get my-media` 复用）、用户自己的 skill | 项目目录同级的 `Saved/`、`Skills/` |
  | `REA_VIDEO_MODELS` | `.local/rea-video/models/` | rea-video 的模型 | `~/.cache/rea-video/models` |
  | `REA_VIDEO_HOME` | `.local/rea-video/home/` | rea-video 的记忆文件 | `~/.rea-video` |
  | `SVP_SKILLHUB_HOME`、`SKILLHUB_CONFIG_PATH`、`SVP_SKILLHUB` | `.local/skillhub/` | 工作区隔离版 SkillHub CLI 的配置、缓存与启动包装脚本（`bin/skillhub`、`bin/skillhub.cmd` 内部同步隔离 `HOME`/`USERPROFILE`） | `~/.skillhub`、`~/.local/bin/skillhub` |
  | `SVP_MAXHUB_HOME`、`MAXHUB_API_KEY`、`maxhub_auth_header` | `.local/maxhub/api_key` | 前置寻源三技能（`douyin` / `maxhub-xhs` / `wechat`）按需读取的 MaxHub API Key（不进 git、不写 `~/.openclaw/openclaw.json`） | `~/.openclaw/openclaw.json` 或全局环境变量 |
  | `PLAYWRIGHT_BROWSERS_PATH` | `browsers/ms-playwright/` | OpenFilm 渲染与新闻页抓图/封面截图共用的浏览器内核（CreatorHub 的 patchright 另用自己版本的内核，同放此处） | 用户缓存目录下的 `ms-playwright` |
  | `npm_config_cache`、`PIP_CACHE_DIR` | `.local/npm-cache/`、`.local/pip-cache/` | 包管理器的下载缓存 | `~/.npm`、用户缓存目录 |
  | `PYTHONUTF8`、`PYTHONIOENCODING` | `1`、`utf-8` | 统一 Python 标准流与文件 UTF-8 编码，防止 Windows GBK 控制台报编码错误 | Windows 默认走系统代码页 |
  | `SVP_PYTHON`、`SVP_REA_VIDEO` | `rea-video/.venv` 对应解释器与跨平台 `rea-video-cli` 启动器 | 自动适配 Windows（`.venv/Scripts/python.exe` + `scripts/rea-video-cli` 模块直启，避开未签名 pip `.exe` 封装壳被 Windows 应用程序控制拦截）与 macOS/Linux（`.venv/bin/*`） | — |
  | `PYTHONPATH`（前置钩子） | `.agents/skills/short-video-pipeline/scripts/py_gpu_site` | 自动适配 Windows `;` / Unix `:` 分隔符，预加载工作区虚拟环境内的 CUDA/cuDNN 并把 Python `onnxruntime`（`rea-video` 分轨/OCR、封面抠像等）优先提升至 `CUDAExecutionProvider`（不改上游源码，无独显自动回退 CPU） | 仅走 `CPUExecutionProvider` |
  | `SVP_ROOT` | 工作区根目录的绝对路径 | 给需要绝对路径的接口用 | — |
  | `PATH`（仅当前 shell） | 前置 `$SVP_ROOT/.local/skillhub/bin`、`$SVP_ROOT/node_modules/.bin` | 确保当前 shell 中直接运行 `skillhub`、`openfilm` 也命中工作区局部版 | 命中工作区外全局版本 |

  启动 CreatorHub 服务的那个 shell 也必须先执行 `env.sh`，否则它会到用户缓存目录里找浏览器内核。

做不到放进工作区的，只有两类：

- 下面「机器上要先有」的系统级软件，由用户安装。
- 各工具运行时自己用的系统临时目录，文件是短暂的，用完即删。agent 自己的临时文件不放那里，放运行目录的 `tmp/`。

## 机器上要先有

| 需要 | 要求 | 检查 |
|---|---|---|
| git | — | `git --version` |
| Node.js 和 npm | Node 22.2 以上（OpenFilm 的要求） | `node --version` |
| Python | 3.12–3.14 中的任意一个（rea-video 需要；CreatorHub 只要 3.10 以上） | `python3.12 --version` 等 |
| ffmpeg、ffprobe | — | `ffmpeg -version` |
| Google Chrome | 发小红书时 CreatorHub 固定用它 | — |
| 桌面环境 | CreatorHub 发布时要打开有界面的浏览器 | — |

缺哪个就告诉用户，由用户安装，不要自己用包管理器往系统里装。

## 安装三个配套仓库

先执行环境脚本（见上一节），再往下做。

### 1. OpenFilm

```bash
npm install openfilm@latest          # 不带 -g，装到 node_modules/
node_modules/.bin/openfilm doctor
```

`doctor` 报缺渲染用的浏览器时，按它的提示处理；执行过环境脚本后，浏览器会下载到 `browsers/ms-playwright/`。不要用 `openfilm open` 触发下载（它会拉起 Studio），在执行过环境脚本的 shell 里直接装 OpenFilm 自带 `playwright-core` 对应版本的内核：

```bash
node node_modules/playwright-core/cli.js install chromium-headless-shell chromium   # OpenFilm 渲染默认用 headless shell；完整 Chromium 供有界面与截图场景
```

`doctor` 的 `Browser` 一行应为 ✓（显示 Chromium 版本与 WebGL 渲染器），`Data` 一行应当是工作区里的 `.local/openfilm`，`Projects` 一行应当是工作区里的 `runs`；不是的话说明环境脚本没生效，先解决再继续。

### 2. rea-video

```bash
git clone https://github.com/JuneYaooo/rea-video.git
python3.12 -m venv rea-video/.venv          # 换成本机有的 3.12–3.14 解释器
(cd rea-video && .venv/bin/python -m pip install -e ".[ocr,asr]" yt-dlp yt-dlp-ejs)
# 本机有 NVIDIA 独显时，在 rea-video/.venv 内将 CPU 版 onnxruntime 替换为自带 CUDA/cuDNN 轮子的 GPU 版，并写入局部 .pth 钩子（不改 rea-video 源码）：
rea-video/.venv/bin/python -m pip uninstall -y onnxruntime onnxruntime-gpu && rea-video/.venv/bin/python -m pip install "onnxruntime-gpu[cuda,cudnn]"
rea-video/.venv/bin/python -c 'import pathlib, site; p = pathlib.Path([s for s in site.getsitepackages() if "site-packages" in s][0]) / "svp_gpu_site.pth"; p.write_text(str((pathlib.Path.cwd() / ".agents/skills/short-video-pipeline/scripts/py_gpu_site").resolve()) + "\n", encoding="utf-8")'
rea-video/.venv/bin/rea-video --help
```
*(Windows 下优先通过 `scripts/rea-video-cli.cmd` / `rea-video/.venv/Scripts/python.exe -m rea_video` 与 `python.exe -m yt_dlp` 调用，或在 `source env.sh` 后直接用 `"$SVP_PYTHON"` 与 `"$SVP_REA_VIDEO"`，避免 `pip` 重新生成的未签名 `.exe` 封装壳触发 Windows 11 应用程序控制策略拦截；同时一并在 `rea-video/.venv` 安装 `yt-dlp yt-dlp-ejs`，使 `scripts/fetch_asset.py` 的官方视频切片能力完全独立于 CreatorHub。无 NVIDIA 独显时跳过 `onnxruntime-gpu` 替换步骤即可。)*

依赖装进 `rea-video/.venv`，不进系统 Python。不要运行它的 `scripts/install_skill.sh`：那个脚本会往系统 Python 和用户主目录里装东西。

装之前看一眼 `rea-video/skills/rea-video/references/setup.md`，新版本对 Python 或依赖的要求变了就以它为准。

### 3. CreatorHub（已安装，服务由用户管理；自动发布暂停接入）

> **当前状态**：CreatorHub 已安装，服务可常驻运行，供用户维护账号登录、按需采集等。**自动发布暂停接入**：做片流程完成后不发布，发布全部由用户手动完成；agent 不调用发布类接口，也不擅自停止或重启服务。新环境安装与启动：

```bash
git clone https://github.com/3441293738/creatorhub.git
(cd creatorhub && python3 creatorhub.py install)                     # 已有 .venv 时用 .venv/Scripts/python.exe（Windows）或 .venv/bin/python
(cd creatorhub && .venv/Scripts/python.exe creatorhub.py start --no-open --skip-install)    # 放后台常驻；依赖已装好时加 --skip-install 省去启动时的依赖检查
curl -fsS http://127.0.0.1:8000/health                               # 返回 {"status":"ok"}
```

`install` 会建它自己的虚拟环境（`creatorhub/.venv`）、下载浏览器组件（patchright 自带版本的 Chromium，执行过环境脚本后下载到 `browsers/ms-playwright/`，和 OpenFilm 用的版本不同，两套共存）、装小红书发布用的 Node 依赖、生成 `config.yaml`，需要联网，耗时较长。`start` 也要在执行过环境脚本的 shell 里运行。

启动后确认 `http://127.0.0.1:8000/health` 与 `http://127.0.0.1:8000/openapi.json` 均可正常返回，并只读查一次 `GET /api/task-queue/summary`，确认没有遗留的 `pending` / `running` 发布任务会被后台引擎自动拉起（有的话停下告诉用户，由用户决定）。具体平台能力与接口定义直接参考 `creatorhub/README.md`、`creatorhub/guide/platforms.json` 和实时 `/openapi.json`（见 [creatorhub-api.md](creatorhub-api.md)）。

**日常启停（用户自己操作，不依赖 agent 会话）**：`scripts/creatorhub/start-creatorhub.cmd` 与 `stop-creatorhub.cmd`（同目录 `.ps1` 为实现；`.ps1` 须保存为 UTF-8 带 BOM，否则 Windows PowerShell 5.1 会把中文读乱）。用户桌面上有指向它们的快捷方式「CreatorHub 启动」「CreatorHub 停止」（用户明确要求的例外，只放快捷方式，脚本本体留在工作区）。
- 启动脚本：已在运行则只提示；否则设置与 `env.sh` 一致的浏览器内核/缓存变量，隐藏窗口后台启动 `creatorhub.py start --no-open --skip-install`，等 `/health` 就绪，并提示队列中是否有会被自动执行的任务。
- 停止脚本：先查 `/api/task-queue/summary`，有执行中的任务时要求输入 `Y` 确认；只结束工作区内 Python 启动的 CreatorHub 进程树（含它打开的账号浏览器窗口），不碰 rea-video 等其它 Python 进程。自动化测试可加 `-NoPause`（启动）/ `-Force`（停止）跳过交互。
- 不用 CreatorHub 官方 Windows 安装版客户端：它装在工作区外、数据在 `%LOCALAPPDATA%\CreatorHub\user-data`，与源码版账号数据库互不相通，且官方明确不可让两版同时操作同一数据。

### 4. SkillHub 局部 CLI 与前置三平台寻源技能（`douyin` / `maxhub-xhs` / `wechat`）

这三个平台数据技能（`@user_2a9d366c/douyin`、`@user_2a9d366c/maxhub-xhs`、`@user_2a9d366c/wechat`）已随仓库保存在 `.agents/skills/@user_2a9d366c/` 并由 `.agents/skills.json` 注册给工作区发现，无需额外第三方脚本依赖（运行时仅用 `curl` + `MAXHUB_API_KEY`）；**仅在前置「找热点、选题、选素材」独立调研阶段使用，与后续分镜制作、OpenFilm 剪辑渲染、封面、文案及手动发布完全割裂**。

新环境若需在工作区内补装局部 `skillhub` CLI（严禁直接裸跑官方 `install.sh` 写入 `~/.skillhub` 与 `~/.local/bin`），在工作区根目录执行：

```bash
. .agents/skills/short-video-pipeline/scripts/env.sh
mkdir -p .local/skillhub/kit .local/skillhub/home/.skillhub .local/skillhub/bin
curl -fsSL https://skillhub-1388575217.cos.ap-guangzhou.myqcloud.com/install/latest.tar.gz \
  | tar -xzf - --strip-components=1 -C .local/skillhub/kit
printf '{\n  "self_update_manifest_url": "https://skillhub-1388575217.cos.ap-guangzhou.myqcloud.com/version.json",\n  "auto_self_upgrade": false\n}\n' > .local/skillhub/home/.skillhub/config.json
# 按需重装或校验三个前置寻源技能到工作区 .agents/skills/：
HOME="$SVP_ROOT/.local/skillhub/home" USERPROFILE="$SVP_ROOT/.local/skillhub/home" \
  SKILLHUB_CONFIG_PATH="$SVP_ROOT/.local/skillhub/home/.skillhub/config.json" \
  SKILLHUB_SKIP_SELF_UPGRADE=1 SKILLHUB_SKIP_WORKSPACE_SKILLS=1 \
  "$SVP_PYTHON" .local/skillhub/kit/skills_store_cli.py list --dir .agents/skills
```

若需安装或覆盖更新这三个技能（始终显式传 `--dir .agents/skills`）：

```bash
skillhub install douyin --namespace user_2a9d366c --dir .agents/skills --force
skillhub install maxhub-xhs --namespace user_2a9d366c --dir .agents/skills --force
skillhub install wechat --namespace user_2a9d366c --dir .agents/skills --force
```

## 更新已有环境

用户说「更新配套仓库」时做。不要在一次做视频的流程中途自动更新。

```bash
. .agents/skills/short-video-pipeline/scripts/env.sh

# OpenFilm（更新后若 package.json 被 npm 改写为固定版本号，用 git checkout -- package.json 保持 "latest"）
npm view openfilm version; node -p 'require("./node_modules/openfilm/package.json").version'   # 先比对远端与本地版本
npm install openfilm@latest
git checkout -- package.json
# OpenFilm 升级常带来新的 playwright-core，旧内核不再匹配：doctor 报 Browser not downloaded yet 时补装
OPENFILM_NO_BROWSER=1 node_modules/.bin/openfilm doctor | grep -E "OpenFilm|Browser"
node node_modules/playwright-core/cli.js install chromium-headless-shell chromium

# rea-video（含独立 yt-dlp；若本机有 NVIDIA 独显，同时卸载 onnxruntime 与 onnxruntime-gpu 再重装，防止命名空间覆盖残留空包）
git -C rea-video fetch && git -C rea-video log --oneline HEAD..@{u}                         # 先看有哪些上游提交
git -C rea-video pull --ff-only
(cd rea-video && "$SVP_PYTHON" -m pip install -e ".[ocr,asr]" --upgrade yt-dlp yt-dlp-ejs)
# 上一步会把 CPU 版 onnxruntime 重新装回来，有独显时下面这步不能省
"$SVP_PYTHON" -m pip uninstall -y onnxruntime onnxruntime-gpu && "$SVP_PYTHON" -m pip install "onnxruntime-gpu[cuda,cudnn]"
"$SVP_PYTHON" -c "import onnxruntime as o; print(o.get_available_providers())"            # 应含 CUDAExecutionProvider

# CreatorHub（服务可能正由用户常驻运行：更新前先只读查 /api/task-queue/summary，无执行中/待确认任务且征得用户同意后再停服务更新）
git -C creatorhub fetch && git -C creatorhub log --oneline HEAD..@{u}
git -C creatorhub pull --ff-only
(cd creatorhub && .venv/Scripts/python.exe creatorhub.py install)   # Unix 用 .venv/bin/python；会补装 patchright 需要的 Chromium
# 更新完成后按用户意愿重新后台启动：.venv/Scripts/python.exe creatorhub.py start --no-open --skip-install

# SkillHub 前置寻源三技能（按需升级工作区 .agents/skills/@user_2a9d366c/ 下的 douyin / maxhub-xhs / wechat）
skillhub install douyin --namespace user_2a9d366c --dir .agents/skills --force
skillhub install maxhub-xhs --namespace user_2a9d366c --dir .agents/skills --force
skillhub install wechat --namespace user_2a9d366c --dir .agents/skills --force
```

更新 CreatorHub 时的注意事项：

- 有任务在执行，或有发布任务处在 `publishing`、`uncertain` 状态时，不要更新，告诉用户原因。
- 停服务前告诉用户一声。更新不会动 `creatorhub/data/`，但更新前仍建议用户自己备份这个目录。
- `git pull --ff-only` 失败（本地有改动或分叉）时停下报告，不要强行覆盖。

更新后必须做：

1. 跑一遍下面的「装完后的验证」。
2. 确认启用的配套仓库最新文档可读（`node_modules/openfilm/SYSTEM_PROMPT.md`、`openfilm skill film`、`openfilm skill media`、`node_modules/openfilm/plugins/film/SPEC.md`、`rea-video/skills/rea-video/SKILL.md`；CreatorHub 服务在运行时另核验 `creatorhub/CHANGELOG.md`、`creatorhub/guide/platforms.json` 与 `http://127.0.0.1:8000/openapi.json`）。后续执行任务时直接以各仓库最新自带文档为准。
3. **核对本工作区对上游的引用有没有失效**：本工作区文档和脚本仍引用了上游的文档路径、命令参数、`film.html` 属性和缓存目录（例如 OpenFilm 0.5.0 把 `manual/`、根目录 `SPEC.md` 挪进 `plugins/`，`.film/` 改名 `.openfilm/`，去掉了 `edit`、`color` skill；rea-video 去掉了 `compare --breakdown` 与 `remake/qa.json`）。升级后对比上游变更（OpenFilm 可 `npm pack openfilm@<旧版本>` 到 `.local/` 下与 `node_modules/openfilm` 做 diff，rea-video 用 `git -C rea-video diff <旧提交>..HEAD -- skills docs rea_video/cli.py`），在 `AGENTS.md`、`SKILL.md`、`references/`、`scripts/` 里搜出受影响处并就地更正；diff 用的临时文件用完即删。
4. **清理不再引用的旧浏览器内核**：`browsers/ms-playwright/.links/` 里每个文件记着一个仍在用这批内核的安装（OpenFilm 的 `playwright-core`、CreatorHub 的 `patchright`），各自的 `browsers.json` 写着需要的版本号。没有任何安装需要的旧 `chromium-<版本>`、`chromium_headless_shell-<版本>` 可以删（单个约 0.3–0.4 GB）。注意 CreatorHub 的 patchright 往往用比 OpenFilm 旧的版本，它在 `.links/` 里有登记时**不要删**；误删后执行一次 `creatorhub.py install` 补回。

## 需要用户亲自做的事

这些 agent 做不了，装完后请用户做：

1. 打开 `http://127.0.0.1:8000`，在账号页扫码登录抖音、小红书、视频号。
2. 小红书的号再做一次「创作者登录」，否则不能发布。
3. **强烈推荐（免费）**：到 Pexels（https://www.pexels.com/api/）和 Pixabay（https://pixabay.com/api/docs/）申请免费 API Key，在 `env.sh` 环境下打开局部 OpenFilm Studio 的 Settings → Services 填入，即可直接用 `openfilm media get image-search` / `video-search --orientation portrait` 搜高清竖屏无版权 B-roll。不填也能跑（内置脚本 `scripts/fetch_asset.py` 会用免 Key 的官方新闻抓图/截图、Wikimedia/NASA/Archive 与代码画面兜底）。
4. 想用配音、AI 出图、AI 出视频：同样在 OpenFilm 的设置里接对应服务；不接也能跑。
5. **可选（前置三平台深度寻源技能专用）**：若要使用 `.agents/skills/@user_2a9d366c/` 下的 `douyin` / `maxhub-xhs` / `wechat` 查三平台热榜、笔记/文章详情或评论痛点，请到 [MaxHub 控制台](https://www.aconfig.cn) 获取 API Key，单行写入工作区 `.local/maxhub/api_key`（执行 `env.sh` 时会自动导出 `MAXHUB_API_KEY` 与 `maxhub_auth_header`，不要写进 `~/.openclaw/openclaw.json`）。不填也不影响日常做片主流程（`fetch_trends.py`、`fetch_asset.py` 与 `openfilm media get` 照常独立工作）。

## 可选：指纹浏览器内核

不装也能发布。要装的话：

1. 到 https://github.com/adryfish/fingerprint-chromium/releases 下载最新的、有对应系统安装包的发行版。不是每个版本都有所有系统的包，最新版没有就往前找一个有的。
2. 解出来放到 `browsers/fingerprint-chromium-<主版本号>/`。
3. 请用户在 CreatorHub 的浏览器内核设置里添加它的主程序路径，并设为默认。主程序文件名必须是 `chrome` 或 `chromium`（Windows 带 `.exe`），大小写不限。

## 装完后的验证

```bash
. .agents/skills/short-video-pipeline/scripts/env.sh
OPENFILM_NO_BROWSER=1 node_modules/.bin/openfilm doctor         # Data、Projects 两行都在工作区里，Browser 一行为 ✓（不是 not downloaded yet）
OPENFILM_NO_BROWSER=1 node_modules/.bin/openfilm media get      # 列出自带库和可用服务
"$SVP_REA_VIDEO" decompose <任意一个 mp4> -o runs/_check --lang zh
ls runs/_check/VIDEO.md runs/_check/video                       # 两者都在才算装对，看完删掉 runs/_check
rm -rf runs/_check
# CreatorHub 服务运行时额外验证（只读）：curl -fsS http://127.0.0.1:8000/health 与 curl -fsS http://127.0.0.1:8000/api/task-queue/summary
```

## 以前装在工作区之外的环境

机器上已有旧的设置或缓存（见上面表格的「不设时会落到」一列）时：

- 执行环境脚本后，各工具只认工作区里的位置，旧位置不再使用。
- 想省掉重新下载，可以把旧位置里的模型和浏览器内核**复制**进工作区对应的目录。
- 旧位置的东西不要删：其他项目可能也在用。告诉用户有哪些、各占多大，由用户决定。
- CreatorHub 若是在执行环境脚本之前启动的，它仍在用旧位置的浏览器内核；下次由用户同意重启后才切换过来。

## 不随仓库迁移的东西

这些都在工作区里，但不进 git。换机器时整个工作区目录一起拷走就都带上了；只克隆仓库的话按下表处理。

| 内容 | 位置 | 只克隆仓库时 |
|---|---|---|
| 账号登录态、数据库、浏览器 Profile | `creatorhub/data/`、`creatorhub/config.yaml` | 重新登录。若要整体搬迁，由用户自己拷贝 `creatorhub/data/`；里面有明文登录态，不要经过网盘、聊天工具或代码仓库 |
| OpenFilm 的设置和服务连接 | `.local/openfilm/` | 重新连接。里面有密钥，同样不要外传 |
| SkillHub 局部 CLI 与 MaxHub 密钥 | `.local/skillhub/`、`.local/maxhub/api_key` | 按上方第 4 节重装局部 CLI 并重新写入 `api_key`，密钥严禁外传或入库 |
| rea-video 的模型 | `.local/rea-video/models/` | 首次运行自动重新下载 |
| 浏览器内核 | `browsers/` | 安装时重新下载；指纹浏览器按上面「可选」一节重装 |
| 归档的运行产物和总索引 | `runs/` | 需要去重历史时，由用户拷贝 `runs/topics-log.jsonl` |
