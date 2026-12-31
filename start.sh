#!/bin/sh
# 临场 MR+AI：在你自己的电脑上运行一个语言模型，让网页能现编故事、现配道具的功能。Mac 和 Linux 用这一份，Windows 用 start.ps1。
# 用法：curl -fsSL https://xanthiawang.github.io/linchang-mr/start.sh | sh
# 它做四件事：看电脑的内存够用哪个模型；没有 Ollama 就用官方脚本装上；下载模型；开一个只有这个网页能用的服务，关掉窗口就停。
# 不改系统设置，不开机启动，不上传任何东西。以后再玩，运行同一行就行，已经下载的不会再下。
main() {
  set -eu
  PAGE=https://xanthiawang.github.io; PORT=28434; HERE=127.0.0.1:$PORT
  say() { printf '%s\n' "$*"; }
  stop() { say ''; say "没有装成：$*"; exit 1; }
  number() { case "$1" in ''|*[!0-9]*) echo 0 ;; *) echo "$1" ;; esac; }

  # ---------- 用哪个模型 ----------
  SYSTEM=$(uname -s); CHIP=$(uname -m); SLOW=''
  if [ "$SYSTEM" = Darwin ]; then
    MEMORY=$(($(sysctl -n hw.memsize) / 1073741824)); BIG=24; SMALL=16; WHAT="${MEMORY} GB 内存"
    [ "$CHIP" = arm64 ] || SLOW='这台 Mac 不是苹果芯片，回答会很慢。'
  elif [ "$SYSTEM" = Linux ]; then
    MEMORY=$(number "$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)"); MEMORY=$(((MEMORY + 512) / 1024)); BIG=12; SMALL=8; WHAT="${MEMORY} GB 显存"
    if [ "$MEMORY" -lt "$SMALL" ]; then MEMORY=$(awk '/MemTotal/ {printf "%d", ($2 + 524288) / 1048576}' /proc/meminfo); BIG=999; SMALL=15; WHAT="${MEMORY} GB 内存"; SLOW='没有找到够大的英伟达显卡，回答会很慢。'; fi
  else stop "这份脚本只管 Mac 和 Linux。Windows 请看网页上的另一行。"; fi
  if [ -n "${LINCHANG_MODEL:-}" ]; then MODEL=$LINCHANG_MODEL
  elif [ "$MEMORY" -ge "$BIG" ]; then MODEL=qwen3:14b
  elif [ "$MEMORY" -ge "$SMALL" ]; then MODEL=qwen3:8b
  else stop "这台电脑是 ${WHAT}，带不动合适的模型。网页的基础玩法不需要模型，照样能玩。"; fi
  case "$MODEL" in qwen3:14b) SIZE='9.3 GB'; ROOM=12 ;; qwen3:8b) SIZE='5.2 GB'; ROOM=8 ;; *) SIZE='几 GB'; ROOM=12 ;; esac

  # ---------- 已经开着就不用再开 ----------
  if curl -fsS -m 2 "http://$HERE/api/tags" 2>/dev/null | grep -q '"qwen3'; then say '大模型已经开着了。回到网页，点「接上我的大模型」。'; exit 0; fi

  # ---------- Ollama ----------
  find_ollama() { command -v ollama 2>/dev/null || { [ -x /Applications/Ollama.app/Contents/Resources/ollama ] && echo /Applications/Ollama.app/Contents/Resources/ollama; } || true; }
  OLLAMA=$(find_ollama); HAVE=''; [ -n "$OLLAMA" ] && HAVE=$(ls "${OLLAMA_MODELS:-$HOME/.ollama/models}/manifests/registry.ollama.ai/library/${MODEL%%:*}/${MODEL##*:}" 2>/dev/null || true)
  say "这台电脑：${WHAT}。合适的模型：${MODEL}。"; [ -z "$SLOW" ] || say "$SLOW"
  [ "$MODEL" != qwen3:8b ] || say '小一号的模型编出来的故事会差一些，有时编不成，网页会换一个做好的。'
  if [ -z "$OLLAMA" ] || [ -z "$HAVE" ]; then
    [ -n "$OLLAMA" ] || say '要装：Ollama，运行大模型的免费软件，用它官方的安装脚本。'
    if [ -z "$HAVE" ]; then
      say "要下载：${MODEL}，${SIZE}，只下一次。"
      FREE=$(df -Pk "$HOME" | awk 'NR==2 {printf "%d", $4 / 1048576}'); [ "$FREE" -ge "$ROOM" ] || stop "硬盘只剩 ${FREE} GB，至少要 ${ROOM} GB。"
    fi
    if [ "${LINCHANG_YES:-}" != 1 ]; then
      ( : < /dev/tty ) 2>/dev/null || stop '这里不能回答问题。确定要装，就在命令前加上 LINCHANG_YES=1 再运行。'
      printf '继续就按回车，不要就输入 n：'; read -r ANSWER < /dev/tty || ANSWER=n; case "$ANSWER" in n*|N*) say '好，什么都没有动。'; exit 0 ;; esac
    fi
  fi
  if [ -z "$OLLAMA" ]; then curl -fsSL https://ollama.com/install.sh | sh || stop 'Ollama 没有装上。可以去 https://ollama.com/download 自己下载，装好再运行这一行。'; OLLAMA=$(find_ollama); [ -n "$OLLAMA" ] || stop '装好了却找不到 Ollama，关掉这个窗口重开一个再试。'; fi

  # ---------- 开服务，只让这个网页用 ----------
  LOG=$(mktemp); OLLAMA_HOST=$HERE OLLAMA_ORIGINS=$PAGE "$OLLAMA" serve > "$LOG" 2>&1 & SERVER=$!
  trap 'kill $SERVER 2>/dev/null; rm -f "$LOG"' EXIT; trap 'exit 0' INT TERM HUP
  N=0; until curl -fsS -m 2 "http://$HERE/api/version" >/dev/null 2>&1; do N=$((N + 1)); kill -0 $SERVER 2>/dev/null && [ $N -lt 60 ] || { tail -3 "$LOG"; grep -q 'in use' "$LOG" && stop "别的程序占着 $PORT 端口。关掉它，或者重启电脑再试。"; stop '服务没有开起来。'; }; sleep 0.5; done
  curl -fsS "http://$HERE/api/tags" | grep -q "\"$MODEL\"" || OLLAMA_HOST=$HERE "$OLLAMA" pull "$MODEL" || stop '模型没有下载完。再运行一次，会接着下。'

  say ''; say '好了，大模型开着。'; say "回到网页 $PAGE/linchang-mr/ ，点「接上我的大模型」，浏览器问要不要允许时选允许。"; say '玩的时候别关这个窗口。不玩了，按 Control 加 C 或者关掉窗口。'
  wait $SERVER || true
}
main
