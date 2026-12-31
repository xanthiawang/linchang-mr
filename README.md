# 临场 MR+AI

用说话和双手改变混合现实游戏的原型。玩家说一句话，游戏里就出现新的道具、规则或一整个故事，道具有真的功能，能拿在手里用。

![拿着手枪对准训练假人](docs/images/stuck_3_aim.jpg)

## 马上试玩

用电脑上的 Chrome 打开 https://xanthiawang.github.io/linchang-mr/ ，不用安装。选鼠标就能玩，想用手就打开摄像头。手部识别在浏览器里完成，画面不离开你的电脑。说话由 Chrome 识别，声音会送到 Google，不愿意的话可以打字。

不装任何东西时，网页听得懂常见说法，故事从 21 个做好的里面挑。

## 让它现编故事

想现编故事、要什么道具就有什么功能，就让你自己的电脑来跑大模型。免费，你的话交给自己电脑上的模型，不发到别的大模型那里。用嘴说的话仍然先由 Chrome 识别成文字。

1. 打开终端，粘贴下面这一行，按回车。它会先告诉你要下载多大，你同意了才开始。

Mac 和 Linux 用这一行。

```sh
curl -fsSL https://xanthiawang.github.io/linchang-mr/start.sh | sh
```

Windows 打开 PowerShell，用这一行。

```powershell
irm https://xanthiawang.github.io/linchang-mr/start.ps1 | iex
```

2. 看到「好了，大模型开着」以后，用 Chrome 或 Edge 打开 https://xanthiawang.github.io/linchang-mr/ ，点「接上我的大模型」，浏览器问要不要允许时选允许。
3. 进去说「讲一个会飞的图书馆的故事」，约半分钟编好。

以后再玩，运行同一行，再点一次接上。玩的时候别关终端窗口，关掉就停。

| 你的电脑 | 用哪个模型 | 下载多大 |
|---|---|---|
| 苹果芯片的 Mac，24 GB 以上内存 | qwen3:14b | 9.3 GB |
| 苹果芯片的 Mac，16 GB 内存 | qwen3:8b | 5.2 GB |
| Windows 或 Linux，12 GB 以上显存的英伟达显卡 | qwen3:14b | 9.3 GB |
| Windows 或 Linux，8 GB 显存的英伟达显卡 | qwen3:8b | 5.2 GB |

只在 48 GB 内存的 Mac 上用 qwen3:14b 试过。qwen3:8b、Windows 和 Linux 还没有试过，模型编不成故事时，网页会换一个做好的。

脚本做四件事。看内存够用哪个模型，没有 Ollama 就用它官方的脚本装上，下载模型，开一个只有这个网页能用的服务。它不改系统设置，也不开机启动。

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

完整版多出来的是自然人声，在本机识别说话，以及给头显和 Unity 用的服务。只能装在苹果芯片的 Mac 上，建议 24 GB 以上内存，要留出约 20 GB 硬盘。打开终端，粘贴下面这一行。

```sh
git clone https://github.com/xanthiawang/linchang-mr && cd linchang-mr && zsh 安装完整版.command
```

它会列出要装的东西和大小，你同意了才开始，装好后自动打开游戏。中途断了就再运行一次，会接着装。以后双击「启动MR模拟房间.command」就能玩，刚装好的第一次要等一分钟左右。地址是 http://127.0.0.1:8795/sim/ ，只在这台电脑上有效。

当场画图和做立体模型还要另外装 Codex 和 TRELLIS.2，没有它们也能玩，新东西先用简单形状。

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
