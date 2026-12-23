// The app's icon, a stand-in: a reticle over a cluster of green crystals on
// gunmetal, drawn here so nothing of the game's own art (or any franchise's
// marks) is used.
//
//   swift app/icon.swift OUT.iconset && iconutil -c icns OUT.iconset
//   swift app/icon.swift --png FILE.png        # 512x512: app/linux/icon-512.png
import AppKit

func draw(_ ctx: CGContext, _ s: CGFloat) {
    // The rounded square of a macOS icon: 824 of 1024, corner 185.
    let inset = s * 100 / 1024, side = s - 2 * inset
    func at(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: inset + x * side, y: inset + y * side) }
    let cs = CGColorSpaceCreateDeviceRGB()
    func colour(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor {
        CGColor(red: r, green: g, blue: b, alpha: a)
    }
    ctx.saveGState()
    ctx.addPath(CGPath(roundedRect: CGRect(x: inset, y: inset, width: side, height: side),
                       cornerWidth: side * 0.225, cornerHeight: side * 0.225, transform: nil))
    ctx.clip()
    let metal = CGGradient(colorsSpace: cs, colors: [colour(0.07, 0.08, 0.09), colour(0.25, 0.28, 0.28)] as CFArray,
                           locations: [0, 1])!
    ctx.drawLinearGradient(metal, start: at(0, 0), end: at(0, 1), options: [])
    // The crystals' glow, then each: a tall hexagonal shard, one face lit.
    let glow = CGGradient(colorsSpace: cs, colors: [colour(0.3, 1, 0.4, 0.55), colour(0.3, 1, 0.4, 0)] as CFArray,
                          locations: [0, 1])!
    ctx.drawRadialGradient(glow, startCenter: at(0.5, 0.36), startRadius: 0, endCenter: at(0.5, 0.36),
                           endRadius: side * 0.48, options: [])
    let shards: [(x: CGFloat, w: CGFloat, h: CGFloat, lean: CGFloat)] =
        [(0.33, 0.13, 0.36, -0.10), (0.68, 0.13, 0.40, 0.11), (0.42, 0.14, 0.54, -0.04), (0.57, 0.16, 0.64, 0.03)]
    for c in shards {
        let y: CGFloat = 0.12, tip = c.x + c.lean
        let left = [at(c.x - c.w / 2, y), at(tip - c.w / 2, y + c.h * 0.8), at(tip, y + c.h), at(tip, y + c.h * 0.7), at(c.x, y - 0.03)]
        let right = [at(c.x + c.w / 2, y), at(tip + c.w / 2, y + c.h * 0.76), at(tip, y + c.h), at(tip, y + c.h * 0.7), at(c.x, y - 0.03)]
        for (face, fill) in [(left, colour(0.45, 0.95, 0.45)), (right, colour(0.10, 0.52, 0.22))] {
            ctx.addLines(between: face)
            ctx.closePath()
            ctx.setFillColor(fill)
            ctx.fillPath()
        }
    }
    // The reticle.
    let mid = at(0.5, 0.52), r = side * 0.30
    ctx.setStrokeColor(colour(1, 0.76, 0.2))
    ctx.setLineWidth(side * 0.032)
    ctx.strokeEllipse(in: CGRect(x: mid.x - r, y: mid.y - r, width: 2 * r, height: 2 * r))
    for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] as [(CGFloat, CGFloat)] {
        ctx.move(to: CGPoint(x: mid.x + dx * r * 0.62, y: mid.y + dy * r * 0.62))
        ctx.addLine(to: CGPoint(x: mid.x + dx * r * 1.3, y: mid.y + dy * r * 1.3))
    }
    ctx.strokePath()
    ctx.setFillColor(colour(1, 0.76, 0.2))
    ctx.fillEllipse(in: CGRect(x: mid.x - side * 0.02, y: mid.y - side * 0.02, width: side * 0.04, height: side * 0.04))
    ctx.restoreGState()
}

func png(_ px: Int, _ path: String) throws {
    let ctx = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    draw(ctx, CGFloat(px))
    let rep = NSBitmapImageRep(cgImage: ctx.makeImage()!)
    try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}

let args = CommandLine.arguments
if args.count > 2, args[1] == "--png" {
    try png(512, args[2])
} else {
    let out = args.count > 1 ? args[1] : "AppIcon.iconset"
    try FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)
    for pt in [16, 32, 128, 256, 512] {
        try png(pt, "\(out)/icon_\(pt)x\(pt).png")
        try png(pt * 2, "\(out)/icon_\(pt)x\(pt)@2x.png")
    }
}
