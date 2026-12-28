import AppKit

// The same star and orbital motif as the navigation header.
let path = URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
try FileManager.default.createDirectory(at:path,withIntermediateDirectories:true)
let gold = NSColor(srgbRed:0.98,green:0.82,blue:0.52,alpha:1)
let navy = NSColor(srgbRed:0.047,green:0.07,blue:0.16,alpha:1)
let sky = NSColor(srgbRed:0.24,green:0.36,blue:0.64,alpha:1)
for pts in [16,32,128,256,512] {
 for scale in [1,2] {
 let n=pts*scale
 let bm=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
 NSGraphicsContext.saveGraphicsState()
 NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:bm)
 let g=NSGraphicsContext.current!.cgContext
 g.scaleBy(x:CGFloat(n)/1024,y:CGFloat(n)/1024)
 g.translateBy(x:512,y:512)
 let bg=NSBezierPath(roundedRect:NSRect(x:-422,y:-422,width:844,height:844),xRadius:192,yRadius:192)
 NSGradient(starting:sky,ending:navy)!.draw(in:bg, angle:-55)
 gold.setStroke()
 let ring=NSBezierPath(ovalIn:NSRect(x:-264,y:-264,width:528,height:528))
 ring.lineWidth=23;ring.stroke()
 g.saveGState()
 g.rotate(by:0.56)
 let orbit=NSBezierPath(ovalIn:NSRect(x:-393,y:-106,width:786,height:212))
 orbit.lineWidth=24;orbit.stroke()
 g.restoreGState()
 let star=NSBezierPath()
 star.move(to:NSPoint(x:0,y:369))
 for (x,y) in [(58,67),(233,0),(58,-67),(0,-369),(-58,-67),(-233,0),(-58,67)]{
 star.line(to:NSPoint(x:x,y:y))
 }
 star.close()
 NSColor.white.setFill();star.fill()
 gold.setFill()
 NSBezierPath(ovalIn:NSRect(x:148,y:145,width:93,height:93)).fill()
 NSGraphicsContext.restoreGraphicsState()
 let name="icon_\(pts)x\(pts)"+(scale==2 ? "@2x" : "")+".png"
 try bm.representation(using:.png,properties:[:])!.write(to:path.appendingPathComponent(name))
 }
}
