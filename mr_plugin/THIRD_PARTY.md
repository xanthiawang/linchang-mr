同伴的四个机制移植自 Lumine 2，来源是 https://github.com/LumineResearch/Lumine2 ，版本 0faaf2ad8dc688fd5b193726e64d4433900103c0，许可是 Apache License 2.0，版权归 Lumine 2 contributors，2026 年。许可全文见 https://www.apache.org/licenses/LICENSE-2.0 。

| 这里的代码 | 来源文件 | 改了什么 |
|---|---|---|
| Memory，CompanionMemory | server/sash/protocol/reasoning_history.py | 用 JavaScript 和 C# 重写。图片换成房间里发生的事。清掉最近记录以前，先把这一轮计划的结果写进那一轮 |
| Latency，CompanionLatency | client/lumine2_client/env/action_continuity.py | 用 JavaScript 和 C# 重写，计算方法不变。用来决定要不要先说一句「我想想」 |
| reply，begin，update | client/lumine2_client/env/action_continuity.py，client/lumine2_client/run.py | 只取做法。新计划的第一步和正在做的一样就不停手，过时的回答丢弃，计划里有一步做不到就整份退回。原来连错五次清记忆，这里是三次 |
| Guard，CompanionGuard | client/lumine2_client/env/mouse_guard.py | 只取做法。原来是玩家动鼠标就让出全部控制，这里是玩家伸手去拿哪一件就让出哪一件，时长同样是 0.75 秒 |

没有使用 Lumine 2 的模型权重、数据和显卡程序。

自己出题、自己玩、自己打分的做法来自 SIMA 2 的论文，arXiv 2512.04797。只取做法，没有使用它的代码，它的代码也没有公开。

网页版另外用到下面这些，都没有改动过。

| 名称 | 用来做什么 | 版本 | 许可 | 放在哪里 |
|---|---|---|---|---|
| MediaPipe Tasks Vision，HandLandmarker 和 BlazeFace 模型 | 在浏览器里找手和脸 | 0.10.21 | Apache License 2.0 | 网页的 eyes 文件夹 |
| Pyodide | 在浏览器里运行 Python | 314.0.8 | Mozilla Public License 2.0 | 网页的 pyodide 文件夹，备用的从 cdn.jsdelivr.net 下载 |
| three.js | 画三维画面 | 0.186.0 | MIT | 网页的 sim/three 文件夹 |

自然人声用 Qwen3-TTS 1.7B CustomVoice 的 8 bit 版本，许可是 Apache License 2.0，由 mlx-audio 0.6.13 运行，它的许可是 MIT。模型不在仓库里，网页里的声音文件是用它读出来的。
