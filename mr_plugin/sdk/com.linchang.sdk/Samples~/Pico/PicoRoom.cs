// Example for PICO headsets: turns on passthrough, reads the room the player captured, and hands its
// surfaces to Linchang, so the player can say "在桌子上放三个苹果" or point and say "在这里放一棵树".
// Put this on the same object as LinchangSDK in a project that has PICO Unity Integration SDK 3.4.0 or later.
//
// Project settings this needs. In PXR_Manager tick Scene Capture and Video Seethrough. In the Android manifest
// declare RECORD_AUDIO, INTERNET and com.picovr.permission.SPATIAL_DATA. The player must have run the system
// Room Capture once. The camera background must be solid colour with alpha 0 for passthrough to show.
//
// Checked: the PICO calls below match the signatures in SDK 3.4.0's source. Not checked: a run on a headset.
// The geometry does not rely on which local axis PICO uses for "up": horizontal surfaces take the highest
// point of the reported box, and a wall's normal is turned to face the player.
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR;
using Unity.XR.PXR;
using Linchang;

public class PicoRoom : MonoBehaviour
{
    [Tooltip("Hold this controller button to talk.")]
    public XRNode talkHand = XRNode.RightHand;
    [Tooltip("Put a companion into the room once the furniture is known.")] public bool companion = true;
    [Tooltip("Give props functions, and let the player ask for a story.")] public bool worlds = true;
    [Tooltip("Read the lines of the character and the companion aloud.")] public bool voices = true;
    LinchangSDK sdk; bool talking, loading;

    static readonly Dictionary<PxrSemanticLabel, string> Labels = new Dictionary<PxrSemanticLabel, string> {
        { PxrSemanticLabel.Floor, "floor" }, { PxrSemanticLabel.Wall, "wall" }, { PxrSemanticLabel.Table, "table" }, { PxrSemanticLabel.Sofa, "sofa" },
        { PxrSemanticLabel.Chair, "chair" }, { PxrSemanticLabel.Bed, "bed" }, { PxrSemanticLabel.Cabinet, "cabinet" } };

    async void Start()
    {
        sdk = GetComponent<LinchangSDK>();
        sdk.propSize = 0.3f;                                   // props sized for a real room
        PXR_Manager.EnableVideoSeeThrough = true;
        PXR_Manager.SceneAnchorDataUpdated += Reload;
        var started = await PXR_MixedReality.StartSenseDataProvider(PxrSenseDataProviderType.SceneCapture);
        if (started != PxrResult.SUCCESS) { Debug.LogWarning("[Linchang] PICO scene capture did not start: " + started); return; }
        Reload();
    }

    void OnDestroy() { PXR_Manager.SceneAnchorDataUpdated -= Reload; }
    void OnApplicationPause(bool paused) { if (!paused) PXR_Manager.EnableVideoSeeThrough = true; }     // passthrough turns off when the app is paused

    async void Reload()
    {
        if (loading) return; loading = true;
        try
        {
            var (result, handles) = await PXR_MixedReality.QuerySceneAnchorAsync((PxrSemanticLabel[])null);
            if (result != PxrResult.SUCCESS || handles == null) { Debug.LogWarning("[Linchang] PICO scene anchors not available: " + result); return; }
            var found = new List<RoomSurface>(); var count = new Dictionary<string, int>();
            var head = Camera.main ? Camera.main.transform.position : Vector3.zero;
            foreach (var h in handles)
            {
                if (PXR_MixedReality.GetSceneSemanticLabel(h, out var label) != PxrResult.SUCCESS || !Labels.TryGetValue(label, out var name)) continue;
                if (PXR_MixedReality.LocateAnchor(h, out var pos, out var rot) != PxrResult.SUCCESS) continue;
                if (PXR_MixedReality.GetSceneAnchorComponentTypes(h, out var types) != PxrResult.SUCCESS) continue;
                var s = System.Array.IndexOf(types, PxrSceneComponentType.Box3D) >= 0 ? FromBox3D(h, pos, rot)
                      : System.Array.IndexOf(types, PxrSceneComponentType.Box2D) >= 0 ? FromBox2D(h, pos, rot, name == "wall", head) : null;
                if (s == null) continue;
                count.TryGetValue(name, out var n); count[name] = n + 1;
                s.id = name + "_" + (n + 1); s.label = name; found.Add(s);
            }
            sdk.SetSurfaces(found);
            if (worlds) sdk.EnableWorlds(); if (voices) sdk.EnableVoices();
            if (companion && found.Count > 0) { var f = Camera.main ? Vector3.ProjectOnPlane(Camera.main.transform.forward, Vector3.up).normalized : Vector3.forward; sdk.AddCompanion(head + f * 1.2f + Vector3.Cross(Vector3.up, f) * 0.5f); }
            Debug.Log("[Linchang] room surfaces: " + found.Count);
        }
        finally { loading = false; }
    }

    // A piece of furniture: the top face of its box, whichever way the box's axes are named.
    static RoomSurface FromBox3D(ulong h, Vector3 pos, Quaternion rot)
    {
        if (PXR_MixedReality.GetSceneBox3DData(h, out var offset, out var boxRot, out var extent) != PxrResult.SUCCESS) return null;
        var q = rot * boxRot; var c = pos + rot * offset;
        var axes = new[] { q * Vector3.right, q * Vector3.up, q * Vector3.forward }; var size = new[] { extent.x, extent.y, extent.z };
        int up = 0; for (int i = 1; i < 3; i++) if (Mathf.Abs(axes[i].y) > Mathf.Abs(axes[up].y)) up = i;
        int a = (up + 1) % 3, b = (up + 2) % 3; if (size[b] > size[a]) { int t = a; a = b; b = t; }
        return new RoomSurface { center = c + Vector3.up * size[up] / 2f, normal = Vector3.up, along = Vector3.ProjectOnPlane(axes[a], Vector3.up).normalized, width = size[a], depth = size[b] };
    }

    // A flat region: the floor, or a wall whose normal is turned toward the player.
    static RoomSurface FromBox2D(ulong h, Vector3 pos, Quaternion rot, bool wall, Vector3 head)
    {
        if (PXR_MixedReality.GetSceneBox2DData(h, out var offset, out var extent) != PxrResult.SUCCESS) return null;
        Vector3 x = rot * Vector3.right, y = rot * Vector3.up, n = rot * Vector3.forward;
        var c = pos + x * offset.x + y * offset.y;
        if (!wall) return new RoomSurface { center = c, normal = Vector3.up, along = Vector3.ProjectOnPlane(extent.x >= extent.y ? x : y, Vector3.up).normalized, width = Mathf.Max(extent.x, extent.y), depth = Mathf.Min(extent.x, extent.y) };
        if (Vector3.Dot(n, head - c) < 0f) n = -n;
        bool xLevel = Mathf.Abs(x.y) < Mathf.Abs(y.y);          // the wall's width runs along its level axis
        return new RoomSurface { center = c, normal = n, along = xLevel ? x : y, width = xLevel ? extent.x : extent.y, depth = xLevel ? extent.y : extent.x };
    }

    void Update()
    {
        // Hold the trigger to talk. The controller ray is read by LinchangSDK itself through Unity's XR input.
        var hand = InputDevices.GetDeviceAtXRNode(talkHand);
        bool down = hand.isValid && hand.TryGetFeatureValue(CommonUsages.triggerButton, out var pressed) && pressed;
        if (down && !talking) talking = sdk.StartListening();
        else if (!down && talking) { talking = false; sdk.StopListening(); }
    }
}
