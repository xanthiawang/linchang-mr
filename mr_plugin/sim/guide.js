// What the player is told aloud about things: that a new thing is there, how to take it, how it is used. A player with a headset on, or with both hands in front of
// a camera, does not read panels. Only words; the C# twin is Runtime/LinchangGuide.cs. No Three.js in here.
export const Guide = {
  // How a thing is taken and used without hands: with keys in the simulator, by pointing and clicking on the web page (sim.js changes these there). press may be a function
  // of the short way of starting, 扣食指 and so on.
  button: '对准它按 F 键，就能拿起来。', press: '拿着它按 F 键',
  // How service/powers.py says it in short, and how it is explained.
  ways: [['扣食指', '食指伸直再扣回来'], ['摇一摇', '拿着它左右摇一摇'], ['挥一下', '拿着它用力挥一下'], ['举到嘴边', '把它举到嘴边'], ['送到嘴边', '把它送到嘴边'], ['戴到头上', '把它举到头上'], ['贴到胸前', '把它贴到胸前'], ['松开再握紧', '手张开，再握紧']],
  // How one gets rid of it again.
  away: '不想要了就甩出去，想放下就停在桌子上松手。',
  // hands: the player uses bare hands. Otherwise keys (simulator) or a controller (headset).
  take(hands, button = Guide.button) { return hands ? '张开手盖住它，再握拳，就拿起来了。' : button; },
  // tells is put together by service/powers.py: 扣食指发射，打中的会冻住；摇一摇，附近的会睡着
  use(tells, hands, press = Guide.press) {
    if (!tells) return '';
    return tells.split('；').map(t => { for (const [short, long] of Guide.ways) if (t.startsWith(short)) { const by = hands ? long : typeof press === 'function' ? press(short) : press, rest = t.slice(short.length); return by + (/^(，|就)/.test(rest) ? '' : '就') + rest; } return t; }).join('；').replace(/[。；]*$/, '') + '。';
  },
  arrived(name, many, hands, lesson, button) { return `${name}来了，就在你面前。` + (lesson ? Guide.take(hands, button) : ''); },
  usage(name, tells, hands, press) { return `${name}的用法是，${Guide.use(tells, hands, press)}`; },
  eat(name, hands = true) { if (!hands) return `${name}可以${/水|汁|茶|酒|奶|咖啡|汤|药|可乐|饮料/.test(name) ? '喝' : '吃'}，拿着它再点一下就行。`; return `${name}可以${/水|汁|茶|酒|奶|咖啡|汤|药|可乐|饮料/.test(name) ? '喝' : '吃'}，把它送到嘴边就行。`; },
  plain(name) { return `${name}没有特别的功能，可以拿着，也可以扔出去。`; },
  hello(name) { return `你好，我是${name}，这里的帮手。你直接说话，我就能听见。想要什么就告诉我，我来变给你。`; },
  robot(name) { return `我是${name}，这里的帮手。我能变出东西，教你怎么用，帮你搬东西，还会讲故事。你不用拿我，直接跟我说话就行。`; },
  // Where something is, seen by the player: degrees to the left of straight ahead, from -180 to 180.
  side(left) { const k = Math.abs(left); return k < 25 ? '正前方' : k > 140 ? '身后' : (left > 0 ? '左' : '右') + (k < 70 ? '前方' : '边'); },
  // covers: a webcam does not see where a hand points, so the hand is held in front of what it means. A headset sees it.
  aim(covers) { return covers ? '瞄准的办法是把手移到目标前面，手挡住谁就对准谁，会有一个红点' : '瞄准的办法是用拿着它的那只手指向目标，会有一个红点，变绿就对准了'; },
  hit(tells) { return `打中了，${/冻/.test(tells || '') ? '它冻住了' : '有效果了'}。`; },
  missed(covers) { return covers ? '没打中。把手移到它前面，看到绿点再来。' : '没打中。让红点落在它身上，变绿了再来。'; },
  making: '样子还在做，要几分钟，现在就能用。',
  board(name) { return `你好，我是${name}，这里的帮手。你左手边有一块板子，用食指点上面的话，我就照做。`; },
  deaf: '我听不到你说话。用食指点左手边板子上的话，我就照做。',
  blind: '我没看到你的手。放下手柄，把两只手举到眼前。还是不行的话，去头显的设置里打开手势追踪。',
  noCamera: '你好，我是沐沐，这里的帮手。想要什么，点下面的话，或者自己打一句。东西来了，点一下就能拿。',
  // what one can do now, by how the player is understood: spoken to, by the board of the headset, or by the page
  free: { say: '想要什么就告诉我，比如，来一把冰冻枪。也可以说，讲一个海盗的故事。', board: '想要什么，就用食指点板子上的话。想玩故事，点一下换一页。', page: '想要什么，点下面的话，或者自己打一句。想玩故事，点一下换一页。' },
  over: { say: '这个故事讲完了。想再来一个，就说，讲一个故事。', board: '这个故事讲完了。点再来一次能重玩，点结束故事就回到房间。', page: '这个故事讲完了。点再来一次能重玩，点结束故事就回到房间。' },
  escort(gate) { return `点一下${gate}，它就会走过去。路上谁来捣乱，就点谁。`; }, missedClick: '没打中。点在它身上再来一次。', stolen: '哎呀，被拿走了一次。', lost: '大模型没有开着。把终端里那一行再运行一次，我就又能现编了。',
  after: { say: ['没关系，说，再来一次，就能重玩。', '故事讲完了。想再玩就说，再来一次，或者，讲一个新故事。'], touch: ['没关系，点再来一次，就能重玩。', '故事讲完了。点再来一次能重玩，点结束故事就回到房间。'] }, nobody: '附近没有人，走近一点再试试。',
  did: { freeze: '冻住了', grow: '变了大小', spin: '转起圈来了', sleep: '睡着了', dance: '跳起舞来了', scare: '吓跑了' }, you: { jump: '你跳了一下。', float: '你飘起来了。', fast: '你跑得更快了。', size: '你变了大小。' }
};
