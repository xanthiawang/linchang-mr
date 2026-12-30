// Example: how Unity's "Get Started" collect game opens its interface to Linchang.
// Put this on the same object as LinchangSDK. It is the only game-specific code needed.
using System.Collections;
using System.Reflection;
using UnityEngine;
using Linchang;

public class GetStartedIntegration : MonoBehaviour
{
    public KeyCode talkKey = KeyCode.V;      // hold to talk on desktop; on a headset bind a controller button instead
    LinchangSDK sdk; Component controller;

    void Start()
    {
        sdk = GetComponent<LinchangSDK>(); sdk.gameName = "Get Started";
        var player = GameObject.FindWithTag("Player");
        controller = player ? player.GetComponent("ThirdPersonController") : null;

        sdk.RegisterEffect("speed", "加速", "Multiplies the player's run speed by amount for seconds. 2 is twice as fast.", (a, s) => Scale(new[] { "MoveSpeed", "SprintSpeed" }, a, s), false, "加速", "跑得更快", "跑快点");
        sdk.RegisterEffect("jump", "跳得更高", "Multiplies jump height by amount for seconds. 3 is three times as high.", (a, s) => Scale(new[] { "JumpHeight" }, a, s), false, "跳得更高", "跳高一点");
        sdk.RegisterEffect("lowgravity", "低重力", "Divides gravity by amount for seconds. 3 feels like the moon.", (a, s) => Scale(new[] { "Gravity" }, 1f / Mathf.Max(0.1f, a), s));
        sdk.RegisterEffect("size", "变大变小", "Multiplies the player's body size by amount for seconds. 2 is a giant, 0.5 is tiny.", (a, s) => StartCoroutine(Size(player, a, s)), false, "变大=2", "变成巨人=3", "变小=0.5");

        // Join the game's own rules: its Pickup component makes the HUD count the prop as a collectible.
        sdk.PropSpawned += (go, c) => { if (c.collectible) { var t = System.Type.GetType("Pickup, Assembly-CSharp"); if (t != null) go.AddComponent(t); } };
        sdk.Replied += r => Debug.Log("[Linchang] heard: " + r.text + " | " + r.say + " | " + r.timing.total_ms + " ms");
    }

    void Update()
    {
        if (Input.GetKeyDown(talkKey)) sdk.StartListening();
        if (Input.GetKeyUp(talkKey)) sdk.StopListening();
    }

    void Scale(string[] fields, float k, float seconds)
    {
        if (controller == null) return;
        foreach (var n in fields)
        {
            FieldInfo f = controller.GetType().GetField(n); if (f == null) continue;
            float old = (float)f.GetValue(controller); f.SetValue(controller, old * k);
            StartCoroutine(Restore(f, old, seconds));
        }
    }
    IEnumerator Restore(FieldInfo f, float old, float seconds) { yield return new WaitForSeconds(seconds); if (controller != null) f.SetValue(controller, old); }
    IEnumerator Size(GameObject p, float k, float seconds) { if (p == null) yield break; var old = p.transform.localScale; p.transform.localScale = old * k; yield return new WaitForSeconds(seconds); if (p != null) p.transform.localScale = old; }
}
