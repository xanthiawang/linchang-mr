# 临场 MR+AI

用说话和双手改变混合现实游戏的原型。玩家说一句话，游戏里就出现新的道具、规则或一整个故事，道具有真的功能，能拿在手里用。

![拿着手枪对准训练假人](docs/images/stuck_3_aim.jpg)

## 马上试玩

用电脑上的 Chrome 打开 https://xanthiawang.github.io/linchang-mr/ ，不用安装。选鼠标就能玩，想用手就打开摄像头。手部识别在浏览器里完成，画面不离开你的电脑。说话由 Chrome 识别，声音会送到 Google，不愿意的话可以打字。

网页版没有语言模型，只听得懂固定的说法，故事从 21 个做好的里面挑。完整版要在自己的 Mac 上运行。

## 现在能做什么

- 说「我想要一把手枪」，手枪飘到手边，小机器人会告诉你怎么拿、怎么用。
- 道具按自己的样子启动。枪扣食指，铃铛摇一摇，魔法棒挥一下，喇叭举到嘴边，帽子举到头上。
- 说「每次我握拳，就来一个星星」，游戏规则当场改变，剧情也跟着变。
- 说「帮小熊守住蜂蜜」「护送小企鹅回家」，大约半分钟做出一个有角色、有剧情、有结局的小世界。
- 小机器人小临听得懂话，会搬东西、答疑问，也会在规则改了以后自己先试玩一遍。

| 守住蜂蜜 | 护送小企鹅 | 靠线索找东西 |
|---|---|---|
| ![守住](docs/images/kind_guard_1_wave.jpg) | ![护送](docs/images/kind_escort_1_walk.jpg) | ![解谜](docs/images/kind_riddle_1_clues.jpg) |

## 走到哪一步

浏览器里的模拟房间可以玩，用鼠标、键盘，或者用摄像头加麦克风。Codex 和 Claude 各当了一次第一次来玩的人，它们提的主要问题已经改掉。Unity 插件写好了并通过编译，还没有在 Unity 和 PICO 头显上运行过。语言模型、语音识别、自然人声和三维建模都在本机运行，画图用 Codex。

## 怎么打开完整版

需要一台 Apple 芯片的 Mac、Ollama 和 qwen3:14b。双击「启动MR模拟房间.command」，浏览器会打开 http://127.0.0.1:8795/sim/ 。这个地址只在运行服务的电脑上有效。

## 目录

| 位置 | 内容 |
|---|---|
| [mr_plugin](mr_plugin/README.md) | 插件、本机服务、模拟房间、全部检查和结果 |
| mr_plugin/sdk/com.linchang.sdk | 给游戏接入的 Unity 包 |
| mr_plugin/service | 听懂话、做规则、编故事、做模型的服务 |
| mr_plugin/sim | 浏览器里的模拟房间 |
| mr_plugin/web | 把模拟房间做成不用安装的网页 |
| codeworld/assets | 三维模型库，用图片生成 |
| thirdparty_game/props | 同一批模型，头显用的格式 |

借用的开源代码和许可写在 [THIRD_PARTY.md](mr_plugin/THIRD_PARTY.md)。
