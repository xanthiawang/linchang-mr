// Finds hands in webcam frames with macOS's own Vision framework. Used only by the browser simulator, where a webcam stands in
// for the headset's hand tracking. Reads frames from stdin (4-byte little-endian length, then a JPEG) and writes one JSON line per frame.
// Nothing is stored and nothing leaves this machine. Build: swiftc -O handpose.swift -o local/bin/handpose
import Foundation
import Vision
import CoreGraphics
import ImageIO

let names: [VNHumanHandPoseObservation.JointName] = [.wrist, .thumbMP, .thumbTip, .indexMCP, .indexPIP, .indexTip, .middleMCP, .middlePIP, .middleTip,
                                                     .ringMCP, .ringPIP, .ringTip, .littleMCP, .littlePIP, .littleTip]
let request = VNDetectHumanHandPoseRequest(); request.maximumHandCount = 2
let faces = VNDetectFaceRectanglesRequest()                  // where the mouth and the head are, for things that are lifted to them. Only the box is used.
let input = FileHandle.standardInput
func read(_ n: Int) -> Data? { var d = Data(); while d.count < n { let c = input.readData(ofLength: n - d.count); if c.isEmpty { return nil }; d.append(c) }; return d }
while let head = read(4) {
    let n = head.withUnsafeBytes { Int(UInt32(littleEndian: $0.loadUnaligned(as: UInt32.self))) }
    guard n > 0, n < 8_000_000, let jpeg = read(n) else { break }
    let t = Date(); var hands: [[String: Any]] = []; var aspect = 1.0; var face: [Double] = []
    autoreleasepool {
        if let src = CGImageSourceCreateWithData(jpeg as CFData, nil), let image = CGImageSourceCreateImageAtIndex(src, 0, nil) {
            aspect = Double(image.width) / Double(max(image.height, 1))
            try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request, faces])
            if let f = (faces.results ?? []).max(by: { $0.boundingBox.height < $1.boundingBox.height })?.boundingBox { face = [Double(f.midX), Double(f.minY), Double(f.maxY)] }
            for o in request.results ?? [] {
                guard let points = try? o.recognizedPoints(.all) else { continue }
                var joints: [[Double]] = []; var weakest = 1.0
                for k in names { let p = points[k]; joints.append([Double(p?.location.x ?? 0), Double(p?.location.y ?? 0)]); weakest = min(weakest, Double(p?.confidence ?? 0)) }
                hands.append(["side": o.chirality == .left ? "left" : o.chirality == .right ? "right" : "", "confidence": Double(o.confidence), "weakest": weakest, "joints": joints])
            }
        }
    }
    let row: [String: Any] = ["hands": hands, "aspect": aspect, "face": face, "ms": Date().timeIntervalSince(t) * 1000]
    if let out = try? JSONSerialization.data(withJSONObject: row) { FileHandle.standardOutput.write(out); FileHandle.standardOutput.write("\n".data(using: .utf8)!) }
}
