#!/bin/zsh
# 临场 MR 插件的 AI 服务。默认只允许本机连接；头显在同一个局域网时，改用下面带 --lan 的那一行。
cd "${0:A:h}"
curl -fsS --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 || open -a Ollama
exec .asr/bin/python -u mr_plugin/service/linchang_service.py
# exec .asr/bin/python -u mr_plugin/service/linchang_service.py --lan
