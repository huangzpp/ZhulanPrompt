import AppKit
import Foundation

let destination = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
func rgb(_ hex: Int) -> NSColor {
    NSColor(
        srgbRed: CGFloat(hex >> 16) / 255, green: CGFloat((hex >> 8) & 255) / 255, blue: CGFloat(hex & 255) / 255,
        alpha: 1)
}
func paint(_ size: Int) -> Data {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0,
        bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let context = NSGraphicsContext.current!.cgContext
    context.scaleBy(x: CGFloat(size) / 1024, y: CGFloat(size) / 1024)
    let box = NSRect(x: 84, y: 84, width: 856, height: 856)
    let shape = NSBezierPath(roundedRect: box, xRadius: 201, yRadius: 201)
    context.saveGState()
    let shadow = NSShadow()
    shadow.shadowColor = NSColor.black.withAlphaComponent(0.21)
    shadow.shadowOffset = NSSize(width: 0, height: -CGFloat(size) * 0.023)
    shadow.shadowBlurRadius = CGFloat(size) * 0.044
    shadow.set()
    rgb(0x0A6865).setFill()
    shape.fill()
    context.restoreGState()
    NSGradient(colors: [rgb(0x2BBAA1), rgb(0x088277), rgb(0x055154)])!.draw(in: shape, angle: -55)
    NSColor.white.withAlphaComponent(0.18).setStroke()
    shape.lineWidth = 3
    shape.stroke()
    context.translateBy(x: 79, y: 941)
    context.scaleBy(x: 8.6, y: -8.6)
    func pt(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: x, y: y) }
    let rear = NSBezierPath()
    rear.move(to: pt(20, 60))
    rear.line(to: pt(20, 31))
    rear.curve(to: pt(29, 22), controlPoint1: pt(20, 25), controlPoint2: pt(23, 22))
    rear.line(to: pt(56, 22))
    rear.curve(to: pt(65, 31), controlPoint1: pt(62, 22), controlPoint2: pt(65, 25))
    rear.line(to: pt(65, 38))
    rear.lineWidth = size <= 32 ? 7.5 : 6.2
    rear.lineCapStyle = .round
    rear.lineJoinStyle = .round
    NSColor.white.setStroke()
    rear.stroke()
    let front = NSBezierPath()
    front.move(to: pt(36, 48))
    front.curve(to: pt(45, 39), controlPoint1: pt(36, 42), controlPoint2: pt(39, 39))
    front.line(to: pt(72, 39))
    front.curve(to: pt(81, 48), controlPoint1: pt(78, 39), controlPoint2: pt(81, 42))
    front.line(to: pt(81, 62))
    front.curve(to: pt(72, 71), controlPoint1: pt(81, 68), controlPoint2: pt(78, 71))
    front.line(to: pt(64, 71))
    front.line(to: pt(50, 81))
    front.line(to: pt(50, 71))
    front.line(to: pt(45, 71))
    front.curve(to: pt(36, 62), controlPoint1: pt(39, 71), controlPoint2: pt(36, 68))
    front.close()
    front.lineWidth = rear.lineWidth
    front.lineCapStyle = .round
    front.lineJoinStyle = .round
    rgb(0x9BFFE5).setStroke()
    front.stroke()
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}
for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let name = "icon_\(points)x\(points)" + (scale == 1 ? "" : "@2x") + ".png"
        try paint(points * scale).write(to: destination.appendingPathComponent(name))
    }
}
