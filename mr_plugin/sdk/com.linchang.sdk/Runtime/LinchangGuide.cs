// What the player is told aloud about things: that a new thing is there, how to take it, how it is used. A player with a headset on does not read panels.
// The C# twin of sim/guide.js. This file does not use UnityEngine, so mr_plugin/world_test/guide.py can compare the two.
using System.Text.RegularExpressions;

namespace Linchang
{
    public static class Guide
    {
        // How service/powers.py says it in short, and how it is explained.
        static readonly string[] Ways = { "扣食指", "食指伸直再扣回来", "摇一摇", "拿着它左右摇一摇", "挥一下", "拿着它用力挥一下", "举到嘴边", "把它举到嘴边", "送到嘴边", "把它送到嘴边", "戴到头上", "把它举到头上", "贴到胸前", "把它贴到胸前", "松开再握紧", "手张开，再握紧" };
        /// How one gets rid of it again.
        public const string Away = "不想要了就甩出去，想放下就停在桌子上松手。";
        public static string Hello(string name) { return "你好，我是" + name + "，这里的帮手。你直接说话，我就能听见。想要什么就告诉我，我来变给你。"; }
        public static string Robot(string name) { return "我是" + name + "，这里的帮手。我能变出东西，教你怎么用，帮你搬东西，还会讲故事。你不用拿我，直接跟我说话就行。"; }
        /// Where something is, seen by the player: degrees to the left of straight ahead, from -180 to 180.
        public static string Side(double left) { double k = System.Math.Abs(left); return k < 25 ? "正前方" : k > 140 ? "身后" : (left > 0 ? "左" : "右") + (k < 70 ? "前方" : "边"); }
        /// covers: a webcam does not see where a hand points, so the hand is held in front of what it means. A headset sees it.
        public static string Aim(bool covers) { return covers ? "瞄准的办法是把手移到目标前面，手挡住谁就对准谁，会有一个红点" : "瞄准的办法是用拿着它的那只手指向目标，会有一个红点，变绿就对准了"; }
        public static string Hit(string tells) { return "打中了，" + ((tells ?? "").Contains("冻") ? "它冻住了" : "有效果了") + "。"; }
        public static string Missed(bool covers) { return covers ? "没打中。把手移到它前面，看到绿点再来。" : "没打中。让红点落在它身上，变绿了再来。"; }
        public const string Making = "样子还在做，要几分钟，现在就能用。";
        /// button: what to say when the player has a controller instead of bare hands.
        public static string Take(bool hands, string button = "对准它按 F 键，就能拿起来。") { return hands ? "张开手盖住它，再握拳，就拿起来了。" : button; }
        /// tells is put together by service/powers.py: 扣食指发射，打中的会冻住
        public static string Use(string tells, bool hands, string press = "拿着它按 F 键")
        {
            if (string.IsNullOrEmpty(tells)) return ""; var parts = tells.Split('；');
            for (int i = 0; i < parts.Length; i++) for (int k = 0; k < Ways.Length; k += 2) if (parts[i].StartsWith(Ways[k])) { string by = hands ? Ways[k + 1] : press, rest = parts[i].Substring(Ways[k].Length); parts[i] = by + (rest.StartsWith("，") || rest.StartsWith("就") ? "" : "就") + rest; break; }
            return Regex.Replace(string.Join("；", parts), "[。；]*$", "") + "。";
        }
        public static string Arrived(string name, bool many, bool hands, bool lesson, string button = "对准它按 F 键，就能拿起来。") { return name + "来了，就在你面前。" + (lesson ? Take(hands, button) : ""); }
        public static string Usage(string name, string tells, bool hands, string press = "拿着它按 F 键") { return name + "的用法是，" + Use(tells, hands, press); }
        public static string Eat(string name) { return name + "可以" + (Regex.IsMatch(name, "水|汁|茶|酒|奶|咖啡|汤|药|可乐|饮料") ? "喝" : "吃") + "，把它送到嘴边就行。"; }
        public static string Plain(string name) { return name + "没有特别的功能，可以拿着，也可以扔出去。"; }
    }
}
