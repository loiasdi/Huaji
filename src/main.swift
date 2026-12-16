import Vision
import SwiftUI
import AppKit
import UniformTypeIdentifiers
import ImageIO

let fm = FileManager.default
let types: [UTType] = [.png,.jpeg,.webP,.tiff,.bmp]
let accentInk = Color(red:0.08,green:0.46,blue:0.41)
let home = fm.homeDirectoryForCurrentUser
let defaultFolder = home.appendingPathComponent("Movies/画迹", isDirectory:true)
func buildProcess(_ input:URL, _ out:URL, _ duration:Int, _ edge:Int, _ cursor:Bool, _ sound:Bool, _ stills:Bool, _ zoom:String, _ rotate:Bool, _ style:String = "auto") -> Process {
    let p=Process()
    p.executableURL=Bundle.main.resourceURL!.appendingPathComponent("Engine/PaintEngine")
    p.currentDirectoryURL=Bundle.main.resourceURL
    var env=ProcessInfo.processInfo.environment
    env["PATH"]="/usr/bin:/bin"
    env["PYTHONDONTWRITEBYTECODE"]="1"; env["PYTHONUTF8"]="1"; env["OPENBLAS_NUM_THREADS"]="1"
    env.removeValue(forKey:"PYTHONHOME"); env.removeValue(forKey:"PYTHONPATH")
    p.environment=env
    var a=[input.path,out.path,"--seconds",String(duration),"--size",String(edge),"--zoom",zoom,"--style",style]
    if cursor { a.append("--cursor") }; if !sound { a.append("--silent") }; if !stills { a.append("--no-stills") }
    if !rotate { a.append("--no-rotate") }
    p.arguments=a;return p
}
final class Studio: ObservableObject {
    @Published var input:URL?; @Published var preview:NSImage?; @Published var dimensions=""
    @Published var seconds=30; @Published var edge=1440
    @Published var style=UserDefaults.standard.string(forKey:"paintStyle") ?? "auto" {
        didSet { UserDefaults.standard.set(style,forKey:"paintStyle") }
    }
    @Published var zoom=UserDefaults.standard.string(forKey:"cameraMode") ?? "auto" {
        didSet { UserDefaults.standard.set(zoom,forKey:"cameraMode") }
    }
    @Published var rotate=UserDefaults.standard.object(forKey:"rotateCanvas") as? Bool ?? true {
        didSet { UserDefaults.standard.set(rotate,forKey:"rotateCanvas") }
    }
    @Published var cursor=true; @Published var sound=true; @Published var stills=true
    @Published var stage=""; @Published var percent=0; @Published var busy=false; @Published var message=""; @Published var result:URL?
    @Published var destination=UserDefaults.standard.url(forKey:"dest") ?? defaultFolder
    var process:Process?; var cancelled=false
    func pick() {
        guard !busy else{return};let panel=NSOpenPanel();panel.allowedContentTypes=types;panel.allowsMultipleSelection=false;panel.canChooseDirectories=false;panel.prompt="选择原画"
        if panel.runModal() == .OK,let url=panel.url {load(url)}
    }
    func load(_ url:URL){
        guard !busy else{return}
        guard url.isFileURL,["png","jpg","jpeg","webp","tif","tiff","bmp"].contains(url.pathExtension.lowercased()),let img=CGImageSourceCreateWithURL(url as CFURL,nil),let info=CGImageSourceCopyPropertiesAtIndex(img,0,nil) as? [CFString:Any],let width=info[kCGImagePropertyPixelWidth] as? Int,let height=info[kCGImagePropertyPixelHeight] as? Int,let thumb=CGImageSourceCreateThumbnailAtIndex(img,0,[kCGImageSourceCreateThumbnailFromImageAlways:true,kCGImageSourceThumbnailMaxPixelSize:1300,kCGImageSourceCreateThumbnailWithTransform:true] as CFDictionary) else {message="无法读取这张图片。请选择 JPG、PNG、WebP、TIFF 或 BMP 文件。";return}
        preview=NSImage(cgImage:thumb,size:.zero);dimensions="\(width) × \(height)";input=url;result=nil;message="";stage=""
    }
    func folder(){
        let panel=NSOpenPanel();panel.canChooseDirectories=true;panel.canChooseFiles=false;panel.canCreateDirectories=true;panel.prompt="保存到这里"
        if panel.runModal() == .OK,let url=panel.url {destination=url;UserDefaults.standard.set(url,forKey:"dest")}
    }
    func cancel(){if !cancelled,let p=process,p.isRunning {cancelled=true;stage="正在取消";p.terminate()}}
    func run(){
        guard let input=input,!busy else{return}
        let stem=String(input.deletingPathExtension().lastPathComponent.prefix(55))+" · 绘画延时"
        var out=destination.appendingPathComponent(stem);var count=1
        while fm.fileExists(atPath:out.path) || (try? fm.destinationOfSymbolicLink(atPath:out.path)) != nil {count+=1;out=destination.appendingPathComponent(stem+" \(count)")}
        let job=buildProcess(input,out,seconds,edge,cursor,sound,stills,zoom,rotate,style);let pipe=Pipe();job.standardOutput=pipe;job.standardError=pipe
        process=job;cancelled=false;percent=0;stage="正在准备";busy=true;result=nil;message=""
        do{try job.run()}catch{message="无法启动本机绘图引擎。请将画迹从安装镜像重新拷贝到“应用程序”。";busy=false;process=nil;return}
        let finalURL=out
        DispatchQueue.global(qos:.userInitiated).async {
            var pending=Data();var error="";var log=""
            while true {
                let chunk=pipe.fileHandleForReading.availableData;if chunk.isEmpty {break};pending.append(chunk)
                while let index=pending.firstIndex(of:10){
                    let line=String(decoding:pending[..<index],as:UTF8.self);pending.removeSubrange(...index)
                    let bits=line.split(separator:"\t",maxSplits:1)
                    if bits.count==2,let value=Int(bits[0]){let label=String(bits[1]);DispatchQueue.main.async { if !self.cancelled {self.percent=value;self.stage=label} }}
                    else if bits.count==2,bits[0]=="ERROR" {error=String(bits[1])}
                    else if !line.isEmpty {log=line}
                }
            }
            job.waitUntilExit();let status=job.terminationStatus;let detail=error.isEmpty ? log:error
            DispatchQueue.main.async {
                self.busy=false;self.process=nil
                if status==0 {self.result=finalURL;self.stage="导出完成"}
                else if self.cancelled {self.stage="已取消"}
                else {self.stage="";self.message="导出失败，请检查图片、保存目录权限和磁盘空间。\n"+String(detail.suffix(260))}
            }
        }
    }
}
struct MainView: View {
    @ObservedObject var model:Studio
    @State var over=false
    var body: some View {
        HStack(spacing:0){
            VStack(spacing:14){
                ZStack {
                    RoundedRectangle(cornerRadius:14).fill(Color(nsColor:.textBackgroundColor).opacity(0.7))
                    if let image=model.preview {
                        Image(nsImage:image).resizable().scaledToFit().padding(18).shadow(color:.black.opacity(0.1),radius:5,y:3)
                    }else{
                        VStack(spacing:12){Image(systemName:"photo.on.rectangle.angled").font(.system(size:44,weight:.light)).foregroundStyle(accentInk).padding(.bottom,8)
                            Text("把一张画拖到这里").font(.title3.weight(.medium))
                            Text("JPG、PNG、WebP、TIFF 或 BMP").font(.callout).foregroundStyle(.secondary)
                            Button("选择图片"){model.pick()}.controlSize(.large).padding(.top,9)
                        }
                    }
                    RoundedRectangle(cornerRadius:14).strokeBorder(over ? accentInk:Color.secondary.opacity(model.preview==nil ? 0.38:0.12),style:StrokeStyle(lineWidth:over ? 2:1,dash:model.preview==nil ? [6,5]:[])).allowsHitTesting(false)
                }.contentShape(Rectangle()).onTapGesture{model.pick()}
                HStack{
                    if let file=model.input { Text(file.lastPathComponent).lineLimit(1).truncationMode(.middle);Text(model.dimensions).monospacedDigit().foregroundStyle(.secondary);Spacer();Button("更换"){model.pick()}.disabled(model.busy) }
                    else {Image(systemName:"lock");Text("仅在这台 Mac 上处理，原画不会上传。")}
                }.font(.callout).foregroundStyle(.secondary).frame(height:25)
            }.padding(22).frame(minWidth:375,maxWidth:.infinity,maxHeight:.infinity)
            .onDrop(of:[UTType.fileURL],isTargeted:$over){items in
                guard !model.busy,let provider=items.first else{return false}
                _=provider.loadObject(ofClass:URL.self){url,_ in if let u=url{DispatchQueue.main.async{model.load(u)}}};return true
            }
            Divider()
            VStack(alignment:.leading,spacing:12){
                VStack(alignment:.leading,spacing:7){Text("绘画延时").font(.system(size:24,weight:.semibold));Text("先构图，再分层绘制，最后保留原画。").foregroundStyle(.secondary).font(.callout)}
                Divider()
                Group{
                    HStack{
                        Text("绘画方式").fontWeight(.medium)
                        Spacer()
                        Picker("绘画方式",selection:$model.style){
                            Text("自动判断").tag("auto")
                            Text("动漫平涂").tag("cel")
                            Text("插画厚涂").tag("paint")
                            Text("写实绘画").tag("real")
                            Text("黑白线稿").tag("ink")
                        }.labelsHidden().frame(width:136)
                    }.help("自动判断若不准确，可手动指定。黑白线稿模式先画灰调，结尾仍保留原图颜色。")
                    VStack(alignment:.leading,spacing:9){Text("视频时长").fontWeight(.medium);Picker("视频时长",selection:$model.seconds){ForEach([15,30,42,60],id:\.self){n in Text("\(n) 秒").tag(n)}}.labelsHidden().pickerStyle(.segmented)}
                    VStack(alignment:.leading,spacing:8){
                        Text("画布缩放").fontWeight(.medium)
                        Picker("画布缩放",selection:$model.zoom){
                            Text("关闭").tag("off");Text("轻柔").tag("soft");Text("自然").tag("auto");Text("特写").tag("close")
                        }.labelsHidden().pickerStyle(.segmented)
                        Toggle("缩放时允许旋转画布",isOn:$model.rotate).disabled(model.zoom=="off")
                        Text(model.zoom=="off" ? "全程保留完整画布。" : "抬笔时调整视角，完稿时回正看全图。").font(.caption).foregroundStyle(.secondary)
                    }
                    HStack{Text("最长边");Spacer();Picker("最长边",selection:$model.edge){ForEach([720,1080,1440,1920],id:\.self){n in Text("\(String(n)) px").tag(n)}}.labelsHidden().frame(width:120)}
                    VStack(alignment:.leading,spacing:11){Toggle("显示笔刷光标",isOn:$model.cursor);Toggle("模拟纸笔声",isOn:$model.sound);Toggle("另存 4 张封面素材",isOn:$model.stills)}
                    Divider()
                    HStack{Text("保存到").foregroundStyle(.secondary);Text(model.destination.deletingLastPathComponent().lastPathComponent+"/"+model.destination.lastPathComponent).lineLimit(1).truncationMode(.middle).help(model.destination.path);Spacer();Button("更改…"){model.folder()}}
                }.disabled(model.busy)
                Spacer(minLength:0)
                if model.busy {VStack(spacing:9){HStack{Text(model.stage);Spacer();Text("\(model.percent)%").monospacedDigit()};ProgressView(value:Double(model.percent),total:100)};Button("取消导出"){model.cancel()}.controlSize(.large).frame(maxWidth:.infinity)}
                else {
                    if let out=model.result {HStack{Button("播放视频"){NSWorkspace.shared.open(out.appendingPathComponent("绘画延时.mp4"))};Spacer();Button("打开文件夹"){NSWorkspace.shared.open(out)}}}
                    Button(action:{model.run()}){Text(model.result==nil ? "开始生成":"再次生成").fontWeight(.medium).frame(maxWidth:.infinity).padding(.vertical,4)}.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent).controlSize(.large).disabled(model.input==nil)
                }
                Text("MP4  ·  30 fps  ·  保持原画比例").font(.caption).foregroundStyle(.secondary).frame(maxWidth:.infinity)
            }.padding(24).frame(width:312).background(Color(nsColor:.controlBackgroundColor).opacity(0.54))
        }.frame(minWidth:735,minHeight:665).tint(accentInk).alert("画迹",isPresented:Binding(get:{!model.message.isEmpty},set:{if !$0{model.message=""}})){Button("好",role:.cancel){}}message:{Text(model.message)}
    }
}
final class Delegate:NSObject,NSApplicationDelegate,NSWindowDelegate {
    let studio=Studio();var window:NSWindow!
    func applicationWillFinishLaunching(_ note:Notification){NSApp.setActivationPolicy(.regular)}
    func applicationDidFinishLaunching(_ note:Notification){
        let bar=NSMenu();let app=NSMenuItem();bar.addItem(app);let m=NSMenu();app.submenu=m;m.addItem(withTitle:"打开原画…",action:#selector(choose),keyEquivalent:"o").target=self;m.addItem(.separator());m.addItem(withTitle:"退出画迹",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q");NSApp.mainMenu=bar
        window=NSWindow(contentRect:NSRect(x:0,y:0,width:846,height:686),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false);window.title="画迹";window.delegate=self;window.isReleasedWhenClosed=false;window.contentView=NSHostingView(rootView:MainView(model:studio));window.center();window.makeKeyAndOrderFront(nil);NSApp.activate(ignoringOtherApps:true)
    }
    @objc func choose(){studio.pick()}
    func application(_ app:NSApplication,open urls:[URL]){if let url=urls.first{studio.load(url)}}
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool{true}
    func applicationWillTerminate(_ n:Notification){studio.cancel()}
}
// Internal, offline helper. Keep the image and all coordinates on this Mac.
func layoutData(_ path:String) throws -> Data {
    let handler=VNImageRequestHandler(url:URL(fileURLWithPath:path),options:[:])
    let body=VNDetectHumanBodyPoseRequest()
    let face=VNDetectFaceLandmarksRequest()
    try? handler.perform([body]);try? handler.perform([face])
    typealias J = VNHumanBodyPoseObservation.JointName
    let keys:[String:J]=["nose":.nose,"le":.leftEye,"re":.rightEye,"neck":.neck,
        "ls":.leftShoulder,"rs":.rightShoulder,"la":.leftElbow,"ra":.rightElbow,
        "lw":.leftWrist,"rw":.rightWrist,"lh":.leftHip,"rh":.rightHip,
        "lk":.leftKnee,"rk":.rightKnee,"lf":.leftAnkle,"rf":.rightAnkle]
    let bodies = (body.results ?? []).prefix(5).compactMap { b -> [String:[Double]]? in
        guard let pts=try? b.recognizedPoints(.all) else{return nil}
        var map=[String:[Double]]()
        for (name,key) in keys {
            if let p=pts[key],p.confidence>0.32 {map[name]=[Double(p.x),1-Double(p.y)]}
        }
        return map.count>=5 ? map:nil
    }
    var faces=[[String:[[Double]]]]()
    for f in (face.results ?? []).prefix(6) {
        guard let l=f.landmarks,let left=l.leftEye,let right=l.rightEye else{continue}
        let box=f.boundingBox
        func coords(_ part:VNFaceLandmarkRegion2D?)->[[Double]] {
            var out=[[Double]]()
            for p in part?.normalizedPoints ?? [] {
                let x=Double(box.minX+p.x*box.width)
                let y=Double(box.minY+p.y*box.height)
                out.append([x,1.0-y])
            }
            return out
        }
        func center(_ part:VNFaceLandmarkRegion2D)->[Double] {
            let ps=coords(part)
            var x=0.0,y=0.0
            for p in ps {x+=p[0];y+=p[1]}
            let n=Double(max(1,ps.count))
            return [x/n,y/n]
        }
        faces.append(["eyes":[center(left),center(right)],"jaw":coords(l.faceContour),"browL":coords(l.leftEyebrow),"browR":coords(l.rightEyebrow),
                      "eyeL":coords(left),"eyeR":coords(right),"mouth":coords(l.outerLips),
                      "nose":coords(l.nose),"ridge":coords(l.noseCrest)])
    }
    return try JSONSerialization.data(withJSONObject:["faces":faces,"bodies":bodies])
}
if CommandLine.arguments.count==3 && CommandLine.arguments[1]=="--layout" {
    do {FileHandle.standardOutput.write(try layoutData(CommandLine.arguments[2]));exit(0)}
    catch {exit(1)}
}
if CommandLine.arguments.count==4 && CommandLine.arguments[1]=="--smoke" {
    let job=buildProcess(URL(fileURLWithPath:CommandLine.arguments[2]),URL(fileURLWithPath:CommandLine.arguments[3]),6,720,false,true,true,"auto",true);try job.run();job.waitUntilExit();exit(job.terminationStatus)
}
let app=NSApplication.shared;let delegate=Delegate();app.delegate=delegate;app.run()
