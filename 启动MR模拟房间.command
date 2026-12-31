#!/bin/zsh
# 临场 MR 模拟房间：用浏览器代替头显，鼠标代替手柄射线。服务没在运行时先启动它，然后打开页面。
cd "${0:A:h}"
[ -x .asr/bin/python ] || { echo '还没有安装。先运行 zsh 安装完整版.command'; exit 1 }
curl -fsS --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 || open -a Ollama
# 手势识别的小程序第一次用时编译，约 5 秒。
[ -x local/bin/handpose ] || { mkdir -p local/bin; swiftc -O mr_plugin/service/handpose.swift -o local/bin/handpose; }
if ! curl -fsS --max-time 1 http://127.0.0.1:8795/sim/ >/dev/null 2>&1; then
  echo '正在启动，好了会自动打开网页。刚装好的第一次要等一分钟左右，以后约十秒。'
  (for i in {1..240}; do sleep 1; curl -fsS --max-time 1 http://127.0.0.1:8795/sim/ >/dev/null 2>&1 && { open http://127.0.0.1:8795/sim/; break }; done) &
  exec .asr/bin/python -u mr_plugin/service/linchang_service.py
fi
open http://127.0.0.1:8795/sim/
