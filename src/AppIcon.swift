import AppKit
let dir=URL(fileURLWithPath:"Huaji.iconset")
func color(_ v:Int,_ alpha:CGFloat=1)->NSColor{
    NSColor(srgbRed:CGFloat((v>>16)&255)/255,green:CGFloat((v>>8)&255)/255,blue:CGFloat(v&255)/255,alpha:alpha)
}
func point(_ x:CGFloat,_ y:CGFloat)->NSPoint{NSPoint(x:x,y:1024-y)}
func path(_ x:CGFloat,_ y:CGFloat)->NSBezierPath{
    let b=NSBezierPath(); b.move(to:point(x,y));return b
}
func line(_ b:NSBezierPath,_ x:CGFloat,_ y:CGFloat){ b.line(to:point(x,y)) }
func curve(_ b:NSBezierPath,_ x:CGFloat,_ y:CGFloat,_ xx:CGFloat,_ yy:CGFloat,_ ex:CGFloat,_ ey:CGFloat){
    b.curve(to:point(ex,ey),controlPoint1:point(x,y),controlPoint2:point(xx,yy))
}
func draw(){
    let tile=NSBezierPath(roundedRect:NSRect(x:96,y:96,width:832,height:832),xRadius:185,yRadius:185)
    NSGraphicsContext.saveGraphicsState()
    let sh=NSShadow();sh.shadowColor=color(0x103638,0.36);sh.shadowOffset=NSSize(width:0,height:-14);sh.shadowBlurRadius=28;sh.set()
    color(0x0a403e).setFill();tile.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(colors:[color(0x33baa5),color(0x11897e),color(0x064946)])!.draw(in:tile,angle:-62)
    tile.lineWidth=3;color(0xeaffeb,0.25).setStroke();tile.stroke()
    let stroke=path(692,366)
    curve(stroke,487,122,135,459,331,667)
    curve(stroke,513,859,721,525,486,555)
    curve(stroke,351,570,324,760,565,786)
    curve(stroke,699,800,789,721,826,635)
    curve(stroke,756,729,654,760,559,738)
    curve(stroke,424,706,445,618,503,618)
    curve(stroke,558,618,491,706,396,614)
    curve(stroke,269,484,482,207,692,366)
    stroke.close();color(0xfffae8).setFill();stroke.fill()
    let brush=path(487,511)
    curve(brush,510,496,490,424,558,413)
    line(brush,597,454)
    curve(brush,588,509,534,524,487,511)
    brush.close();color(0xffbe54).setFill();brush.fill()
    let ferrule=path(565,403);line(ferrule,610,351);line(ferrule,657,399);line(ferrule,607,444);ferrule.close();color(0xfffae8).setFill();ferrule.fill()
    let handle=path(620,340)
    curve(handle,711,238,794,194,809,211)
    curve(handle,831,231,772,303,667,389)
    handle.close();color(0xffc464).setFill();handle.fill()
}
for n in [16,32,128,256,512]{
    for k in [1,2]{
        let s=n*k
        let original=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:s,pixelsHigh:s,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        let c=NSGraphicsContext(bitmapImageRep:original)!;NSGraphicsContext.current=c
        c.cgContext.scaleBy(x:CGFloat(s)/1024,y:CGFloat(s)/1024)
        draw()
        NSGraphicsContext.restoreGraphicsState()
        let name="icon_\(n)x\(n)"+(k==2 ? "@2x":"")+".png"
        try original.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent(name))
    }
}
