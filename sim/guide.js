// What the player is told aloud about things: that a new thing is there, how to take it, how it is used. A player with a headset on, or with both hands in front of
// a camera, does not read panels. Only words; the C# twin is Runtime/LinchangGuide.cs. No Three.js in here.
export const Guide = {
  // How service/powers.py says it in short, and how it is explained.
  ways: [['扣食指', '食指伸直再扣回来'], ['摇一摇', '拿着它左右摇一摇'], ['挥一下', '拿着它用力挥一下'], ['举到嘴边', '把它举到嘴边'], ['送到嘴边', '把它送到嘴边'], ['戴到头上', '把它举到头上'], ['贴到胸前', '把它贴到胸前'], ['松开再握紧', '手张开，再握紧']],
  // How one gets rid of it again.
  away: '不想要了就甩出去，想放下就停在桌子上松手。',
  // hands: the player uses bare hands. Otherwise keys (simulator) or a controller (headset).
  take(hands, button = '对准它按 F 键，就能拿起来。') { return hands ? '张开手盖住它，再握拳，就拿起来了。' : button; },
  // tells is put together by service/powers.py: 扣食指发射，打中的会冻住；摇一摇，附近的会睡着
  use(tells, hands, press = '拿着它按 F 键') {
    if (!tells) return '';
    return tells.split('；').map(t => { for (const [short, long] of Guide.ways) if (t.startsWith(short)) { const by = hands ? long : press, rest = t.slice(short.length); return by + (/^(，|就)/.test(rest) ? '' : '就') + rest; } return t; }).join('；').replace(/[。；]*$/, '') + '。';
  },
  arrived(name, many, hands, lesson, button) { return `${name}来了，就在你面前。` + (lesson ? Guide.take(hands, button) : ''); },
  usage(name, tells, hands, press) { return `${name}的用法是，${Guide.use(tells, hands, press)}`; },
  eat(name) { return `${name}可以${/水|汁|茶|酒|奶|咖啡|汤|药|可乐|饮料/.test(name) ? '喝' : '吃'}，把它送到嘴边就行。`; },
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
  noCamera: '这里用不了摄像头，没关系。想要什么就说，或者打字告诉我，拿东西我来帮你。'
};
