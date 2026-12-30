#!/usr/bin/env python3
"""Code-rendered What-If test: Moon disappeared. PIL frames + ffmpeg, 1080p."""
import math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
W,H,FPS,DUR=1920,1080,30,30
OUT="test_moon.mp4"
def font(s):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(p): return ImageFont.truetype(p,s)
    return ImageFont.load_default()
stars=[( (i*373)%W,(i*719)%H,1+i%3) for i in range(300)]
def frame(t):
    im=Image.new("RGB",(W,H),(5,8,25)); d=ImageDraw.Draw(im,"RGBA")
    for x,y,r in stars:
        a=120+int(100*math.sin(t*2+x)); d.ellipse([x-r,y-r,x+r,y+r],fill=(255,255,255,a))
    # Earth
    ex,ey,er=620,620,300
    d.ellipse([ex-er,ey-er,ex+er,ey+er],fill=(30,90,200))
    for i in range(6):
        a=t*0.05+i*1.1; cx,cy=ex+math.cos(a)*150,ey+math.sin(a)*110
        d.ellipse([cx-90,cy-45,cx+90,cy+45],fill=(40,160,90,200))
    d.ellipse([ex-er,ey-er,ex+er,ey+er],outline=(120,200,255),width=4)
    # Moon vanishing 3-8s
    mx,my,mr=1420,320,130
    if t<8:
        alpha=255 if t<3 else int(255*(8-t)/5)
        glow=int(40*abs(math.sin(t*3)))
        d.ellipse([mx-mr-glow,my-mr-glow,mx+mr+glow,my+mr+glow],fill=(255,240,180,60))
        d.ellipse([mx-mr,my-mr,mx+mr,my+mr],fill=(230,230,220,alpha))
        for dx,dy,r in [(-40,-30,28),(35,20,20),(0,55,16)]:
            d.ellipse([mx+dx-r,my+dy-r,mx+dx+r,my+dy+r],fill=(190,190,180,alpha))
    else:
        # dashed circle where moon was
        for a in range(0,360,12):
            x1,y1=mx+math.cos(math.radians(a))*mr,my+math.sin(math.radians(a))*mr
            x2,y2=mx+math.cos(math.radians(a+6))*mr,my+math.sin(math.radians(a+6))*mr
            d.line([x1,y1,x2,y2],fill=(255,80,80),width=5)
        d.text((mx-150,my+mr+30),"MOON VANISHED!",font=font(54),fill=(255,80,80),stroke_width=3,stroke_fill=(0,0,0))
    # ocean waves bottom, flatten after 12s
    amp=28 if t<12 else max(3,28-(t-12)*3)
    pts=[(x,H-90+math.sin(x/90+t*3)*amp) for x in range(0,W,20)]
    d.polygon(pts+[(W,H),(0,H)],fill=(10,60,140,220))
    # text timeline
    if t<3: txt,sub="WHAT IF THE MOON","DISAPPEARED TONIGHT?"
    elif t<12: txt,sub="FIRST HOUR","Tides begin to die..."
    elif t<20: txt,sub="FIRST DAY","Nights turn pitch black"
    else: txt,sub="FIRST YEAR","Earth starts to wobble"
    d.text((70,60),txt,font=font(92),fill=(255,220,0),stroke_width=5,stroke_fill=(0,0,0))
    d.text((74,170),sub,font=font(56),fill=(255,255,255),stroke_width=3,stroke_fill=(0,0,0))
    # progress bar
    d.rectangle([0,H-12,W*t/DUR,H],fill=(255,60,60))
    return im
os.makedirs("frames",exist_ok=True)
for i in range(FPS*DUR):
    frame(i/FPS).save(f"frames/{i:05d}.png")
# synth music bed
import wave,struct
sr=44100; w=wave.open("bed.wav","wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
for i in range(sr*DUR):
    t=i/sr; v=0.12*math.sin(2*math.pi*110*t)+0.08*math.sin(2*math.pi*165*t)*(0.5+0.5*math.sin(2*math.pi*0.25*t))
    if abs(t-8)<0.4: v+=0.25*math.sin(2*math.pi*60*t)*math.exp(-abs(t-8)*6)
    w.writeframes(struct.pack("<h",int(max(-1,min(1,v))*32767)))
w.close()
subprocess.run(["ffmpeg","-y","-framerate",str(FPS),"-i","frames/%05d.png","-i","bed.wav",
 "-c:v","libx264","-crf","18","-preset","medium","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k",
 "-shortest",OUT],check=True)
print("DONE",OUT,os.path.getsize(OUT))
