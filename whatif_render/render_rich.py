#!/usr/bin/env python3
"""RICH Moon What-If: layered PIL animation, subject fills frame, labels/arrows/counters."""
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W,H,FPS=1920,1080,30
BASE=os.path.dirname(os.path.abspath(__file__)); os.chdir(BASE)
random.seed(7); np.random.seed(7)
FD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def F(s): return ImageFont.truetype(FD,int(s))
def clamp(x,a=0,b=1): return max(a,min(b,x))
def ease(x): x=clamp(x); return 1-(1-x)**3
def lerp(a,b,x): return a+(b-a)*x
def mix(c1,c2,x): return tuple(int(lerp(c1[i],c2[i],x)) for i in range(3))

SCENES_TXT=[
 "What if the Moon suddenly vanished from our sky tonight? In seconds, Earth would lose its closest partner, and everything would begin to change.",
 "First, the tides would die. The Moon's gravity pulls our oceans toward it, but without the Moon, the water would stop rising and falling along every coast.",
 "Then the oceans would slowly shift toward the poles. Coastal cities could flood, beaches would change forever, and sea life that depends on tides would suffer badly.",
 "At night, the sky would turn completely pitch black. No moonlight would guide animals, predators would lose their light, and only the stars would remain above us.",
 "Worst of all, Earth's tilt would slowly wobble without the Moon holding it steady. Seasons could swing to extremes, and our stable climate might collapse. Would we survive?",
]

def make_voice():
    durs=[]
    if all(os.path.exists(f"rich_v{i}.wav") for i in range(5)) and "--revoice" not in sys.argv:
        for i in range(5):
            durs.append(float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f"rich_v{i}.wav"])))
        return durs
    from kokoro_onnx import Kokoro
    import soundfile as sf
    k=Kokoro("/home/hatch/workspace/explainer-video-test/models/kokoro-v1.0.onnx",
             "/home/hatch/workspace/explainer-video-test/models/voices-v1.0.bin")
    for i,txt in enumerate(SCENES_TXT):
        s,sr=k.create(txt,voice="am_michael",speed=1.0,lang="en-us")
        sf.write(f"rich_v{i}.wav",s,sr); durs.append(len(s)/sr)
    return durs

# ---------- sprites ----------
def glow_sprite(r,color):
    s=r*2; a=np.zeros((s,s),dtype=np.float32)
    y,x=np.mgrid[0:s,0:s]; d=np.sqrt((x-r)**2+(y-r)**2)/r
    a=np.clip(1-d,0,1)**2*255
    im=np.zeros((s,s,4),dtype=np.uint8); im[...,:3]=color; im[...,3]=a.astype(np.uint8)
    return Image.fromarray(im)

def earth_sprite(R=380):
    s=R*2; y,x=np.mgrid[0:s,0:s].astype(np.float32)
    dx,dy=(x-R)/R,(y-R)/R; d2=dx*dx+dy*dy; inside=d2<=1
    # ocean radial + terminator (light from upper right)
    light=np.clip(0.55+0.65*(dx*0.7-dy*0.7),0.12,1.15)
    img=np.zeros((s,s,4),dtype=np.uint8)
    ocean=np.array([18,95,205],float); deep=np.array([6,38,110],float)
    base=deep[None,None,:]+(ocean-deep)[None,None,:]*(1-np.sqrt(np.clip(d2,0,1)))[...,None]
    img[...,:3]=(base*light[...,None]).clip(0,255).astype(np.uint8); img[...,3]=inside*255
    im=Image.fromarray(img); dr=ImageDraw.Draw(im,"RGBA")
    # continents: blobby polygons (deterministic)
    conts=[(0.24,0.28,0.15,0.12),(0.68,0.24,0.15,0.11),(0.38,0.62,0.14,0.16),(0.72,0.60,0.12,0.11),(0.20,0.74,0.10,0.08)]
    rng=random.Random(11)
    for cx,cy,rx,ry in conts:
        pts=[]
        for k in range(14):
            a=k/14*2*math.pi; rr=0.65+rng.random()*0.55
            pts.append(((cx+math.cos(a)*rx*rr)*s,(cy+math.sin(a)*ry*rr)*s))
        dr.polygon(pts,fill=(34,145,76,255))
        pts2=[(px*0.97+R*0.03,py*0.97+R*0.03) for px,py in pts]
        dr.polygon(pts2,fill=(74,175,88,255))
    # polar caps
    dr.ellipse([R*0.55,-R*0.32,R*1.45,R*0.30],fill=(245,250,255,235))
    dr.ellipse([R*0.6,R*1.78,R*1.4,R*2.25],fill=(245,250,255,220))
    # mask to circle + rim
    mask=Image.new("L",(s,s),0); ImageDraw.Draw(mask).ellipse([2,2,s-2,s-2],fill=255)
    im.putalpha(mask)
    dr=ImageDraw.Draw(im,"RGBA")
    dr.ellipse([3,3,s-3,s-3],outline=(140,215,255,255),width=6)
    dr.arc([10,10,s-10,s-10],start=-80,end=70,fill=(220,245,255,200),width=10)
    return im

def cloud_layer(R=380):
    s=R*2; im=Image.new("RGBA",(s,s),(0,0,0,0)); dr=ImageDraw.Draw(im,"RGBA")
    rng=random.Random(23)
    for _ in range(20):
        cx,cy=rng.uniform(0.08,0.92)*s,rng.uniform(0.08,0.92)*s
        if (cx-R)**2+(cy-R)**2>R*R*0.92: continue
        for j in range(5):
            rx=rng.uniform(22,52); ry=rx*0.34
            dr.ellipse([cx-rx+j*22,cy-ry,cx+rx+j*22,cy+ry],fill=(255,255,255,120))
    mask=Image.new("L",(s,s),0); ImageDraw.Draw(mask).ellipse([4,4,s-4,s-4],fill=255)
    im.putalpha(Image.composite(im.getchannel("A"),Image.new("L",(s,s),0),mask))
    return im

def moon_sprite(R=150):
    s=R*2; y,x=np.mgrid[0:s,0:s].astype(np.float32)
    dx,dy=(x-R)/R,(y-R)/R; d2=dx*dx+dy*dy
    light=np.clip(0.72+0.5*(dx*0.6-dy*0.6),0.35,1.1)
    img=np.zeros((s,s,4),dtype=np.uint8)
    base=np.array([225,228,232],float)[None,None,:]*light[...,None]
    img[...,:3]=base.clip(0,255).astype(np.uint8); img[...,3]=(d2<=1)*255
    im=Image.fromarray(img); dr=ImageDraw.Draw(im,"RGBA"); rng=random.Random(5)
    for _ in range(26):
        cx,cy=rng.uniform(0.15,0.85)*s,rng.uniform(0.15,0.85)*s
        if (cx-R)**2+(cy-R)**2>R*R*0.8: continue
        r=rng.uniform(8,34)
        dr.ellipse([cx-r,cy-r,cx+r,cy+r],fill=(168,172,180,200),outline=(140,145,155,220),width=3)
        dr.arc([cx-r,cy-r,cx+r,cy+r],start=200,end=340,fill=(245,248,250,220),width=4)
    dr.ellipse([2,2,s-2,s-2],outline=(255,252,225,255),width=4)
    return im

def gradient(top,bottom,nebula=None):
    arr=np.zeros((H,W,3),dtype=np.float32)
    for i in range(3): arr[...,i]=np.linspace(top[i],bottom[i],H)[:,None]
    im=Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    if nebula:
        for (cx,cy,r,col) in nebula:
            g=glow_sprite(r,col); g.putalpha(g.getchannel("A").point(lambda a:int(a*0.35)))
            im.alpha_composite(g,(cx-r,cy-r))
    return im

STARS=[(random.uniform(0,W),random.uniform(0,H),random.uniform(0.8,2.6),random.uniform(0,6.28),random.choice([0.25,0.55,1.0])) for _ in range(420)]
PARTS=[(random.uniform(0,W),random.uniform(0,H),random.uniform(2,5),random.uniform(0,6.28)) for _ in range(70)]

def starfield(im,t,drift=6,ymax=H):
    dr=ImageDraw.Draw(im,"RGBA")
    for x,y,r,ph,dep in STARS:
        yy=y%ymax if ymax<H else y
        xx=(x+t*drift*dep)%W
        a=int(110+120*abs(math.sin(t*1.6+ph)))
        dr.ellipse([xx-r,yy-r,xx+r,yy+r],fill=(255,255,255,a))
        if r>2.2:
            dr.line([xx-r*4,yy,xx+r*4,yy],fill=(255,255,255,a//3),width=2)
            dr.line([xx,yy-r*4,xx,yy+r*4],fill=(255,255,255,a//3),width=2)
    for x,y,r,ph in PARTS:
        xx=(x+math.sin(t*0.5+ph)*30+t*10)%W; yy=(y-math.sin(t*0.35+ph)*22)%H
        dr.ellipse([xx-r,yy-r,xx+r,yy+r],fill=(160,220,255,70))

def label(im,x,y,text,size=84,fg=(255,220,0),bg=(180,20,30),scale=1.0,anchor="la"):
    f=F(size*scale); dr=ImageDraw.Draw(im,"RGBA")
    bb=dr.textbbox((0,0),text,font=f,stroke_width=4)
    tw,th=bb[2]-bb[0],bb[3]-bb[1]; pad=int(22*scale)
    if anchor=="ma": x-=tw//2
    dr.rounded_rectangle([x-pad,y-pad//2,x+tw+pad,y+th+pad],radius=22,fill=bg+(235,),outline=(255,255,255,255),width=4)
    dr.text((x-bb[0],y-bb[1]),text,font=f,fill=fg,stroke_width=4,stroke_fill=(0,0,0))
    return tw+2*pad

def arrow(dr,x1,y1,x2,y2,color,width=10,head=30):
    dr.line([x1,y1,x2,y2],fill=color,width=width)
    a=math.atan2(y2-y1,x2-x1)
    for da in (2.65,-2.65):
        dr.line([x2,y2,x2+math.cos(a+da)*head,y2+math.sin(a+da)*head],fill=color,width=width)

def dashed_ellipse(dr,cx,cy,rx,ry,t,color,width=5,dash=14):
    n=90
    for i in range(n):
        if (i+int(t*8))%2: continue
        a1=i/n*2*math.pi; a2=(i+0.8)/n*2*math.pi
        dr.line([cx+math.cos(a1)*rx,cy+math.sin(a1)*ry,cx+math.cos(a2)*rx,cy+math.sin(a2)*ry],fill=color,width=width)

EARTH=earth_sprite(380); CLOUDS=cloud_layer(380); MOON=moon_sprite(150)
GLOW_C=glow_sprite(300,(70,170,255)); GLOW_W=glow_sprite(260,(255,240,190)); GLOW_R=glow_sprite(220,(255,70,60))

def paste_c(im,spr,cx,cy,scale=1.0,alpha=1.0,rot=0):
    s=spr
    if scale!=1.0:
        s=s.resize((max(2,int(s.width*scale)),max(2,int(s.height*scale))),Image.LANCZOS)
    if rot: s=s.rotate(rot,resample=Image.BICUBIC,expand=True)
    if alpha<1:
        s=s.copy(); s.putalpha(s.getchannel("A").point(lambda a:int(a*alpha)))
    im.alpha_composite(s,(int(cx-s.width/2),int(cy-s.height/2)))

def draw_earth(im,cx,cy,R,t,rot=0):
    paste_c(im,GLOW_C,cx,cy,scale=R/300*1.25,alpha=0.75+0.2*math.sin(t*2))
    sc=R/380
    paste_c(im,EARTH,cx,cy,scale=sc,rot=rot)
    # moving clouds clipped roughly by offset oscillation
    off=math.sin(t*0.25)*22*sc
    paste_c(im,CLOUDS,cx+off,cy,scale=sc*0.99,rot=rot,alpha=0.9)

BG=[
 gradient((4,8,38),(16,32,86),[(1500,200,420,(80,60,200)),(300,900,380,(0,110,190))]),
 gradient((8,26,70),(6,60,110),[(1600,180,380,(255,220,150))]),
 gradient((26,34,66),(52,66,96),[(400,160,420,(90,110,170))]),
 gradient((2,3,16),(8,12,34),[(960,300,520,(70,80,180))]),
 gradient((5,8,40),(20,26,80),[(200,540,420,(255,170,60)),(1700,220,380,(80,60,200))]),
]

# ---------- scenes: p = progress 0..1, t = scene time ----------
def scene1(t,p):
    im=BG[0].copy(); starfield(im,t)
    dr=ImageDraw.Draw(im,"RGBA")
    paste_c(im,GLOW_W,1930,-30,scale=1.6,alpha=0.8)
    dr=ImageDraw.Draw(im,"RGBA")
    dashed_ellipse(dr,520,560,800,400,t,(110,220,255,200),5)
    draw_earth(im,520,560,365,t)
    label(im,520,985,"EARTH",44,(255,255,255),(10,70,160),anchor="ma")
    # moon vanishing
    mx,my=1420,360
    vanish=ease(clamp((p-0.38)/0.30))
    if vanish<1:
        paste_c(im,GLOW_W,mx,my,scale=1.5*(1-vanish*0.6),alpha=0.9*(1-vanish))
        paste_c(im,MOON,mx,my,scale=(1-vanish*0.85),alpha=1-vanish)
    # ghost dashed + red X
    if vanish>0.15:
        for i in range(40):
            if i%2: continue
            a1=i/40*2*math.pi; a2=(i+0.8)/40*2*math.pi
            dr.line([mx+math.cos(a1)*155,my+math.sin(a1)*155,mx+math.cos(a2)*155,my+math.sin(a2)*155],fill=(255,90,90,230),width=6)
        s=120*ease(clamp((p-0.5)/0.2))
        if s>4:
            dr.line([mx-s,my-s,mx+s,my+s],fill=(255,45,45,255),width=20)
            dr.line([mx+s,my-s,mx-s,my+s],fill=(255,45,45,255),width=20)
    # explosion particles
    if 0.38<p<0.95:
        q=(p-0.38)/0.57
        for i in range(70):
            a=i/70*2*math.pi+ (i%7)*0.13; dist=40+q*(260+(i%9)*36)
            x,y=mx+math.cos(a)*dist,my+math.sin(a)*dist*0.82
            r=max(1.5,7*(1-q)); col=(255,230,160,int(255*(1-q))) if i%3 else (170,220,255,int(255*(1-q)))
            dr.ellipse([x-r,y-r,x+r,y+r],fill=col)
    # orbit label + arrow
    arrow(dr,1050,760,1300,560,(110,220,255,255),9,34)
    dr.text((980,785),"MOON'S ORBIT",font=F(40),fill=(160,230,255),stroke_width=3,stroke_fill=(0,0,0))
    pop=1+0.16*math.sin(clamp((p-0.55)/0.2)*math.pi) if p>0.55 else 0.001
    if p>0.55: label(im,1420,600,"MOON GONE!",96,scale=pop,anchor="ma")
    else: label(im,1420,600,"THE MOON",72,(255,255,255),(30,40,90),anchor="ma")
    label(im,70,56,"WHAT IF THE MOON VANISHED?",62,(255,220,0),(12,16,60))
    return im

def scene2(t,p):
    im=BG[1].copy(); starfield(im,t,ymax=430)
    dr=ImageDraw.Draw(im,"RGBA")
    mx,my=1560,215
    vanish=ease(clamp((p-0.45)/0.25))
    paste_c(im,GLOW_W,mx,my,scale=1.25,alpha=0.85*(1-vanish))
    if vanish<1: paste_c(im,MOON,mx,my,scale=0.95*(1-vanish*0.8),alpha=1-vanish)
    if vanish>0.2:
        s=95*ease(clamp((p-0.58)/0.18))
        dr.line([mx-s,my-s,mx+s,my+s],fill=(255,45,45),width=17)
        dr.line([mx+s,my-s,mx-s,my+s],fill=(255,45,45),width=17)
    label(im,mx,395,"MOON" if vanish<0.5 else "MOON GONE",40,(255,255,255) if vanish<0.5 else (255,120,120),(30,40,90),anchor="ma")
    # cliffs / beach
    dr.polygon([(0,470),(300,470),(380,1080),(0,1080)],fill=(96,74,52,255))
    dr.polygon([(0,470),(300,470),(330,600),(0,640)],fill=(140,110,70,255))
    for i in range(9):  # palm-ish trees on cliff
        x=40+i*32; y=470-((i*37)%26)
        dr.line([x,y,x+6,y-52],fill=(70,48,28),width=7)
        for da in (-0.9,-0.35,0.25,0.8):
            dr.line([x+6,y-52,x+6+math.sin(da+math.sin(t*2+i)*0.06)*46,y-52-math.cos(da)*30],fill=(36,150,70),width=6)
    # ocean cross-section: tide bulge toward moon, flattening
    bulge=(1-ease(clamp((p-0.42)/0.35)))*150
    base_y=560
    for layer,(col,amp,off) in enumerate([((24,120,215,255),16,0),((14,88,180,235),22,46),((8,58,140,235),26,110)]):
        pts=[]
        for x in range(240,W+20,16):
            mound=bulge*math.exp(-((x-1420)/430)**2) if layer==0 else bulge*0.5*math.exp(-((x-1420)/430)**2)
            y=base_y+off-mound+math.sin(x/130+t*(2.4-layer*0.5)+layer*2)*amp
            pts.append((x,y))
        dr.polygon(pts+[(W,H),(240,H)],fill=col)
    # foam crest
    for x in range(280,W,46):
        mound=bulge*math.exp(-((x-1420)/430)**2)
        y=base_y-mound+math.sin(x/130+t*2.4)*16
        dr.ellipse([x-16,y-6,x+16,y+6],fill=(200,235,255,255))
    # seabed + coral + fish + bubbles
    dr.polygon([(240,1010),(700,960),(1250,1005),(1920,950),(1920,1080),(240,1080)],fill=(196,168,110,255))
    for i in range(12):
        x=420+i*125; y=1005-((i*53)%40)
        dr.line([x,y,x-14,y-44],fill=(255,110,130),width=8); dr.line([x,y,x+16,y-52],fill=(255,150,90),width=8)
        dr.line([x,y,x,y-62],fill=(255,90,120),width=8)
    for i in range(9):
        fx=(300+((i*263+t*(46+i*7))%1450)); fy=720+((i*97)%210)+math.sin(t*2+i)*14
        col=[(255,170,40),(255,110,160),(90,220,255)][i%3]
        dr.ellipse([fx-42,fy-18,fx+42,fy+18],fill=col+(255,))
        dr.polygon([(fx-40,fy),(fx-72,fy-24),(fx-72,fy+24)],fill=col+(255,))
        dr.ellipse([fx+18,fy-7,fx+30,fy+5],fill=(0,0,0,255))
    for i in range(34):
        bx=340+(i*173)%1500; by=980-((t*55+i*67)%330)
        r=4+(i%4)*2; dr.ellipse([bx-r,by-r,bx+r,by+r],outline=(210,245,255,190),width=3)
    # gravity arrows moon -> ocean, then break
    broken=clamp((p-0.48)/0.2)
    for i,tx in enumerate([1080,1280,1480,1680]):
        sx,sy=mx-60+i*36,my+150; ty=base_y-70-bulge*math.exp(-((tx-1420)/430)**2)
        pulse=0.5+0.5*math.sin(t*4-i)
        if broken<0.5:
            arrow(dr,sx,sy,tx,ty,(255,220,90,255),11,36)
        else:
            # snapped: two falling segments, red
            drop=(broken-0.5)*260
            dr.line([sx,sy+drop*0.4,sx+(tx-sx)*0.34,(sy+(ty-sy)*0.34)+drop],fill=(255,70,60,255),width=11)
            dr.line([sx+(tx-sx)*0.62,sy+(ty-sy)*0.62+drop*0.7,tx,ty+drop*0.5],fill=(255,70,60,255),width=11)
    dr.text((760,300),"MOON'S GRAVITY PULLS THE OCEAN",font=F(44),fill=(255,235,160),stroke_width=3,stroke_fill=(0,0,0))
    # tide gauge left-center
    gx,gy=470,300; dr.rounded_rectangle([gx-95,gy-215,gx+95,gy+248],radius=26,fill=(8,20,55,235),outline=(255,255,255),width=4)
    dr.text((gx,gy-195),"TIDE",font=F(42),fill=(255,255,255),anchor="ma")
    lvl=1-ease(clamp((p-0.42)/0.4))*0.92
    dr.rounded_rectangle([gx-52,gy+170-max(40,300*lvl),gx+52,gy+170],radius=14,fill=(40,170,255,255))
    dr.text((gx,gy+178),"HIGH" if lvl>0.5 else "LOW!",font=F(38),fill=(255,220,0) if lvl>0.5 else (255,80,80),anchor="ma")
    if p>0.55:
        pop=1+0.15*math.sin(clamp((p-0.55)/0.2)*math.pi)
        label(im,1050,86,"TIDES STOP!",92,scale=pop,anchor="ma")
    else:
        label(im,1050,86,"THE TIDES",72,(255,255,255),(10,70,140),anchor="ma")
    return im

def buildings(seed,x0,x1,base,hmin,hmax,col,win_col):
    rng=random.Random(seed); im=Image.new("RGBA",(W,H),(0,0,0,0)); dr=ImageDraw.Draw(im,"RGBA")
    wins=[]; x=x0
    while x<x1:
        bw=rng.randint(105,185); bh=rng.randint(hmin,hmax); top=base-bh
        dr.rectangle([x,top,x+bw,base],fill=col+(255,))
        dr.rectangle([x,top,x+bw,top+14],fill=tuple(min(255,c+36) for c in col)+(255,))
        if rng.random()<0.5: dr.rectangle([x+bw*0.3,top-34,x+bw*0.7,top],fill=col+(255,))
        for wy in range(top+34,base-30,44):
            for wx in range(x+16,x+bw-24,38):
                if rng.random()<0.72: wins.append((wx,wy,rng.random()))
        x+=bw+rng.randint(8,26)
    return im,wins,win_col

CITY_BACK,CITY_WINS_B,_=buildings(31,-20,1940,880,300,620,(52,66,102),(255,214,120))
CITY_FRONT,CITY_WINS_F,_=buildings(47,-20,1940,960,190,430,(30,40,72),(255,224,150))

def scene3(t,p):
    im=BG[2].copy(); starfield(im,t,ymax=300)
    dr=ImageDraw.Draw(im,"RGBA")
    # storm clouds rolling
    for i in range(10):
        cx=((i*260+t*36)%(W+420))-210; cy=70+((i*61)%110)
        for j in range(4):
            dr.ellipse([cx-150+j*80,cy-46,cx+150+j*80,cy+52],fill=(44,54,84,215))
    # rain
    for i in range(130):
        x=(i*149+t*620)%W; y=(i*211+t*980)%H
        dr.line([x,y,x-13,y+38],fill=(170,215,255,130),width=3)
    im.alpha_composite(CITY_BACK)
    for wx,wy,ph in CITY_WINS_B:
        if math.sin(t*1.3+ph*20)>-0.85: dr.rectangle([wx,wy,wx+20,wy+26],fill=(255,214,120,225))
    im.alpha_composite(CITY_FRONT)
    dr=ImageDraw.Draw(im,"RGBA")
    for wx,wy,ph in CITY_WINS_F:
        if math.sin(t*1.7+ph*26)>-0.8: dr.rectangle([wx,wy,wx+22,wy+28],fill=(255,226,150,235))
    # street
    dr.rectangle([0,950,W,H],fill=(34,38,52,255))
    for x in range(30,W,150): dr.rectangle([x,1012,x+80,1026],fill=(255,220,90,255))
    # rising flood water
    rise=ease(clamp(p/0.85)); wy=lerp(1045,690,rise)
    for layer,(col,amp,off) in enumerate([((26,140,225,238),15,0),((12,96,190,225),20,42)]):
        pts=[(x,wy+off+math.sin(x/115+t*(3-layer)+layer*2.2)*amp) for x in range(0,W+20,16)]
        dr.polygon(pts+[(W,H),(0,H)],fill=col)
    # giant curling wave right side advancing
    wx0=lerp(2050,1180,ease(clamp(p/0.7)))
    wave=[]
    for k in range(25):
        a=k/24*math.pi*1.25
        wave.append((wx0+math.cos(a)*330+math.sin(t*2.2)*14, 760-math.sin(a)*430))
    dr.polygon(wave+[(W,H),(wx0+330,H)],fill=(18,120,215,242))
    for k in range(16):  # foam on crest
        a=k/15*math.pi*1.1
        x,y=wx0+math.cos(a)*330,760-math.sin(a)*430
        r=20+((k*29)%26)+math.sin(t*5+k)*6
        dr.ellipse([x-r,y-r,x+r,y+r],fill=(240,252,255,225))
    # splash particles at waterline
    for i in range(60):
        x=(i*173+((i*97)%80))%W; ph=(t*1.4+i*0.37)%1
        y=wy-ph*95; r=3+ph*6
        dr.ellipse([x-r,y-r,x+r,y+r],fill=(220,246,255,int(210*(1-ph))))
    # floating cars bobbing
    for i,(cx,col) in enumerate([(330,(230,60,60)),(880,(250,190,40)),(1620,(90,200,120))]):
        cy=wy+6+math.sin(t*2.1+i*2.1)*13; tilt=math.sin(t*1.7+i)*7
        car=Image.new("RGBA",(300,150),(0,0,0,0)); cd=ImageDraw.Draw(car,"RGBA")
        cd.rounded_rectangle([18,58,282,116],radius=26,fill=col+(255,))
        cd.rounded_rectangle([72,14,222,72],radius=24,fill=col+(255,))
        cd.rectangle([88,26,140,62],fill=(190,230,255,255)); cd.rectangle([154,26,208,62],fill=(190,230,255,255))
        for wx_ in (70,226): cd.ellipse([wx_-30,88,wx_+30,148],fill=(18,18,24,255)); cd.ellipse([wx_-13,105,wx_+13,131],fill=(190,195,205,255))
        paste_c(im,car,cx,cy,rot=tilt)
    dr=ImageDraw.Draw(im,"RGBA")
    # counter
    metres=rise*3.2
    dr.rounded_rectangle([62,150,560,330],radius=28,fill=(6,18,48,240),outline=(255,255,255),width=4)
    dr.text((96,172),"WATER LEVEL",font=F(44),fill=(160,225,255))
    dr.text((96,224),f"+{metres:.1f} m",font=F(92),fill=(255,90,80) if metres>1.4 else (255,220,0),stroke_width=3,stroke_fill=(0,0,0))
    # level ruler right of counter
    for i in range(5):
        y=1045-i*88; dr.line([600,y,660,y],fill=(255,255,255,220),width=5)
        dr.text((668,y-20),f"{i}m",font=F(34),fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    arrow(dr,630,1010,630,wy+26,(255,80,70,255),10,34)
    pop=1+0.13*math.sin(clamp((p-0.25)/0.2)*math.pi) if p>0.25 else 1
    label(im,960,52,"COASTAL CITIES FLOOD!",80,scale=pop,anchor="ma")
    return im

def scene4(t,p):
    im=BG[3].copy()
    dr=ImageDraw.Draw(im,"RGBA")
    # milky way band
    for i in range(240):
        q=i/240; x=lerp(-100,2020,q); y=lerp(760,-60,q)+math.sin(q*9)*46+((i*137)%220)-110
        r=1+((i*31)%4); dr.ellipse([x-r,y-r,x+r,y+r],fill=(120,140,190,255))
    starfield(im,t,drift=3)
    # moon ghost dashed + X top left
    mx,my=330,300
    for i in range(44):
        if i%2: continue
        a1=i/44*2*math.pi; a2=(i+0.8)/44*2*math.pi
        dr.line([mx+math.cos(a1)*165,my+math.sin(a1)*165,mx+math.cos(a2)*165,my+math.sin(a2)*165],fill=(190,200,220,200),width=6)
    s=118; dr.line([mx-s,my-s,mx+s,my+s],fill=(255,50,50),width=18); dr.line([mx+s,my-s,mx-s,my+s],fill=(255,50,50),width=18)
    dr.text((mx,my+195),"NO MOON",font=F(46),fill=(255,110,110),anchor="ma",stroke_width=3,stroke_fill=(0,0,0))
    # light meter draining
    lvl=1-ease(clamp(p/0.7))
    dr.rounded_rectangle([1420,120,1860,330],radius=28,fill=(6,10,34,240),outline=(255,255,255),width=4)
    dr.text((1452,140),"MOONLIGHT",font=F(44),fill=(190,215,255))
    dr.rounded_rectangle([1452,205,1828,258],radius=16,fill=(40,48,80,255))
    if lvl>0.12: dr.rounded_rectangle([1452,205,1452+376*lvl,258],radius=16,fill=(255,240,170,255))
    dr.text((1452,262),f"{int(lvl*100)}%",font=F(52),fill=(255,220,0) if lvl>0.2 else (255,80,80))
    # pitch-black skyline
    rng=random.Random(99); x=-20
    wins=[]
    while x<W:
        bw=rng.randint(110,200); bh=rng.randint(240,560); top=1080-bh
        dr.rectangle([x,top,x+bw,1080],fill=(3,4,12,255))
        dr.rectangle([x,top,x+bw,top+8],fill=(26,32,58,255))
        for wy in range(top+36,1040,48):
            for wx in range(x+16,x+bw-24,40):
                if rng.random()<0.4: wins.append((wx,wy,rng.random()))
        x+=bw+rng.randint(6,22)
    # windows flicker out as darkness falls
    for wx,wy,ph in wins:
        on=ph> p*1.15 and math.sin(t*2+ph*30)>-0.7
        if on: dr.rectangle([wx,wy,wx+20,wy+26],fill=(255,205,110,int(235*(1-p*0.75))))
    # street lamps dimming
    for i in range(6):
        lx=180+i*330; glow_a=int(190*(1-ease(clamp(p/0.8))))
        if glow_a>8:
            g=GLOW_W.copy(); g.putalpha(g.getchannel("A").point(lambda a:int(a*glow_a/255)))
            paste_c(im,g,lx,905,scale=0.55)
        dr=ImageDraw.Draw(im,"RGBA")
        dr.line([lx,1080,lx,905],fill=(10,12,24),width=10)
        dr.ellipse([lx-15,888,lx+15,918],fill=(255,225,150,glow_a) if glow_a>8 else (30,34,52,255))
    # owl on branch, foreground right, blinking glowing eyes
    ox,oy=1560,640+math.sin(t*1.4)*8
    dr.line([1180,830,1920,760],fill=(24,16,10),width=34)
    dr.line([1420,800,1560,690],fill=(24,16,10),width=18)
    for i in range(14):  # leaves
        lx=1230+i*52; ly=815-i*5+math.sin(t*2+i)*7
        dr.ellipse([lx-30,ly-14,lx+30,ly+14],fill=(10,34,22,255))
    dr.ellipse([ox-118,oy-150,ox+118,oy+190],fill=(52,38,28,255))          # body
    dr.ellipse([ox-82,oy-20,ox+82,oy+168],fill=(96,74,52,255))            # belly
    for i in range(5):
        dr.arc([ox-60,oy+6+i*30,ox+60,oy+58+i*30],start=15,end=165,fill=(60,44,30),width=6)
    dr.polygon([(ox-105,oy-118),(ox-58,oy-196),(ox-28,oy-112)],fill=(52,38,28,255))  # ear tufts
    dr.polygon([(ox+105,oy-118),(ox+58,oy-196),(ox+28,oy-112)],fill=(52,38,28,255))
    dr.ellipse([ox-98,oy-158,ox+98,oy-6],fill=(74,56,40,255))             # head
    blink=0.12 if (t%3.4)<0.16 else 1.0
    for ex in (ox-44,ox+44):
        paste_c(im,GLOW_W,ex,oy-84,scale=0.30,alpha=0.75)
        dr=ImageDraw.Draw(im,"RGBA")
        dr.ellipse([ex-34,oy-84-34*blink,ex+34,oy-84+34*blink],fill=(255,196,40,255))
        if blink>0.5: dr.ellipse([ex-14,oy-98,ex+14,oy-70],fill=(8,8,10,255))
    dr.polygon([(ox-15,oy-46),(ox+15,oy-46),(ox,oy-20)],fill=(240,150,40,255))  # beak
    dr.ellipse([ox-140,oy-30,ox-84,oy+150],fill=(42,30,22,255))           # wings
    dr.ellipse([ox+84,oy-30,ox+140,oy+150],fill=(42,30,22,255))
    # fireflies
    for i in range(36):
        fx=(i*271+math.sin(t*0.9+i)*70)%W; fy=620+((i*131)%380)+math.cos(t*1.2+i)*26
        a=int(120+120*math.sin(t*3+i*2))
        dr.ellipse([fx-5,fy-5,fx+5,fy+5],fill=(190,255,140,max(0,a)))
    pop=1+0.13*math.sin(clamp((p-0.3)/0.2)*math.pi) if p>0.3 else 1
    label(im,900,66,"NO MOONLIGHT!",92,scale=pop,anchor="ma")
    dr.text((900,190),"Nights turn pitch black",font=F(48),fill=(200,222,255),anchor="ma",stroke_width=3,stroke_fill=(0,0,0))
    return im

def season_icon(dr,cx,cy,kind,t):
    dr.ellipse([cx-92,cy-92,cx+92,cy+92],fill=(10,20,60,238),outline=(255,255,255),width=5)
    if kind=="WINTER":
        for k in range(6):
            a=k*math.pi/3+t*0.4
            dr.line([cx,cy,cx+math.cos(a)*58,cy+math.sin(a)*58],fill=(170,230,255),width=9)
            for sgn in (-1,1):
                bx,by=cx+math.cos(a)*38,cy+math.sin(a)*38
                dr.line([bx,by,bx+math.cos(a+sgn*0.8)*26,by+math.sin(a+sgn*0.8)*26],fill=(170,230,255),width=7)
    elif kind=="SUMMER":
        paste_c_dummy=None
        dr.ellipse([cx-40,cy-40,cx+40,cy+40],fill=(255,205,40))
        for k in range(8):
            a=k*math.pi/4+t*0.5
            dr.line([cx+math.cos(a)*52,cy+math.sin(a)*52,cx+math.cos(a)*76,cy+math.sin(a)*76],fill=(255,170,40),width=10)
    elif kind=="AUTUMN":
        for i,(dx,dy,col) in enumerate([(-30,-16,(240,130,40)),(28,8,(215,80,40)),(-4,36,(250,180,60))]):
            yy=dy+math.sin(t*2.4+i*2)*9
            dr.ellipse([cx+dx-30,cy+yy-16,cx+dx+30,cy+yy+16],fill=col)
            dr.line([cx+dx-30,cy+yy,cx+dx+34,cy+yy-8],fill=(120,70,30),width=5)
    else:  # SPRING flower
        for k in range(6):
            a=k*math.pi/3
            px,py=cx+math.cos(a)*36,cy+math.sin(a)*36-12
            dr.ellipse([px-27,py-27,px+27,py+27],fill=(255,130,190))
        dr.ellipse([cx-24,cy-36,cx+24,cy+12],fill=(255,220,60))
        dr.line([cx,cy+12,cx,cy+70],fill=(60,190,90),width=9)
    dr.text((cx,cy+104),kind,font=F(36),fill=(255,255,255),anchor="ma",stroke_width=3,stroke_fill=(0,0,0))

def scene5(t,p):
    im=BG[4].copy(); starfield(im,t)
    dr=ImageDraw.Draw(im,"RGBA")
    # sun left edge + rays
    paste_c(im,GLOW_W,60,540,scale=2.1,alpha=0.95)
    dr=ImageDraw.Draw(im,"RGBA")
    dr.ellipse([-190,300,310,780],fill=(255,190,50,255))
    dr.ellipse([-160,335,275,745],fill=(255,218,90,255))
    for i in range(9):
        y=210+i*82+math.sin(t*2+i)*8
        arrow(dr,300,y,560,y+(540-y)*0.12,(255,214,110,190),8,30)
    dr.text((120,820),"SUN",font=F(46),fill=(255,225,150),anchor="ma",stroke_width=3,stroke_fill=(0,0,0))
    cx,cy,R=1010,575,320
    amp=lerp(6,26,ease(clamp(p/0.85)))
    tilt=23.5+math.sin(t*1.55)*amp*0.55
    dashed_ellipse(dr,cx,cy,640,300,t,(110,220,255,170),5)
    # vertical reference dashed
    for y in range(cy-520,cy+521,44): dr.line([cx,y,cx,y+24],fill=(255,255,255,180),width=5)
    dr.text((cx-24,cy-448),"STRAIGHT UP",font=F(32),fill=(220,235,255),anchor="ra",stroke_width=2,stroke_fill=(0,0,0))
    draw_earth(im,cx,cy,R,t,rot=-tilt+23.5)  # earth body wobbles around tilt
    dr=ImageDraw.Draw(im,"RGBA")
    a=math.radians(tilt)
    ax,ay=math.sin(a),-math.cos(a)  # axis direction (tilted from vertical)
    x1,y1=cx-ax*(R+95),cy-ay*(R+95); x2,y2=cx+ax*(R+95),cy+ay*(R+95)
    dr.line([x1,y1,x2,y2],fill=(255,80,70),width=11)
    dr.ellipse([x2-20,y2-20,x2+20,y2+20],fill=(255,80,70),outline=(255,255,255),width=4)
    dr.ellipse([x1-20,y1-20,x1+20,y1+20],fill=(255,80,70),outline=(255,255,255),width=4)
    dr.text((x2+30,y2+6),"NORTH POLE",font=F(38),fill=(255,150,140),stroke_width=3,stroke_fill=(0,0,0))
    # angle arc + 23.5 label
    dr.arc([cx-250,cy-250,cx+250,cy+250],start=-90,end=-90+tilt,fill=(255,220,0),width=9)
    lx=cx+215; ly=cy-255
    dr.rounded_rectangle([lx-8,ly-46,lx+308,ly+46],radius=20,fill=(120,20,20,240),outline=(255,255,255),width=4)
    dr.text((lx+16,ly-32),"23.5° TILT",font=F(48),fill=(255,230,90))
    # wobble arrows
    for sgn in (-1,1):
        wx=cx+sgn*(R+95); wy=cy-R-70
        arrow(dr,wx,wy,wx+sgn*math.sin(t*1.55)*46+sgn*54,wy-38,(255,120,110,255),10,34)
    # seasons corners
    season_icon(dr,430,215,"WINTER",t); season_icon(dr,1690,215,"SUMMER",t)
    season_icon(dr,430,855,"SPRING",t); season_icon(dr,1690,855,"AUTUMN",t)
    pop=1+0.13*math.sin(clamp((p-0.3)/0.2)*math.pi) if p>0.3 else 1
    label(im,1010,44,"EARTH'S AXIS WOBBLES!",76,scale=pop,anchor="ma")
    if p>0.72:
        label(im,1010,952,"WOULD WE SURVIVE?",64,(255,255,255),(160,20,30),anchor="ma")
    return im

SCENE_FNS=[scene1,scene2,scene3,scene4,scene5]

def render_frame(t,durs):
    acc=0; idx=len(durs)-1; lt=durs[-1]
    for i,d in enumerate(durs):
        if t<acc+d: idx=i; lt=t-acc; break
        acc+=d
    im=SCENE_FNS[idx](lt,clamp(lt/durs[idx]))
    # 0.35s crossfade at boundary
    if idx>0 and lt<0.35:
        prev=SCENE_FNS[idx-1](durs[idx-1]-0.01,0.999)
        im=Image.blend(prev.convert("RGB"),im.convert("RGB"),ease(lt/0.35)).convert("RGBA")
    dr=ImageDraw.Draw(im,"RGBA")
    total=sum(durs)
    dr.rectangle([0,H-14,W,H],fill=(10,12,30,220))
    dr.rectangle([0,H-14,W*t/total,H],fill=(255,70,60,255))
    dr.text((W-28,H-64),f"{idx+1} / 5",font=F(36),fill=(255,255,255),anchor="ra",stroke_width=3,stroke_fill=(0,0,0))
    return im.convert("RGB")

def main():
    durs=make_voice(); total=sum(durs)
    print("durations",[round(d,2) for d in durs],"total",round(total,2),flush=True)
    if "--stills" in sys.argv:
        acc=0
        for i,d in enumerate(durs):
            render_frame(acc+d*0.72,durs).save(f"rich_chk{i}.jpg",quality=90); acc+=d
        print("stills done"); return
    # audio: voice concat + synth bed (pad chords + soft pulse), always audible
    subprocess.run(["ffmpeg","-y","-v","error"]+sum([["-i",f"rich_v{i}.wav"] for i in range(5)],[])+
        ["-filter_complex","".join(f"[{i}]aresample=44100,apad=pad_dur=0.15[v{i}];" for i in range(5))+
         "".join(f"[v{i}]" for i in range(5))+"concat=n=5:v=0:a=1[voice]","-map","[voice]","rich_voice.wav"],check=True)
    vd=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0","rich_voice.wav"]))
    # scene durations must match padded voice: scale frame timing to vd
    scale=vd/total; durs=[d*scale for d in durs]; total=vd
    sr=44100; tt=np.arange(int(sr*vd))/sr
    chords=[(110,164.8,220),(98,146.8,196),(87.3,130.8,174.6),(82.4,123.5,164.8)]
    bed=np.zeros_like(tt)
    seg=vd/8
    for i,(a,b,c) in enumerate(chords*2):
        m=(tt>=i*seg)&(tt<(i+1)*seg); env=np.sin(np.pi*np.clip((tt[m]-i*seg)/seg,0,1))**0.5
        bed[m]+=(0.055*np.sin(2*np.pi*a*tt[m])+0.045*np.sin(2*np.pi*b*tt[m])+0.035*np.sin(2*np.pi*c*tt[m]))*env
    bed+=0.028*np.sin(2*np.pi*55*tt)*(0.6+0.4*np.sin(2*np.pi*0.5*tt))
    import soundfile as sf; sf.write("rich_bed.wav",bed.astype(np.float32),sr)
    n=int(total*FPS)
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
        "-r",str(FPS),"-i","-","-i","rich_voice.wav","-i","rich_bed.wav",
        "-filter_complex","[1][2]amix=inputs=2:duration=first:weights=1 0.85:normalize=0,loudnorm=I=-14:TP=-1.5[a]",
        "-map","0:v","-map","[a]","-c:v","libx264","-crf","18","-preset","medium","-pix_fmt","yuv420p",
        "-c:a","aac","-b:a","192k","-shortest","test_moon_rich.mp4"],stdin=subprocess.PIPE)
    for i in range(n):
        proc.stdin.write(render_frame(i/FPS,durs).tobytes())
        if i%300==0: print(f"frame {i}/{n}",flush=True)
    proc.stdin.close(); proc.wait()
    print("DONE",os.path.getsize("test_moon_rich.mp4"))

if __name__=="__main__": main()
