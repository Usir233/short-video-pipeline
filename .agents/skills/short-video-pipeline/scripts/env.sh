# 把配套仓库的设置、缓存、模型、浏览器内核都指到工作区里。
#
# 用法（bash、zsh、sh 都可以，在工作区内任意目录）：
#   . <到工作区根目录的相对路径>/.agents/skills/short-video-pipeline/scripts/env.sh
#
# 安装、更新、运行配套仓库的任何命令之前都要先 source 它。
# 每个新开的 shell 都要重新 source 一次。
# Windows 下用 Git Bash 执行，或按同样的变量名自行设置。

# 从当前目录往上找工作区根目录，不写死绝对路径。
_svp_dir="$PWD"
while [ "$_svp_dir" != "/" ] && [ ! -f "$_svp_dir/.agents/skills/short-video-pipeline/SKILL.md" ]; do
  _svp_dir="$(dirname "$_svp_dir")"
done

if [ ! -f "$_svp_dir/.agents/skills/short-video-pipeline/SKILL.md" ]; then
  echo "env.sh：当前目录不在短视频工作区里，没有设置任何变量" >&2
  unset _svp_dir
  return 1 2>/dev/null || exit 1
fi

export SVP_ROOT="$_svp_dir"
unset _svp_dir

# OpenFilm：设置、服务连接、日志、库缓存
export OPENFILM_HOME="$SVP_ROOT/.local/openfilm"
# OpenFilm：没指定位置时的项目目录、导出目录、「保存」的片段、用户自己的 skill
# （不设的话会落到 ~/Videos/OpenFilm（Windows/Linux）或 ~/Movies/OpenFilm（macOS）和桌面）
export OPENFILM_LIBRARY="$SVP_ROOT/runs"
export OPENFILM_EXPORTS="$SVP_ROOT/runs"
export OPENFILM_SAVED="$SVP_ROOT/.local/openfilm-user/saved"
export OPENFILM_SKILLS="$SVP_ROOT/.local/openfilm-user/skills"

# rea-video：模型、它自己的记忆文件
export REA_VIDEO_MODELS="$SVP_ROOT/.local/rea-video/models"
export REA_VIDEO_HOME="$SVP_ROOT/.local/rea-video/home"

# SkillHub（工作区局部 CLI）与前置寻源三技能（douyin / maxhub-xhs / wechat）本地密钥隔离
export SVP_SKILLHUB_HOME="$SVP_ROOT/.local/skillhub/home"
export SKILLHUB_CONFIG_PATH="$SVP_SKILLHUB_HOME/.skillhub/config.json"
export SKILLHUB_SKIP_SELF_UPGRADE=1
export SKILLHUB_SKIP_WORKSPACE_SKILLS=1
export SVP_SKILLHUB="$SVP_ROOT/.local/skillhub/bin/skillhub"
export SVP_MAXHUB_HOME="$SVP_ROOT/.local/maxhub"
if [ -z "${MAXHUB_API_KEY:-}" ] && [ -s "$SVP_MAXHUB_HOME/api_key" ]; then
  _svp_mh_key="$(tr -d '\r\n ' < "$SVP_MAXHUB_HOME/api_key")"
  if [ -n "$_svp_mh_key" ]; then
    export MAXHUB_API_KEY="$_svp_mh_key"
  fi
  unset _svp_mh_key
fi
if [ -n "${MAXHUB_API_KEY:-}" ] && [ -z "${maxhub_auth_header:-}" ]; then
  export maxhub_auth_header="Authorization: Bearer $MAXHUB_API_KEY"
fi

# 浏览器内核：OpenFilm 渲染与新闻页抓图/封面截图共用（按需启用 CreatorHub 时亦共用）
export PLAYWRIGHT_BROWSERS_PATH="$SVP_ROOT/browsers/ms-playwright"

# 包管理器的下载缓存与 Python UTF-8 编码统一（防止 Windows GBK 控制台报编码错误）
export npm_config_cache="$SVP_ROOT/.local/npm-cache"
export PIP_CACHE_DIR="$SVP_ROOT/.local/pip-cache"
export PYTHONUTF8=1
export PYTHONIOENCODING="utf-8"

# 工作区跨平台命令入口变量（自动适配 Windows Scripts/*.exe 与 macOS/Linux bin/*，避免误调系统 Python）
if [ -x "$SVP_ROOT/rea-video/.venv/Scripts/python.exe" ]; then
  export SVP_PYTHON="$SVP_ROOT/rea-video/.venv/Scripts/python.exe"
elif [ -x "$SVP_ROOT/rea-video/.venv/bin/python" ]; then
  export SVP_PYTHON="$SVP_ROOT/rea-video/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  export SVP_PYTHON="python3"
else
  export SVP_PYTHON="python"
fi

if [ -x "$SVP_ROOT/rea-video/.venv/Scripts/python.exe" ]; then
  # Windows 下优先通过工作区脚本包装器调用 `python.exe -m rea_video`，避开 pip 重新生成的未签名 `rea-video.exe` 被应用程序控制策略拦截
  export SVP_REA_VIDEO="$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/rea-video-cli"
elif [ -x "$SVP_ROOT/rea-video/.venv/bin/rea-video" ]; then
  export SVP_REA_VIDEO="$SVP_ROOT/rea-video/.venv/bin/rea-video"
else
  export SVP_REA_VIDEO="$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/rea-video-cli"
fi

# Python 自动 GPU 推理钩子（自动预加载虚拟环境内 CUDA/cuDNN 并将 ONNX Runtime 提升至 CUDA/DirectML，不改动配套仓库源码）
_svp_py_gpu="$SVP_ROOT/.agents/skills/short-video-pipeline/scripts/py_gpu_site"
if _svp_py_gpu_win="$(cd "$_svp_py_gpu" && pwd -W 2>/dev/null)"; then
  case ";${PYTHONPATH:-};" in
    *";$_svp_py_gpu_win;"*) ;;
    *) export PYTHONPATH="$_svp_py_gpu_win${PYTHONPATH:+;$PYTHONPATH}" ;;
  esac
  unset _svp_py_gpu_win
else
  case ":${PYTHONPATH:-}:" in
    *":$_svp_py_gpu:"*) ;;
    *) export PYTHONPATH="$_svp_py_gpu${PYTHONPATH:+:$PYTHONPATH}" ;;
  esac
fi
unset _svp_py_gpu

# 仅在当前 shell 会话中把工作区的 node_modules/.bin 与 .local/skillhub/bin 放到 PATH 最前，
# 避免直接执行 openfilm / skillhub 时误命中工作区外的全局版本（不改动任何 shell 配置文件）。
for _svp_bin in "$SVP_ROOT/.local/skillhub/bin" "$SVP_ROOT/node_modules/.bin"; do
  case ":$PATH:" in
    *":$_svp_bin:"*) ;;
    *) export PATH="$_svp_bin:$PATH" ;;
  esac
done
unset _svp_bin

mkdir -p "$OPENFILM_HOME" "$OPENFILM_SAVED" "$OPENFILM_SKILLS" \
  "$REA_VIDEO_MODELS" "$REA_VIDEO_HOME" \
  "$SVP_SKILLHUB_HOME/.skillhub" "$SVP_MAXHUB_HOME" \
  "$PLAYWRIGHT_BROWSERS_PATH" "$npm_config_cache" "$PIP_CACHE_DIR" "$SVP_ROOT/runs"
