#!/bin/sh
# 临场 MR+AI：在你自己的电脑上运行一个语言模型，让网页能现编故事、现配道具的功能。Mac 和 Linux 用这一份，Windows 用 start.ps1。
# 用法：curl -fsSL https://xanthiawang.github.io/linchang-mr/start.sh | sh
# 它做四件事：看电脑带不带得动；没有 Ollama 就用官方脚本装上；下载大模型 qwen3:14b，9.3 GB；开一个只有这个网页能用的服务，关掉窗口就停。网页没开着就替你打开。
# 不改系统设置，不开机启动，不上传任何东西。以后再玩，运行同一行就行，已经下载的不会再下。
main() {
  set -eu
  PAGE=https://xanthiawang.github.io; PORT=28434; HERE=127.0.0.1:$PORT
  say() { printf '%s\n' "$*"; }
  stop() { say ''; say "没有装成：$*"; exit 1; }
  number() { case "$1" in ''|*[!0-9]*) echo 0 ;; *) echo "$1" ;; esac; }

  # ---------- 电脑带不带得动 ----------
  MODEL=qwen3:14b; SIZE='9.3 GB'; ROOM=12; SYSTEM=$(uname -s); SLOW=''
  if [ "$SYSTEM" = Darwin ]; then
    MEMORY=$(($(sysctl -n hw.memsize) / 1073741824)); [ "$MEMORY" -ge 24 ] || SLOW=1; [ "$(uname -m)" = arm64 ] || SLOW=1
  elif [ "$SYSTEM" = Linux ]; then
    MEMORY=$(awk '/MemTotal/ {printf "%d", ($2 + 524288) / 1048576}' /proc/meminfo); CARD=$(number "$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)"); [ "$CARD" -ge 11500 ] && MEMORY=99 || SLOW=1
  else stop "这份脚本只管 Mac 和 Linux。Windows 请看网页上的另一行。"; fi
  [ "$MEMORY" -ge 15 ] || stop "这台电脑只有 ${MEMORY} GB 内存，带不动大模型。不装也能玩，故事从做好的里面挑。"

  # ---------- 已经开着就不用再开 ----------
  if curl -fsS -m 2 "http://$HERE/api/tags" 2>/dev/null | grep -q "\"$MODEL\""; then say '大模型已经开着了，回到网页就行。'; exit 0; fi

  # ---------- Ollama ----------
  find_ollama() { command -v ollama 2>/dev/null || { [ -x /Applications/Ollama.app/Contents/Resources/ollama ] && echo /Applications/Ollama.app/Contents/Resources/ollama; } || true; }
  OLLAMA=$(find_ollama); HAVE=''; [ -n "$OLLAMA" ] && HAVE=$(ls "${OLLAMA_MODELS:-$HOME/.ollama/models}/manifests/registry.ollama.ai/library/${MODEL%%:*}/${MODEL##*:}" 2>/dev/null || true)
  [ -z "$SLOW" ] || say '这台电脑跑大模型会比较慢，编一个故事可能要几分钟。'
  if [ -z "$HAVE" ]; then
    FREE=$(df -Pk "$HOME" | awk 'NR==2 {printf "%d", $4 / 1048576}'); [ "$FREE" -ge "$ROOM" ] || stop "硬盘只剩 ${FREE} GB，至少要 ${ROOM} GB。"
    say "开始装。大模型 ${MODEL} 有 ${SIZE}，只下这一次。不想装了就按 Control 加 C。"
  fi
  if [ -z "$OLLAMA" ]; then say '先装 Ollama，运行大模型的免费软件，用它官方的安装脚本。'; curl -fsSL https://ollama.com/install.sh | sh || stop 'Ollama 没有装上。可以去 https://ollama.com/download 自己下载，装好再运行这一行。'; OLLAMA=$(find_ollama); [ -n "$OLLAMA" ] || stop '装好了却找不到 Ollama，关掉这个窗口重开一个再试。'; fi

  # ---------- 开服务，只让这个网页用 ----------
  LOG=$(mktemp); OLLAMA_HOST=$HERE OLLAMA_ORIGINS=$PAGE "$OLLAMA" serve > "$LOG" 2>&1 & SERVER=$!
  trap 'kill $SERVER 2>/dev/null; rm -f "$LOG"' EXIT; trap 'exit 0' INT TERM HUP
  N=0; until curl -fsS -m 2 "http://$HERE/api/version" >/dev/null 2>&1; do N=$((N + 1)); kill -0 $SERVER 2>/dev/null && [ $N -lt 60 ] || { tail -3 "$LOG"; grep -q 'in use' "$LOG" && stop "别的程序占着 $PORT 端口。关掉它，或者重启电脑再试。"; stop '服务没有开起来。'; }; sleep 0.5; done
  curl -fsS "http://$HERE/api/tags" | grep -q "\"$MODEL\"" || OLLAMA_HOST=$HERE "$OLLAMA" pull "$MODEL" || stop '模型没有下载完。再运行一次，会接着下。'

  say ''; say '好了，大模型开着。'; say '玩的时候别关这个窗口。不玩了，按 Control 加 C 或者关掉窗口。'
  # 网页开着的话，几秒内就会来问有哪些模型。等不到，说明网页没开，替你打开。
  if [ "${LINCHANG_OPEN:-1}" = 1 ]; then
    asked() { grep -c '"/api/tags"' "$LOG" || true; }; BEFORE=$(asked); N=0; until [ "$(asked)" -gt "$BEFORE" ] || [ $N -ge 8 ]; do N=$((N + 1)); sleep 1; done
    if [ $N -ge 8 ]; then say "正在打开网页 $PAGE/linchang-mr/"; if [ "$SYSTEM" = Darwin ]; then open "$PAGE/linchang-mr/#ready"; else xdg-open "$PAGE/linchang-mr/#ready" >/dev/null 2>&1 || true; fi; fi
  fi
  wait $SERVER || true
}
main
