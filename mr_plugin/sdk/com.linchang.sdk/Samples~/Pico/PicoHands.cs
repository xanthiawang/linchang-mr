// Lets the player use bare hands on a PICO headset: no controller needed for pointing, talking, grabbing or answering.
// Put this next to LinchangSDK and PicoRoom. PicoRoom's controller button keeps working when a controller is picked up.
//
//   pinch thumb and index finger and hold       talk; let go to send. The other hand, or the same one, points.
//   walk up, close the hand around a thing      take it: a prop, or any object of yours passed to sdk.RegisterGrabbable(cube, "cube_1", "方块").
//                                               It moves and turns with the hand. Open the hand to put it down, swing and open to throw it,
//                                               or close the other hand around it to pass it over.
//   pinch a small thing within reach and hold   the same with two fingers
//   pinch a prop within reach and let go        pick it up
//   thumbs up / thumbs down                     yes / no when the service asks whether a rule is what you meant
//   clap, fist, open palm, V sign, thumbs       can trigger rules: "每次我拍手就来一个星星"
//
// Project settings this needs. In PXR_Manager tick Hand Tracking and set the support type to "Controllers and hands" or "Hands only".
// The SDK then writes com.picovr.permission.HAND_TRACKING into the Android manifest. The player turns hand tracking on in the headset's settings.
//
// Checked: the PICO calls below match the signatures in SDK 3.4.0's source, and the gesture logic is tested on computed hand
// motions (mr_plugin/hands_test). Not checked: a run on a headset.
using UnityEngine;
using Unity.XR.PXR;
using Linchang;

public class PicoHands : MonoBehaviour
{
    LinchangSDK sdk; HandJointLocations data = new HandJointLocations(); HandAimState aim = new HandAimState();
    readonly P3[] left = new P3[(int)Linchang.Joint.Count], right = new P3[(int)Linchang.Joint.Count];
    // PICO reports 26 joints. These are the 15 the gesture reader uses, in the order of Linchang.Joint.
    static readonly HandJoint[] Use = {
        HandJoint.JointWrist, HandJoint.JointThumbProximal, HandJoint.JointThumbTip,
        HandJoint.JointIndexProximal, HandJoint.JointIndexIntermediate, HandJoint.JointIndexTip,
        HandJoint.JointMiddleProximal, HandJoint.JointMiddleIntermediate, HandJoint.JointMiddleTip,
        HandJoint.JointRingProximal, HandJoint.JointRingIntermediate, HandJoint.JointRingTip,
        HandJoint.JointLittleProximal, HandJoint.JointLittleIntermediate, HandJoint.JointLittleTip };

    void Start() { sdk = GetComponent<LinchangSDK>(); sdk.EnableHands(); }

    void Update()
    {
        // With a controller in hand PICO reports that as the input, and the SDK goes back to the controller ray.
        bool hands = PXR_HandTracking.GetActiveInputDevice() == ActiveInputDevice.HandTrackingActive;
        sdk.UpdateHands(hands && Read(HandType.HandLeft, left) ? left : null, hands && Read(HandType.HandRight, right) ? right : null,
                        hands ? Aim(HandType.HandLeft) : null, hands ? Aim(HandType.HandRight) : null);
    }

    Vector3 World(Vector3 p) { return sdk.trackingOrigin ? sdk.trackingOrigin.TransformPoint(p) : p; }

    bool Read(HandType hand, P3[] into)
    {
        if (!PXR_HandTracking.GetJointLocations(hand, ref data) || data.isActive == 0 || data.jointLocations == null || data.jointLocations.Length < (int)HandJoint.JointMax) return false;
        for (int i = 0; i < Use.Length; i++)
        {
            var j = data.jointLocations[(int)Use[i]];
            if ((j.locationStatus & HandLocationStatus.PositionValid) == 0) return false;
            var p = World(j.pose.Position.ToVector3()); into[i] = new P3(p.x, p.y, p.z);
        }
        return true;
    }

    Ray? Aim(HandType hand)
    {
        if (!PXR_HandTracking.GetAimState(hand, ref aim) || (aim.aimStatus & HandAimStatus.AimRayValid) == 0) return null;
        var turn = aim.aimRayPose.Orientation.ToQuat(); if (sdk.trackingOrigin) turn = sdk.trackingOrigin.rotation * turn;
        return new Ray(World(aim.aimRayPose.Position.ToVector3()), turn * Vector3.forward);
    }
}
