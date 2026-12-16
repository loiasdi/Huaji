"""Offline painting-process simulator. No subject templates, external data or network."""
import sys,os,subprocess,shutil,math,tempfile,argparse,wave,signal
from pathlib import Path
import numpy as np, cv2 as cv
from PIL import Image,ImageOps
from skimage.morphology import skeletonize
from scipy.ndimage import distance_transform_edt
cv.setNumThreads(3)
cv.setRNGSeed(828)
rng=np.random.default_rng(851)
def report(n,s):print(f'{n}\t{s}',flush=True)
def odd(v):return max(3,int(v)|1)
def load(file,limit):
    with Image.open(file) as img:
        if img.width*img.height>65000000:raise ValueError('图片过大，请先缩小到 6500 万像素以内。')
        im=ImageOps.exif_transpose(img).convert('RGBA')
        if min(im.size)<24 or max(im.size)>10*min(im.size):raise ValueError('图片过小或过长，请先裁剪。')
        im.thumbnail((limit,limit),Image.Resampling.LANCZOS)
        paper=Image.new('RGB',im.size,'white');paper.paste(im,mask=im.getchannel('A'))
    src=np.array(paper)[:,:,::-1].copy();h,w=src.shape[:2]
    return cv.copyMakeBorder(src,0,h%2,0,w%2,cv.BORDER_REPLICATE)

def ink(src,scale):
    gray=cv.cvtColor(src,cv.COLOR_BGR2GRAY);sm=cv.GaussianBlur(gray,(3,3),.62)
    edges=cv.Canny(sm,44,116,L2gradient=True);density=np.mean(edges>0)
    if density>.085:
        sm=cv.bilateralFilter(sm,7,34,6);edges=cv.Canny(sm,58,130,L2gradient=True)
    base=cv.morphologyEx(sm,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(odd(17*scale),)*2))
    black=base.astype('f')-gray
    a=np.clip((black-11)/np.maximum(42,base.astype('f')-50),0,1)
    a*=np.clip((193-gray.astype('f'))/54,.15,1)
    # A separate contour response handles light-on-dark edges without filling dark fabrics.
    close=cv.dilate(np.uint8(a>.3),np.ones((odd(5*scale),)*2,'uint8'))
    c=cv.GaussianBlur(edges.astype('f')/255,(3,3),.62)*1.32
    a=np.maximum(a,c*(1-close)*.78);a=np.maximum(a,np.clip((86-gray.astype('f'))/56,0,1)*np.clip((cv.dilate(sm,np.ones((odd(15*scale),)*2,'uint8')).astype('f')-sm)/50,0,1))
    if np.mean(a>.25)>.19:a=cv.GaussianBlur(edges.astype('f')/255,(3,3),.66)*1.6
    a=np.clip(a,0,1);a[a<.085]=0
    return a

def paths(mask):
    """Trace the centreline graph. Prefer continuing on the tangent at intersections."""
    s=np.pad(skeletonize(mask),1);stride=s.shape[1];flat=s.ravel();ids=np.flatnonzero(flat)
    ne=np.array([-stride,1,stride,-1,-stride+1,stride+1,stride-1,-stride-1]);
    dirs=np.array([[0,-1],[1,0],[0,1],[-1,0],[1,-1],[1,1],[-1,1],[-1,-1]],float);dirs/=np.linalg.norm(dirs,axis=1)[:,None]
    pref=ne[(-dirs@dirs.T).argsort(1)];lookup={int(k):v.tolist() for k,v in zip(ne,pref)};default=ne.tolist();deg=cv.filter2D(s.astype('uint8'),-1,np.ones((3,3),'uint8')).ravel()[ids]
    seq=[]
    for first in ids[np.argsort(deg,kind='stable')]:
        if not flat[first]:continue
        pos=int(first);opts=default;chain=[]
        while True:
            chain.append(pos);flat[pos]=False
            for off in opts:
                if flat[pos+off]:pos+=off;opts=lookup[off];break
            else:break
        if len(chain)>=4:seq.append(chain)
    return seq,stride

class Portrait:
    """Stroke groups in a local, eye-aligned coordinate system. No pixel templates."""
    def __init__(self,axes):
        self.axes=axes
        a,b=axes[3][[0,-1]]
        u=(b-a)/2.52
        self.basis=np.array([u,[-u[1],u[0]]])
        self.origin=(a+b)/2+.05*self.basis[1]
        self.inverse=np.linalg.inv(self.basis)
        self.span=np.linalg.norm(u)

    def key(self,x,y):
        # Classify whole pen paths, not separate pixels in neighboring rectangles.
        pts=(np.column_stack([x,y])-self.origin)@self.inverse
        u,v=pts.mean(axis=0);r=abs(u);side=int(u>0)
        low,top=pts[:,1].max(),pts[:,1].min()
        width,height=np.ptp(pts,axis=0)
        length=len(x)/self.span
        # Cheek contours meet at the chin.
        if (.19<v<1.015 and .41<r<.93 and low<1.37 and height>.24 and
            np.min(np.abs(pts[:,0]))<.78) or (.94<v<1.22 and r<.40 and width>.18):
            return (0,v>.96,side,v)
        # Both lids before the irises; lash fragments stay with their eye.
        if .25<r<.97 and -.235<v<.26 and height<.43 and width<.75:
            if abs(r-.5)<.117 and abs(v)<.09 and height>.05:
                part=3 if max(width,height)<.16 else 2
            else:part=0 if v<.07 else 1
            return (1,part,side,-length)
        if .26<r<.86 and -.5<v<=-.235 and height<.13:
            return (1,4,side,-length)
        if r<.39 and .28<v<.94 and height<.33:
            return (1,5,v,u)
        # Front locks, crown and tall silhouettes, then each side's long locks.
        if r<1.23 and top>-.99 and low<.12 and -.93<v<.12:
            return (2,int(r>.34),side,-length)
        if v<-.78 or (v<-.22 and r>1.16):
            return (3,int(r>.65)+side*(r>.65),length<.6,v)
        if r<.7 and 1.05<v<2.12:
            return (5,int(v>1.59),length<.5,u)
        if v<1.4 or (r>.62 and v<2.58 and top<1.9):
            return (4,side,int(max(0,v)*1.4),-length)
        # Garment silhouette first, trim and short folds afterwards.
        if r<.63 and v>=2.12:return (7,int(v),u,v)
        if r>2.24 and v>2.08:return (8,side,v,-length)
        if length>.62:return (6,side,v,-length)
        return (7,int(v),u,v)

    def colour_order(self,regs,family,bg):
        # Sample within the drawn shapes, not from a fixed colour chart.
        h,w=regs.shape
        ranks={family[i]:6 for i in bg}
        for rank,centres in enumerate([[(0,.44),(-.39,.46),(.39,.46)],
                                       [(0,-1.12),(-1.19,.63),(1.19,.63)],
                                       [(0,2.36),(-.58,2.79),(.58,2.79)]]):
            for uv in centres:
                x,y=np.rint(self.origin+uv@self.basis).astype(int)
                if 0<=x<w and 0<=y<h:
                    ranks.setdefault(family[regs[y,x]],rank)
        return ranks

def strokes(alpha,k,lines=None,phases=None,axes=None):
    if axes is None:axes=guides(alpha)
    portrait=Portrait(axes) if axes else None
    h,w=alpha.shape;curves,stride=paths(alpha>.225)
    if not curves:curves,stride=paths(alpha>.085)
    if not curves:
        return np.zeros((h,w),'f'),np.zeros((h,w),'f'),None
    seq=[]
    for chain in curves:
        y,x=divmod(np.array(chain),stride);x-=1;y-=1
        # Very short strokes come after the major contours. Prefer upper and central features.
        score=(len(chain)<max(9,k*22))*.8+(x.mean()/w-.5)**2*.98+.58*y.mean()/h-.041*math.log(len(x))
        if y[0]>.09*h+y[-1] or (abs(y[0]-y[-1])<=.09*h and x[0]>x[-1]):x=x[::-1];y=y[::-1]
        if portrait is not None:score=portrait.key(x,y)
        seq.append((score,x,y))
    schedule=np.zeros((h,w),'f');mass=np.zeros_like(schedule);stroke_ids=np.zeros((h,w),np.int32);progress=0
    if not portrait:
        def cell(item):
            score,x,y=item
            row=int(y.mean()*7/h);col=int(x.mean()*6/w)
            return (row,col if row%2==0 else 5-col,score)
        seq.sort(key=cell)
    else:
        seq.sort(key=lambda item:item[0])
    for i,(score,x,y) in enumerate(seq,1):
        if lines is not None:lines.append(np.column_stack((x,y)))
        if portrait is not None and phases is not None:phases.append(score[0])
        stroke_ids[y,x]=i
        length=len(x);cost=length**.84+2
        if portrait and score[0]==1:cost*=1.48
        schedule[y,x]=progress+np.arange(1,length+1,dtype='f')*cost/length;progress+=cost
        mass[y,x]=length
    schedule/=progress
    yy,xx=distance_transform_edt(schedule==0,return_distances=False,return_indices=True)
    return schedule[yy,xx],mass[yy,xx],stroke_ids[yy,xx]

def guides(alpha):
    """Only suggest construction axes for a convincing pair of nested round contours."""
    h,w=alpha.shape;s=min(w,h);rings=[]
    for c in cv.findContours(np.uint8(alpha>.26),cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,a,b=cv.boundingRect(c)
        if .007*s<a<.14*s and .62<a/b<1.35 and .54<cv.contourArea(c)/(a*b)<.855:
            rings.append((x+a/2,y+b/2,(a+b)/2))
    if len(rings)>450:return []
    eyes=[(x,y,r) for x,y,r in rings if r>.021*s and
          any(.24<u/r<.63 and math.hypot(x-i,y-j)<.18*r for i,j,u in rings)]
    for x,y,r in sorted(eyes,key=lambda p:-p[2]):
        for X,Y,R in eyes:
            d=X-x
            if not (.08*s<d<.46*s and 2.9*r<d<6.3*r and .87<R/r<1.15 and abs(Y-y)<.15*d):continue
            # Work in the tilted baseline coordinate system.
            def path(u,v):return np.column_stack(((X+x)/2+d*u-(Y-y)*v,(Y+y)/2+d*v+(Y-y)*u))
            p=np.linspace(-2.47,4.02,104);t=np.linspace(-1,1,22)
            return [path(1.14*np.cos(p),1.30*np.sin(p)-.17),
                    path(1.12*np.cos(p+.07),1.32*np.sin(p+.07)-.19),
                    path(.013*(1-t*t),t*1.52-.17),path(t*1.26,.057*(1-t*t)-.05),
                    path(np.array([-1,-.77,-.37,0,.38,.79,.99]),np.array([0,.6,.95,1.16,.94,.59,0]))]
    return []

def landmarks(src):
    """Run the optional offline Vision helper on the same upright image as the engine."""
    import json
    here=Path(__file__).resolve().parent
    if getattr(sys,'frozen',False):
        helper=Path(sys.executable).resolve().parents[2]/'MacOS'/'Huaji'
    else:
        helper=(here.parent if here.name=='Resources' else here/'画迹.app'/'Contents')/'MacOS'/'Huaji'
    if not helper.is_file():return {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            f=str(Path(tmp)/'layout.png')
            if not cv.imwrite(f,src):return {}
            data=subprocess.run([str(helper),'--layout',f],capture_output=True,timeout=12,check=True)
            return json.loads(data.stdout)
    except (OSError,ValueError,subprocess.SubprocessError):return {}

def classify(file):
    """Analyse the content once at a canonical scale, never the export raster."""
    with Image.open(file) as im:
        if im.width*im.height>65000000:raise ValueError('图片过大，请先缩小到 6500 万像素以内。')
        # Exclude uniform paper and transparent padding before resampling. The
        # trim affects classification only; exports always keep the whole canvas.
        im=ImageOps.exif_transpose(im)
        if 'A' in im.getbands() or 'transparency' in im.info:
            fg=im.convert('RGBA')
            im=Image.new('RGB',fg.size,'white');im.paste(fg,mask=fg.getchannel('A'))
        else:im=im.convert('RGB')
        from PIL import ImageChops
        bg=im.getpixel((0,0))
        if min(bg)>230 or max(bg)<28:
            mask=ImageChops.difference(im,Image.new('RGB',im.size,bg)).convert('L').point(lambda a:255 if a>7 else 0)
            box=mask.getbbox()
            if box and min(box[2]-box[0],box[3]-box[1])>=24:im=im.crop(box)
        im.thumbnail((900,900),Image.Resampling.LANCZOS)
        a=np.array(im)
    g=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
    # Estimate the share of soft modelling vs. crisp, isolated edges. Spatial
    # voting keeps a busy border from determining the style of the whole picture.
    scale=max(.55,max(g.shape)/900)
    variation=cv.absdiff(g,cv.GaussianBlur(g,(0,0),3.2*scale))
    fine=cv.absdiff(g,cv.GaussianBlur(g,(0,0),.9*scale))
    busy=cv.resize(np.float32(variation>=2),(8,8),interpolation=cv.INTER_AREA)
    soft=np.mean((variation>=2)&(variation<23)&(fine<7))
    if np.mean(busy>.45)>.47 and soft>.30:return 'paint'
    if np.mean(np.ptp(a,axis=2)<8)>.995 and np.mean(g>235)>.58:return 'ink'
    return 'cel'


def colour_layers(src,draft,k,real=False):
    """Quantized local colours, dark planes, then lit planes. No thumbnails
    are enlarged into video frames. The original residual is reserved for detail."""
    from scipy.spatial import cKDTree
    lab=cv.cvtColor(src,cv.COLOR_BGR2LAB)
    # Local value field separates broad illumination from fine reflections.
    illum=cv.GaussianBlur(lab[:,:,0],(0,0),max(2,16*k)).astype('f')
    chroma=cv.bilateralFilter(lab,odd(15*k),38,8*k)
    model=chroma.astype('f')
    model[:,:,0]=.72*illum+.28*model[:,:,0]
    # Sample a palette from the source, with compressed lightness so that
    # variations on the same surface tend to keep the same base colour.
    features=model.copy();features[:,:,0]*=.36
    sample=features.reshape(-1,3)[::max(1,src.shape[0]*src.shape[1]//36000)].copy()
    K=20 if real else 14
    _,_,centres=cv.kmeans(sample,K,None,(cv.TERM_CRITERIA_EPS|cv.TERM_CRITERIA_MAX_ITER,18,.3),2,cv.KMEANS_PP_CENTERS)
    labels=cKDTree(centres).query(features.reshape(-1,3))[1].reshape(illum.shape).astype('uint8')
    labels=cv.medianBlur(labels,odd(15*k))
    centres[:,0]/=.36
    base=centres[labels]
    base[:,:,0]=np.clip(146+.63*(base[:,:,0]-128),0,255)
    def rgb(a):return cv.cvtColor(np.clip(np.rint(a),0,255).astype('uint8'),cv.COLOR_LAB2BGR)
    block=cv.addWeighted(rgb(base),.86,draft,.14,0)
    # Mix the palette and local colour in Lab. Work from the shadow side;
    # only the subsequent pass can introduce the bright planes.
    surface=chroma.astype('f')
    broad=cv.GaussianBlur(surface,(0,0),max(1.2,4.6*k))
    surface=.58*surface+.42*broad
    surface[:,:,0]=surface[:,:,0]*.68+.32*illum
    shadow=base*.74+broad*.26
    shadow[:,:,0]=np.minimum(base[:,:,0],.54*illum+.46*broad[:,:,0])
    dark=rgb(shadow)
    shadowmask=shadow[:,:,0]<base[:,:,0]-3
    dark[~shadowmask]=block[~shadowmask]
    lit=rgb(surface)
    if real:lit=cv.addWeighted(lit,.64,cv.bilateralFilter(src,odd(11*k),31,5*k),.36,0)
    # Block large related values together: masses of hair/clothes, midtones,
    # light planes. Keep the order inside each family spatially continuous.
    keys=np.digitize(centres[:,0],np.percentile(centres[:,0],[30,68]))
    return block,dark,lit,keys[labels]

def smooth_path(p,level=2):
    q=np.asarray(p,dtype='f')
    for _ in range(level):
        q=np.vstack([q[:1],np.stack([.75*q[:-1]+.25*q[1:],.25*q[:-1]+.75*q[1:]],axis=1).reshape(-1,2),q[-1:]])
    return q

def figures(src,alpha,info):
    h,w=alpha.shape;size=np.array([w,h]);axes=[];features=[];focus=None;scale=0
    for face in info.get('faces',[]):
        f={k:np.array(v)*size for k,v in face.items() if len(v)>=2}
        if 'eyes' not in f or 'jaw' not in f:continue
        left,right=sorted(f['eyes'],key=lambda v:v[0]);d=right-left;span=np.linalg.norm(d)
        if span<.036*min(w,h):continue
        mid=(left+right)/2;v=np.array([-d[1],d[0]])
        jaw=f['jaw'];chin=jaw[len(jaw)//2]
        if not .6<np.linalg.norm(chin-mid)/span<2.4:continue
        if span>scale:focus=mid/size;scale=span
        t=np.linspace(0,2*np.pi,53)
        head=mid-.29*v+1.12*np.cos(t[:,None])*d+1.24*np.sin(t[:,None])*v
        bridge=f.get('ridge',[mid])[0]
        axes+=[head,smooth_path([bridge-1.68*v,bridge-.45*v,bridge,chin+.12*v]),
               smooth_path([mid-1.34*d,mid+.028*v,mid+1.34*d]),smooth_path(jaw[::2])]
        features.append((smooth_path(jaw),151))
        for side in ('L','R'):
            eye=f.get('eye'+side)
            if eye is None or len(eye)<6:continue
            u=eye[:4] if eye[1,1]+eye[2,1]<eye[4,1]+eye[5,1] else eye[[0,5,4,3]]
            lower=eye[[0,5,4,3]] if u[1,1]==eye[1,1] else eye[:4]
            features.append((smooth_path(u),192))
            features.append((smooth_path(lower[1:]),131))
            centre=(eye[1]+eye[2]+eye[4]+eye[5])/4
            for radius,level in ((.079,168),(.035,188)):
                theta=np.linspace(-.43,3.65,16)
                iris=centre+radius*(np.cos(theta[:,None])*d+np.sin(theta[:,None])*v)
                features.append((iris,level))
            brow=f.get('brow'+side)
            if brow is not None:features.append((smooth_path(brow[:max(2,len(brow)//2)]),145))
        if 'ridge' in f:features.append((smooth_path(f['ridge'][1:4]),108))
        if 'nose' in f:
            q=f['nose'];features.extend([(smooth_path(q[2:4]),123),(smooth_path(q[4:6]),116)])
        if 'mouth' in f:
            q=f['mouth'];C=q.mean(0)
            features.append((smooth_path([q[-1],.58*q[0]+.42*C,C,q[len(q)//2]]),161))
            features.append((smooth_path(q[:len(q)//2+1]),105))
            features.append((smooth_path(q[len(q)//2+2:-2]),96))
    for b in info.get('bodies',[]):
        p={k:size*np.array(x) for k,x in b.items()}
        if not {'rs','ls'}<=p.keys():continue
        neck=(p['rs']+p['ls'])/2
        if not axes and {'le','re'}<=p.keys():
            eye=(p['le']+p['re'])/2;r=np.linalg.norm(p['le']-p['re'])
            t=np.linspace(0,6.29,50)
            axes.append(eye+r*np.column_stack([1.15*np.cos(t),1.42*np.sin(t)-.15]))
        if 'nose' in p:axes.append(np.array([p['nose'],neck]))
        axes.append(np.array([p['rs'],p['ls']]))
        if {'rh','lh'}<=p.keys():
            hip=(p['rh']+p['lh'])/2
            axes.extend([np.array([neck,hip]),np.array([p['rh'],p['lh']])])
            for side in 'rl':
                a,b=p[side+'s'],p[side+'h']
                axes.append(smooth_path([a,.48*a+.52*b+(hip-b)*.17,b]))
        for pair in ('saw','hkf'):
            for side in 'rl':
                chain=[p[side+j] for j in pair if side+j in p]
                if len(chain)>1:axes.append(np.array(chain))
    if not axes:
        axes=guides(alpha)
        if axes:
            portrait=Portrait(axes)
            focus=portrait.origin/size
            features.extend(eye_marks(portrait.origin,*portrait.basis))
    # Follow the observed shoulder/hip tilt. Build rib cage and pelvis from
    # the measured span rather than drawing a stock figure under every input.
    for b in info.get('bodies',[]):
        if not {'ls','rs','lh','rh'}<=b.keys():continue
        ls,rs,lh,rh=(size*np.array(b[j]) for j in ('ls','rs','lh','rh'))
        shoulders=(ls+rs)*.5;hips=(lh+rh)*.5;spine=hips-shoulders
        if np.linalg.norm(spine)<.06*h:continue
        t=np.linspace(-.3,6.05,35)[:,None]
        axes.append(shoulders+.29*spine+.43*(ls-rs)*np.cos(t)+.33*spine*np.sin(t))
        axes.append(hips+.60*(lh-rh)*np.cos(t)+.16*spine*np.sin(t))
    return [(p,93) for p in axes],features,focus

def eye_marks(mid,d,v):
    # Place a pair of open arcs on the measured eye line. These are rough
    # position marks, not extra contour lines on the ink layer.
    t=np.linspace(-2.88,-.22,15)[:,None]
    a=np.linspace(-.65,3.79,20)[:,None]
    lids=[(mid+side*d+.20*np.cos(t)*d+.15*np.sin(t)*v,144) for side in (-.5,.5)]
    irises=[(mid+side*d+.115*np.cos(a)*d+.122*np.sin(a)*v,117) for side in (-.5,.5)]
    return lids+irises

def masses(src,alpha,lines,k,info,tonal):
    """Spend a small, fixed perimeter budget on forms, never a budget per edge."""
    h,w=alpha.shape;D=max(h,w);r=min(1,360/D)
    big,face,focus=figures(src,alpha,info)
    if not big:
        # Look for matching solid pupils with a light iris around each. This
        # looser test guides the head region but never infers individual facial strokes.
        gray=cv.cvtColor(src,cv.COLOR_BGR2GRAY);s=min(w,h)
        candidates=[]
        for c in cv.findContours(np.uint8(alpha>.26),cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,a,b=cv.boundingRect(c)
            if not (.011*s<a<.065*s and .65<a/b<1.35 and .59<cv.contourArea(c)/a/b<.83):continue
            cx=x+a//2;cy=y+b//2
            if gray[cy,cx]>115:continue
            t=np.linspace(0,6.28,20);xx=(cx+.76*a*np.cos(t)).astype(int);yy=(cy+.76*b*np.sin(t)).astype(int)
            if min(xx)<0 or max(xx)>=w or min(yy)<0 or max(yy)>=h:continue
            if np.median(gray[yy,xx])>int(gray[cy,cx])+33:candidates.append((cx,cy,a,b))
        pairs=[]
        for x,y,a,b in candidates[:100]:
            for X,Y,A,B in candidates[:100]:
                if not (.095*s<X-x<.38*s and 5*a<X-x<12*a and abs(Y-y)<.24*(X-x) and .82<A/a<1.22 and .82<B/b<1.22):continue
                if np.linalg.norm(src[Y,X].astype(float)-src[y,x])>48:continue
                d=np.array([X-x,Y-y]);v=np.array([y-Y,X-x]);mid=np.array([x+X,y+Y])*.5
                pairs.append((X-x,mid,d,v))
        if pairs and len(pairs)<5:
            _,mid,d,v=max(pairs,key=lambda a:a[0]);t=np.linspace(0,6.3,65)[:,None]
            big=[(mid+1.14*np.cos(t)*d+(1.29*np.sin(t)-.16)*v,90),
                 (np.array([mid-1.64*v,mid+1.17*v]),85),(np.array([mid-1.25*d,mid+1.25*d]),85)]
            focus=mid/[w,h]
            face.extend(eye_marks(mid,d,v))
    # On a thumbnail, select long smooth edges that cover different parts of the
    # page. Short loops, sharp zigzags, parallel edges and local texture drop out.
    small=cv.resize(src,None,fx=r,fy=r,interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(small,cv.COLOR_BGR2GRAY)
    used=np.zeros_like(gray);coverage=np.zeros((5,5))
    # Tone boundaries on a defocused thumbnail suggest the silhouette even
    # when jewelry, curls or foliage break every high-resolution line.
    field=cv.GaussianBlur(gray,(0,0),5.6)
    def mass_lines(percentile,limit):
        lvl=np.percentile(field,percentile)
        mask=np.uint8(field<lvl)
        mask=cv.morphologyEx(mask,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))
        edge=cv.morphologyEx(mask,cv.MORPH_GRADIENT,np.ones((3,3),'uint8'))
        edge[:3,:]=0;edge[-3:,:]=0;edge[:,:3]=0;edge[:,-3:]=0
        if focus is not None and info.get('faces'):
            for f in info['faces']:
                if len(f['jaw'])<3:continue
                pts=np.array(f['jaw'])*[w*r,h*r]
                c=np.mean(f['eyes'],axis=0)*[w*r,h*r]
                cv.ellipse(edge,tuple(c.astype('i')),(int(np.ptp(pts[:,0])*.5),int(np.ptp(pts[:,0])*.62)),0,0,360,0,-1)
        edge[used>0]=0
        seq,stride=paths(edge!=0);jobs=[];total=0
        for run in sorted(seq,key=len,reverse=True):
            if len(run)<43:break
            y,x=divmod(np.array(run),stride);p=np.column_stack((x-1,y-1))
            if np.linalg.norm(np.ptp(p,axis=0))<34:continue
            q=cv.approxPolyDP(p.astype('f'),4.4,False).reshape(-1,2)
            if len(q)<2:continue
            jobs.append((smooth_path(q/r),106))
            cv.polylines(used,[p.astype('i')],False,1,13)
            total+=len(run)
            if total>limit*D*r:break
        return jobs
    macro=mass_lines(58,2.7) if tonal or not big else []
    def curves(sigma,limit,cap):
        blur=cv.GaussianBlur(gray,(0,0),sigma)
        ed=cv.Canny(blur,10,24,L2gradient=True)
        seq,stride=paths(ed>0);cand=[]
        for run in seq:
            if len(run)<limit:continue
            y,x=divmod(np.array(run),stride);p=np.column_stack((x-1,y-1))
            extent=np.linalg.norm(np.ptp(p,axis=0))
            if extent<limit*.76 or extent<len(run)*.31:continue
            cand.append((extent**1.25/len(run)**.35,p))
        jobs=[];total=0.
        for _,p in sorted(cand,key=lambda item:-item[0]):
            x,y=p.T
            if used[y,x].mean()>.32:continue
            i,j=int(5*y.mean()/gray.shape[0]),int(5*x.mean()/gray.shape[1])
            if coverage[i,j]>1.6:continue
            q=cv.approxPolyDP(p.astype('f'),sigma*1.26,False).reshape(-1,2)
            if len(q)<2:continue
            q+=rng.normal(0,.36*sigma,q.shape)
            jobs.append((smooth_path(q/r),103 if sigma>2.5 else 135))
            total+=len(p)/r;coverage[i,j]+=.9
            cv.polylines(used,[p.astype('i')],False,1,round(4*sigma))
            if total>cap*D:break
        return jobs
    structure=macro+curves(3.15,29,1.35 if macro else (2.15 if big else 3.45))
    if not structure and not big and lines:
        for p in sorted(lines,key=lambda p:-np.linalg.norm(np.ptp(p,axis=0)))[:5]:
            q=cv.approxPolyDP(p.astype('f'),max(1,.018*D),False).reshape(-1,2)
            if len(q)>1:structure.append((smooth_path(q),99))
    if not structure and not big and lines:structure=[(lines[0],95)]
    if face:
        for f in info.get('faces',[]):
            pts=np.asarray(f['jaw'])
            if len(pts)>2:
                cv.fillConvexPoly(used,cv.convexHull(np.int32(pts*[w*r,h*r])),1)
    detail=face+(mass_lines(36,1.35) if tonal else [])+curves(1.62,24 if tonal else 17,2.4 if tonal else 7.3)
    return big+structure,detail,focus,len(face)

def pencil(alpha,k,lines,src,info,tonal):
    layout,jobs,focus,n=masses(src,alpha,lines,k,info or {},tonal)
    # The rough sketch is intentionally much sparser than the ink. Never
    # duplicate the same traced path at multiple levels of jitter.
    if not tonal:
        budget=0;D=max(alpha.shape)
        cells=np.zeros((5,5))
        for p in sorted(lines,key=len,reverse=True):
            if len(p)<max(12,38*k):continue
            if np.linalg.norm(np.ptp(p,axis=0))<len(p)*.39:continue
            x,y=np.int32(p.mean(0)*5/alpha.shape[::-1])
            if cells[y,x]>.62*D:continue
            q=cv.approxPolyDP(p.astype('f'),3.6*k,False).reshape(-1,2)
            if len(q)<2:continue
            cells[y,x]+=len(p)
            q+=rng.normal(0,1.45*k,q.shape)
            jobs.append((smooth_path(q),132));budget+=len(p)
            if budget>6*D:break
    if not jobs:jobs=[(p,126) for p in sorted(lines,key=len,reverse=True)[:5]]
    # Keep adjacent sketch marks together instead of alternating opposite
    # corners in descending length order. Face marks stay at the front.
    def nearby(queue):
        if len(queue)>400 or not queue:return queue
        out=[queue[0]];pending=queue[1:]
        while pending:
            tip=out[-1][0][-1]
            i=min(range(len(pending)),key=lambda j:min(np.linalg.norm(pending[j][0][0]-tip),np.linalg.norm(pending[j][0][-1]-tip)))
            q,level=pending.pop(i)
            if np.linalg.norm(q[-1]-tip)<np.linalg.norm(q[0]-tip):q=q[::-1]
            out.append((q,level))
        return out
    jobs=jobs[:n]+nearby(jobs[n:])
    return jobs,layout,focus

def trace(alpha,k,jobs):
    h,w=alpha.shape;draw=np.zeros((h,w),'uint8');time=np.full((h,w),np.inf,'f')
    clock=0.
    for p,level in jobs:
        for start,stop in zip(p,p[1:]):
            distance=np.linalg.norm(stop-start)
            n=max(1,int(distance/(8*k)));pts=np.rint(np.linspace(start,stop,n+1)*4).astype('i')
            for a,b in zip(pts,pts[1:]):
                clock+=(distance+.02)/n
                x,y=np.minimum(a,b)//4-4;X,Y=np.maximum(a,b)//4+5
                x=max(x,0);y=max(y,0);X=min(X,w);Y=min(Y,h)
                if X<=x or Y<=y:continue
                patch=np.zeros((Y-y,X-x),'uint8')
                off=np.int32([4*x,4*y])
                cv.line(patch,tuple(a-off),tuple(b-off),int(level*rng.uniform(.76,1.08)),max(1,round(k*1.55)),cv.LINE_AA,2)
                dst=draw[y:Y,x:X];np.maximum(dst,patch,out=dst)
                t=time[y:Y,x:X];np.minimum(t,clock,out=t,where=patch>0)
    time/=max(clock,.001)
    tone=(draw.astype('f')*rng.uniform(.71,1.08,(h,w)).astype('f'))[:,:,None]*np.array([.59,.84,.99],'f')
    return np.uint8(255-tone),time

def areas(src,alpha,k,axes,structure):
    # CIELAB palette segmentation. Strong narrow ink strokes are separate from the coloured paper.
    h,w=alpha.shape;blur=cv.bilateralFilter(src,7,20,4);lab=cv.cvtColor(blur,cv.COLOR_BGR2LAB)
    sm=cv.resize(lab,None,fx=min(1,264/max(h,w)),fy=min(1,264/max(h,w)),interpolation=cv.INTER_AREA)
    sample=sm.reshape(-1,3).astype('f');K=min(24,max(3,int(np.std(sample[:,0])*.26+10)))
    _,_,centres=cv.kmeans(sample,K,None,(cv.TERM_CRITERIA_EPS|cv.TERM_CRITERIA_MAX_ITER,18,.4),2,cv.KMEANS_PP_CENTERS)
    from scipy.spatial import cKDTree
    raw_labels=cKDTree(centres).query(lab.reshape(-1,3))[1].reshape(h,w).astype('uint8')
    labels=cv.medianBlur(raw_labels,odd(k*5))
    seed=np.zeros((h,w),'int32');num=0;threshold=max(16,h*w//2800)
    for color in range(K):
        mask=((labels==color)&(alpha<.53)).astype('uint8');n,cc,stats,_=cv.connectedComponentsWithStats(mask,8)
        good=np.flatnonzero(stats[:,4]>=threshold);good=good[good!=0];mapping=np.zeros(n,'int32');mapping[good]=num+np.arange(1,len(good)+1);num+=len(good);seed+=mapping[cc]
    if not num:seed[:]=1;num=1
    y,x=distance_transform_edt(seed==0,return_distances=False,return_indices=True);regs=seed[y,x];del x,y
    # Distance alone can leak a background colour through ink into a small
    # island (laces, eyes, pendants). Rescue incompatible fills with a
    # representative of their *own* source palette, not a neighbouring shape.
    seed_colour=np.zeros(num+1,'uint8')
    np.maximum.at(seed_colour,seed,labels)
    assigned=centres[seed_colour[regs]]
    mismatch=(np.sum((lab-assigned)**2,axis=2)>24**2)&(alpha<.84)
    del assigned
    rescue=np.unique(raw_labels[mismatch])
    if len(rescue):
        mapping=np.zeros(K,'int32')
        mapping[rescue]=num+1+np.arange(len(rescue))
        regs[mismatch]=mapping[raw_labels[mismatch]]
        num+=len(rescue)
    bins=np.bincount(regs.ravel(),minlength=num+1);rim=np.bincount(np.r_[regs[0],regs[-1],regs[:,0],regs[:,-1]],minlength=num+1)
    bg=set(np.flatnonzero((rim>.065*(2*w+2*h))&(bins>.06*h*w)))
    # Flat colour is deliberately lighter than the final cel shading. Never recolour the last stage.
    total=np.bincount(seed.ravel(),minlength=num+1).clip(1)
    pal=np.stack([np.bincount(seed.ravel(),weights=ch.ravel(),minlength=num+1)/total for ch in cv.split(blur)],1)
    if len(rescue):
        pal[mapping[rescue]]=cv.cvtColor(np.uint8(np.rint(centres[rescue]))[None],cv.COLOR_LAB2BGR)[0]
    # Consolidate shadow variants of similar hue for the flat pass.
    labpal=cv.cvtColor(np.uint8(pal[None]),cv.COLOR_BGR2LAB)[0].astype('f')
    family=np.arange(num+1)
    # Keep all pieces that have the same colour together. Never borrow a
    # background colour or brighten one lock of hair but not its neighbour.
    locked=np.zeros(num+1,bool);locked[0]=True
    for i in bg:locked[i]=True
    for i in np.argsort(-bins):
        if locked[i]:continue
        delta=labpal[i]-labpal;light=delta[:,0];ab=np.linalg.norm(delta[:,1:],axis=1)
        same=(np.abs(light)<10)&(ab<4)
        shadow=(light>=10)&(light<53)&(ab<7.8)&(bins<bins[i]*.6)
        take=(same|shadow)&~locked
        family[take]=i;locked[take]=True
    flatpal=pal[family]*.93+pal*.07
    base=flatpal[regs]*.96+blur*.04
    # Rare colours may be missing from a small palette. Limit the error
    # with coarse local swatches rather than revealing full source texture.
    suspect=np.max(np.abs(base-blur),axis=2)>48
    if suspect.any():
        base[suspect]=np.clip(np.rint(blur[suspect].astype('f')/24)*24,0,255)
    base=base*.9+255*.1;inkmix=np.minimum(src,61).astype('f');a=alpha[:,:,None]
    flat=(base*(1-a)+inkmix*a).astype('uint8');clean=(255*(1-a)+inkmix*a).astype('uint8')
    unchanged=(cv.absdiff(src,clean).max(2)<=3)&(cv.absdiff(flat,clean).max(2)<=4)
    flat[unchanged]=clean[unchanged]
    order=regs.ravel().argsort(kind='stable');groups=[]
    for i,ix in enumerate(np.split(order,bins.cumsum()[:-1])):
        if not ix.size:continue
        y,x=divmod(ix,w);score=(i in bg)*2+abs(x.mean()/w-.5)*.58+y.mean()/h*.42-.1*np.log(len(ix)/(h*w))
        groups.append((score,ix))
    # Lay in related flat colours in one sitting. For shading revisit broad
    # areas before small accents, regardless of palette.
    priorities={}
    for score,ix in groups:
        f=family[regs.flat[ix[0]]]
        priorities[f]=min(priorities.get(f,np.inf),score)
    ranks=Portrait(axes).colour_order(regs,family,bg) if axes else {}
    def group_key(item):
        score,ix=item
        f=family[regs.flat[ix[0]]]
        return ranks.get(f,3),priorities[f],score
    # Ordered material masks clip the brush, never reorder it by camera.
    material=np.zeros(h*w,'i')
    rank={}
    for score,ix in sorted(groups,key=group_key):
        f=family[regs.flat[ix[0]]]
        material[ix]=rank.setdefault(f,len(rank))
    material=material.reshape(h,w)
    # A shirt and its backdrop can be the same colour. A palette alone
    # would paint through the silhouette. Close small line gaps and keep
    # large paper-connected regions in a later, separate group.
    edge=cv.dilate(np.uint8(structure>.21),np.ones((odd(3*k),)*2,'uint8'))
    n,parts,stats,_=cv.connectedComponentsWithStats(1-edge,8)
    outside=np.zeros(n,bool)
    rim=np.unique(np.r_[parts[0],parts[-1],parts[:,0],parts[:,-1]])
    outside[rim]=stats[rim,4]>.025*h*w
    outside[0]=False
    outer=outside[parts]
    enclosed=(edge==0)&~outer
    if outer.mean()>.10 and enclosed.mean()>.05:
        # Attach boundary pixels to their nearest side. No change to the
        # colour layers themselves, only to the time at which they are drawn.
        y,x=distance_transform_edt(edge,return_distances=False,return_indices=True)
        exterior=outer[y,x]
        # Only defer colours which occupy a substantial portion of the
        # outside. A sleeve touching a canvas edge need not be background.
        area=np.bincount(material[exterior],minlength=len(rank))
        interior=np.bincount(material[~exterior],minlength=len(rank))
        backdrop=(area>.10*h*w)&(area>interior*1.3)
        material[exterior&backdrop[material]]+=len(rank)
    return clean,flat,material

from dataclasses import dataclass

@dataclass
class Pass:
    name:str
    ix:np.ndarray       # ordered canvas offsets; not screen coordinates
    values:np.ndarray
    ends:np.ndarray     # boundaries between physical brush dabs / pen samples
    cost:np.ndarray
    signal:np.ndarray  # maximum per-channel change in canvas order
    radius:int
    weight:float
    zoom:int=0
    after:object=None
    start:int=0
    stop:int=0

def brush_path(h,w,radius,phase):
    """Plan an unbroken succession of curved sweeps in canvas coordinates.
    Adjacent lanes reverse at the edge. Disks overlap even at the inflections.
    This function has no access to the camera, source colours or output fps."""
    vertical=phase%2==1
    W,H=(h,w) if vertical else (w,h)
    r=radius
    spacing=max(1,int(r*1.18));step=max(1,int(.46*r))
    # Local excursions rather than one straight scan across the entire canvas.
    bands=max(1,round(W/max(r*9,.24*W)))
    bounds=np.rint(np.linspace(0,W-1,bands+1)).astype(int)
    groups=[]
    for i in range(bands):
        left,right=bounds[i:i+2]
        q=np.linspace(left,right,max(2,1+math.ceil((right-left)/step)))
        paths=[]
        for row,y in enumerate(range(-spacing,H+2*spacing,spacing)):
            x=q if row%2==0 else q[::-1]
            yy=y+r*(.67*np.sin(x/(3.1*r)+phase)+.46*np.sin(x/(1.9*r)+.23*row+i))
            yy=yy.clip(0,H-1)
            # Bend both ends of a stroke so the boundary between bands
            # interlocks instead of creating a visible rectangular tile.
            xx=x+r*(.72*np.sin(yy/(2.85*r)+phase)+.36*np.sin(yy/(1.8*r)))
            xx=xx.clip(0,W-1)
            if i==0:xx[x==left]=0
            if i==bands-1:xx[x==right]=W-1
            paths.append(np.column_stack((xx,yy)))
        group=np.vstack(paths)
        groups.append(group if i%2==0 else group[::-1])
    route=np.rint(np.vstack(groups)).astype('i')
    if vertical:route=route[:,::-1].copy()
    if phase%4>=2:route[:,0]=w-1-route[:,0]
    return route

def footprints(mask,r,phase):
    """Rasterise disk contacts in trajectory order. Later strokes can only
    paint the pixels left untouched by earlier strokes on this layer."""
    h,w=mask.shape
    route=brush_path(h,w,r,phase)
    stamp=np.zeros((h,w),np.int32)
    for i in range(len(route)-1,-1,-1):
        cv.circle(stamp,tuple(route[i]),r,i+1,-1)
    # Cover narrow corners missed by the variable curvature. Join each fill
    # to the nearest stroke, never put all residual pixels on the last frame.
    holes=(stamp==0)&mask
    if np.any(holes):
        from scipy.spatial import cKDTree
        tree=cKDTree(route)
        more=[]
        for y,x in zip(*np.nonzero(holes)):
            if stamp[y,x]:continue
            more.append((int(x),int(y)))
            y0=max(0,y-r);x0=max(0,x-r)
            roi=stamp[y0:y+r+1,x0:x+r+1]
            patch=np.zeros(roi.shape,'uint8')
            cv.circle(patch,(int(x-x0),int(y-y0)),r,1,-1)
            roi[(roi==0)&(patch!=0)]=len(route)+len(more)
        if more:
            order=np.r_[np.arange(len(route)),tree.query(more)[1]+.5].argsort(kind='stable')
            renumber=np.zeros(len(order)+1,'i');renumber[order+1]=np.arange(1,len(order)+1)
            stamp=renumber[stamp];route=np.vstack([route,more])[order]
    return stamp,route

def local_order(route,r):
    """Index local brush cells along a continuous space-filling curve.
    Clipping a long serpentine by colour otherwise scatters consecutive
    contacts across the page. Keep the brush order inside each cell."""
    x,y=(route//max(1,int(1.7*r))).astype('int64').T
    order=np.zeros(len(x),'int64')
    side=1<<int(max(x.max(),y.max())).bit_length()
    s=side//2
    while s:
        rx=(x&s)!=0;ry=(y&s)!=0
        order+=(s*s)*((3*rx)^ry)
        flip=rx&~ry
        x[flip]=s-1-x[flip];y[flip]=s-1-y[flip]
        x[~ry],y[~ry]=y[~ry],x[~ry]
        s//=2
    ranks=np.empty(len(route),'int64')
    ranks[np.argsort(order,kind='stable')]=np.arange(len(route))
    return ranks

def group_pass(name,current,target,mask,r,weight,phase=0,times=None,zoom=0,materials=None):
    """Partition a layer into complete contacts; never derive a cursor by
    averaging widely separated pixels. Empty dabs are pen-up travel."""
    h,w=mask.shape
    ix=np.flatnonzero(mask).astype('i')
    if not len(ix):return None
    if times is None:
        stamp,route=footprints(mask,r,phase)
        keys=stamp.ravel()[ix]
        if materials is not None:
            # Clip the same stroke path by material, finishing one material
            # before the next (e.g. skin, hair and cloth).
            keys=keys.astype('int64')+(len(route)+1)*materials.ravel()[ix].astype('int64')
    else:keys=times.ravel()[ix]
    priority=keys
    if materials is not None:
        stride=len(route)+1
        priority=(keys//stride)*stride+local_order(route,r)[keys%stride-1]
    order=np.argsort(priority,kind='stable')
    keys=keys[order];ix=ix[order]
    ends=np.r_[np.flatnonzero(keys[1:]!=keys[:-1])+1,len(ix)].astype('i')
    starts=np.r_[0,ends[:-1]]
    dest=current.reshape(-1,3)
    values=target.reshape(-1,3)[ix]
    delta=np.abs(values.astype('int16')-dest[ix]).max(1).astype('uint8')
    sizes=ends-starts
    # A stamp can cover both a dark line and almost unchanged paper. Choose
    # the closest visible pixel, not an arbitrary anti-aliased edge pixel.
    peak=np.maximum.reduceat(delta,starts)
    if times is None:
        centres=route[(keys[starts]%(len(route)+1))-1]
        cx=np.repeat(centres[:,0],sizes);cy=np.repeat(centres[:,1],sizes)
        yy,xx=divmod(ix,w);dist=(xx-cx)**2+(yy-cy)**2
        dist[delta<np.repeat(np.minimum(peak,12),sizes)]=np.iinfo(dist.dtype).max
        nearest=np.minimum.reduceat(dist,starts)
        pick=np.minimum.reduceat(np.where(dist==np.repeat(nearest,sizes),np.arange(len(ix)),len(ix)),starts)
    else:
        pick=np.maximum.reduceat(np.where(delta==np.repeat(peak,sizes),np.arange(len(ix)),-1),starts)
    for data in (ix,values,delta):
        data[ends-1],data[pick]=data[pick].copy(),data[ends-1].copy()
    # Keep faint corrections for the exact finish, but charge time only
    # for work with a visible change when the pass has such work.
    visible=delta>=min(6,int(peak.max()))
    count=np.add.reduceat(visible,starts,dtype=np.int64)
    energy=np.add.reduceat(delta*visible,starts,dtype=np.int64)/np.maximum(1,count)
    cost=count**.62*(.66+np.sqrt(energy/128)*.6)
    dest[ix]=values
    return Pass(name,ix,values,ends,cost,delta,r,weight,zoom)

def region_mask(shape,focus,span):
    h,w=shape
    y,x=np.ogrid[:h,:w]
    dx=(x-focus[0]*w)/min(.228*w,span)
    dy=(y-focus[1]*h)/min(.224*h,span*1.18)
    return dx*dx+dy*dy<=1

def head_strokes(ink_mask,ids,local,mass,focus,span,k):
    """When a face was measured, finish its framing strokes and features
    before the torso. Assign each entire stroke once, even across a boundary."""
    h,w=ink_mask.shape
    y,x=np.nonzero(ink_mask)
    labels=ids[y,x]
    n=int(ids.max())+1
    weights=np.bincount(labels,minlength=n).clip(1)
    u=(np.bincount(labels,weights=x,minlength=n)/weights-focus[0]*w)/span
    v=(np.bincount(labels,weights=y,minlength=n)/weights-focus[1]*h)/span
    ext=np.zeros(n,'f')
    np.maximum.at(ext,labels,mass[y,x])
    # Envelope of the head, including the outer hair. Avoid nearby details
    # of the outfit, and keep small feature strokes for the zoomed pass.
    head=(u**2+((v+.17)/1.13)**2)<1.48
    core=(u**2+((v-.08)/.85)**2)<.39
    major=head&~core&(ext>max(25*k,.18*span))
    first=ink_mask&major[ids]
    near=split_ink(ink_mask,ids,local)&~first
    return first,near

def split_ink(mask,ids,where):
    bad=np.bincount(ids[mask&~where],minlength=int(ids.max())+1)
    return mask&(bad[ids]==0)

def outlines(src,k,axes=None):
    ranges=np.ptp(src.reshape(-1,3),axis=0)
    if ranges.max()<6:raise ValueError('画面几乎是纯色，请选择其他原画。')
    def candidates():
        yield ink(src,k)
        # Two saturated regions can have the same luminance. In that case
        # even normalizing the grey channel produces a blank page.
        for plane in (cv.cvtColor(src,cv.COLOR_BGR2GRAY),src[:,:,ranges.argmax()]):
            if np.ptp(plane)<6:continue
            enhanced=cv.normalize(plane,None,0,255,cv.NORM_MINMAX)
            yield ink(cv.cvtColor(enhanced,cv.COLOR_GRAY2BGR),k)
    for a in candidates():
        lines=[];phases=[]
        axes_used=guides(a) if axes is None else axes
        pen,mass,ids=strokes(a,k,lines,phases,axes_used)
        if ids is not None:return a,lines,phases,axes_used,pen,mass,ids
    raise ValueError('没有识别到轮廓，请选择对比更明显的原画。')

def analysis_source(file,src,limit):
    # Geometry is measured once at a fixed scale. Small inputs are never
    # enlarged. Keep the original export raster for all final colour work.
    if limit==1440 or max(src.shape[:2])<min(limit,1440):return src
    return load(file,1440)

def construction(reference,src,info,tonal):
    rh,rw=reference.shape[:2];rk=max(.45,max(rh,rw)/1152)
    a,lines,phases,axes,pen,mass,ids=outlines(reference,rk)
    jobs,layout,focus=pencil(a,rk,lines,reference,info,tonal)
    has_face=focus is not None
    if focus is None:
        if axes:focus=axes[3].mean(0)/[rw,rh]
        else:
            heat=cv.resize(a,(80,80),interpolation=cv.INTER_AREA)
            y,x=np.unravel_index(cv.GaussianBlur(heat,(0,0),8,borderType=cv.BORDER_CONSTANT).argmax(),heat.shape)
            focus=np.array([(x+.5)/80,(y+.5)/80])
    h,w=src.shape[:2]
    if (rh,rw)!=(h,w):
        scale=np.array([w/rw,h/rh])
        def mapped(q):return (q+.5)*scale-.5
        axes=[mapped(q) for q in axes]
        jobs=[(mapped(q),level) for q,level in jobs]
        layout=[(mapped(q),level) for q,level in layout]
        del lines,pen,mass,ids
        if not tonal:
            a,_,phases,axes,pen,mass,ids=outlines(src,max(.45,max(h,w)/1152),axes)
        else:
            a=np.zeros((h,w),'f')
            pen=mass=ids=None
    return a,phases,axes,pen,mass,ids,jobs,layout,focus,has_face

def make_plan(src,info,style,reference=None):
    global rng
    rng=np.random.default_rng(851);cv.setRNGSeed(828)
    h,w=src.shape[:2];D=max(h,w);k=max(.45,D/1152)
    tonal=style in ('paint','real')
    if reference is None:reference=src
    a,phases,axes,pen,mass,ids,jobs,layout,focus,has_face=construction(reference,src,info,tonal)
    draft,skT=trace(a,k,jobs)
    guide,gt=trace(a,k,layout)
    structure=a
    if not tonal:
        peak=np.zeros(ids.max()+1,'f')
        np.maximum.at(peak,ids[a>0],a[a>0])
        remove=((mass<k*20)&(peak[ids]<.80))|((mass<k*9)&(peak[ids]<.96))
        if phases:
            # Retain delicate facial accents, not every stray hair or trim.
            remove&=np.array([0]+phases)[ids]>1
        if np.any(a[~remove]>.12):a=np.where(remove,0,a)
    span=.235*min(w,h)
    if has_face and info.get('faces'):
        face=min(info['faces'],key=lambda f:np.linalg.norm(np.mean(f['eyes'],axis=0)-focus))
        span=np.clip(np.linalg.norm(np.diff(np.array(face['eyes'])*[w,h],axis=0))*1.45,.13*min(w,h),.30*min(w,h))
    local=region_mask((h,w),focus,span)
    paper=np.full_like(src,255);canvas=paper.copy()
    passes=[]
    def add(name,target,radius,weight,phase=0,times=None,zone=None,zoom=0,materials=None):
        mask=cv.absdiff(canvas,target).max(2)>0
        if zone is not None:mask&=zone
        if not mask.any():return
        p=group_pass(name,canvas,target,mask,max(2,int(round(radius*k))),weight,phase,times,zoom,materials)
        passes.append(p)
    def fade(target):
        if passes:passes[-1].after=target
        canvas[:]=target
    add('构图',guide,4,1.68,times=gt)
    faint=cv.addWeighted(guide,.34,paper,.66,0)
    fade(faint)
    sketch=np.minimum(draft,faint)
    add('起稿',sketch,4,2.22,times=skT)
    fade(cv.addWeighted(sketch,.45 if tonal else .29,paper,.55 if tonal else .71,0))
    if tonal:
        block,dark,lit,materials=colour_layers(src,draft,k,style=='real')
        add('铺固有色',block,43,2.45,0,materials=materials)
        add('铺暗部',dark,32,1.55,1)
        add('面部明暗' if info.get('faces') else '局部明暗',lit,22,1.18,2,zone=local,zoom=1)
        add('塑造亮面',lit,26,1.45,2)
        stills=[('01-起稿',sketch),('02-固有色',block),('03-明暗',lit)]
    else:
        clean,flat,materials=areas(src,a,k,axes,structure)
        ink_mask=clean.min(2)<255
        if phases:
            part=np.array([-1]+phases)[ids]
            near=ink_mask&(part==1)
            first=ink_mask&(part==0)
        elif has_face:
            first,near=head_strokes(ink_mask,ids,local,mass,focus,span,k)
        else:
            near=split_ink(ink_mask,ids,local)
            # Complete the major silhouettes before the local marks. Both
            # partitions are made ONCE, in the source image coordinate system.
            first=ink_mask&~near&(mass>=max(54*k,np.percentile(mass[ink_mask],62)))
        add('勾轮廓',clean,4,1.3,times=pen,zone=first)
        add('勾局部',clean,4,1.35,times=pen,zone=near,zoom=1)
        add('整理线条',clean,4,1.7,times=pen,zone=ink_mask&~(first|near))
        fade(clean)
        if style=='ink':
            gray=cv.cvtColor(src,cv.COLOR_BGR2GRAY)
            flat=cv.cvtColor(gray,cv.COLOR_GRAY2BGR)
            add('补灰调',flat,23,1.45,1)
        else:
            add('分区铺色',flat,37,2.35,1,materials=materials)
            # Separate cool/dark cel shadows from the subsequent light pass.
            shade=cv.cvtColor(src,cv.COLOR_BGR2GRAY).astype('i')<cv.cvtColor(flat,cv.COLOR_BGR2GRAY).astype('i')-9
            shade=cv.morphologyEx(shade.astype('uint8'),cv.MORPH_OPEN,np.ones((3,3),'uint8'))!=0
            add('铺暗部',cv.addWeighted(flat,.16,src,.84,0),23,1.1,2,zone=shade)
        stills=[('01-起稿',sketch),('02-线稿',clean),('03-灰调' if style=='ink' else '03-铺色',flat)]
    # Small positive luminance residuals (specular glints) are reserved for
    # the last pass. All other correction pixels are painted exactly once.
    lum=cv.cvtColor(src,cv.COLOR_BGR2GRAY)
    glint=(lum.astype('i')-cv.GaussianBlur(lum,(0,0),max(1,4*k))>22)&(lum>162)
    # Contrast against the neighbourhood alone includes white paper along
    # ink edges. A final glint must actually brighten the painted surface.
    current=cv.cvtColor(canvas,cv.COLOR_BGR2GRAY)
    glint&=(lum.astype('i')-current>=12)
    add('刻画局部',src,15,1.4,3,zone=local&~glint,zoom=2)
    add('细化材质',src,17,2.1,0,zone=~glint)
    add('补高光',src,10,.42,2,zone=glint)
    assert np.array_equal(canvas,src)
    return passes,stills+[('04-成图',src)],focus


def track(path,seconds,amp,passes):
    from scipy.signal import butter,sosfilt
    rate=44100;ns=int(seconds*rate);raw=rng.normal(size=ns);out=np.zeros(ns);env=np.zeros(ns)
    for p in passes:
        a,b=p.start/len(amp),p.stop/len(amp)
        level,lo,hi=(.63,720,5800) if p.radius<=7 else (.42,220,2900)
        j=int(ns*a);end=int(ns*b);f=sosfilt(butter(2,(lo,hi),btype='bandpass',fs=rate,output='sos'),raw[j:end]);out[j:end]=level*f
        while j<end:
            n=min(end-j,int(rate*rng.uniform(.046,.26)));u=np.arange(n)/max(1,n)
            env[j:j+n]=np.sin(u*math.pi)**.68*rng.uniform(.36,1.0)*(.8+.15*np.sin(u*math.pi*7));j+=n+int(rate*rng.uniform(.005,.042))
    out*=env*np.interp(np.arange(ns)/ns,np.linspace(0,1,len(amp)),amp)
    with wave.open(str(path),'wb') as f:
        f.setnchannels(1);f.setframerate(rate);f.setsampwidth(2);f.writeframes((out*3600).clip(-32768,32767).astype('<i2').tobytes())

class Camera:
    """Read-only view on the timed plan. Never receives editable stroke order."""
    def __init__(self,size,count,mode,rotate=True):
        self.h,self.w=size;self.count=count;self.mode=mode
        self.pose=np.tile([.5,.5,1.,0.],(count,1))
        self.rotate=rotate
    def box(self,where,z,angle=0.):
        # Fit all four corners of the viewport within the image. With this
        # conservative angle bound, the entire gesture also stays inside.
        aspect=self.h/self.w
        limit=(z-1)*min(aspect,1/aspect)*.94
        t=np.clip(angle,-limit,limit) if self.rotate else 0.
        half=(math.cos(t)+abs(math.sin(t))*np.array([aspect,1/aspect]))/(2*z)
        return np.r_[np.clip(where,half,1-half),z,t]
    def move(self,first,last,target):
        # Pen lifted. A quick pinch settles before the next stroke, and the
        # twist follows a fraction later. Interpolate log magnification for a bounded push-in.
        origin=self.pose[first].copy()
        assert last>first
        for f in range(first+1,last):
            t=(f-first)/(last-first)
            def ease(x):return x*x*(3-2*x)
            u=ease(t+.12*t*(1-t))
            z=origin[2]*(target[2]/origin[2])**u
            angle=origin[3]+ease(t-.18*t*(1-t))*(target[3]-origin[3])
            self.pose[f]=self.box((1-u)*origin[:2]+u*target[:2],z,angle)
        self.pose[last:]=target
    def matrix(self,pose):
        x,y,z,t=pose;c=math.cos(t)*z;s=math.sin(t)*z
        m=np.array([[c,-s,0],[s,c,0]])
        size=np.array([self.w,self.h])
        m[:,2]=(size-1)/2-m[:,:2]@(size*pose[:2]-.5)
        return m
    def project(self,ix,pose):
        y,x=divmod(ix,self.w);m=self.matrix(pose)
        return ((m[0,0]*x+m[0,1]*y+m[0,2]+.5)/self.w,(m[1,0]*x+m[1,1]*y+m[1,2]+.5)/self.h)
    def crop(self,frame,f):
        if self.pose[f,2]<=1.00000001:return frame
        return cv.warpAffine(frame,self.matrix(self.pose[f]),(self.w,self.h),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    def brush(self,img,f,point,radius):
        pos=self.matrix(self.pose[f])@np.array([*point,1.])
        pt=tuple(np.rint(pos).astype(int));r=round(radius*self.pose[f,2])
        cv.circle(img,pt,r,(250,250,250),2,cv.LINE_AA);cv.circle(img,pt,r,(75,69,60),1,cv.LINE_AA)


def timing(passes,count,size,gestures=None):
    """Allocate frames by workload. A camera rest is charged only if used."""
    if gestures is None:gestures={i for i,p in enumerate(passes) if p.zoom}
    h,w=size;D=max(h,w)
    pause=max(1,min(9,round(count*.007)))
    tail=max(6,min(48,round(count*.047)))
    travel=min(18,round(8+count*.01),max(5,count//30))
    start=round(count*.005)
    gap=pause*len(passes)+2*travel*len(gestures)
    available=count-tail-start-gap
    weight=[]
    for p in passes:
        active=np.count_nonzero(p.signal>=6)/(h*w)
        work=np.count_nonzero(p.cost)/(D/1152)
        scale=np.clip(.28+active**.48+.22*np.log1p(work/480),.20,1.72)
        if p.radius<.01*D and p.name not in ('补高光','刻画局部'):
            scale=np.clip((work/2200)**.38,.36,1.9)
        weight.append(p.weight*scale*min(1.,int(p.signal.max())/12))
    assert available>=len(passes)
    # A tiny accent cannot occupy more frames than there are actual marks.
    # Redistribute spare time before scheduling; never emit duplicate cuts.
    caps=np.array([np.count_nonzero(p.signal>=min(6,int(p.signal.max()))) for p in passes])
    durations=np.ones(len(passes),dtype=int)
    spare=min(available,int(caps.sum()))-len(passes)
    while spare>0:
        wgt=np.where(durations<caps,weight,0.)
        extra=np.diff(np.rint(np.r_[0,np.cumsum(wgt)]/wgt.sum()*spare)).astype(int)
        extra=np.minimum(extra,caps-durations)
        durations+=extra;spare-=int(extra.sum())
    for i,(p,d) in enumerate(zip(passes,durations)):
        rest=travel if i in gestures else 0
        p.start=start+rest;p.stop=p.start+d
        start=p.stop+pause+rest
    return travel

def framing(passes,size,count,mode,rotate,travel,gestures=None):
    cam=Camera(size,count,mode,rotate)
    if mode=='off':return cam
    h,w=size
    for i,p in enumerate(passes):
        if gestures is not None and i not in gestures:continue
        if not p.zoom or p.stop-p.start<max(10,travel):continue
        y,x=divmod(p.ix,w)
        centre=np.array([x.min()+x.max()+1,y.min()+y.max()+1])/[2*w,2*h]
        amount={'soft':.44,'auto':.91,'close':1.36}[mode]
        amount*=max(.4,min(1,max(size)/1060))
        if p.zoom==1:amount*=.84
        # Limit the relative zoom speed and avoid punching in very far
        # for a detail that occupies only a fraction of a second.
        amount=min(amount,math.expm1(.057*travel),.035*(p.stop-p.start))
        # Determine the resting tilt from local stroke orientation.
        sample=p.ix[p.ends-1]
        dy,dx=divmod(sample,w);slope=np.sign((np.diff(dx).astype(float)*np.diff(dy)).sum())
        sign=(slope or 1) if p.zoom==1 else -(slope or 1)
        angle=math.radians({'soft':5,'auto':11,'close':14}[mode])*sign
        angle*=min(1,travel/15)
        if p.zoom==2:angle*=.57
        for ratio,twist in ((1,1),(.91,.6),(.82,.28),(.82,0),(.65,0),(.42,0)):
            pose=cam.box(centre,1+amount*ratio,angle*twist)
            u,v=cam.project(p.ix,pose)
            if min(u.min(),v.min(),1-u.max(),1-v.max())>.012:
                cam.move(p.start-travel-1,p.start-1,pose)
                cam.move(p.stop,p.stop+travel,cam.pose[0].copy())
                break
    return cam

def schedule(passes,size,count,mode,rotate):
    """Reclaim skipped gestures without ever changing the brush order.
    Dropping a rest can only shrink this set, so the loop is bounded."""
    gestures={i for i,p in enumerate(passes) if p.zoom and mode!='off'}
    while True:
        travel=timing(passes,count,size,gestures)
        cam=framing(passes,size,count,mode,rotate,travel,gestures)
        active={i for i in gestures if cam.pose[passes[i].start,2]>1}
        if active==gestures:return cam
        gestures=active

def samples(p):
    """End each frame on a visible stamp. Coalesce adjacent low-contrast
    corrections, including the tail. Never permute the contact sequence."""
    count=p.stop-p.start
    valid=np.flatnonzero(p.cost)
    time=np.cumsum(p.cost[valid],dtype=float)
    goals=np.arange(1,count+1)*time[-1]/count
    if len(valid)>=count:
        cuts=np.searchsorted(time,goals)
        ends=p.ends[valid]
    else:
        # At high frame counts split large contacts between visible pixels.
        ends=np.flatnonzero(p.signal>=min(6,int(p.signal.max())))+1
        right=np.searchsorted(ends,p.ends[valid],side='right')
        cuts=np.rint(np.interp(goals,np.r_[0,time],np.r_[0,right])).astype(int)-1
    assert len(ends)>=count
    i=np.arange(count)
    cuts=np.clip(np.maximum.accumulate(cuts-i),0,len(ends)-count)+i
    out=ends[cuts]
    out[-1]=len(p.ix)
    return out

def frames(src,passes,count,cursor,camera,observer=None):
    h,w=src.shape[:2];canvas=np.full_like(src,255);dest=canvas.reshape(-1,3);f=0
    for i,p in enumerate(passes):
        while f<p.start:
            yield f,camera.crop(canvas,f),p.name,0
            f+=1
        prev=0
        for j in samples(p):
            new=p.ix[prev:j]
            dest[new]=p.values[prev:j]
            assert len(new)
            signal=p.signal[prev:j]
            # Usually the last point is best. On a dim residual tail look
            # back only inside this frame, never into the previous stroke.
            pos=-1
            if signal[-1]<12:
                pos=-1-int(np.argmax(signal[::-1]>=min(12,int(signal.max()))))
            cy,cx=divmod(int(new[pos]),w)
            point=(cx,cy)
            if observer is not None:observer(f,p,new,point)
            img=camera.crop(canvas,f)
            if cursor and point is not None:
                if img is canvas:img=canvas.copy()
                camera.brush(img,f,point,p.radius)
            yield f,img,p.name,len(new)
            f+=1;prev=j
        assert prev==len(p.ix) and f==p.stop
        if p.after is not None:
            fade=max(1,min(9,round(count*.007)))
            for t in range(1,fade+1):
                img=cv.addWeighted(canvas,1-t/fade,p.after,t/fade,0)
                yield f,camera.crop(img,f),p.name,0
                f+=1
            canvas[:]=p.after
    assert np.array_equal(canvas,src)
    while f<count:
        yield f,camera.crop(canvas,f),'定格成图',0
        f+=1
    assert f==count and np.allclose(camera.pose[-1],[.5,.5,1,0])

def render(args,out):
    if getattr(sys,'frozen',False):
        ff=str(Path(sys.executable).resolve().parent/'ffmpeg')
        if not os.access(ff,os.X_OK):raise ValueError('找不到内置编码器，请重新安装画迹。')
    else:
        ff=shutil.which('ffmpeg') or next((x for x in ('/opt/homebrew/bin/ffmpeg','/usr/local/bin/ffmpeg') if os.path.isfile(x)),None)
    if not ff:raise ValueError('未找到 FFmpeg，请先安装。')
    report(1,'读取原画')
    src=load(args.source,args.size);h,w=src.shape[:2]
    style=classify(args.source) if args.style=='auto' else args.style
    names={'cel':'动漫平涂','paint':'插画厚涂','real':'写实绘画','ink':'黑白线稿'}
    report(4,'分析构图 · '+names[style])
    reference=analysis_source(args.source,src,args.size)
    info=landmarks(reference)
    report(8,'规划笔顺与色层')
    passes,stills,focus=make_plan(src,info,style,reference)
    del reference
    framesN=args.seconds*30
    report(15,'安排笔触和抬笔间隔')
    camera=schedule(passes,(h,w),framesN,args.zoom,not args.no_rotate)
    if not args.no_stills:
        folder=out/'封面素材';folder.mkdir()
        for name,img in stills:
            if not cv.imwrite(str(folder/(name+'.png')),img):raise ValueError('无法写入关键帧')
    del stills
    result=out/'绘画延时.mp4';audio=not args.silent;inter=out/'silent.mp4' if audio else result
    cmd=[ff,'-nostdin','-loglevel','error','-f','rawvideo','-s',f'{w}x{h}','-pix_fmt','bgr24','-r','30','-i','-','-an','-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-threads','4','-crf','15','-pix_fmt','yuv420p','-preset','veryfast','-movflags','+faststart',str(inter)]
    amp=[];proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i,frame,label,n in frames(src,passes,framesN,args.cursor,camera):
            if i%max(2,framesN//92)==0:report(18+int(i/framesN*77),label)
            proc.stdin.write(memoryview(np.ascontiguousarray(frame)));amp.append(min(1,n/24))
        proc.stdin.close()
        if proc.wait()!=0:raise RuntimeError('视频编码失败，请检查剩余空间。')
    finally:
        # FFmpeg may block on the next raw frame even after SIGTERM.
        # An aborted encoder writes only to our disposable staging folder.
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if not proc.stdin.closed:
            try:proc.stdin.close()
            except BrokenPipeError:pass
    if audio:
        report(96,'合成笔触声');wav=out/'pencil.wav';track(wav,args.seconds,amp,passes)
        subprocess.run([ff,'-nostdin','-loglevel','error','-i',str(inter),'-i',str(wav),'-c:v','copy','-c:a','aac','-b:a','128k','-movflags','+faststart',str(result)],check=True)
        wav.unlink();inter.unlink()
    if result.stat().st_size<500:raise ValueError('未能生成视频。')

def main():
    ap=argparse.ArgumentParser(description='画迹：在本地把一张画转成绘画延时视频。')
    ap.add_argument('source',type=Path);ap.add_argument('destination',type=Path,help='新建的输出目录，不得已存在');ap.add_argument('--seconds',type=int,default=30,choices=range(6,121),metavar='6–120');ap.add_argument('--size',type=int,choices=[720,1080,1440,1920],default=1440);ap.add_argument('--cursor',action='store_true');ap.add_argument('--no-stills',action='store_true');ap.add_argument('--silent',action='store_true');ap.add_argument('--zoom',choices=['off','soft','auto','close'],default='auto',help='画布缩放：关闭 / 轻柔 / 自然 / 特写');ap.add_argument('--no-rotate',action='store_true',help='禁用画布旋转');ap.add_argument('--style',choices=['auto','cel','paint','real','ink'],default='auto');args=ap.parse_args()
    dest=args.destination.absolute()
    if os.path.lexists(dest):raise ValueError('此名称已被使用，请换一个保存名称。')
    dest.parent.mkdir(parents=True,exist_ok=True)
    def stop(*_):
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        raise SystemExit(130)
    signal.signal(signal.SIGTERM,stop)
    with tempfile.TemporaryDirectory(prefix='.drawing-',dir=dest.parent) as tmp:
        render(args,Path(tmp))
        if os.path.lexists(dest):raise ValueError('保存位置已存在，请重新选择。')
        Path(tmp).rename(dest)
    report(100,'导出完成')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('ERROR\t'+str(e),flush=True);sys.exit(1)
