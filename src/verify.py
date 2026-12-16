"""Offline regression checks: python3 -B verify.py <image> [more images ...]."""
import argparse, hashlib, tempfile, subprocess, sys, time
from pathlib import Path
import numpy as np
import cv2 as cv
from PIL import Image, ImageOps
import paint

MODES=[('off',True),('soft',True),('auto',True),('close',True),('auto',False)]
SECONDS=[6,15,30,42,60,120]

def signature(plan):
    digest=hashlib.sha256()
    for p in plan:
        digest.update(p.name.encode())
        for a in (p.ix,p.values,p.ends,p.cost,p.signal):
            digest.update(a.tobytes())
    return digest.digest()

def check_camera(cam,plan):
    h,w=cam.h,cam.w
    assert np.allclose(cam.pose[[0,-1]],[.5,.5,1,0])
    assert np.max(np.abs(np.diff(np.log(cam.pose[:,2])))) < np.log(1.10)
    if cam.mode=='off':assert np.all(cam.pose[:,2]==1)
    if not cam.rotate:assert not np.any(cam.pose[:,3])
    # No abandoned camera travel windows between two painting stages.
    pause=max(1,min(9,round(cam.count*.007)))
    for prev,p in zip(plan,plan[1:]):
        if cam.pose[prev.start,2]==cam.pose[p.start,2]==1:
            assert p.start-prev.stop==pause
    for p in plan:
        pose=cam.pose[p.start]
        assert np.all(cam.pose[p.start-1:p.stop]==pose)
        if pose[2]>1:
            u,v=cam.project(p.ix,pose)
            assert min(u.min(),v.min(),1-u.max(),1-v.max())>0
        if p.name in ('构图','起稿'):assert pose[2]==1
    corners=np.array([[-.5,-.5,1],[w-.5,-.5,1],[-.5,h-.5,1],[w-.5,h-.5,1]])
    for pose in np.unique(cam.pose,axis=0):
        xy=corners@cv.invertAffineTransform(cam.matrix(pose)).T+.5
        assert (xy>=-1e-5).all() and (xy<=[w+1e-5,h+1e-5]).all()

def render_check(src,plan,cam):
    prev=np.full_like(src,255).reshape(-1,3)
    points=0
    def contact(f,p,new,pt):
        nonlocal points
        assert len(new)>0 and pt is not None
        end=cuts[p.name][f-p.start]
        vals=p.values[end-len(new):end]
        delta=np.abs(prev[new].astype('int16')-vals).max(1)
        assert np.all(delta>0) and np.array_equal(delta,p.signal[end-len(new):end])
        if p.name=='补高光':
            before=cv.cvtColor(prev[new][None],cv.COLOR_BGR2GRAY)
            after=cv.cvtColor(vals[None],cv.COLOR_BGR2GRAY)
            assert np.all(after.astype('i')-before>=12)
        x,y=pt
        hit=delta[new==y*cam.w+x]
        assert len(hit)==1 and hit[0]>=min(12,int(delta.max())),(p.name,f)
        assert delta.max()>=minimum[p.name],(p.name,f,delta.max())
        prev[new]=vals
        points+=1
        if f==p.stop-1 and p.after is not None:prev[:]=p.after.reshape(-1,3)
    cuts={p.name:paint.samples(p) for p in plan}
    minimum={p.name:min(6,int(p.signal.max())) for p in plan}
    for f,img,label,n in paint.frames(src,plan,cam.count,True,cam,contact):
        assert img.shape==src.shape
    assert f+1==cam.count and np.array_equal(img,src) and np.array_equal(prev,src.reshape(-1,3))
    return points

def check(file,limit,forced=None):
    src=paint.load(file,limit);size=src.shape[:2]
    style=forced or paint.classify(file)
    if not forced:
        with tempfile.TemporaryDirectory() as tmp:
            with Image.open(file) as img:
                a=ImageOps.exif_transpose(img).convert('RGBA')
                for n in (112,114):
                    path=Path(tmp)/'border.png'
                    ImageOps.expand(a,border=n,fill='white').save(path)
                    assert paint.classify(path)==style,(file,n,style,paint.classify(path))
    reference=paint.analysis_source(file,src,limit)
    info=paint.landmarks(reference)
    plan,stills,focus=paint.make_plan(src,info,style,reference)
    if not forced:
        alt=720 if limit!=720 else 1440
        other=paint.load(file,alt)
        if other.shape!=src.shape:
            ref2=paint.analysis_source(file,other,alt)
            assert np.array_equal(reference,ref2)
            alt_plan,_,alt_focus=paint.make_plan(other,info,style,ref2)
            assert np.allclose(focus,alt_focus)
            assert [p.name for p in alt_plan[:2]]==['构图','起稿']
            del alt_plan
    assert np.array_equal(stills[-1][1],src)
    names=[p.name for p in plan]
    assert names[:2]==['构图','起稿'],names
    if style in ('paint','real'):
        assert '铺固有色' in names and '勾轮廓' not in names
    sig=signature(plan)
    checks=0
    for seconds in SECONDS:
        count=seconds*30
        for mode,rotate in MODES:
            cam=paint.schedule(plan,size,count,mode,rotate)
            check_camera(cam,plan)
            for p in plan:
                cuts=paint.samples(p)
                assert len(cuts)==p.stop-p.start and cuts[-1]==len(p.ix)
                assert np.all(np.diff(np.r_[0,cuts])>0)
                strongest=np.maximum.reduceat(p.signal,np.r_[0,cuts[:-1]])
                assert strongest.min()>=min(6,int(p.signal.max()))
            checks+=1
            if seconds==30 and mode=='auto' and rotate:
                points=render_check(src,plan,cam)
        assert signature(plan)==sig
    print(file.name,style,'views',checks,'cursor frames',points,flush=True)
    return checks,points

def edge_cases():
    # A colour boundary invisible to the luminance-only detector.
    a=np.full((320,240,3),(55,165,245),dtype='uint8')
    cv.circle(a,(120,140),85,(245,170,163),-1)
    assert np.ptp(cv.cvtColor(a,cv.COLOR_BGR2GRAY))==0
    # A long export with fewer sketch pixels than the old duration budget.
    b=np.zeros((60,50,3),'uint8')
    cv.circle(b,(25,30),15,(255,255,255),2)
    for src,seconds in ((a,6),(b,120)):
        for style in ('ink','paint','cel'):
            ps,_,_=paint.make_plan(src,{},style)
            n=seconds*30
            cam=paint.schedule(ps,src.shape[:2],n,'auto',True)
            check_camera(cam,ps)
            render_check(src,ps,cam)
    # Two identical colours separated by an ink outline must not be
    # ordered as a single material; inside finishes before background.
    canvas=np.full((360,300,3),(100,180,240),dtype='uint8')
    cv.rectangle(canvas,(77,75),(214,275),(30,25,21),3)
    plan,_,_=paint.make_plan(canvas,{},'cel')
    p=next(p for p in plan if p.name=='分区铺色')
    y,x=divmod(p.ix,300)
    inner=(x>85)&(x<200)&(y>90)&(y<260)
    outer=(x<60)|(x>230)|(y<60)|(y>290)
    assert np.flatnonzero(inner).max()<np.flatnonzero(outer).min()
    # Tiny islands surrounded by an unrelated material must not borrow
    # the surrounding colour even if they are below the seed threshold.
    islands=np.full((480,480,3),(70,60,190),dtype='uint8')
    cv.rectangle(islands,(140,110),(355,350),(45,45,45),4)
    for x in range(180,340,24):
        cv.circle(islands,(x,240),4,(210,245,75),-1)
    _,st,_=paint.make_plan(islands,{},'cel')
    assert np.max(np.abs(st[2][1][240,180:340:24].astype('i')-islands[240,180:340:24]))<45
    try:paint.make_plan(np.full_like(a,255),{},'cel')
    except ValueError as e:assert '纯色' in str(e)
    else:raise AssertionError('blank input should fail')

def export_checks(file):
    script=str(Path(paint.__file__).resolve())
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);out=root/'画迹 · 重复保存'
        cmd=[sys.executable,'-B',script,str(file),str(out),'--size','720','--seconds','6']
        out.mkdir();sentinel=out/'保留.txt';sentinel.write_text('keep')
        result=subprocess.run(cmd,capture_output=True,timeout=15)
        assert result.returncode!=0 and sentinel.read_text()=='keep'
        sentinel.unlink();out.rmdir()
        out.symlink_to(root/'missing')
        assert subprocess.run(cmd,capture_output=True,timeout=15).returncode!=0
        assert out.is_symlink() and not (root/'missing').exists()
        out.unlink()
        for wait in (.001,.023,.089):
            with subprocess.Popen(cmd+['--seconds','60'],stdout=subprocess.PIPE,text=True) as proc:
                for line in proc.stdout:
                    if line.startswith('18\t'):break
                else:raise AssertionError('encoder did not start')
                time.sleep(wait);proc.terminate()
                try:assert proc.wait(timeout=4)==130
                finally:
                    if proc.poll() is None:proc.kill()
            assert not list(root.iterdir())
        subprocess.run(cmd+['--zoom','off','--no-stills','--silent'],check=True,stdout=subprocess.PIPE,timeout=60)
        assert list(out.iterdir())==[out/'绘画延时.mp4']
        video=cv.VideoCapture(str(out/'绘画延时.mp4'))
        assert video.isOpened() and int(video.get(cv.CAP_PROP_FRAME_COUNT))==180
        video.release()
        print('Export, collisions, cancellation and cleanup OK')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('images',nargs='+',type=Path)
    ap.add_argument('--size',type=int,default=720)
    ap.add_argument('--export',action='store_true')
    args=ap.parse_args()
    if args.export:export_checks(args.images[0])
    # Check contact coverage including fill-ins at the edges between brush bands.
    for phase in range(4):
        mask=np.ones((360,610),bool)
        stamp,route=paint.footprints(mask,11,phase)
        assert np.all(stamp>0)
        y,x=np.nonzero(mask);cx,cy=route[stamp[y,x]-1].T
        assert np.max((x-cx)**2+(y-cy)**2)<=11**2
    edge_cases()
    results=[check(f,args.size) for f in args.images]
    print('auto totals: views / cursor frames',np.sum(results,axis=0))
    for style in ('ink','real'):
        check(args.images[0],720,style)
    print('OK')

if __name__=='__main__':main()
