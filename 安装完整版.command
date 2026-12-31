#!/bin/zsh
# 临场 MR+AI 完整版的安装。只给苹果芯片的 Mac 用，要 24 GB 以上内存。别的电脑请用网页版接上自己的大模型，见 README。
# 用法：git clone https://github.com/xanthiawang/linchang-mr && cd linchang-mr && zsh 安装完整版.command
# 东西都装在这个文件夹里，另外两样装在系统的老地方：Ollama 和它的模型，以及语音识别的模型。可以反复运行，装过的会跳过。
set -e; cd "${0:A:h}"
say() { print -r -- "$*" }; stop() { say ''; say "没有装完：$*"; exit 1 }
ask() { [ "${LINCHANG_YES:-}" = 1 ] && return 0; local a; read -r "a?$1 继续就按回车，不要就输入 n：" < /dev/tty || return 1; [[ "$a" != [nN]* ]] }

[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || stop '完整版要苹果芯片的 Mac。别的电脑请用网页版。'
MEMORY=$(($(sysctl -n hw.memsize) / 1073741824)); [ $MEMORY -ge 24 ] || say "这台 Mac 有 ${MEMORY} GB 内存，建议 24 GB 以上，回答可能很慢。"
xcode-select -p >/dev/null 2>&1 || { xcode-select --install 2>/dev/null || true; stop '先装苹果的命令行工具，窗口已经弹出来了。装好再运行一次。'; }

WHISPER=$(sed -n "s/^WHISPER = '\(.*\)'/\1/p" codeworld/asr.py); HEARD=~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo/snapshots/$WHISPER; MODEL=qwen3:14b
OLLAMA=$(command -v ollama || true); [ -n "$OLLAMA" ] || { [ -x /Applications/Ollama.app/Contents/Resources/ollama ] && OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama; } || true
NEED=(); NEW=0
[ -n "$OLLAMA" ] || NEED+=('Ollama，运行大模型的免费软件')
[ -e ~/.ollama/models/manifests/registry.ollama.ai/library/qwen3/14b ] || { NEED+=('大模型 qwen3:14b，9.3 GB'); NEW=$((NEW + 10)) }
[ -d $HEARD ] || { NEED+=('语音识别模型 whisper-large-v3-turbo，1.6 GB'); NEW=$((NEW + 2)) }
[ -x .asr/bin/python ] || { NEED+=('Python 3.12 和运行库，装好约 1.1 GB'); NEW=$((NEW + 2)) }
[ -d node_modules/three/build ] || NEED+=('three.js，装好 22 MB')
if [ $#NEED -gt 0 ]; then
  say '要装的东西：'; for n in $NEED; do say "  $n"; done
  FREE=$(df -Pk "$HOME" | awk 'NR==2 {printf "%d", $4 / 1048576}'); [ $FREE -ge $((NEW + 5)) ] || stop "硬盘只剩 ${FREE} GB，至少要 $((NEW + 5)) GB。"
  ask '' || { say '好，什么都没有动。'; exit 0 }
fi

# ---------- Python 和运行库 ----------
python_in() {                                              # python_in 文件夹 要装的东西…
  local d=$1; shift; export PATH="$HOME/.local/bin:$PATH"
  if ! command -v uv >/dev/null; then say '装 uv，用来装 Python，用它官方的安装脚本。'; curl -LsSf https://astral.sh/uv/install.sh | sh || stop 'uv 没有装上，看看网络。'; fi
  [ -x $d/bin/python ] || uv venv -q --python 3.12 $d; uv pip install -q --python $d/bin/python "$@" || { rm -rf $d; stop '运行库没有装完，看看网络，再运行一次。'; }
}
[ -x .asr/bin/python ] || { say '装 Python 和运行库。'; python_in .asr -r requirements.txt }

# ---------- three.js ----------
if [ ! -d node_modules/three/build ]; then
  say '装 three.js。'; T=$(mktemp -d); curl -fsSL -o $T/three.tgz ${LINCHANG_THREE:-https://registry.npmjs.org/three/-/three-0.186.0.tgz} && tar -xzf $T/three.tgz -C $T && mkdir -p node_modules && mv $T/package node_modules/three || stop 'three.js 没有下载下来，再运行一次。'; rm -rf $T
fi

# ---------- 模型 ----------
curl -fsS -m 8 -o /dev/null https://huggingface.co 2>/dev/null || export HF_ENDPOINT=https://hf-mirror.com      # 国内常连不上
[ -d $HEARD ] || { say '下载语音识别模型。'; .asr/bin/hf download mlx-community/whisper-large-v3-turbo --revision $WHISPER >/dev/null || stop '语音识别模型没有下载完，再运行一次会接着下。' }
if [ -z "$OLLAMA" ]; then say '装 Ollama。'; curl -fsSL https://ollama.com/install.sh | sh || stop 'Ollama 没有装上，可以去 https://ollama.com/download 自己下载。'; OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama; fi
curl -fsS -m 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1 || { open -a Ollama; for i in {1..60}; do sleep 0.5; curl -fsS -m 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break; done }
"$OLLAMA" list 2>/dev/null | grep -q "^$MODEL" || "$OLLAMA" pull $MODEL || stop '大模型没有下载完，再运行一次会接着下。'

# ---------- 自然人声，可以不装 ----------
if [ ! -f local/tts_model/model.safetensors ] && [ "${LINCHANG_VOICE:-ask}" != 0 ]; then
  say '还可以装自然人声 Qwen3-TTS，3.4 GB。不装就用 Mac 自带的声音。'
  if ask ''; then python_in .tts mlx-audio==0.6.13; .asr/bin/hf download mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit --local-dir local/tts_model >/dev/null || say '人声模型没有下载完，先用自带的声音。再运行一次会接着下。'; fi
fi

say ''; say '装好了。以后双击「启动MR模拟房间.command」就能玩。'
say '当场画图和做立体模型还要另外装 Codex 和 TRELLIS.2，没有也能玩，新东西先用简单形状。'
[ "${LINCHANG_START:-1}" = 0 ] || exec zsh 启动MR模拟房间.command
