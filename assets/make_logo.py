import numpy as np
from PIL import Image, ImageDraw, ImageFont
W,H,S=192,104,4                      # logical pixels, supersample for shading
C64={'black':(0,0,0),'dgrey':(98,98,98),'grey':(137,137,137),'lgrey':(173,173,173),
     'white':(255,255,255),'blue':(53,40,121),'lblue':(108,94,181)}
ramp=[C64[k] for k in ('black','dgrey','grey','lgrey','white')]
bayer=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]])/16.0
def dither(v,levels):                 # v in 0..1 -> index 0..levels-1, ordered dither
    h,w=v.shape; t=np.tile(bayer,(h//4+1,w//4+1))[:h,:w]
    x=v*(levels-1); return np.clip(np.floor(x+t),0,levels-1).astype(int)
# --- dumbbell intensity + mask at supersampled res
w,h=W*S,H*S; yy,xx=np.mgrid[0:h,0:w]/S
inten=np.zeros((h,w)); mask=np.zeros((h,w),bool)
def cyl(x0,x1,yc,r,base=0.15,gain=0.85):
    m=(xx>=x0)&(xx<x1)&(abs(yy-yc)<r)
    d=(yy-yc)/r                         # -1 top .. 1 bottom, light from top-left
    v=base+gain*np.clip(np.sqrt(np.clip(1-d**2,0,1))*0.8-d*0.35,0,1)
    v=v+0.25*np.exp(-((d+0.45)/0.18)**2)  # specular streak
    inten[m]=np.clip(v[m],0,1); mask[m]=True
cx,cy=W/2,30
cyl(cx-62,cx+62,cy,3.2)                                   # bar
for side in (-1,1):
    for i,(off,r,t) in enumerate([(30,7,5),(36,13,6),(43,17,7),(51,15,6)]):
        a=cx+side*off; x0,x1=(a,a+t) if side>0 else (a-t,a)
        cyl(x0,x1,cy,r,base=0.08+0.04*i)
    a=cx+side*58; cyl(min(a,a+side*5),max(a,a+side*5),cy,4.5)   # collar
small=lambda arr: arr.reshape(H,S,W,S).mean(axis=(1,3))
I=small(inten); M=small(mask.astype(float))>0.5
idx=dither(I,len(ramp))
img=np.zeros((H,W,3),np.uint8); img[:]=C64['blue']
img[M]=np.array(ramp)[idx[M]]
# --- TESTO wordmark, dithered light blue -> white gradient
font=ImageFont.truetype('/tmp/fontwork/anton.ttf',44)
tm=Image.new('L',(W,H),0); d=ImageDraw.Draw(tm)
bb=d.textbbox((0,0),'TESTO',font=font); tw=bb[2]-bb[0]
d.text(((W-tw)/2-bb[0],52-bb[1]),'TESTO',font=font,fill=255)
T=np.array(tm)>110
g=np.clip((np.arange(H)[:,None]-52)/42,0,1)*np.ones((1,W))
ti=dither(1-g,2)                       # 1 -> white, 0 -> light blue
img[T&(ti==1)]=C64['white']; img[T&(ti==0)]=C64['lblue']
# drop shadow for the wordmark (black, 1px right/down) behind text
sh=np.zeros_like(T); sh[2:,2:]=T[:-2,:-2]; img[sh&~T]=C64['black']
out=Image.fromarray(img).resize((W*6,H*6),Image.NEAREST)
out.save('/home/claude/testo/assets/logo.png')
Image.fromarray(img).save('/home/claude/testo/assets/logo-1x.png')
